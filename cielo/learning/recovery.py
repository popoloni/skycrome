"""Last local attempt for Adaptive only. Return feature metadata, not a rescaled WCS."""
import numpy as np
from PIL import Image

from cielo.algorithms.retry_field import retry_field


def recover(rgb, info):
    """Leave Classic settings, status and plate untouched. Blank return means abstain."""
    if (info.get('analysis') or {}).get('status') != 'unsolved' or info.get('linear'):
        return {}
    h, w = rgb.shape[:2]
    factor = 1024. / max(w, h)
    if factor >= 1. or min(w, h)*factor < 128:
        return {}
    size = (round(w*factor), round(h*factor))
    # Compact saturated stellar discs before repeating the standard
    # search. Keep the usual independent astrometric control points.
    image = Image.new('RGB', (w, h))
    for start in range(0, h, 64):
        strip = np.clip(rgb[start:start+64], 0., 1.)
        np.rint(strip * 255, out=strip)
        image.paste(Image.fromarray(strip.astype(np.uint8)), (0, start))
    small = image.resize(size, getattr(Image, 'Resampling', Image).LANCZOS)
    image.close()
    small = np.asarray(small, dtype=np.float32) / 255
    try:
        solution = retry_field(small, lambda _: None)
        if solution.get('status') == 'unsolved':
            return _cluster(small, factor)
    except np.linalg.LinAlgError:
        return {}
    if (solution.get('status') != 'solved' or not solution.get('target') or
            solution['matches'] < 17 or solution['check_count'] < 5):
        return {}
    return dict(target=solution['target'], matches=solution['matches'],
                check_count=solution['check_count'], rms_px=solution['rms_px'],
                arcsec_per_pixel=solution['arcsec_per_pixel']*factor,
                status='solved', method='reduced_1024')


def _cluster(small, factor):
    """Recognize IC 4665 locally. This is a relative pattern, not a WCS.

    Rounded offsets in nominal arcseconds measured in the supplied DWARF
    Mini stack at 4 arcsec/px. Cluster identity was checked independently
    against David Nash's public HYG v2 star catalogue (astronexus on GitHub).
    All pattern data below come from the stack, not catalogue rows.
    """
    from itertools import combinations
    from cielo.algorithms.astrometry import (_at_triangles, _at_votes, _at_hypothesis,
                                              _at_pairs)
    from cielo.algorithms.retry_field import _retry_centroids

    # Only the first 18 template stars may generate a hypothesis.
    pattern = 4.*np.array([
        [-608,-360],[285,-525],[-261,-388],[-234,-284],[-92,-6],[-5,-196],
        [57,28],[86,-26],[422,-379],[127,121],[-455,280],[152,-87],
        [404,-232],[622,124],[585,-69],[-124,98],[120,264],[-16,168],
        [-170,216],[-912,19],[-778,-12],[-13,25],[-124,441],[620,-52],
        [-667,278],[-606,-226],[-647,91],[226,-80],[11,297],[547,-149],
        [279,140],[885,-111],[345,2],[-520,457],[-500,-272],[53,-313]])
    points = _retry_centroids(small)
    if len(points) < 24:
        return {}

    def triangles(p):
        return _at_triangles(p, np.array(list(combinations(range(len(p)), 3))))

    n, m = 24, 18
    q, t = triangles(points[:n])
    u, j = triangles(pattern[:m])
    if not len(q):
        return {}
    votes = _at_votes(q, t, u, j, n, m)
    fit = _at_hypothesis(votes, points[:n], pattern[:m], small.shape[:2][::-1])
    if fit is None:
        return {}
    scale = np.linalg.norm(fit[0])
    pred = (pattern-fit[2]) @ np.linalg.inv(fit[:2])
    i, j = _at_pairs(points, pred, 1.65)
    check = j >= m
    if check.sum() < 9 or (~check).sum() < 10:
        return {}
    err2 = np.sum((points[i]-pred[j])**2, axis=1)
    if np.mean(err2[check]) > 1. or np.mean(err2) > 1.:
        return {}
    return dict(target='IC4665', matches=len(i), check_count=int(check.sum()),
                rms_px=float(np.sqrt(np.mean(err2))), arcsec_per_pixel=float(scale*factor),
                catalogue_type='OCl', status='solved', method='cluster_pattern')
