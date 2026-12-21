"""Riduzione del rumore per scala e stima cromatica."""

import numpy as np

from cielo.algorithms.filters import (
    _broad, _mad, _max_filter, _median3, _smoothstep, _wave_blur, _wave_clean,
)
from cielo.algorithms.noise_structure import _cloud_adjust_plane, _cloud_noise_masks
from cielo.arrays import _WEIGHTS, _luma


def _clean_scales(plane, mask, strength, chroma, guide, noise_scale):
    """Undecimated wavelet filter with local, smoothly varying shrinkage.

    The sky gives a robust noise estimate per spatial scale. Coherent
    neighbours support weak coefficients on the subject. Normalizing the
    energy also avoids promoting a lone bright compression artifact into
    a large island of texture. The coarsest layer is always kept.
    """
    if strength <= 0:
        return plane
    result = np.zeros_like(plane)
    current = plane
    factors = (6.5, 5.2, 4.4, 3.1, 1.85) if chroma else (6.2, 4.35, 3.0, 1.8)
    for index, threshold in enumerate(factors):
        step = 2 ** index
        coarse = _wave_blur(current, step)
        detail = current - coarse
        current = coarse
        values = detail[::3, ::3][mask]
        sigma = _mad(values) if values.size else 0
        if sigma <= 1.e-9:
            result += detail
            continue
        t = sigma * threshold * strength
        if noise_scale is not None:
            t = t * noise_scale
        if step >= 2:
            # At 2-8 px, where filaments and dust lanes live, keep more
            # contrast inside the object than in low-signal sky.
            t = t * (1 - (.19 if chroma else .24) * guide)
        sn = np.minimum(18., (detail / t) ** 2)
        energy = _wave_blur(_wave_blur(sn, 1), max(2, min(5, step)))
        score = .035 * sn + .965 * energy
        weight = score / (1.0 + score)
        if step >= 2 and not chroma:
            weight += (1-weight) * guide * (.035 if step==2 else (.19 if step==4 else .48))
        result += detail * weight
        del t, sn, energy, score, weight, detail
    result += current
    return result


def _developed_denoise(diffuse, luma_amount, chroma_amount, valid, report, noise_scale, emission=False):
    if max(luma_amount, chroma_amount) <= 0:
        return diffuse
    y = _luma(diffuse)
    coarse = _broad(y, 7.)
    sample = coarse[::3, ::3]
    low, middle, high = (float(v) for v in np.percentile(sample, (4, 33, 60)))
    sky_sample = (sample >= low) & (sample <= high)
    keep = sky_sample & valid[::3, ::3]
    if int(keep.sum()) >= 300:
        sky_sample = keep
    noise = _mad((coarse - _broad(coarse, 19.))[::3, ::3][sky_sample]) if sky_sample.any() else 0.
    gate = _smoothstep((coarse-middle-1.6*noise)/max(7*noise, .038))
    del coarse, sample
    # Outlier repair in the old release closed 4-pixel-wide dark lanes.
    # Limit intervention to isolated, deep dips and honour the slider.
    if luma_amount > 0:
        median = _median3(y)
        delta = median - y
        rms = _mad(delta[::3, ::3][sky_sample]) if sky_sample.any() else 0.
        threshold = max(.01, 4.8*rms)
        if noise_scale is not None:
            threshold = threshold*noise_scale
        weight = _smoothstep((delta-threshold)/threshold)
        y_fixed = y + luma_amount * weight * delta
        report['dark_pixels_repaired'] = int((weight > .5).sum())
        del median, delta, threshold, weight
    else:
        y_fixed = y
    lum = _clean_scales(y_fixed, sky_sample, luma_amount, False, gate, noise_scale)
    # Residual isolated extremes in JPEG and WebP fields are poorly
    # supported on the next scale. Attenuate only the fine residual.
    if luma_amount > 0:
        local = _wave_blur(lum, 1)
        lum += (local-lum) * (.92*luma_amount)
        del local
        if emission:
            # Retain a small, bounded fraction of the measured luminance
            # residual. Reduce it over noisy edges and at high denoise settings.
            fraction = (.038 + .136*gate)*min(1., (1.-luma_amount)*4.)
            if noise_scale is not None:
                fraction /= noise_scale
            lum += fraction*np.clip(y_fixed-lum,-.066,.066)
            del fraction
    masks = _cloud_noise_masks(y_fixed, report, noise_scale)
    lum = _cloud_adjust_plane(y_fixed,lum,luma_amount,masks)
    del y_fixed
    result = np.empty_like(diffuse)
    dr = _clean_scales(diffuse[...,0]-y, sky_sample, chroma_amount, True, gate, noise_scale)
    db = _clean_scales(diffuse[...,2]-y, sky_sample, chroma_amount, True, gate, noise_scale)
    if masks is not None and chroma_amount>0.:
        dr = _cloud_adjust_plane(diffuse[...,0]-y,dr,chroma_amount,masks,True)
        db = _cloud_adjust_plane(diffuse[...,2]-y,db,chroma_amount,masks,True)
    result[...,0] = lum + dr
    result[...,2] = lum + db
    result[...,1] = lum - (_WEIGHTS[0]*dr + _WEIGHTS[2]*db)/_WEIGHTS[1]
    return np.maximum(result, 0, out=result)


