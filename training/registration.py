"""Register an edited RGB target to the unmodified Skycrome render, offline.

All coordinates are pixel centres in Pillow's corner-based convention. The fitted
similarity maps baseline -> reference. Only the reference is resampled. The same
integer crop must be applied to every candidate before comparing it with the
returned image. No extrapolation, reflection or non-rigid warp is used.
"""
from itertools import combinations
from math import degrees

import numpy as np
from PIL import Image

from cielo.algorithms.astrometry import _at_centroids, _at_pairs, _at_triangles, _at_votes

_FILTER = getattr(Image, 'Resampling', Image)
_AFFINE = getattr(Image, 'Transform', Image).AFFINE


def _stars(image):
    small = image
    if max(image.size) > 1800:
        scale = 1800 / max(image.size)
        size = tuple(round(x * scale) for x in image.size)
        if min(size) < 24:
            raise ValueError('Field too narrow for stellar alignment.')
        small = image.resize(size, _FILTER.LANCZOS)
    points = _at_centroids(np.asarray(small, dtype=np.float32) / 255)
    points = (points + .5) * np.asarray(image.size) / small.size
    if len(points) < 12:
        raise ValueError('Too few stars to verify alignment. Supply a stellar reference '
                         'or register the images externally and use aligned mode.')
    return points[:, 0] + 1j * points[:, 1]


def _xy(z):
    return np.column_stack((z.real, z.imag))


def _triangles(stars):
    if len(stars) <= 34:
        triangles = np.array(list(combinations(range(len(stars)), 3)), dtype=int)
    else:
        near = np.argsort(abs(stars[:, None] - stars), axis=1)[:, 1:8]
        idx = np.array(list(combinations(range(7), 2)))
        origins = np.broadcast_to(np.arange(len(stars))[:, None, None],
                                  (len(stars), len(idx), 1))
        tri = np.concatenate((origins, near[:, idx]), axis=-1).reshape(-1, 3)
        triangles = np.unique(np.sort(tri, axis=1), axis=0)
    return _at_triangles(_xy(stars), triangles)


def _seed(a, b, diameter, count):
    """Use triangle votes to propose pairs, then verify on other bright sources."""
    h, k = min(len(a), count), min(len(b), count)
    q, t = _triangles(a[:h])
    u, r = _triangles(b[:k])
    if not len(q) or not len(u):
        return None
    votes = np.zeros((h, k), dtype=np.int64)
    # Bound triangle cross-products even for near-periodic star patterns.
    for start in range(0, len(u), 96):
        votes += _at_votes(q, t, u[start:start + 96], r[start:start + 96], h, k)
    i, j = np.unravel_index(np.argsort(votes.ravel())[::-1][:24], votes.shape)
    m, n = np.triu_indices(len(i), 1)
    keep = (abs(a[i[m]] - a[i[n]]) > diameter * .09) & (j[m] != j[n])
    m, n = m[keep], n[keep]
    ratios = (b[j[n]] - b[j[m]]) / (a[i[n]] - a[i[m]])
    offsets = b[j[m]] - ratios * a[i[m]]
    best = None
    # Chunk the residuals so even a crowded field has a bounded working set.
    for start in range(0, len(ratios), 8):
        slopes = ratios[start:start + 8]
        shifts = offsets[start:start + 8]
        pred = slopes[:, None] * a[None, :280] + shifts[:, None]
        dist = abs(pred[:, :, None] - b[:400]).min(axis=2)
        tol = np.maximum(1.75, abs(slopes) * max(1.75, diameter * .0025))
        score = np.maximum(0., 1. - dist / tol[:, None]).sum(axis=1)
        p = score.argmax()
        if best is None or score[p] > best[0]:
            best = (score[p], slopes[p], shifts[p])
    return best and best[1:]


def _refine(a, b, initial, size, ref_size):
    """Robust similarity fit with one-to-one assignments and held-out check stars."""
    slope, shift = initial
    # Every fourth baseline star is withheld from hypothesis generation and fitting.
    check = np.arange(len(a)) % 4 == 3
    scale0 = abs(slope)
    if not .05 <= scale0 <= 20:
        return None
    px = max(1., max(ref_size) / 1800, scale0, scale0 * max(size) / 1800)
    for radius in (4., 2.4, 1.6, 1.25):
        i, j = _at_pairs(_xy(b), _xy(slope * a[~check] + shift), radius * px)
        if len(i) < 8:
            return None
        x, y = a[~check][j], b[i]
        dx = x - x.mean()
        norm = np.vdot(dx, dx).real
        if norm <= 0:
            return None
        slope = np.vdot(dx, y - y.mean()) / norm
        shift = y.mean() - slope * x.mean()
    tol = 1.25 * px
    i, j = _at_pairs(_xy(b), _xy(slope * a + shift), tol)
    # Reject coincidental neighbours in very dense fields. This is a conservative
    # uniform-density heuristic, not a significance test.
    chance = len(a) * len(b) * np.pi * tol**2 / np.prod(ref_size)
    withheld = check[j]
    if (len(i) < max(12, chance + 6 * np.sqrt(chance)) or withheld.sum() < 3
            or np.min(np.ptp(_xy(a[j]), axis=0) / size) < .20):
        return None
    errors = abs(slope * a[j] + shift - b[i])
    rms = float(np.sqrt(np.mean(errors**2)))
    if rms > .75 * px or np.median(errors[withheld]) > .8 * px:
        return None
    return slope, shift, dict(matches=len(i), check_stars=int(withheld.sum()),
                              rms_reference_px=round(rms, 4))


