"""Private, lossless follow-up comparisons. Keep inputs and outputs outside Git.

From the repo root, working inside an ignored directory such as private-training/:

    python -m training.vespera.paired freeze trial-A frames.json renders key.json
    python -m training.vespera.paired build key.json renders review.html
    python -m training.vespera.paired score key.json votes.txt

frames.json is a list of {key, group, sha256} records, where key is the
original TIFF stem and sha256 identifies its bytes. Optional dims, source,
title, n and xy follow build_blind. An optional tip is shown beside the views.
Supply renders/<stem>/base.png and trial.png stripped of metadata. Freeze
randomizes the order once and binds the private key to the exact PNG files.
Build preserves their bytes. Keep the HTML private as well as the key.
Score takes copied text or exported JSON. These are follow-up decisions on
existing examples, so scoring never appends observations to the training set.
"""
import argparse
import base64
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import random
import re

from PIL import Image

from .build_blind import _metadata, _safe_id

SLOTS = ('1', '2')
SCHEMA = 'skycrome-blind-v1'


def _batch(code, files, labels, images):
    payload = json.dumps([files, labels, images], sort_keys=True, allow_nan=False)
    return 'Skycrome.Ves' + _safe_id(code) + '.' + hashlib.sha256(payload.encode()).hexdigest()[:12]


def _frames(files):
    if not isinstance(files, list) or not files:
        raise ValueError('Expected at least one frame')
    seen = set()
    digests = set()
    for f in files:
        if not isinstance(f, dict):
            raise ValueError('Expected frame record')
        stem = _safe_id(f.get('key'))
        digest = f.get('sha256')
        if not isinstance(digest, str) or not re.fullmatch('[a-fA-F0-9]{64}', digest):
            raise ValueError('Invalid source fingerprint')
        if stem in seen or digest.lower() in digests:
            raise ValueError('Duplicate frame or TIFF')
        group = f.get('group')
        if not isinstance(group, str) or not group.strip() or len(group.splitlines()) != 1 or ' — ' in group:
            raise ValueError('Invalid group')
        seen.add(stem)
        digests.add(digest.lower())
    return seen


def validate(key):
    """Check all identities and the ordered slot manifest before building or scoring."""
    if not isinstance(key, dict) or not {'batch', 'files', 'labels', 'images'} <= key.keys():
        raise ValueError('Missing paired key data')
    files, labels, images = key['files'], key['labels'], key['images']
    stems = _frames(files)
    if not isinstance(labels, dict) or set(labels) != stems:
        raise ValueError('Mismatched labels')
    if not isinstance(images, list) or len(images) != 2 * len(files):
        raise ValueError('Expected exactly two image fingerprints per frame')
    for i, f in enumerate(files):
        stem, dims = f['key'], f.get('dims')
        if not isinstance(dims, list) or len(dims) != 2 or not all(type(d) is int and d > 0 for d in dims):
            raise ValueError('Invalid working size')
        _metadata(f, dims)
        order = labels[stem]
        if not isinstance(order, dict) or set(order) != set(SLOTS):
            raise ValueError('Invalid slots')
        variants = {_safe_id(v) for v in order.values()}
        if len(variants) != 2 or variants & {'none', 'tie', 'mixed'}:
            raise ValueError('Expected two distinct, non-reserved variant names')
        for j, slot in enumerate(SLOTS):
            row = images[2*i+j]
            if (not isinstance(row, (list, tuple)) or len(row) != 3 or
                    tuple(row[:2]) != (stem, slot) or not isinstance(row[2], str) or
                    not re.fullmatch('[a-f0-9]{64}', row[2])):
                raise ValueError('Invalid or out-of-order image fingerprint')
    match = re.fullmatch(r'Skycrome\.Ves([A-Za-z0-9_-]+)\.[0-9a-f]{12}', str(key['batch']))
    if not match or key['batch'] != _batch(match[1], files, labels, images):
        raise ValueError('Unexpected paired review identifier')


def _preview(root, stem, variant, dims):
    path = (root / stem / (variant + '.png')).resolve(strict=True)
    if root not in path.parents:
        raise ValueError('Preview escapes render directory')
    raw = path.read_bytes()
    with Image.open(io.BytesIO(raw), formats=('PNG',)) as image:
        if (dims is not None and dims != list(image.size)) or getattr(image, 'is_animated', False):
            raise ValueError('Invalid or misaligned preview')
        image.load()
        return list(image.size), hashlib.sha256(raw).hexdigest(), raw


def freeze(code, files, renders):
    """Return a new private codebook without changing the caller's records."""
    _safe_id(code)
    _frames(files)
    root = Path(renders).resolve(strict=True)
    records, labels, images = [], {}, []
    rng = random.SystemRandom()
    for f in files:
        stem, dims = f['key'], f.get('dims')
        labels[stem] = dict(zip(SLOTS, rng.sample(['base', 'trial'], 2)))
        for slot, variant in labels[stem].items():
            dims, digest, _ = _preview(root, stem, variant, dims)
            images.append([stem, slot, digest])
        records.append(dict(f, dims=dims))
    key = dict(batch=_batch(code, records, labels, images), files=records, labels=labels, images=images)
    validate(key)
    return key


