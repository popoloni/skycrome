"""Desktop fit, grouped validation and evaluation of a frozen Skycrome model."""
from collections import defaultdict
import json
from pathlib import Path
import tempfile

from cielo.learning.predictor import (FEATURE_NAMES, MODEL_SCHEMA, VERSION, predict,
                                      read_model, transfer_key, validate_model)
from training.optimize import safe_score
from training.pairs import open_pair, read_pairs


def build_model(rows, transfer=()):
    return validate_model(dict(schema=MODEL_SCHEMA, engine=VERSION, features=list(FEATURE_NAMES),
                               examples=rows, transfer=sorted(transfer)))


def _write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2,
                               allow_nan=False) + '\n', encoding='utf-8')


def _passes(base, result):
    return result['loss'] <= base['loss'] + 1e-9 and safe_score(base, result)


def _record(case, entry, folder):
    _write(folder / 'features.json', case.features)
    _write(folder / 'registration.json', case.registration)
    _write(folder / 'baseline.json', case.base_score)
    return dict(id=entry['id'], split=entry['split'], target=case.target,
                features=case.features, base=case.base, baseline=case.base_score)


def _fit(entries, folder, budget, log):
    rows, records = [], []
    for entry in entries:
        if entry['split'] != 'train':
            continue
        log('Fit ' + entry['id'])
        dest = folder / 'cases' / entry['id']
        with open_pair(entry) as case:
            record = _record(case, entry, dest)
            fit = case.fit(budget)
            _write(dest / 'optimized.json', fit)
            record.update(method=fit['method'], trials=fit['trials'],
                          settings=fit['settings'], best=fit['best'])
            records.append(record)
            if not _passes(case.base_score, fit['best']):
                raise ValueError('Unsafe fit for ' + entry['id'])
            if fit['best']['loss'] < case.base_score['loss'] and fit['settings']:
                row = dict(features=case.features, settings=fit['settings'])
                if any(old['features'] == row['features'] and old != row for old in rows):
                    raise ValueError('Conflicting labels for an identical descriptor')
                if row not in rows:
                    rows.append(row)
        del case
    if not records:
        raise ValueError('A fit requires at least one training field')
    return rows, records


def _check_transfer(rows, records, entries, log):
    """Leave out the whole object, including other stacks or acquisition types."""
    groups = defaultdict(list)
    for rec in records:
        others = [r for r in rows if r['features']['target'] != rec['target']]
        for level in ('family', 'global'):
            key = transfer_key(level, rec['features'])
            proposal = predict(rec['features'], rec['base'], build_model(others, [key]),
                               levels=(level,))
            check = dict(id=rec['id'], target=rec['target'], reason=proposal['reason'])
            groups[key].append(check)
            if not proposal['accepted']:
                continue
            log('Cross-validation ' + key + ' ' + rec['id'])
            with open_pair(entries[rec['id']]) as case:
                score = case.score(proposal['options'])
                check.update(classic=case.base_score['loss'], adaptive=score['loss'],
                             passed=_passes(case.base_score, score))
            del case

    summary, enabled = {}, []
    for key, checks in groups.items():
        # Average by object, not by exposure count. Refuse any regression.
        by_object = defaultdict(list)
        for check in checks:
            if 'passed' in check:
                gain = (check['classic'] - check['adaptive']) / max(1e-8, check['classic'])
                by_object[check['target']].append(gain)
        count = len(by_object)
        mean = sum(sum(g) / len(g) for g in by_object.values()) / max(1, count)
        approved = (count >= (3 if key.startswith('family/') else 5) and
                    mean >= .01 and all(c.get('passed', True) for c in checks))
        if approved:
            enabled.append(key)
        summary[key] = dict(enabled=approved, evaluated_targets=count,
                            mean_relative_gain=mean, checks=checks)
    return sorted(enabled), summary


