"""Desktop registration of DWARF stacks and their developed RGB references.

Inputs share the original working pixel scale. A normal export is an integer
crop. A vertically stitched export can have a different alignment in each of
its two panels. Only that second mode resamples the reference. All coordinates
are pixel centres in Pillow's corner-based convention, as in registration.py.
"""
import numpy as np
from PIL import Image

from cielo.algorithms.astrometry import _at_pairs
from training.registration import _AFFINE, _FILTER, _overlap, _seed, _stars, _xy


def _rms(errors):
    return float(np.sqrt(np.mean(errors**2)))


def _translation(a, b, check, size, ref_size):
    """Vote on the crop origin, then check an independent subset of stars."""
    w, h = size
    u, v = ref_size
    if u > w or v > h:
        raise ValueError('The developed crop cannot be larger than the stack.')

    # Each pair proposes an origin in the stack. Ignore votes outside its
    # footprint. The two star lists are bounded by the centroid extractor.
    offsets = np.rint(a[~check, None] - b[None, :])
    legal = ((offsets.real >= 0) & (offsets.real <= w-u) &
             (offsets.imag >= 0) & (offsets.imag <= h-v))
    origins, counts = np.unique(offsets[legal], return_counts=True)
    if not len(counts) or counts.max() < 8:
        raise ValueError('No supported integer crop.')
    origin = origins[counts.argmax()]
    if np.any((abs(origins-origin) > 2) & (counts >= .5*counts.max())):
        raise ValueError('Ambiguous crop. Several offsets match the stars.')

    x, y = int(origin.real), int(origin.imag)
    box = (x, y, x+u, y+v)
    points = a - origin
    inside = (points.real >= 0) & (points.real < u) & (points.imag >= 0) & (points.imag < v)
    i, j = _at_pairs(_xy(b), _xy(points), 1.25)
    valid = inside[j]
    i, j = i[valid], j[valid]
    held = check[j]
    if (len(j) < max(12, .25*min(inside.sum(), len(b))) or
            held.sum() < max(3, .2*(inside & check).sum()) or
            np.min(np.ptp(_xy(points[j]), axis=0) / ref_size) < .35):
        raise ValueError('Insufficient star coverage to verify the crop.')

    # A small rotation can look like translation near the centre. Require the
    # residual similarity fit to stay within the same subpixel tolerance over
    # the whole frame. Never apply this fit to the pixels.
    delta = b[i] - points[j]
    errors = abs(delta)
    residual = delta[~held]
    sample = points[j[~held]]
    centered = sample - sample.mean()
    slope = np.vdot(centered, residual) / np.vdot(centered, centered)
    corners = np.array([0, u, 1j*v, u+1j*v])
    drift = float(max(abs(residual.mean() + slope*(corners-sample.mean()))))
    rms = _rms(errors[held])
    if max(rms, drift) > .4:
        raise ValueError('Subpixel shift, rotation or scaling. Use general registration.')
    return box, dict(mode='dwarf', matches=len(j), check_stars=int(held.sum()),
                     rms_reference_px=round(rms, 4), corner_drift_px=round(drift, 4),
                     crop=list(box), scale=1., rotation_deg=0., shift_xy=[-x, -y],
                     full_field=size == ref_size)


def _panel_fit(a, b, field, target, span):
    """Find one near-unit similarity from stars well away from the seam."""
    if min(field.sum(), target.sum()) < 12:
        raise ValueError('Too few stars in the outer part of a mosaic panel.')
    for count in (34, 400):
        seed = _seed(a[field], b[target], span, count)
        if seed is None or abs(seed[0]-1) > .05:
            continue
        slope, shift = seed
        # Recover correspondences as far as the boundary of this panel.
        for radius in (3., 2., 1.5, 1.25):
            i, j = _at_pairs(_xy(b), _xy(slope*a + shift), radius)
            if len(j) < 40:
                break
            x, y = a[j], b[i]
            dx = x - x.mean()
            slope = np.vdot(dx, y-y.mean()) / np.vdot(dx, dx)
            shift = y.mean() - x.mean()*slope
        else:
            if abs(slope-1) < .05:
                return slope, shift, x.imag
    raise ValueError('Insufficient independent panel correspondences.')


