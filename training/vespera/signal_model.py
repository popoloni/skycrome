"""Experimental ridge-regularized three-way classifier. No target IDs as features."""
import argparse
from pathlib import Path

import numpy as np

from cielo.learning.features import FEATURE_NAMES
from .fit_votes import assess, balanced, load, positive, save, split_data

CLASSES = ('classic', 'A', 'B')
FAMILIES = ('galaxy', 'cluster', 'planetary', 'emission', 'reflection', 'remnant')


def design(row):
    return (row['signal'] + [float(row['coverage'] == 'yes'), float(row['linear'])]
            + [float(row['family'] == f) for f in FAMILIES])


def estimate(rows):
    votes = positive(rows)
    if {r['choice'] for r in votes} != set(CLASSES):
        raise ValueError('Each training fold must contain exactly the classic, A and B classes')
    y = np.array([CLASSES.index(r['choice']) for r in votes])
    targets = np.eye(len(CLASSES))[y]
    w = np.array([weight for _, weight in balanced(votes)])
    counts = w @ targets
    w /= np.sqrt(counts[y])
    w *= len({r['group'] for r in votes}) / w.sum()
    x = np.array([design(r) for r in votes])
    center = np.average(x, axis=0, weights=w)
    x = np.column_stack([np.ones(len(x)), x - center])
    params = np.zeros((x.shape[1], len(CLASSES)))
    for _ in range(600):
        z = x @ params
        probs = np.exp(z - z.max(axis=1, keepdims=True))
        probs /= probs.sum(axis=1, keepdims=True)
        grad = x.T @ (w[:, None] * (probs - targets))
        grad[1:] += params[1:]  # Leave the intercept unpenalized.
        params -= .04 * grad
    features = list(FEATURE_NAMES) + ['mosaic_recognised', 'linear'] + list(FAMILIES)
    return dict(classes=CLASSES, features=features, center=center.tolist(), weights=params.tolist(),
                regularization=1.0, level='offline')


def infer(model, row):
    x = np.r_[1., np.asarray(design(row)) - model['center']]
    z = x @ np.array(model['weights'])
    return model['classes'][np.argmax(z)]


def run(workdir):
    train, validation = split_data(load(workdir / 'observations.json'))
    models = {g: estimate([s for s in train if s['group'] != g]) for g in {r['group'] for r in train}}
    oof = [dict(id=r['id'], choice=r['choice'], group=r['group'], logit=infer(models[r['group']], r))
           for r in train]
    summary = assess(oof, 'logit')
    summary['correct_by_class'] = {v: sum(r['choice'] == v == r['logit'] for r in oof) for v in CLASSES}
    out = estimate(train)
    save(workdir / 'signal.json', out)
    save(workdir / 'signal_cv.json', dict(summary=summary, held_out_fields=oof,
                                          validation=[(r['id'], infer(out, r)) for r in validation]))
    return summary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('workdir', type=Path, help='Private directory containing observations.json')
    print(run(parser.parse_args().workdir))
