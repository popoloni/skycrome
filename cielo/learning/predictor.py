"""Conservative nearest-neighbour regression for the *extra* editor controls.

The input is one small numeric descriptor. The output is a fresh recipe. No
raster, coordinate, image name or user preset is used as a lookup key.
"""
from copy import deepcopy
import json
import math
from pathlib import Path
import re

from cielo.algorithms.advanced import ADVANCED_RANGES, advanced_settings
from cielo.algorithms.finish import finish_settings
from cielo.learning.features import FEATURE_NAMES
from cielo.version import VERSION

MODEL_FILE = Path(__file__).with_name('models') / 'adaptive.json'
MODEL_SCHEMA = 'skycrome-neighbours-v1'
TUNABLE = (
    'star_size', 'star_light', 'star_color', 'halo_reduction', 'protect_stars',
    'sky_target', 'sky_softness', 'faint_lift', 'highlights', 'local_small',
    'local_medium', 'local_large', 'temperature', 'tint', 'vibrance',
    'suppress_green', 'sat_red', 'sat_cyan', 'sat_blue', 'red_hue',
    'preserve_faint', 'sky_denoise', 'ring_guard', 'fine_detail',
)
# Absolute editor intensities are specific to a target and its Classic profile.
_TARGET_CONTROLS = ('star_reduction', 'sharpen', 'contrast', 'boost_signal', 'denoise_luma',
                    'denoise_chroma', 'deconv_detail', 'deconv_stars', 'saturation',
                    'halpha_color', 'sky_cleanup', 'galaxy_tint')
# Only these controls may cross object families. No colour, curves or star size.
_GLOBAL_KEYS = ('sky_softness', 'faint_lift', 'protect_stars', 'preserve_faint',
                'sky_denoise', 'ring_guard', 'fine_detail')
_MIN_TARGETS = {'target': 1, 'family': 3, 'global': 5}
_MIN_SIMILARITY = {'target': .78, 'family': .70, 'global': .66}
_MAX_MODEL_BYTES = 2 * 1024 * 1024


def checked_settings(settings):
    """Reject arbitrary engine switches and unvalidated controller values."""
    if not isinstance(settings, dict) or set(settings) - {'noise_amount', 'advanced', 'diffuse_finish', *_TARGET_CONTROLS}:
        raise ValueError('Unsupported adjustment')
    for key in set(settings).intersection((*_TARGET_CONTROLS, 'noise_amount')):
        v = settings[key]
        if type(v) not in (int, float) or not 0 <= v <= 1:
            raise ValueError('Invalid adjustment strength')
    if 'advanced' in settings:
        advanced = settings['advanced']
        if not isinstance(advanced, dict) or set(advanced).difference((*TUNABLE, 'star_threshold')):
            raise ValueError('Unsupported advanced setting')
        advanced_settings(advanced)
    if 'diffuse_finish' in settings:
        finish = settings['diffuse_finish']
        if not isinstance(finish, dict) or set(finish) not in ({'rgb'}, {'red','green','blue'}):
            raise ValueError('Unsupported curve')
        finish_settings(finish)
    return deepcopy(settings)


def _check_features(f):
    fields = {'target','family','linear','mosaic','instrument','filter','profile','values'}
    if not isinstance(f, dict) or set(f) != fields:
        raise ValueError('Invalid descriptor')
    if not all(type(f[k]) is bool for k in ('linear', 'mosaic')):
        raise ValueError('Invalid data type')
    for key in ('target', 'family', 'instrument', 'filter', 'profile'):
        if not isinstance(f[key], str) or len(f[key]) > 120:
            raise ValueError('Invalid field label')
    if not isinstance(f['values'], list) or len(f['values']) != len(FEATURE_NAMES) or not all(
            type(x) in (float, int) and 0 <= x <= 1 for x in f['values']):
        raise ValueError('Invalid feature vector')


def validate_model(model):
    fields = {'schema', 'engine', 'features', 'examples', 'transfer'}
    if (not isinstance(model, dict) or set(model) != fields or
            model['schema'] != MODEL_SCHEMA or model['engine'] != VERSION or
            model['features'] != list(FEATURE_NAMES)):
        raise ValueError('Incompatible model')
    rows = model['examples']
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ValueError('Invalid training set')
    for row in rows:
        if not isinstance(row, dict) or set(row) != {'features', 'settings'}:
            raise ValueError('Invalid training row')
        _check_features(row['features'])
        if not row['features']['target']:
            raise ValueError('Training rows need an identified field')
        checked_settings(row['settings'])
    if not isinstance(model['transfer'], list) or not all(
            isinstance(k, str) and re.fullmatch(r'(?:family/[a-z]+|global)/[01]/[01]', k)
            for k in model['transfer']):
        raise ValueError('Invalid transfer scope')
    return model


