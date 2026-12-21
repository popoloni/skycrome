"""Riduzione dei profili saturi estesi nelle immagini già sviluppate."""

import numpy as np

from cielo.algorithms.filters import _smoothstep
from cielo.arrays import _luma


def _bright_stamp(shape, x, y, reach):
    """Truncate at the sensor edge. Keep fractional centroids throughout."""
    h, w = shape[:2]
    i, j = int(round(y)), int(round(x))
    sy = slice(max(0, i-reach), min(h, i+reach+1))
    sx = slice(max(0, j-reach), min(w, j+reach+1))
    dy = np.arange(sy.start, sy.stop, dtype=np.float32) - y
    dx = np.arange(sx.start, sx.stop, dtype=np.float32) - x
    return (sy, sx), np.hypot(dy[:, None], dx[None, :])


def _bright_width(halo, x, y):
    """Half-maximum radius using the available fraction of each annulus."""
    box, dist = _bright_stamp(halo.shape, x, y, 55)
    light = _luma(halo[box])
    peak = float(np.median(light[dist <= 1.6]))
    if peak < .30:
        return None
    rings = np.floor(dist).astype(np.int32)
    count = np.bincount(rings.ravel())
    above = np.bincount(rings[light >= .5*peak], minlength=len(count))
    coverage = above / np.maximum(count, 1)
    crossings = np.flatnonzero(coverage < .50)
    if not len(crossings):
        return None
    edge = int(crossings[0])
    if not 4 <= edge <= 50:
        return None
    # Interpolate rather than jumping one pixel when coverage crosses 50%.
    radius = edge - .5 + (coverage[edge-1]-.5)/(coverage[edge-1]-coverage[edge])
    return float(radius), peak


def _split_bright_halos(halo, sources, star_level, report):
    """Remove broad measured haloes from the point-source reduction pass.

    A neighbour on the shoulder otherwise inherits the entire local halo as
    its own peak. Only the already separated positive halo is taken here.
    The input photo, small-star layer and diffuse layer remain untouched.
    """
    report.update(bright_star_count=0, bright_star_stats=[])
    if halo is None or star_level <= 0. or not report.get('halo_count'):
        return []
    patches = []
    h, w = halo.shape[:2]
    centers = sources[:report['halo_count']]
    for x, y in centers:
        if not (0 <= x < w and 0 <= y < h):
            continue
        width = _bright_width(halo, x, y)
        if width is None:
            continue
        radius, peak = width
        reach = min(150, int(6*radius+14))
        box, dist = _bright_stamp(halo.shape, x, y, reach)
        tile = halo[box]
        # Neighbouring bright haloes can overlap. Reserve the other core,
        # tapering ownership smoothly at the midpoint between centroids.
        own = _smoothstep((reach-dist)/max(4., radius))
        for nx, ny in centers:
            sep = np.hypot(x-nx, y-ny)
            if sep < 1.e-6 or sep > 2*reach:
                continue
            sy, sx = box
            dx = np.arange(sx.start, sx.stop, dtype=np.float32)-nx
            dy = np.arange(sy.start, sy.stop, dtype=np.float32)-ny
            delta = np.hypot(dx[None, :], dy[:, None]) - dist
            own *= _smoothstep(.5 + delta / max(4., .2*sep))
        measured = tile * own[..., None]
        tile -= measured
        patches.append((float(x), float(y), radius, peak, reach, measured))
    return patches


def _refine_bright_stars(stars, bright_halos, star_level, report):
    """Contract measured wide cores and retain a low chromatic shoulder.

    Reintroduce once, after point-source deconvolution. The taper multiplies
    measured halo flux only. No synthetic source or background is drawn.
    """
    weight = float(np.clip(star_level, 0., 1.))
    if not bright_halos or weight <= 0.:
        return
    stats = []
    for x, y, radius, peak, reach, measured in bright_halos:
        box, dist = _bright_stamp(stars.shape, x, y, reach)
        light = _luma(measured)
        # A saturated star has an underestimated peak. Its shoulder is a
        # better guide to colour. Preserve the observed hue within bounds.
        ring = (dist >= .83*radius) & (dist <= 1.55*radius) & (light >= .15*peak)
        if int(ring.sum()) >= 8:
            color = np.median(measured[ring], axis=0)
            color = color / max(float(_luma(color)), 1.e-6) - 1.
            # A clipped shoulder poorly constrains the weakest channel.
            # Temper deficits more than excesses, retaining luminance.
            color = np.where(color >= 0., color, .30*color)
            color -= _luma(color)
            color *= min(4.0, .74/max(float(np.max(np.abs(color))), 1.e-5))
        else:
            color = np.zeros(3, dtype=np.float32)
        # A broad star should still be broader than the field PSF. Scale
        # with its own half-width. A smooth wing keeps the local sky visible.
        target = max(1.7, radius/(1.+3.68*weight**.70))
        u = dist/target
        core = 1./(1.+u**8)
        shoulder = .31/(1.+(u/2.7)**2)
        mix = float(_smoothstep(weight/.48))
        gain = core + (1.-core)*shoulder + 1.75*core**2.55
        if report.get('mixed_emission'):
            # Roll off large cores smoothly before restoring their colour.
            # An eighth power leaves a flat disc on strongly tinted stars.
            gain = 2.6/(1.+(u/.80)**4) + .21/(1.+(u/2.)**2)
        tint = (1.-_smoothstep((light*gain-.09)/.64))/(1.+(light*gain/.22)**1.5)
        for channel in range(3):
            reduced = light*gain*(1.+color[channel]*tint)
            stars[box][..., channel] += mix*reduced + (1.-mix)*measured[..., channel]
        stats.append(dict(x=round(x,3), y=round(y,3), radius_px=round(radius,3),
                          taper_px=round(target,3)))
    report.update(bright_star_count=len(stats), bright_star_stats=stats)