def _seam(top, bottom, height):
    """Minimize misassigned fit stars, allowing isolated chance neighbours."""
    rows = np.arange(height)
    errors = (len(top) - np.searchsorted(np.sort(top), rows) +
              np.searchsorted(np.sort(bottom), rows))
    choices = rows[errors == errors.min()]
    seam = round((int(choices[0]) + int(choices[-1]))/2)
    if (errors[seam] > max(1, .01*min(len(top), len(bottom))) or
            not .25*height < seam < .75*height or np.ptp(choices) > .03*height):
        raise ValueError('Ambiguous mosaic boundary.')
    return seam


def _two_panels(a, b, check, size, reference):
    w, h = size
    fit = a[~check]
    top = _panel_fit(fit, b, fit.imag < .35*h, b.imag < .4*reference.height, max(size))
    bottom = _panel_fit(fit, b, fit.imag > .65*h, b.imag > .6*reference.height, max(size))
    seam = _seam(top[2], bottom[2], h)

    # In top-panel coordinates the bottom edge must lie strictly below the
    # seam, so no reference star is mapped onto both strips. Vertical distance
    # is linear across the seam, hence checking both endpoints suffices.
    edges = np.array([0, w]) + 1j*seam
    mapped = (bottom[0]*edges + bottom[1] - top[1]) / top[0]
    if min(mapped.imag-seam) < 1 or max(abs(mapped-edges)) > .03*max(size):
        raise ValueError('Overlapping or disconnected panel footprints.')

    panels = (top, bottom)
    boxes = [_overlap(size, reference.size, m, t) for m, t, _ in panels]
    crop = tuple(op(box[k] for box in boxes) for k, op in enumerate((max, max, min, min)))
    left, upper, right, lower = crop
    if (right-left)*(lower-upper) < w*h*.75 or not upper < seam < lower:
        raise ValueError('Insufficient panel coverage.')

    # Assign all stars in one pass so each reference star has at most one
    # counterpart. Validate the held-out residuals separately on each side.
    inside = ((a.real >= left) & (a.real < right) & (a.imag >= upper) & (a.imag < lower))
    above = a.imag < seam
    pred = np.where(above, top[0]*a + top[1], bottom[0]*a + bottom[1])
    i, j = _at_pairs(_xy(b), _xy(pred), 1.25)
    valid = inside[j]
    i, j = i[valid], j[valid]
    errors = abs(pred[j]-b[i])
    diagnostics = []
    for (m, t, _), side in zip(panels, (above, ~above)):
        held = side[j] & check[j]
        if held.sum() < max(10, .25*(side & inside & check).sum()) or _rms(errors[held]) > .65:
            raise ValueError('Unreliable panel check stars.')
        diagnostics.append(dict(matches=int(side[j].sum()), check_stars=int(held.sum()),
                                rms_reference_px=round(_rms(errors[held]), 4), scale=float(abs(m)),
                                rotation_deg=float(np.angle(m, deg=True)),
                                shift_xy=[float(t.real), float(t.imag)]))
    stats = dict(mode='two_panels', matches=len(j), check_stars=int(check[j].sum()),
                 rms_reference_px=round(_rms(errors[check[j]]), 4), panels=diagnostics,
                 seam_y=seam, crop=list(crop), full_field=False)

    aligned = Image.new('RGB', (right-left, lower-upper))
    for (m, t, _), first, last in zip(panels, (upper, seam), (seam, lower)):
        origin = m*complex(left, first) + t
        coeff = (m.real, -m.imag, origin.real, m.imag, m.real, origin.imag)
        region = reference.transform((right-left, last-first), _AFFINE, coeff, _FILTER.BICUBIC)
        aligned.paste(region, (0, first-upper))
    return aligned, crop, stats


def align_dwarf(stack, reference, mode):
    """Return a registered reference, stack crop and JSON-safe diagnostics.

    Use the original display RGB stack, before processing, for every trial.
    The two-panel mode is explicit because it requires a horizontal join.
    Both modes exclude every fourth stack star from proposal and fitting.
    """
    if mode not in ('dwarf', 'two_panels'):
        raise ValueError('Expected dwarf or two_panels registration.')
    for image in (stack, reference):
        if not isinstance(image, Image.Image) or image.mode != 'RGB' or min(image.size) < 24:
            raise ValueError('Registration requires two RGB images at least 24 px per side.')
    a, b = _stars(stack), _stars(reference)
    check = np.arange(len(a)) % 4 == 3
    if mode == 'dwarf':
        box, stats = _translation(a, b, check, stack.size, reference.size)
        return reference.copy(), box, stats
    return _two_panels(a, b, check, stack.size, reference)
