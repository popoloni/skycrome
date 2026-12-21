"""Correzione locale della forma delle stelle."""

import numpy as np


def _shape_star_model(stamp, input_stamp, dx, dy):
    """Fit a positive elliptical Gaussian to the compact core in log intensity."""
    lum = (stamp[:, :, 0] * .2126 + stamp[:, :, 1] * .7152 + stamp[:, :, 2] * .0722)
    radius2 = dx * dx + dy * dy
    annulus = (radius2 > 8**2) & (radius2 < 11**2)
    floor = float(np.median(lum[annulus]))
    signal = np.maximum(lum - floor, 0.)
    peak = float(signal[radius2 < 2.5**2].max())
    if peak <= 1e-7:
        return None
    noise_image = (input_stamp[:, :, 0] * .2126 + input_stamp[:, :, 1] * .7152
                   + input_stamp[:, :, 2] * .0722)
    sky = noise_image[annulus]
    scatter = 1.4826 * np.median(np.abs(sky - np.median(sky)))
    if peak < 7.5 * max(scatter, 1e-7) or input_stamp[radius2 <= 3.5**2].max() >= .975:
        return None
    use = (radius2 < 7.5**2) & (signal > .16 * peak)
    if use.sum() < 12:
        return None
    px, py = dx[use], dy[use]
    vectors = np.column_stack((np.ones_like(px), px, py, px*px, px*py, py*py))
    relative = signal[use] / peak
    weights = np.sqrt(relative)
    obs = np.log(relative)
    coeff, residuals, rank, _ = np.linalg.lstsq(vectors * weights[:, None], obs * weights,
                                                  rcond=None)
    if rank < 6 or np.mean((vectors @ coeff - obs) ** 2) > .19**2:
        return None
    precision = np.array([[-2*coeff[3], -coeff[4]], [-coeff[4], -2*coeff[5]]])
    eig, basis = np.linalg.eigh(precision)
    if eig[0] <= 0:
        return None
    sigmas = 1. / np.sqrt(eig)  # major axis first
    ratio = sigmas[0] / sigmas[1]
    if sigmas[1] < .85 or sigmas[0] > 3.5 or not 1.15 <= ratio <= 1.85:
        return None
    offset = np.linalg.solve(precision, coeff[1:3])
    if np.dot(offset, offset) > 1.0:
        return None
    return offset, sigmas, basis


def _shape_sample(stamp, sx, sy):
    """Bilinear inverse warp. A zero border surrounds the tapered input source."""
    h, w = stamp.shape[:2]
    x = np.clip(sx, 0, w-1.00001)
    y = np.clip(sy, 0, h-1.00001)
    x0, y0 = x.astype(np.intp), y.astype(np.intp)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    upper = (1-fx)*stamp[y0, x0] + fx*stamp[y0, x0+1]
    lower = (1-fx)*stamp[y0+1, x0] + fx*stamp[y0+1, x0+1]
    return (1-fy)*upper + fy*lower


def _shape_aperture_moments(stamp, dx, dy, keep):
    """Independent six-pixel aperture: positive RGB sum, centroid, second moments."""
    weights = stamp[keep].sum(axis=1)
    total = weights.sum()
    if total <= 1e-14:
        return None
    east, down = dx[keep], dy[keep]
    center = np.array([weights @ east, weights @ down]) / total
    east = east - center[0]
    down = down - center[1]
    cross = (weights * east) @ down
    cov = np.array([[(weights * east) @ east, cross],
                    [cross, (weights * down) @ down]]) / total
    eigen = np.linalg.eigvalsh(cov)
    if eigen[0] <= 0:
        return None
    return float(np.sqrt(eigen[1]/eigen[0])), center