def build(key, renders, output):
    """Regenerate an offline viewer in the original order with byte-identical PNGs."""
    validate(key)
    if Path(output).suffix.lower() != '.html':
        raise ValueError('Choose an HTML output file')
    root = Path(renders).resolve(strict=True)
    metadata = [dict(_metadata(f, f['dims']), tip=str(f.get('tip') or '')) for f in key['files']]
    images = []
    for i, (stem, slot, expected) in enumerate(key['images']):
        variant = key['labels'][stem][slot]
        _, digest, raw = _preview(root, stem, variant, metadata[i//2]['dims'])
        if digest != expected:
            raise ValueError('Preview changed since freeze')
        images.append(f'<script type="application/octet-stream" id="{stem}-{slot}">'
                      f'data:image/png;base64,{base64.b64encode(raw).decode("ascii")}</script>')
    page = Path(__file__).with_name('paired.html').read_text(encoding='utf-8')
    page = page.replace('__PREFS__', json.dumps(key['batch'])).replace('__IMAGES__', '\n'.join(images))
    data = json.dumps(metadata, allow_nan=False).replace('<', r'\u003c')
    with Path(output).open('x', encoding='utf-8') as out:
        out.write(page.replace('__DATA__', data, 1))


def _summary(text, batch, files):
    code, digest = batch.split('.')[1:]
    lines = text.splitlines()
    if not lines or lines[0] != f'Skycrome Vespera {code[3:]} · {digest}':
        raise ValueError('Wrong batch header')
    answers = []
    for line in lines[1:]:
        if not line.strip():
            continue
        name, vote = line.split(' — ', 1)
        file, target = name.split(' ', 1)
        if file not in files:
            raise ValueError('Unknown file')
        vote, _, note = vote.partition(' · ')
        vote, sep, stars = vote.partition(' con le stelle di ')
        if sep and stars not in SLOTS:
            raise ValueError('Invalid star slot')
        choice = {'Pari': 'tie', 'Nessuna': 'none', 'senza voto': None}.get(vote, vote)
        answers.append(dict(file=file, sha256=files[file]['sha256'], target=target,
                            choice=choice, stars=stars or None, note=note))
    return dict(schema=SCHEMA, batch=batch, answers=answers)


def decode(key, text):
    """Decode a text summary, JSON string or exported dict, preserving ties and omissions."""
    validate(key)
    files = {f['key'] + '.TIF': f for f in key['files']}
    doc = text
    if isinstance(text, str):
        text = text.lstrip('\ufeff').strip()
        doc = json.loads(text) if text.startswith('{') else _summary(text, key['batch'], files)
    if (not isinstance(doc, dict) or doc.get('batch') != key['batch'] or
            doc.get('schema') != SCHEMA or not isinstance(doc.get('answers'), list)):
        raise ValueError('Wrong review or missing answers')
    results, counts = {}, Counter()
    for row in doc['answers']:
        if not isinstance(row, dict) or not isinstance(row.get('file'), str) or 'choice' not in row:
            raise ValueError('Invalid answer record')
        name = row['file']
        f = files.get(name)
        if (not f or name in results or row.get('sha256') != f['sha256'] or
                row.get('target') != f['group']):
            raise ValueError('Check filename, digest, group and duplicates')
        choice, stars, note = row['choice'], row.get('stars'), row.get('note', '')
        if (choice not in (*SLOTS, 'none', 'tie', None) or not isinstance(note, str) or
                (stars is not None and (choice not in SLOTS or stars not in SLOTS))):
            raise ValueError('Invalid vote')
        slots = key['labels'][f['key']]
        selected = slots.get(choice, choice)
        mixed = stars is not None and stars != choice
        if selected:
            counts['mixed' if mixed else selected] += 1
        results[name] = dict(diffuse=selected, stars=slots.get(stars or choice), mixed=mixed, note=note)
    pending = [name for name in files if not results.get(name, {}).get('diffuse')]
    return dict(batch=key['batch'], results=results, counts=dict(counts), pending=pending)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    create = commands.add_parser('freeze')
    create.add_argument('code')
    create.add_argument('frames', type=Path)
    create.add_argument('renders', type=Path)
    create.add_argument('key', type=Path)
    page = commands.add_parser('build')
    page.add_argument('key', type=Path)
    page.add_argument('renders', type=Path)
    page.add_argument('output', type=Path)
    score = commands.add_parser('score')
    score.add_argument('key', type=Path)
    score.add_argument('votes', type=Path)
    args = parser.parse_args()
    if args.command == 'freeze':
        key = freeze(args.code, json.loads(args.frames.read_text(encoding='utf-8-sig')), args.renders)
        with args.key.open('x', encoding='utf-8') as out:
            json.dump(key, out, ensure_ascii=False, indent=2)
        return
    key = json.loads(args.key.read_text(encoding='utf-8-sig'))
    if args.command == 'build':
        build(key, args.renders, args.output)
    else:
        print(json.dumps(decode(key, args.votes.read_text(encoding='utf-8-sig')), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
