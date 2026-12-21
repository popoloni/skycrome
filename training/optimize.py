"""Small-budget desktop search over sparse, absolute editor adjustments.

The callback renders from the original on every trial. The caller owns the
images, registration and scoring. No model or image is read or written here.
"""
from copy import deepcopy
import math
from numbers import Real

from cielo.algorithms.advanced import ADVANCED_RANGES, advanced_settings


# Smaller search envelope than the editor. Each entry gives lower/upper
# bounds and a coarse coordinate step. A sky target of zero means "automatic".
_SEARCH = {
    'star_size': (76, 118, 12), 'star_light': (72, 125, 12),
    'star_color': (72, 140, 16), 'halo_reduction': (0, 60, 32),
    'protect_stars': (0, 65, 24), 'sky_target': (0, 45, 6),
    'sky_softness': (0, 70, 32), 'faint_lift': (0, 75, 30),
    'highlights': (0, 80, 40), 'local_small': (-40, 60, 24),
    'local_medium': (-40, 60, 28), 'local_large': (-40, 60, 24),
    'temperature': (-40, 40, 16), 'tint': (-30, 30, 10),
    'vibrance': (-55, 55, 25), 'suppress_green': (0, 60, 25),
    'sat_red': (-50, 50, 18), 'sat_cyan': (-50, 50, 16),
    'sat_blue': (-50, 50, 16), 'red_hue': (-12, 12, 4),
    'preserve_faint': (0, 60, 26), 'sky_denoise': (0, 60, 25),
    'ring_guard': (0, 65, 30), 'fine_detail': (-40, 55, 20),
    'noise_amount': (.55, 1., .12),
}
_NEUTRAL = {key: ADVANCED_RANGES[key][2] for key in _SEARCH if key != 'noise_amount'}
_NEUTRAL['noise_amount'] = 1.


def _number(value):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError('Expected a finite metric or setting')
    return float(value)


def _ratio(value):
    value = _number(value)
    if not 0 <= value <= 1:
        raise ValueError('Expected a value between zero and one')
    return value


def safe_score(baseline, candidate):
    """Check guards independently of loss, always relative to the original.

    Permit at most one percentage point of additional star loss and one
    additional clipped channel sample per 10,000 at either end of the range.
    """
    try:
        base, new = baseline['guards'], candidate['guards']
        if _ratio(new['star_retention']) + .01 < _ratio(base['star_retention']):
            return False
        for key in ('added_clip', 'added_black'):
            if key == 'added_black' and key not in base and key not in new:
                continue
            if _ratio(new[key]) > _ratio(base[key]) + .0001:
                return False
        return True
    except (TypeError, KeyError, ValueError, OverflowError):
        return False


def _score(raw):
    """Keep only numeric evidence, never callback metadata or source paths."""
    guards = raw['guards']
    clean = {k: _ratio(guards[k]) for k in ('star_retention', 'added_clip')}
    for key in ('added_black', 'reference_clip', 'candidate_clip'):
        if key in guards:
            clean[key] = _ratio(guards[key])
    if 'reference_stars' in guards:
        count = _number(guards['reference_stars'])
        if count < 0 or not count.is_integer():
            raise ValueError('Invalid reference star count')
        clean['reference_stars'] = int(count)
    result = dict(loss=_ratio(raw['loss']), guards=clean,
                  components={k: _number(v) for k, v in raw['components'].items()
                              if isinstance(k, str) and k.isidentifier()})
    if 'hints' in raw:
        result['hints'] = {key: _number(raw['hints'][key])
                           for key in ('sky_target', 'temperature', 'vibrance',
                                       'star_size', 'star_light', 'noise')
                           if key in raw['hints']}
    return result


def _start(seed):
    if seed is None:
        return {}
    if not isinstance(seed, dict) or set(seed) - {'advanced', 'noise_amount'}:
        raise ValueError('Expected sparse advanced controls and optional noise_amount')
    advanced = seed.get('advanced', {})
    if not isinstance(advanced, dict) or set(advanced) - (_SEARCH.keys() & ADVANCED_RANGES.keys()):
        raise ValueError('Unsupported training control')
    settings = advanced_settings(advanced)
    values = {k: settings[k] for k in advanced}
    values['noise_amount'] = _ratio(seed.get('noise_amount', 1.))
    for k, value in values.items():
        low, high, _ = _SEARCH[k]
        if not low <= value <= high:
            raise ValueError('Seed exceeds the search envelope for ' + k)
    return {k: v for k, v in values.items() if v != _NEUTRAL[k]}


def _overlay(point):
    advanced = {k: v for k, v in point.items() if k != 'noise_amount'}
    result = {'advanced': advanced} if advanced else {}
    if 'noise_amount' in point:
        result['noise_amount'] = point['noise_amount']
    return result


