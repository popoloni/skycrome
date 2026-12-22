"""Rebuild the optional private TIFF replay index from the Vespera 01 review."""
import argparse
import hashlib
import json
from pathlib import Path

from cielo.version import VERSION
from .fit_votes import load


def compile_choices(votes, winners, originals):
    """Use only the original bytes and the winning recipes from the same review."""
    if votes['schema'] != 'skycrome-preferences-v1' or VERSION != '2.5.0':
        raise ValueError('Expected the Vespera 01 vote schema and engine 2.5.0')
    files = {}
    seen = set()
    for answer in votes['answers']:
        choice = answer['choice']
        if choice is None:
            continue
        name = answer['file']
        if (Path(name).name != name or '\\' in name or
                Path(name).suffix.lower() not in ('.tif', '.tiff')):
            raise ValueError('Expected a TIFF basename')
        path = originals / name
        if path.is_symlink() or not path.is_file() or path.stem in seen:
            raise ValueError('Missing, linked or duplicate original')
        seen.add(path.stem)
        digest = hashlib.sha256()
        with path.open('rb') as stream:
            for chunk in iter(lambda: stream.read(262144), b''):
                digest.update(chunk)
            size = stream.tell()
        key = digest.hexdigest()
        bucket = files.setdefault(str(size), {})
        if key != answer['sha256'] or key in bucket:
            raise ValueError('Original does not match the vote or is duplicated')
        entry = dict(choice=choice)
        if choice != 'none':
            if choice not in ('classic', 'A', 'B') or path.stem not in winners:
                raise ValueError('Missing or unsupported winning variant')
            recipe = {'linear': None, 'mosaic': None, 'module': None, **winners[path.stem]}
            if (set(recipe) != {'profile', 'options', 'linear', 'mosaic', 'module'}
                    or recipe['linear'] is not (None if choice == 'classic' else True)
                    or recipe['mosaic'] is not None or recipe['module'] is not None
                    or not isinstance(recipe['profile'], str) or not isinstance(recipe['options'], dict)):
                raise ValueError('Invalid recipe for this vote')
            entry['recipe'] = recipe
        bucket[key] = entry
    return dict(schema='skycrome-local-choices-v1', engine=VERSION, files=files)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ('votes', 'winners', 'originals', 'output'):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    index = compile_choices(load(args.votes), load(args.winners), args.originals)
    data = json.dumps(index, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')
    if len(data) > 256 * 1024:
        parser.error('Replay index exceeds the mobile reader limit')
    with args.output.open('xb') as out:
        out.write(data)
