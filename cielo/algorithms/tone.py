"""Stretch e composizione dei livelli."""

import math

import numpy as np

from cielo.algorithms.filters import _broad, _gauss, _mad, _smoothstep, _wave_blur
from cielo.algorithms.stars import _fold_negative
from cielo.arrays import _WEIGHTS, _luma, _resize_float


def _display_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth, report, reliability=None):
    """Tone and colour for developed photos. All sliders at zero bypass this stage.

    Estimate the sky on a star-separated image. Compress only the toe,
    expand the low midtones using one curve for the field, and add local
    contrast above a smooth sky-noise gate. Adjust chroma separately from
    the black point, rolling out-of-gamut highlights toward neutral.
    """
    if max(contrast, boost, sharpen, saturation, halpha, warmth) <= 0:
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 7.)
    wide = _broad(y, 31.)
    sub = mid[::3, ::3]
    low, sky, high, upper = (float(v) for v in np.percentile(sub, (4, 33, 57, 99.3)))
    sample = (sub >= low) & (sub <= high)
    sigma = _mad((mid-wide)[::3, ::3][sample]) if sample.any() else 0.
    gate = _smoothstep((mid-sky-1.8*sigma) / max(10*sigma, .048))
    gate = np.maximum(gate, .5*_smoothstep((wide-sky-2*sigma)/max(10*sigma, .055)))
    if reliability is not None:
        gate *= reliability
    # Protect contrast inside faint objects while keeping sky variation quiet.
    if contrast > 0 or sharpen > 0:
        fine = _wave_blur(y, 1)
        structure = _wave_blur(fine, 2)
    if sharpen > 0:
        band = fine - _wave_blur(structure, 3)
        scatter = _mad(band[::3, ::3][sample]) if sample.any() else 0.
        band *= _smoothstep(np.abs(band)/max(2.2*scatter, 1.e-7))
        detail = 1.28 * sharpen * gate * band
    else:
        detail = 0.
    if contrast > 0:
        # Multiscale modulation is bounded on both sides of a dark lane.
        local = .47*(structure-mid) + .47*(mid-wide)
        limit = .30*np.maximum(structure, .025)
        detail = detail + contrast * gate * np.clip(local, -limit, limit)
        del local, limit
    adjusted = np.maximum(y+detail, 0.)
    if contrast > 0 or sharpen > 0:
        del fine, structure
    del detail, wide
    # Dim the pedestal only where there is room. For sky levels near
    # zero or white the black point naturally tends to identity.
    floor = sky * (1 - contrast * .88 * float(_smoothstep((sky-.025)/.1)) *
                   float(_smoothstep((.84-sky)/.45)))
    slope = 1 + boost * float(np.clip(.49 / max(upper-sky, .01), .45, 4.3))
    if (contrast > 0 or boost > 0) and sky < .85:
        # Soft transition from the sky slope into the brighter object.
        excess = adjusted - sky
        toe = max(.014, 4.5*sigma)
        sky_gain = min(1., floor/sky) if sky > 1.e-8 else 1.
        above = np.maximum(excess, 0)
        t = above / max(1-sky, .001)
        stretched = (1-floor) * slope * t / (1 + (slope-1)*t)
        # Keep noise in the darkest regions from being lifted with the target.
        # Gate the extra slope with the surrounding signal, not the
        # instantaneous sample. A grain alone cannot engage the full lift.
        mix = .30*above/(above+toe) + .70*_smoothstep((mid-sky) / (3.8*toe))
        if reliability is not None:
            mix *= reliability
        mapped = floor + sky_gain*excess + mix*(stretched-sky_gain*above)
        del excess, above, t, stretched, mix
        report.update(sky_input_dn=round(255*sky,3), sky_target_dn=round(255*floor,3),
                      midtone_slope=round(slope,3), structure_sigma_dn=round(255*sigma,3))
    else:
        mapped = adjusted
    del adjusted
    mapped = np.clip(mapped, 0., 1.)
    # Use small strips for chroma maths to limit peak memory.
    out = np.empty_like(diffuse)
    for row in range(0, y.shape[0], 128):
        win = slice(row, row+128)
        target = mapped[win]
        cr = diffuse[win,:,0] - y[win]
        cb = diffuse[win,:,2] - y[win]
        weight = gate[win]
        if halpha > 0:
            # Rotate reddish hues only. Avoid suppressing real green/cyan
            # emission and avoid any colour injection into a neutral field.
            angle = np.arctan2(cb, cr)
            sector = _smoothstep((angle+1.48)/.70) * _smoothstep((.32-angle)/.32)
            angle += halpha * weight * sector * (-.22-angle)
            radius = np.hypot(cr, cb)
            cr, cb = radius*np.cos(angle), radius*np.sin(angle)
        if warmth > 0:
            tint = .014 * warmth * (1-weight) * np.clip(mid[win]/max(sky, 1.e-6), 0, 1.3)
            cr += tint
            cb -= .09*tint
        cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
        # Moderately suppress excess green on high saturation settings.
        # Leave cyan alone where green and blue share the excess.
        excess = np.maximum(0., cg - np.maximum(cr,cb))
        correction = (saturation*.84) * excess
        cr += correction * _WEIGHTS[1]
        cb += correction * _WEIGHTS[1]
        cg -= correction * (1.-_WEIGHTS[1])
        # Separate the chroma gain from the luminance stretch. Background
        # chroma is attenuated to keep compression noise out of the sky.
        factor = 1 - .70*saturation + 3.30*saturation * weight
        if 'residual_cast_rgb' in report:
            # Very strongly tinted broadband stacks are prone to residual
            # colour mottling even when the average sky looks neutral.
            factor *= .58 + .28 * _smoothstep(target/.36)
        if contrast > 0 or boost > 0:
            factor *= np.clip(target/np.maximum(y[win], 1.e-8), .4, 1.36) ** .68
        if reliability is not None:
            factor *= .2+.8*reliability[win]
        # Smooth shoulder in the last part of the colour gamut. A hard
        # limit would flatten red detail in the brightest emission fronts.
        room = np.full_like(target, 1.e6)
        for channel in (cr, cg, cb):
            bound = np.where(channel > 0, (1-target)/np.maximum(channel, 1.e-9),
                             target/np.maximum(-channel, 1.e-9))
            np.minimum(room, bound, out=room)
        knee = 1. - .26 * max(saturation, halpha, warmth)
        shoulder = np.maximum(factor-knee*room, 0)
        factor -= shoulder**2 / np.maximum((1-knee)*room + shoulder, 1.e-8)
        out[win,:,0] = target + factor*cr
        out[win,:,1] = target + factor*cg
        out[win,:,2] = target + factor*cb
    return np.clip(out, 0, 1, out=out)