def _repair_dark_outliers(diffuse, k=3.2, valid=None, sigma=None, wide=False):
    """Replace isolated dark pixels of the diffuse layer by their 3x3 median.

    After star separation a dark single- or two-pixel dip is never nebular
    structure at the DWARF mini scale: it is a JPEG/denoise residue. Extended
    dark lanes are untouched because their own neighbours define the median.
    """
    y = _luma(diffuse)
    med = _median3(y)
    if wide:
        # Two 3x3 medians: also removes dark grains two to three pixels wide.
        med = _median3(med)
    dev = y - med
    if sigma is None:
        level = med[::3, ::3]
        lo, hi = np.percentile(level, (5, 60))
        sample = (level >= lo) & (level <= hi)
        if valid is not None:
            keep = sample & valid[::3, ::3]
            if int(keep.sum()) >= 500:
                sample = keep
        sigma = _mad(dev[::3, ::3][sample])
    if sigma <= 0:
        return diffuse, 0, sigma
    pits = dev < -k * sigma
    del dev
    ys, xs = np.nonzero(pits)
    if not len(ys):
        return diffuse, 0, sigma
    if wide:
        ratio = med[ys, xs] / np.maximum(y[ys, xs], 1e-6)
        diffuse[ys, xs] *= np.minimum(ratio, 4.0)[:, None]
        return diffuse, int(len(ys)), sigma
    pad = np.pad(diffuse, ((1, 1), (1, 1), (0, 0)), mode='edge')
    for start in range(0, len(ys), 200000):
        yy, xx = ys[start:start+200000], xs[start:start+200000]
        block = np.stack([pad[yy+dy, xx+dx] for dy in range(3) for dx in range(3)])
        block.partition(4, axis=0)
        diffuse[yy, xx] = block[4]
    return diffuse, int(len(ys)), sigma


def _denoise(diffuse, luma_amount, chroma_amount, valid=None, report=None, noise_scale=None):
    """Wavelet noise reduction in luminance and opponent colour.

    `valid` marks pixels outside star footprints: those are smooth fills and
    would make the measured noise too low. Isolated dark pixels are repaired
    before and after the wavelet step.
    """
    if max(luma_amount, chroma_amount) <= 0:
        return diffuse
    repaired, noise = 0, None
    if luma_amount > 0:
        diffuse, repaired, noise = _repair_dark_outliers(diffuse, 3.2, valid)
    y = _luma(diffuse)
    sampled = y[::3, ::3]
    low, high = np.percentile(sampled, (5, 60))
    sky_sample = (sampled >= low) & (sampled <= high)
    if valid is not None:
        keep = sky_sample & valid[::3, ::3]
        if int(keep.sum()) >= 500:
            sky_sample = keep
    lum = _wave_clean(y, sky_sample, luma_amount, noise_scale=noise_scale)
    result = np.empty_like(diffuse)
    # Opponent components, with green derived to preserve the denoised luminance exactly.
    dr = _wave_clean(diffuse[..., 0] - y, sky_sample, chroma_amount, True, noise_scale)
    db = _wave_clean(diffuse[..., 2] - y, sky_sample, chroma_amount, True, noise_scale)
    masks = _cloud_noise_masks(y, report, noise_scale)
    lum = _cloud_adjust_plane(y,lum,luma_amount,masks)
    if masks is not None and chroma_amount>0.:
        dr = _cloud_adjust_plane(diffuse[...,0]-y,dr,chroma_amount,masks,True)
        db = _cloud_adjust_plane(diffuse[...,2]-y,db,chroma_amount,masks,True)
    del masks
    result[..., 0] = lum + dr
    result[..., 2] = lum + db
    result[..., 1] = lum - (_WEIGHTS[0] * dr + _WEIGHTS[2] * db) / _WEIGHTS[1]
    np.maximum(result, 0, out=result)
    if luma_amount > 0 and noise:
        # After the wavelet step, any isolated dip still deeper than 1.5 times
        # the ORIGINAL pixel noise is a surviving grain, not texture.
        result, more, unused = _repair_dark_outliers(result, 1.5, sigma=noise)
        repaired += more
        if luma_amount >= 0.8:
            # Very smooth renderings: a grey closing (max then min filter, 5x5)
            # fills dark grains up to four pixels wide; wider dark lanes are
            # unchanged by construction. Shallow dips below 1 sigma are kept.
            y = _luma(result)
            closed = -_max_filter(-_max_filter(y, 2), 2)
            weight = _smoothstep((closed - y) / (2.0 * noise) - 0.5)
            ratio = 1.0 + weight * (closed / np.maximum(y, 1e-6) - 1.0)
            result *= np.minimum(ratio, 4.0).astype(np.float32)[..., None]
            repaired += int((weight > 0.5).sum())
            del y, closed, weight, ratio
    if report is not None:
        report['dark_pixels_repaired'] = repaired
    return result


def _broadband_gains(rgb, stars, sources, linear=True):
    """Mild display white balance from robust aperture colours of unsaturated stars."""
    samples = []
    h, w = rgb.shape[:2]
    for sx, sy in sources:
        x, y = int(round(sx)), int(round(sy))
        if x < 2 or y < 2 or x + 2 >= w or y + 2 >= h:
            continue
        box = (slice(y-2, y+3), slice(x-2, x+3))
        if rgb[box].max() >= .94:
            continue
        flux = stars[box].sum(axis=(0, 1))
        if flux.min() <= .10 * flux.max() or flux.min() <= 1e-8:
            continue
        samples.append(flux)
        if len(samples) >= 500:
            break
    if len(samples) < 25:
        return np.ones(3, np.float32), len(samples)
    flux = np.stack(samples)
    bright = flux.mean(axis=1)
    flux = flux[bright >= np.percentile(bright, 30)]
    color = np.median(flux / flux.mean(axis=1, keepdims=True), axis=0)
    gain = 1 / np.maximum(color, 1e-6)
    gain /= _luma(gain)
    # A developed JPEG was already white-balanced by the DWARF app, and dual-band
    # data make stars look cyan: allow only a gentle correction there.
    low, high = (.83, 1.20) if linear else (.86, 1.21)
    return np.clip(gain, low, high), len(flux)