def _move(point, direction, scale=1.):
    proposal = point.copy()
    for key, step in direction.items():
        low, high, _ = _SEARCH[key]
        old = point.get(key, _NEUTRAL[key])
        value = min(high, max(low, old + scale*step))
        value = round(value, 6) if key == 'noise_amount' else round(value)
        if value == _NEUTRAL[key]:
            proposal.pop(key, None)
        else:
            proposal[key] = value
    return proposal


def _directions(score):
    """Poll coupled control groups, prioritising the largest measured mismatches."""
    hints = score.get('hints', {})
    error = score['components']
    size = 10 if hints.get('star_size', 0) > 0 else -12
    light = 10 if hints.get('star_light', 0) > 0 else -10
    warmth = 16 if hints.get('temperature', 0) > 0 else -16
    colour = -1 if hints.get('vibrance', 0) < 0 else 1
    noise = [dict(sky_denoise=28), dict(noise_amount=-.12, preserve_faint=20)]
    if hints.get('noise', 0) < 0:
        noise.reverse()
    target = round(min(45, max(5, hints.get('sky_target', 22))))
    groups = [
        ('stars diameter', dict(star_size=size, star_light=light, protect_stars=24)),
        ('diffuse transition', dict(faint_lift=30, sky_softness=32)),
        ('noise', noise[0]),
        ('colour', dict(vibrance=colour*24)),
        ('structure', dict(local_small=24, local_medium=30, local_large=18)),
        ('sky', dict(sky_target=target)),
        ('halo', dict(halo_reduction=32)),
        ('colour', dict(temperature=warmth)),
        ('highlights clipping', dict(highlights=42)),
        ('noise', noise[1]),
        ('structure', dict(fine_detail=20, ring_guard=30)),
        ('colour', dict(sat_red=colour*18)),
        ('stars', dict(star_color=16)),
        ('colour', dict(tint=8, suppress_green=25)),
        ('transition', dict(preserve_faint=30)),
        ('colour', dict(sat_cyan=colour*16, sat_blue=colour*16, red_hue=-4)),
    ]
    # Stable ties preserve a useful order for custom objectives without hints.
    groups.sort(key=lambda pair: max(error.get(k, 0) for k in pair[0].split()), reverse=True)
    return [step for _, step in groups]


def optimize(evaluate, *, budget=24, seed=None):
    """Return the best safe settings and the audit trail of actual renders.

    Budget includes the unmodified reference run and the optional seed.
    Each callback receives an independent overlay on the same Classic profile.
    A perfect baseline, ties and unsafe changes preserve the original rendering.
    """
    if type(budget) is not int or budget < 1:
        raise ValueError('A positive integer render budget is required')
    start = _start(seed)
    baseline = _score(evaluate({}))
    best, point = baseline, {}
    history = [dict(settings={}, loss=baseline['loss'], safe=True, accepted=True)]
    seen = {()}

    def poll(proposal):
        nonlocal best, point
        key = tuple(sorted(proposal.items()))
        if key in seen or len(history) >= budget or best['loss'] == 0:
            return 0.
        seen.add(key)
        settings = _overlay(proposal)
        score = _score(evaluate(deepcopy(settings)))
        safe = safe_score(baseline, score)
        gain = best['loss'] - score['loss'] if safe else 0.
        history.append(dict(settings=settings, loss=score['loss'], safe=safe, accepted=gain > 0))
        if gain > 0:
            best, point = score, proposal
        return gain

    poll(start)
    directions = _directions(best)
    improvements = []
    for direction in directions:
        if len(history) >= max(2, 2*budget//3):
            break
        # The sky target is absolute. Adding two pedestal settings is meaningless.
        if 'sky_target' in direction:
            direction = dict(sky_target=direction['sky_target'] - point.get('sky_target', 0))
        gain = poll(_move(point, direction))
        if gain > 0:
            improvements.append((gain, direction))

    # Bisect and extend the successful moves. Include independent coordinates
    # to separate controls whose coupled probe was unhelpful or too strong.
    improvements.sort(key=lambda item: -item[0])
    for _, direction in improvements:
        for scale in (.5, .25):
            anchor = point
            for sign in (-1, 1):
                poll(_move(anchor, direction, sign*scale))
    for scale in (.5, .25, .125, .0625):
        keys = sorted(_SEARCH, key=lambda k: k not in point)
        for key in keys:
            if len(history) >= budget or best['loss'] == 0:
                break
            anchor = point
            if key == 'sky_target' and key not in anchor:
                poll(_move(anchor, {key: 20}))
                continue
            for sign in (-1, 1):
                poll(_move(anchor, {key: _SEARCH[key][2]}, sign*scale))

    return dict(settings=_overlay(point), baseline=baseline, best=best,
                trials=len(history), history=history)