def _broadband_residual(diffuse, report):
    gains = np.asarray(report.get('stellar_balance_gains', (1., 1., 1.)))
    if np.max(np.abs(gains-1)) < .07:
        return diffuse
    sub = diffuse[::4, ::4]
    lum = _luma(sub)
    floor, lo, hi = np.percentile(lum, (30, 78, 96))
    if hi-floor < .08:
        return diffuse
    points = sub[(lum >= lo) & (lum <= hi) & (lum > floor+.06)]
    if len(points) < 60:
        return diffuse
    median = np.median(points, axis=0)
    cast = median-_luma(median)
    if np.max(np.abs(cast)) < .022 or np.dot(cast, gains-1) >= 0:
        return diffuse
    amount = np.clip(cast / max(float(_luma(median)-floor), .08), -.26, .26)
    amount -= _luma(amount)
    level = np.maximum(_luma(diffuse)-floor, 0)
    weight = _smoothstep(level/.14)
    weight *= .72 * np.minimum(level, .19)
    del level
    for k in range(3):
        diffuse[..., k] -= weight * float(amount[k])
    report['residual_cast_rgb'] = amount.tolist()
    return np.maximum(diffuse, 0, out=diffuse)


def _local_contrast(diffuse, amount):
    if amount <= 0:
        return diffuse
    h, w = diffuse.shape[:2]
    y = _luma(diffuse)
    miniature = _resize_float(y, (max(4, w // 12), max(4, h // 12)))
    broad = _resize_float(_gauss(miniature, 2.5), (w, h))
    median = float(np.median(y[::3, ::3]))
    # The gain follows the structure (a 2-3 px smoothed luminance), not single
    # pixels: v1.2 deepened every residual dark grain by up to 25 %.
    structure = _wave_blur(_wave_blur(y, 1), 2)
    scale = np.maximum(structure, max(median * 0.60, 1e-8))
    relative = np.clip((structure - broad) / scale, -.35, .40)
    gain = 1 + amount * .70 * relative
    return diffuse * gain[..., None]


def _sharpen_structures(diffuse, strength):
    """Increase local luminance detail only above the noise of a dark sky sample."""
    if strength <= 0:
        return diffuse
    y = _luma(diffuse)
    fine = _wave_blur(y, 1)
    broad = _wave_blur(fine, 3)
    band = fine - broad
    sub = broad[::3, ::3]
    low, sky, high = (float(v) for v in np.percentile(sub, (5, 40, 60)))
    mask = (sub >= low) & (sub <= high)
    sigma = _mad(band[::3, ::3][mask]) if mask.any() else 0.0
    eps = max(1e-10, float(y.max()) * 1e-7)
    signal = np.clip((broad - sky) / max(5 * sigma, eps), 0, 1)
    detail = np.sign(band) * np.maximum(np.abs(band) - 1.8 * sigma, 0)
    relative = np.clip(detail / np.maximum(y, eps), -.14, .16)
    return diffuse * (1 + strength * signal * relative)[..., None]


def _display_parameters(lum, strength=.5):
    """Estimate one asinh display curve for the entire frame."""
    sample = lum[::2, ::2]
    # Do not let blank stack borders dictate the pedestal. On a field
    # mostly made of zeros the remaining samples may only be stars.
    valid = sample > 0
    if .60 < float(valid.mean()) < .99:
        sample = sample[valid]
    low, sky, center, mid, white = (float(v) for v in np.percentile(
        sample, (10, 15, 50, 99.0, 99.98)))
    # A sparse field can have its 99.98th percentile in the noise itself.
    # A second difference rejects smooth gradients and probes noise at
    # a four-pixel spacing. Bound the estimate by the darker histogram tail.
    if lum.shape[1] > 8:
        d2 = lum[::3, :-8:3] - 2 * lum[::3, 4:-4:3] + lum[::3, 8::3]
        sigma = min((center - low) / 1.28155, _mad(d2) / math.sqrt(6))
    else:
        sigma = 0.0
    mid = max(mid, sky + 24 * sigma)
    white = max(white, mid, sky + 32 * sigma, sky + 1e-8)
    # The toe keeps some sky below the selected pedestal.
    toe = min(.045, .35 * sky / max(white, 1e-9))
    k = (5. * (10.0 ** (2.0 * (strength - .5)))) / max(mid - sky, .015 * (white - sky), 1e-9)
    scale = max(float(np.arcsinh(k * (white - sky))), 1e-8)
    return sky, toe, k, scale


def _display_luminance(lum, params):
    sky, toe, k, scale = params
    above = toe + (.96 - toe) * np.arcsinh(k * np.maximum(lum - sky, 0)) / scale
    return np.where(lum < sky, toe * lum / max(sky, 1e-12), above).astype(np.float32)


def _render_linear_layers(diffuse, stars, full_y, base_y, params):
    """Map the two layers to display space while preserving the target luma.

    A single RGB channel reaching white must not arrest the rise of all
    three. Desaturate only out-of-gamut highlights toward the target grey.
    For stars, add the requested colour until it hits a channel limit, then
    use the remaining RGB headroom. The diffuse image stays independent of
    star intensity. Process strips to bound peak working memory on iOS.
    """
    total = np.empty_like(diffuse)
    for start in range(0, len(diffuse), 128):
        rows = slice(start, start + 128)
        base = diffuse[rows]
        sy = base_y[rows]
        target = np.clip(_display_luminance(sy, params), 0, 1)
        gain = target / np.maximum(sy, 1e-12)
        upper = np.maximum(base.max(axis=2) - sy, 1e-12)
        np.minimum(gain, (1 - target) / upper, out=gain)
        base -= sy[..., None]
        base *= gain[..., None]
        base += target[..., None]
        np.clip(base, 0, 1, out=base)
        delta = np.clip(_display_luminance(full_y[rows], params) - target, 0, 1 - target)
        stellar = stars[rows]
        ideal = stellar * (delta / np.maximum(_luma(stellar), 1e-12))[..., None]
        room = 1 - base
        neutral = room * (delta / np.maximum(1 - target, 1e-12))[..., None]
        change = ideal - neutral
        fraction = np.ones_like(target)
        for k in range(3):
            excess = change[..., k]
            limit = (room[..., k] - neutral[..., k]) / np.maximum(excess, 1e-12)
            np.minimum(fraction, np.where(excess > 0, limit, 1), out=fraction)
        increment = neutral + np.maximum(fraction, 0)[..., None] * change
        total[rows] = np.minimum(base + np.maximum(increment, 0), 1)
    return total, diffuse


def _linear_partition(diffuse, stars):
    """Clamp only the display partition. Preserve the non-negative master."""
    diffuse, stars = _fold_negative(diffuse, stars)
    # A signed residual can exceed the locally corrected sky.
    stars += np.minimum(diffuse, 0)
    np.maximum(stars, 0, out=stars)
    np.maximum(diffuse, 0, out=diffuse)
    return diffuse, stars
