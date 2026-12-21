"""Optional per-target refinement on registered, developed RGB stacks."""
import numpy as np
from PIL import Image, ImageFilter

from cielo.algorithms.finish import finish_lut
from training.optimize import safe_score

_KNOTS = np.array([0., 32., 64., 128., 192., 255.])


def _curve(x, y):
    """Fit a robust, regularized monotone mapping at the editor's four knots."""
    # A prior at every knot keeps weakly sampled highlights near the identity.
    basis = np.stack([np.interp(x, _KNOTS, col) for col in np.eye(6)[1:-1]], axis=1)
    w = np.ones_like(x)
    prior = np.maximum(6., len(x)*np.array([.008, .005, .002, .001]))
    for _ in range(4):
        weighted = basis.T * w
        delta = np.linalg.solve(weighted @ basis + np.diag(prior), weighted @ (y-x))
        residual = y - x - basis @ delta
        w = np.minimum(1., 7./np.maximum(1., abs(residual)))
    pts = np.clip(_KNOTS[1:-1] + delta, [15, 33, 75, 141], [53, 96, 164, 221])
    for i in range(1, 4):
        pts[i] = max(pts[i], pts[i-1]+10)
    return pts


def fit_curves(diffuse, stars, reference):
    """Use diffuse samples only. Exclude star cores and high residuals in the reference."""
    x = np.asarray(diffuse)[::5, ::5, :].astype(float)
    star = np.asarray(stars)[::5, ::5, :].astype(float)
    y = np.asarray(reference)[::5, ::5, :].astype(float)
    valid = (star.max(axis=2) < 4) & (y.max(axis=2) < 246)
    if np.count_nonzero(valid) < 128:
        return {}
    # Constrain the per-channel deviations to avoid giving faint neutral areas a cast.
    curves = np.stack([_curve(x[..., c][valid], (y-star)[..., c][valid]) for c in range(3)])
    mean = curves.mean(axis=0)
    curves = mean + np.clip(curves-mean, [-6, -12, -16, -16], [6, 12, 16, 16])
    return {key: np.rint(col).astype(int).tolist()
            for key, col in zip(('red', 'green', 'blue'), curves)}


def _alternative(base, score):
    """Test a softer stretch and a less aggressive reduction where stars were lost."""
    stars = score['guards']['star_retention']
    reduction = base.get('star_reduction', .65)
    recipe = dict(star_reduction=round(min(.73, reduction*.71 if stars < .90 else reduction*.88), 3),
                  sharpen=.26, contrast=.32, boost_signal=.20,
                  denoise_luma=.94, denoise_chroma=1., deconv_detail=.47, deconv_stars=.41)
    if base.get('emission'):
        recipe.update(saturation=.52, halpha_color=.52, sky_cleanup=.58)
    if base.get('continuum'):
        recipe.update(saturation=.38, galaxy_tint=.18)
    return {k: v for k, v in recipe.items() if k in base and v != base[k]}


def refine(fit, base, render, crop, reference, metrics, stack=None):
    """Rank cheap 8-bit approximations, then verify every winner on the full engine."""
    result = dict(fit, history=list(fit['history']), method='search+curves')
    def consider(settings, exact):
        ok = safe_score(fit['baseline'], exact)
        accept = ok and exact['loss'] < result['best']['loss']
        result['history'].append(dict(settings=settings, loss=exact['loss'],
                                      safe=ok, accepted=accept))
        result['trials'] += 1
        if accept:
            result.update(settings=settings, best=exact)

    seeds = [fit['settings'], _alternative(base, fit['baseline'])]
    if (stack is not None and base.get('continuum') and
            stack.convert('L').filter(ImageFilter.BoxBlur(10)).getextrema()[1] >= 240):
        # A saturated 21-pixel patch could be a bright star or a galaxy nucleus.
        # Test a stricter halo fit, then remeasure retention and clipping.
        edits = dict(fit['settings'].get('advanced', {}), star_threshold=120)
        seeds.append(dict(fit['settings'], advanced=edits))
    for seed in seeds:
        total, body, stars = (im.crop(crop) for im in render(seed))
        original = metrics.score(total)
        consider(seed, original)
        curves = fit_curves(body, stars, reference)
        if not curves:
            continue
        proposed = []
        for factor in (1., .6):
            edits = {k: np.rint(_KNOTS[1:-1] * (1.-factor) + factor*np.asarray(v)).astype(int).tolist()
                     for k, v in curves.items()}
            lut = finish_lut(edits, size=256)*255
            approx = np.asarray(stars).astype(np.float32)
            for c in range(3):
                approx[..., c] += lut[np.asarray(body)[..., c], c]
            preview = Image.fromarray(np.rint(np.minimum(approx, 255)).astype('uint8'))
            rank = metrics.score(preview)
            if safe_score(fit['baseline'], rank):
                proposed.append((rank['loss'], edits))
        if proposed:
            loss, curves = min(proposed, key=lambda x: x[0])
            if loss < result['best']['loss'] + .001:
                settings = dict(seed, diffuse_finish=curves)
                consider(settings, metrics.score(render(settings)[0].crop(crop)))
    return result