def _overlap(size, ref_size, slope, shift):
    """Large axis-aligned common rectangle. Convexity makes four corners sufficient."""
    w, h = size
    y = np.arange(h) + .5
    lo, hi = np.full(h, .5), np.full(h, w - .5)
    origin = slope * (1j * y) + shift
    # Leave room for all four taps in each bicubic interpolation direction.
    for c, base, dim in ((slope.real, origin.real, ref_size[0]),
                         (slope.imag, origin.imag, ref_size[1])):
        if abs(c) < 1e-12:
            hi[(base < 1.51) | (base > dim - 1.51)] = -1
        else:
            p, q = (1.51 - base) / c, (dim - 1.51 - base) / c
            lo = np.maximum(lo, np.minimum(p, q))
            hi = np.minimum(hi, np.maximum(p, q))
    left = np.ceil(lo - .5)
    right = np.floor(hi - .5) + 1
    rows = np.flatnonzero(right - left >= 24)
    if len(rows) < 24:
        raise ValueError('No usable common region.')
    rows = rows[np.linspace(0, len(rows) - 1, min(400, len(rows)), dtype=int)]
    t, b = rows[:, None], rows[None, :]
    l = np.maximum(left[t], left[b])
    r = np.minimum(right[t], right[b])
    area = np.maximum(0, r - l) * np.maximum(0, b - t + 1)
    i, j = np.unravel_index(area.argmax(), area.shape)
    if (area[i, j] < .1 * max(w * h, np.prod(ref_size) / abs(slope)**2)
            or r[i, j] - l[i, j] < 24 or rows[j] - rows[i] < 23):
        raise ValueError('Insufficient common sky area for training.')
    return int(l[i, j]), int(rows[i]), int(r[i, j]), int(rows[j] + 1)


def align_reference(baseline, reference, mode='auto'):
    """Return (cropped aligned reference, baseline crop box, JSON diagnostics).

    auto requires stellar correspondence and fails closed. aligned is an explicit
    assertion by the operator that both images already span the same sky rectangle.
    """
    if mode not in ('aligned', 'auto'):
        raise ValueError('Registration mode must be auto or aligned.')
    for im in (baseline, reference):
        if not isinstance(im, Image.Image) or im.mode != 'RGB' or min(im.size) < 24:
            raise ValueError('Registration requires two RGB images at least 24 px per side.')
    w, h = baseline.size
    u, v = reference.size
    aspect_ok = abs(u * h - w * v) <= max(w, h, u, v)
    report = dict(mode=mode, matches=0, check_stars=0, rms_reference_px=None)
    box = (0, 0, w, h)
    full = mode == 'aligned'
    if full:
        if not aspect_ok:
            raise ValueError('Aligned mode requires the same aspect ratio and sky area.')
    else:
        a, b = _stars(baseline), _stars(reference)
        fit = _refine(a, b, (u/w, 0j), baseline.size, reference.size) if aspect_ok else None
        # Retry with local triangles if editing changed the bright-star order.
        for count in (34, 400):
            if fit is not None:
                break
            seed = _seed(a[np.arange(len(a)) % 4 != 3], b, max(w, h), count)
            if seed is not None:
                fit = _refine(a, b, seed, baseline.size, reference.size)
        if fit is None:
            raise ValueError('No reliable stellar alignment. Check the field, crop and orientation.')
        slope, shift, stats = fit
        report.update(stats)
        corners = np.array([0, w, h * 1j, w + h * 1j])
        exact = corners.real * (u/w) + 1j * corners.imag * (v/h)
        full = aspect_ok and max(abs(slope * corners + shift - exact)) < .25 * max(1., u/w)
    if full:
        # Keep identical pixels for already registered examples.
        result = reference.copy() if baseline.size == reference.size else reference.resize(
            baseline.size, _FILTER.LANCZOS)
        slope, shift = u / w, 0j
    else:
        box = _overlap(baseline.size, reference.size, slope, shift)
        x, y, right, bottom = box
        start = slope * complex(x, y) + shift
        coeff = (slope.real, -slope.imag, start.real, slope.imag, slope.real, start.imag)
        result = reference.transform((right - x, bottom - y), _AFFINE, coeff, _FILTER.BICUBIC)
    report.update(crop=list(box), scale=float(abs(slope)), rotation_deg=degrees(np.angle(slope)),
                  shift_xy=[float(shift.real), float(shift.imag)], full_field=bool(full))
    return result, box, report
