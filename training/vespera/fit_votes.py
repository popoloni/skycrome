"""Fit coverage and nearest-field baselines, holding out each training field in turn."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from math import exp, isfinite
from pathlib import Path
from statistics import mean

from cielo.learning.features import FEATURE_NAMES

LABELS = ('A', 'classic', 'B', 'C', 'D')


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def save(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def split_data(rows):
    """Check field isolation even for rejected or as yet unlabelled examples."""
    seen = set()
    train, validation = [], []
    for row in rows:
        if not row['id'] or row['id'] in seen or not row['group']:
            raise ValueError('Missing field or duplicate/missing example ID')
        seen.add(row['id'])
        signal = row['signal']
        if len(signal) != len(FEATURE_NAMES) or not all(isfinite(x) and 0 <= x <= 1 for x in signal):
            raise ValueError('Expected one bounded value per signal feature')
        if row['split'] == 'train' and row['choice'] in LABELS + ('none',):
            train.append(row)
        elif row['split'] == 'validation' and row['choice'] is None:
            validation.append(row)
        else:
            raise ValueError('Expected voted training rows and unlabelled validation rows only')
    if {r['group'] for r in train}.intersection(r['group'] for r in validation):
        raise ValueError('A field appears in both training and validation')
    return train, validation


def positive(rows):
    if any(r['split'] != 'train' for r in rows):
        raise ValueError('Only training data may be fitted')
    votes = [r for r in rows if r['choice'] in LABELS]
    if not votes:
        raise ValueError('No positive training votes')
    return votes


def balanced(rows):
    counts = Counter(r['group'] for r in rows)
    return [(r, 1 / counts[r['group']]) for r in rows]


def hist(weighted):
    counts = dict.fromkeys(LABELS, 0.)
    for row, weight in weighted:
        counts[row['choice']] += weight
    return counts


def fit(data):
    votes = positive(data)
    weighted = balanced(votes)
    strata = {}
    # Unknown coverage does not imply a proven single frame.
    for key in sorted({r['coverage'] for r in votes}):
        sub = [(r, w) for r, w in weighted if r['coverage'] == key]
        strata[key] = dict(groups=len({r['group'] for r, _ in sub}), votes=hist(sub))
    return dict(schema='skycrome-preference-study-01', level='offline', positive=len(votes),
                rejected=sum(r['choice'] == 'none' for r in data),
                groups=len({r['group'] for r in votes}), global_votes=hist(weighted), strata=strata)


def predict(model, row):
    group = model['strata'].get(row['coverage'], {})
    if group.get('groups', 0) < 3:
        return 'abstain'
    return max(group['votes'], key=group['votes'].get)


def neighbours(data, query):
    """At most one compatible stack per field, including in crowded fields."""
    by_group = {}
    for row in positive(data):
        if row['group'] == query['group']:
            raise ValueError('Query field must be held out')
        if row['linear'] != query['linear'] or row['coverage'] != query['coverage']:
            continue
        ds = [(x - y) ** 2 for x, y in zip(row['signal'], query['signal'])]
        score = exp(-mean(ds) / .055 - max(ds) / .25)
        if row['family'] != query['family']:
            score *= .70
        old = by_group.get(row['group'])
        if old is None or old[1] < score:
            by_group[row['group']] = (row, score)
    if len(by_group) < 3:
        return 'abstain'
    scores = hist(sorted(by_group.values(), key=lambda x: -x[1])[:5])
    return max(scores, key=scores.get)


def assess(rows, col):
    acc = defaultdict(list)
    abstained = 0
    for row in rows:
        if row['choice'] not in LABELS:
            continue
        if row[col] == 'abstain':
            abstained += 1
        else:
            acc[row['group']].append(row[col] == row['choice'])
    return dict(correct=sum(map(sum, acc.values())), evaluated=sum(map(len, acc.values())),
                groups=len(acc), macro=round(mean(map(mean, acc.values())), 6) if acc else None,
                abstained=abstained)


def run(workdir):
    train, validation = split_data(load(workdir / 'observations.json'))
    results = []
    for group in sorted({r['group'] for r in train}):
        other = [r for r in train if r['group'] != group]
        fitted = fit(other)
        for q in train:
            if q['group'] != group:
                continue
            res = {k: q[k] for k in ('id', 'group', 'choice', 'coverage')}
            res.update(top=predict(fitted, q), neighbour=neighbours(other, q),
                       constant=max(fitted['global_votes'], key=fitted['global_votes'].get), auto='classic')
            results.append(res)
    report = {k: assess(results, k) for k in ('top', 'constant', 'auto', 'neighbour')}
    for col in LABELS[:3]:
        report['chosen_' + col] = dict(total=sum(r['choice'] == col for r in results),
                                       correct=sum(r['choice'] == r['top'] == col for r in results))
    model = fit(train)
    save(workdir / 'model.json', model)
    save(workdir / 'cv_summary.json', report)
    save(workdir / 'validation_predictions.json', [
        dict(id=r['id'], top=predict(model, r), neighbour=neighbours(train, r)) for r in validation])
    with (workdir / 'cv.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=results[0].keys())
        writer.writeheader()
        writer.writerows(results)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workdir', type=Path, help='Private directory containing observations.json')
    print(run(parser.parse_args().workdir))