def correct_star_shapes(stars, sources, strength, original=None):
    """Round moderately elliptical, isolated stars around their fitted centroids.

    Parameters are the additive stellar RGB layer, full-resolution (x,y) centroids,
    strength 0..1, and optionally the matching input RGB for local S/N and clipping.
    Conserves per-channel stellar sums on the pre-display float layer. No resizing
    of circular stars. Disabling this operation returns the original array.
    """
    strength = float(strength)
    if not np.isfinite(strength) or not 0 <= strength <= 1:
        raise ValueError('Intensità della correzione forme fuori intervallo.')
    stats = {'corrected_count': 0, 'shape_strength': strength,
             'shape_median_axis_ratio_input': None,
             'shape_aperture_ratio_before': None, 'shape_aperture_ratio_after': None,
             'shape_aperture_max_shift_px': None}
    if strength == 0 or not len(sources):
        return stars, stats
    h, w = stars.shape[:2]
    reference = stars if original is None else original
    if reference.shape != stars.shape:
        raise ValueError('Stelle e immagine originale devono avere la stessa geometria.')
    cell = 32
    groups = {}
    points = [(float(x), float(y)) for x, y in sources if 0 <= x < w and 0 <= y < h]
    for index, (x, y) in enumerate(points):
        groups.setdefault((int(x)//cell, int(y)//cell), []).append(index)
    probe = 11
    axis = np.arange(-probe, probe+1, dtype=np.float64)
    gx, gy = np.meshgrid(axis, axis)
    corrected = None
    ratios = []
    apertures = []
    for index, (x, y) in enumerate(points):
        ix, iy = round(x), round(y)
        if min(ix, iy, w-1-ix, h-1-iy) < probe:
            continue
        patch = (slice(iy-probe, iy+probe+1), slice(ix-probe, ix+probe+1))
        fit = _shape_star_model(stars[patch], reference[patch], gx+(ix-x), gy+(iy-y))
        if fit is None:
            continue
        shift, sigmas, basis = fit
        cx, cy = x+shift[0], y+shift[1]
        radius = max(4.5, 3.7*sigmas[0])
        half = int(np.ceil(1.40*radius)) + 2
        if min(ix, iy, w-1-ix, h-1-iy) < half:
            continue
        # Reject neighbours throughout the footprint, including a margin for their wings.
        bx, by = int(x)//cell, int(y)//cell
        near = (j for xx in range(bx-1, bx+2) for yy in range(by-1, by+2)
                for j in groups.get((xx, yy), ()) if j != index)
        distance = max(13., 2*radius + 2.)
        if any((points[j][0]-cx)**2 + (points[j][1]-cy)**2 < distance**2 for j in near):
            continue
        # Inverse warp around centroid. Product of the axis factors is exactly one.
        local = (slice(iy-half, iy+half+1), slice(ix-half, ix+half+1))
        stamp = stars[local]
        coord = np.arange(2*half+1, dtype=np.float64)
        xx, yy = np.meshgrid(coord, coord)
        pivot_x, pivot_y = cx - (ix-half), cy - (iy-half)
        dx, dy = xx-pivot_x, yy-pivot_y
        rr = np.hypot(dx, dy)
        edge = np.clip((radius-rr) / max(.28*radius, 1.), 0., 1.)
        taper = edge * edge * (3.-2.*edge)
        isolated = stamp * taper[..., None]
        inverse_scale = (sigmas / np.sqrt(np.prod(sigmas))) ** strength
        transform = (basis * inverse_scale) @ basis.T
        warped = _shape_sample(isolated, pivot_x + transform[0,0]*dx + transform[0,1]*dy,
                               pivot_y + transform[1,0]*dx + transform[1,1]*dy)
        sums = isolated.sum(axis=(0, 1))
        adjusted = warped.sum(axis=(0, 1))
        factor = np.divide(sums, adjusted, out=np.ones(3), where=adjusted > 1e-14)
        if np.any((factor < .90) | (factor > 1.10)):
            continue
        change = warped * factor - isolated
        # The fit uses only bright core samples. Validate the visible full star
        # independently with second moments about its measured aperture centroid.
        # The aperture is fixed on the original source-list position for both reads.
        apx = xx - (x - (ix-half))
        apy = yy - (y - (iy-half))
        keep = apx*apx + apy*apy < 36.
        before = _shape_aperture_moments(stamp, apx, apy, keep)
        after = _shape_aperture_moments(stamp + change, apx, apy, keep)
        if before is None or after is None or after[0] >= before[0] - 1e-6:
            continue
        moved = float(np.linalg.norm(after[1] - before[1]))
        if moved > .15:
            continue
        if corrected is None:
            corrected = stars.copy()
        # Add only the adjustment, leaving any unrelated signal outside the source intact.
        corrected[local] += change.astype(np.float32)
        ratios.append(float(sigmas[0]/sigmas[1]))
        apertures.append((before[0], after[0], moved))
    if ratios:
        # Clip only the new negatives: the signed layer keeps its sharpening rings.
        np.maximum(corrected, np.minimum(stars, 0.), out=corrected)
        bounds = np.array(apertures)
        stats.update(corrected_count=len(ratios), shape_median_axis_ratio_input=float(np.median(ratios)),
                     shape_aperture_ratio_before=float(np.median(bounds[:, 0])),
                     shape_aperture_ratio_after=float(np.median(bounds[:, 1])),
                     shape_aperture_max_shift_px=float(bounds[:, 2].max()))
        return corrected, stats
    return stars, stats