def _validate(entry, folder, model, previous, rec, log):
    # Reuse a known render only for a literally identical recipe in the same run.
    # A separate 'evaluate' invocation always recomputes from the input.
    def proposals(item):
        proposal = predict(item['features'], item['base'], model)
        old = predict(item['features'], item['base'], previous) if previous is not None else None
        return proposal, old

    def known(item, recipe):
        if recipe is None or recipe['options'] == item['base']:
            return item['baseline']
        if 'best' in item and recipe['options'] == {**item['base'], **item['settings']}:
            return item['best']
        return None

    dest = folder / 'cases' / entry['id']
    if rec is not None:
        proposal, old = proposals(rec)
        score, prior = known(rec, proposal), known(rec, old)
    if rec is None or score is None or prior is None:
        log('Evaluate ' + entry['id'])
        with open_pair(entry) as case:
            if rec is None:
                rec = _record(case, entry, dest)
            proposal, old = proposals(rec)
            score = case.score(proposal['options'])
            prior = (case.base_score if old is None else score if old['options'] == proposal['options']
                     else case.score(old['options']))
    base = rec['baseline']
    passed = _passes(base, score) and _passes(prior, score)
    _write(dest / 'validation.json', dict(prediction=proposal, score=score,
                                          previous=prior if old else None, passed=passed))
    result = dict(id=rec['id'], target=rec['target'], split=entry['split'], passed=passed,
                  classic=base['loss'], adaptive=score['loss'], level=proposal['level'],
                  similarity=proposal['confidence'], reason=proposal['reason'],
                  guards=score['guards'])
    if old is not None:
        result['previous'] = prior['loss']
    if 'method' in rec:
        result.update(method=rec['method'], trials=rec['trials'])
    return result


def _run(entries, folder, model, previous, budget, log):
    fitting = model is None
    transfer, records = {}, []
    if fitting:
        rows, records = _fit(entries, folder, budget, log)
        if previous is not None:
            required = {r['features']['target'] for r in previous['examples']}
            if required.difference(r['target'] for r in records):
                raise ValueError('Include the previous training fields for a regression check')
        scopes, transfer = _check_transfer(rows, records, {e['id']: e for e in entries}, log)
        model = build_model(rows, scopes)
    trained = {r['features']['target'] for r in model['examples']}
    trained.update(r['target'] for r in records)
    if previous is not None:
        trained.update(r['features']['target'] for r in previous['examples'])
    fitted = {r['id']: r for r in records}
    results = []
    for entry in entries:
        result = _validate(entry, folder, model, previous, fitted.get(entry['id']), log)
        if result['split'] == 'test' and result['target'] in trained:
            raise ValueError('Test object overlaps the training set: ' + result['target'])
        results.append(result)
    passed = bool(model['examples']) and all(r['passed'] for r in results)
    report = dict(action='fit' if fitting else 'evaluate', engine=VERSION,
                  passed=passed, model_rows=len(model['examples']), transfer=model['transfer'],
                  cross_validation=transfer, cases=results,
                  test_targets=len({r['target'] for r in results if r['split'] == 'test'}),
                  fallback_count=sum(r['level'] == 'classic' for r in results))
    _write(folder / 'report.json', report)
    if fitting and passed:
        _write(folder / 'adaptive.json', model)
        read_model(folder / 'adaptive.json')  # Check the on-device size limit too.
    return report


def run(manifests, out, *, model=None, previous=None, budget=24, log=print):
    """Write a new experiment directory. Never replace a model or a previous run."""
    out = Path(out)
    if out.exists() or out.is_symlink():
        raise FileExistsError('Choose a new output directory')
    if type(budget) is not int or budget < 1:
        raise ValueError('Use a positive render budget')
    entries = [e for manifest in manifests for e in read_pairs(manifest)]
    if not entries or len({e['id'].lower() for e in entries}) != len(entries):
        raise ValueError('Provide distinct case IDs across manifests')
    paths = [e[k] for e in entries for k in ('input', 'reference')]
    if len(set(paths)) != len(paths):
        raise ValueError('Repeated input or reference across manifests')
    if model is not None:
        model = read_model(model)
    if previous is not None:
        previous = read_model(previous)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / 'run'
        report = _run(entries, folder, model, previous, budget, log)
        if out.exists() or out.is_symlink():
            raise FileExistsError('Output directory appeared during fit')
        folder.rename(out)
    return report
