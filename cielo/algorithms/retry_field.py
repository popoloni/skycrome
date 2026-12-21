"""Secondo tentativo astrometrico locale per stelle sature e campi ritagliati."""

import base64
import itertools
import zlib

import numpy as np

from cielo.algorithms.astrometry import (
    _at_hypothesis, _at_plane, _at_refine, _at_sky, _at_triangles, _at_votes,
)
from cielo.algorithms.filters import _gauss, _mad, _max_filter, _wave_blur
from cielo.arrays import _luma, _resize_float
from cielo.catalog import _AT_CONES, _AT_PAYLOAD, _AT_TARGETS


def _retry_centroids(rgb):
    """Rank by a wider aperture to retain the bright, flat-topped stars in exports."""
    height, width = rgb.shape[:2]
    lum = _luma(rgb)
    scale = min(1., 2048. / max(height, width))
    if scale < 1:
        lum = _resize_float(lum, (max(1, round(width * scale)), max(1, round(height * scale))))
    h, w = lum.shape
    smoothed = _gauss(lum, 2.4)
    signal = smoothed - _wave_blur(smoothed, 10)
    threshold = max(1.e-9, 6. * _mad(signal[::3, ::3]))
    y, x = np.where((signal == _max_filter(signal, 4)) & (signal > threshold))
    best = np.argsort(signal[y, x])[::-1][:650]
    radius = 5
    dy, dx = np.mgrid[-radius:radius + 1, -radius:radius + 1]
    ring = dx**2 + dy**2 >= radius**2
    points = []
    for k in best:
        u, v = x[k], y[k]
        if min(u, v, w-1-u, h-1-v) < radius:
            continue
        tile = lum[v-radius:v+radius+1, u-radius:u+radius+1]
        flux = np.maximum(0., tile - np.median(tile[ring]))
        flux[ring] = 0.
        total = float(flux.sum())
        if total <= 0 or total < 1.6 * float(flux.max()):
            continue
        cx = float((flux * dx).sum() / total)
        cy = float((flux * dy).sum() / total)
        if cx**2 + cy**2 < (.63 * radius)**2:
            points.append((u + cx, v + cy))
    # Preserve the pixel-centre convention of the WCS, even after resampling.
    xy = np.asarray(points, float).reshape(-1, 2)
    return (xy - np.array([w - 1, h - 1]) / 2.) * [width / w, height / h]


def retry_field(rgb, progress=print):
    """Try narrower cones after an unsuccessful first pass. Do not relax WCS checks."""
    progress('Secondo tentativo locale su campi più stretti e stelle sature…')
    size = rgb.shape[:2][::-1]
    xy = _retry_centroids(rgb)
    failed = dict(status='unsolved', detected=len(xy), working_size=list(size))
    if len(xy) < 15:
        return failed

    def triangles(n):
        return np.array(list(itertools.combinations(range(n), 3)))

    n = min(17, len(xy))
    q, t = _at_triangles(xy[:n], triangles(n))
    if not len(t):
        return failed
    stars = np.frombuffer(zlib.decompress(base64.b64decode(_AT_PAYLOAD)), '<i4').reshape(-1, 3).astype(float)
    stars[:, :2] /= 1.e6
    vectors = _at_sky(stars[:, :2])
    # Reserve control stars *before* generating triangles. Even sparse fields
    # then have an independent holdout for the original WCS validation.
    train = stars[:, 2].astype(int) % 4 != 0
    limits = np.cos(np.deg2rad([.65, 1., 1.3]))
    combos = {k: triangles(k) for k in range(8, 23)}
    shortlist = []
    for name in _AT_CONES:
        center = np.array(_AT_TARGETS[name][:2])
        dots = vectors @ _at_sky(center)
        nearby = np.flatnonzero(train & (dots > limits[-1]))
        previous = None
        for limit in limits:
            ids = nearby[dots[nearby] > limit][:22]
            m = len(ids)
            if m < 8 or np.array_equal(previous, ids):
                continue
            previous = ids
            uv = _at_plane(vectors[ids], center)
            u, j = _at_triangles(uv, combos[m])
            votes = _at_votes(q, t, u, j, n, m)
            score = int(np.sort(votes.max(axis=1))[-6:].sum())
            if score >= 30:
                shortlist.append((score, name, votes, uv))

    for _, name, votes, uv in sorted(shortlist, key=lambda x: x[0], reverse=True)[:12]:
        mat = _at_hypothesis(votes, xy[:n], uv, size)
        if mat is None:
            continue
        center = np.array(_AT_TARGETS[name][:2])
        ids = np.flatnonzero(vectors @ _at_sky(center) > np.cos(np.deg2rad(4.5)))[:900]
        # n=0 reserves every catalogue ID divisible by four as a check star.
        sol = _at_refine(xy, center, mat, vectors[ids], stars[ids], size, 0)
        if sol is not None:
            sol.update(detected=len(xy), atlas_seed=name, method='narrow_field')
            progress('Campo risolto · %s · %d stelle · %.3f″/px' % (
                sol['target'] or 'coordinate', sol['matches'], sol['arcsec_per_pixel']))
            return sol
    return failed
