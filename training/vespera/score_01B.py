"""Decode a blind vote export against frozen predictions without refitting."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from .fit_votes import load, split_data


def evaluate(workdir, doc):
    codebook = load(workdir / 'key_01B.json')
    if doc.get('batch') != codebook['batch'] or doc.get('schema') != 'skycrome-blind-v1':
        raise ValueError('Wrong batch or vote schema')
    train, validation = split_data(load(workdir / 'observations.json'))
    fields = {r['id']: r['group'] for r in train + validation}
    held_out = {r['id'] for r in validation}
    index = {r['key'] + '.TIF': r for r in codebook['files']}
    if len(index) != len(codebook['files']):
        raise ValueError('Duplicate file in key')
    pred = {r['id']: r['top'] for r in load(workdir / 'validation_predictions.json')}
    alt = dict(load(workdir / 'signal_cv.json')['validation'])
    if set(pred) != held_out or set(alt) != held_out:
        raise ValueError('Predictions must cover only and all validation records')

    seen = set()
    results = []
    for row in doc['answers']:
        item = index.get(row['file'])
        if item is None or item['sha256'] != row['sha256'] or item['group'] != row['target']:
            raise ValueError('Unknown file or mismatched identity')
        key = item['key']
        if key in seen or fields.get(key) != item['group']:
            raise ValueError('Duplicate vote or mismatched field')
        seen.add(key)
        label = row['choice']
        if label not in ('1', '2', '3', 'none', None):
            raise ValueError('Unknown vote')
        chosen = label if label in ('none', None) else codebook['labels'][key][label]
        results.append(dict(id=key, field=item['group'], vote=chosen, notes=row.get('note', ''),
                            validation=key in held_out, top=pred.get(key), signal=alt.get(key)))

    # Rejected training examples can be voted on again but never enter validation metrics.
    valid = [r for r in results if r['validation'] and r['vote'] not in (None, 'none')]
    metrics = {}
    for col in ('top', 'signal'):
        by_field = defaultdict(list)
        for row in valid:
            by_field[row['field']].append(row[col] == row['vote'])
        metrics[col] = dict(correct=sum(map(sum, by_field.values())), evaluated=len(valid),
                            fields=len(by_field), macro=mean(map(mean, by_field.values())) if by_field else None)
    return dict(results=results, metrics=metrics,
                validation_rejections=sum(r['validation'] and r['vote'] == 'none' for r in results))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workdir', type=Path, help='Private directory with observations, key and predictions')
    parser.add_argument('votes', type=Path, help='Blind JSON vote export')
    args = parser.parse_args()
    print(json.dumps(evaluate(args.workdir, load(args.votes)), ensure_ascii=False, indent=2))
