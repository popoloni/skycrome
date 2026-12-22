"""Install explicitly selected follow-ups into a copy of the local replay index.

python -m training.vespera.apply_paired index.json key.json votes.txt recipes.json out.json

Work in private-training/. For each trial PNG, retain an entry in recipes.json
keyed by its SHA-256 digest with fields source_sha256 and spec. The latter is
a validated development for a known working size. For 02C use kind=settings
and a whole-frame recipe, or supply an additional sky recipe, precondition
and blend kind. For 02D use kind=wings, amount in [0,1] and the accepted
settings from 02C for both passes. See cielo.learning.refinements.checked.

This compiler never modifies the base choice, adds examples, imports comments
or fits the cross-field predictor. The private key binds each slot to its PNG.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from cielo.version import VERSION
from cielo.learning.refinements import SLOTS, checked
from .paired import decode


def apply(index, key, votes, recipes):
    """Attach unmixed trial wins to existing TIFF rows. Replaying a review is idempotent."""
    report = decode(key, votes)
    version = key['batch'].split('.')[1][3:]
    if version not in SLOTS:
        raise ValueError('Unsupported mobile review')
    if index.get('schema') != 'skycrome-local-choices-v1' or index.get('engine') != VERSION:
        raise ValueError('Incompatible replay index')
    output = deepcopy(index)
    rows = {}
    for bucket in output['files'].values():
        for digest, row in bucket.items():
            if digest in rows:
                raise ValueError('Duplicate source')
            rows[digest] = row
    fingerprints = {(stem, slot): digest for stem, slot, digest in key['images']}
    for frame in key['files']:
        stem = frame['key']
        labels = key['labels'][stem]
        if set(labels.values()) not in ({'trial', 'base'}, {'prova', 'voto'}):
            raise ValueError('Expected a baseline and a trial')
        answer = report['results'].get(stem + '.TIF')
        if not answer or answer['mixed'] or answer['diffuse'] not in ('trial', 'prova'):
            continue
        slot = next(s for s, label in labels.items() if label == answer['diffuse'])
        digest = frame['sha256'].lower()
        entry = recipes.get(fingerprints[stem, slot])
        if not isinstance(entry, dict) or entry.get('source_sha256') != digest or digest not in rows:
            raise ValueError('Missing source or trial recipe')
        spec = entry.get('spec')
        row = rows[digest]
        field = SLOTS[version]
        if field in row and row[field] != spec:
            raise ValueError('Conflicting decision for a previously installed review')
        row[field] = deepcopy(spec)
        if checked(row, version)['size'] != frame['dims']:
            raise ValueError('Review size mismatch')
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('index', 'key', 'votes', 'recipes', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()

    def load(path):
        return json.loads(path.read_text(encoding='utf-8-sig'))

    result = apply(load(args.index), load(args.key), args.votes.read_text(encoding='utf-8-sig'),
                   load(args.recipes))
    data = json.dumps(result, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    if len(data) > 256 * 1024:
        parser.error('Replay index exceeds the mobile reader limit')
    with args.output.open('xb') as f:
        f.write(data)


if __name__ == '__main__':
    main()