def read_model(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError(path.name)
    with path.open('rb') as stream:
        raw = stream.read(_MAX_MODEL_BYTES + 1)
    if len(raw) > _MAX_MODEL_BYTES:
        raise ValueError('Oversized model')
    return validate_model(json.loads(raw.decode('utf-8')))


def transfer_key(level, features):
    kind = 'family/' + features['family'] if level == 'family' else 'global'
    return '{}/{}/{}'.format(kind, int(features['linear']), int(features['mosaic']))


def _similarity(a, b):
    # Reject known acquisition conflicts. Missing EXIF is common on photo imports.
    if any(a[k] != b[k] for k in ('linear', 'mosaic')):
        return None
    if any(a[k] != b[k] and 'unknown' not in (a[k], b[k]) for k in ('filter', 'instrument')):
        return None
    delta = {key: abs(x-y) for key, x, y in zip(FEATURE_NAMES, a['values'], b['values'])}
    if delta['mixed_emission'] or delta['wide_core']:
        return None
    distance = sum(v*v for v in delta.values()) / len(delta)
    # Downweight on large changes in any single feature, even with similar averages.
    return math.exp(-distance / .055 - max(delta.values())**2 / .25)


def _combine(neighbours, level, options):
    """Blend relative to neutral values. Missing adjustments carry neutral weight."""
    if level == 'target' and neighbours[0][0] >= .99999:
        return deepcopy(neighbours[0][1]['settings'])
    weights = [score**4 for score, _ in neighbours]
    total = sum(weights)
    amount = neighbours[0][0] * {'target': .90, 'family': .70, 'global': .45}[level]
    rows = [r['settings'] for _, r in neighbours]

    def mix(values, default):
        return default + amount * sum(w*(v-default) for w, v in zip(weights, values))/total

    result, advanced = {}, {}
    for key in (_GLOBAL_KEYS if level == 'global' else TUNABLE):
        default = ADVANCED_RANGES[key][2]
        value = round(mix([r.get('advanced', {}).get(key, default) for r in rows], default))
        if value != default:
            advanced[key] = value
    if advanced:
        result['advanced'] = advanced
    noise = round(mix([r.get('noise_amount', 1.) for r in rows], 1.), 3)
    if noise != 1.:
        result['noise_amount'] = noise
    if level == 'target':
        neutral = [32, 64, 128, 192]
        # Target-level regression takes one vote from the nearest stack.
        first = rows[0]
        if 'star_threshold' in first.get('advanced', {}):
            threshold = round(mix([first['advanced']['star_threshold']], 100))
            result.setdefault('advanced', {})['star_threshold'] = threshold
        if first.get('diffuse_finish'):
            result['diffuse_finish'] = {
                k: [round(mix([v], pt)) for v, pt in zip(values, neutral)]
                for k, values in first['diffuse_finish'].items()}
        for key in _TARGET_CONTROLS:
            if key in first and key in options:
                result[key] = round(mix([first[key]], options[key]), 3)
    return checked_settings(result)


def fallback(options, reason, score=0.):
    return dict(options=deepcopy(options), accepted=False, level='classic',
                confidence=round(score, 4), reason=reason)


def predict(features, options, model, levels=('target', 'family', 'global')):
    """Predict from validated data. Allow transfer only in validated strata."""
    _check_features(features)
    best = 0.
    reason = 'no_match'
    for level in levels:
        if level == 'target' and not features['target']:
            continue
        if level == 'family' and features['family'] == 'unknown':
            continue
        nearest = {}
        for row in model['examples']:
            ref = row['features']
            if level == 'target' and features['target'] != ref['target']:
                continue
            if level != 'target' and features['target'] == ref['target']:
                continue
            if level == 'family' and features['family'] != ref['family']:
                continue
            if level == 'target' and features['profile'] != ref['profile']:
                continue
            sim = _similarity(features, ref)
            if sim is None:
                continue
            # One vote per object prevents repeated stacks dominating a family.
            key = ref['target']
            if key not in nearest or sim > nearest[key][0]:
                nearest[key] = (sim, row)
        if not nearest:
            continue
        ranked = sorted(nearest.values(), key=lambda p: -p[0])
        best = max(best, ranked[0][0])
        if level != 'target' and transfer_key(level, features) not in model['transfer']:
            if reason == 'no_match':
                reason = 'unvalidated'
            continue
        candidates = [p for p in ranked if p[0] >= _MIN_SIMILARITY[level]][:5]
        if len(candidates) < _MIN_TARGETS[level]:
            reason = 'low_confidence'
            continue
        edits = _combine(candidates, level, options)
        if edits:
            return dict(options={**deepcopy(options), **edits}, accepted=True,
                        level=level, confidence=round(candidates[0][0], 4), reason='matched')
    return fallback(options, reason, best)


def suggest(features, options, path=MODEL_FILE):
    """Missing, incompatible or damaged data must never block the classic editor."""
    try:
        return predict(features, options, read_model(path))
    except FileNotFoundError:
        return fallback(options, 'no_model')
    except (OSError, ValueError, TypeError, RecursionError, OverflowError):
        return fallback(options, 'invalid_model')
