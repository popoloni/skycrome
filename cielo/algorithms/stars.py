"""Separazione e riduzione delle stelle e degli aloni."""

import math

from PIL import Image
import numpy as np

from cielo.algorithms.filters import _broad, _mad, _max_filter, _smoothstep, _wave_blur
from cielo.algorithms.shapes import _shape_sample
from cielo.arrays import _luma, _star_resize_float


def _star_smooth(a, step=1):
    """Separable B-spline filter, with reflection at image boundaries."""
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (2 * step, 2 * step)
        padded = np.pad(a, pad, mode='reflect')
        result = np.zeros_like(a)
        for j, weight in enumerate((1, 4, 6, 4, 1)):
            sl = [slice(None), slice(None)]
            sl[axis] = slice(j * step, j * step + a.shape[axis])
            result += padded[tuple(sl)] * (weight / 16.0)
        a = result
    return a


def _star_candidates(small, response, threshold_sigma=4.4, valid=None):
    """Local maxima above a per-tile robust threshold.

    `valid` marks pixels outside earlier star footprints. Those footprints are
    filled by a smooth interpolation, so including them would underestimate
    the noise and let residual passes pick noise peaks.
    """
    h, w = small.shape
    if min(h, w) < 9:
        return []
    center = small[1:-1, 1:-1]
    peaks = np.ones(center.shape, dtype=bool)
    for dy, dx in ((0, 0), (0, 1), (0, 2), (1, 0),
                   (1, 2), (2, 0), (2, 1), (2, 2)):
        peaks &= center >= small[dy:dy+h-2, dx:dx+w-2]
    # Local noise is especially important on JPEGs with a bright galactic core.
    noise_floor = max(float(small.max()) * 0.00006, 1.e-9)
    threshold = np.empty_like(response)
    htile = 96
    for y in range(0, h, htile):
        for x in range(0, w, htile):
            roi = response[max(y-16, 0):y+htile+16:2,
                           max(x-16, 0):x+htile+16:2]
            if valid is not None:
                keep = valid[max(y-16, 0):y+htile+16:2, max(x-16, 0):x+htile+16:2]
                if int(keep.sum()) >= 60:
                    roi = roi[keep]
            middle = np.median(roi)
            sigma = 1.4826 * np.median(np.abs(roi - middle))
            threshold[y:y+htile, x:x+htile] = max(noise_floor, middle + threshold_sigma * sigma)
    peaks &= response[1:-1, 1:-1] > threshold[1:-1, 1:-1]
    ys, xs = np.where(peaks)
    ys, xs = ys + 1, xs + 1
    scores = response[ys, xs]
    limit = min(len(scores), 18000)
    if limit == 0:
        return []
    top = np.argpartition(scores, len(scores) - limit)[-limit:]
    top = top[np.argsort(scores[top])[::-1]]
    return zip(ys[top], xs[top], scores[top], threshold[ys[top], xs[top]])


def _star_background(rgb, mask):
    """Normalized interpolation from unmasked neighbouring pixels at several scales.

    Returns a SIGNED stellar layer (rgb - fill) * mask. Version 1.2 kept only the
    positive part, so inside every footprint the diffuse layer became
    min(rgb, fill): it kept the negative noise excursions and the dark
    sharpening rings of developed JPEGs, which then showed as black pepper.
    """
    box = getattr(Image, 'Resampling', Image).BOX
    bilinear = getattr(Image, 'Resampling', Image).BILINEAR
    weight = (1.0 - mask) ** 3
    weights = [weight]
    while min(weights[-1].shape) >= 4:
        h, w = weights[-1].shape
        weights.append(_star_resize_float(weights[-1], ((h+1)//2, (w+1)//2), box))
        if min(weights[-1].shape) <= 3 or weights[-1].min() > 0.85:
            break
    stars = np.empty_like(rgb)
    for c in range(3):
        # Sum and weight are downsampled separately, avoiding leakage of star cores.
        levels = [weight * rgb[:, :, c]]
        for reduced in weights[1:]:
            levels.append(_star_resize_float(levels[-1], reduced.shape, box))
        filled = levels[-1] / np.maximum(weights[-1], 1.e-12)
        for level in range(len(levels) - 2, -1, -1):
            w = weights[level]
            coarse = _star_resize_float(filled, w.shape, bilinear)
            filled = levels[level] + (1.0 - w) * coarse
        stars[:, :, c] = (rgb[:, :, c] - filled) * mask
    return stars


def _fold_negative(diffuse, stars):
    """Return the negative stellar part to the diffuse layer (exact partition)."""
    negative = np.minimum(stars, 0.0)
    return diffuse + negative, stars - negative


def _star_fit_width(lum, x, y, floor, amp, radius):
    """Fit log of an isolated, unsaturated and well-sampled stellar core."""
    size = min(10, max(4, int(math.ceil(2.4 * radius))))
    xx, yy = int(round(x)), int(round(y))
    patch = lum[yy-size:yy+size+1, xx-size:xx+size+1]
    if patch.shape != (2*size+1, 2*size+1):
        return None
    dy, dx = np.ogrid[-size:size+1, -size:size+1]
    rr = (dy + yy - y) ** 2 + (dx + xx - x) ** 2
    v = (patch - floor) / max(amp, 1.e-12)
    valid = (v > 0.22) & (v < 1.01) & (rr < (radius * 2.1) ** 2)
    if int(valid.sum()) < 8:
        return None
    pos, logv = rr[valid], np.log(v[valid])
    pos, logv = pos - pos.mean(), logv - logv.mean()
    ss = float(np.dot(pos, pos))
    if ss < 0.001:
        return None
    slope = float(np.dot(pos, logv)) / ss
    if slope >= -0.015 or float(np.mean((logv - slope*pos)**2)) > 0.035:
        return None
    sigma = math.sqrt(-0.5 / slope)
    return sigma if 0.65 < sigma < 5.2 else None


def separate_stars(rgb, linear=False, residual=False, max_area=None, threshold_sigma=None,
                   max_fall=None, valid=None):
    """Estimates an additive star layer on an already aligned float32 RGB image.

    Detection uses local contrast, compactness and elongation. A radial
    "fall" test (median level 2-3 px from the peak, relative to the peak)
    separates point sources from broader nebular knots: it is calibrated on
    the brightest stars of the same frame, or given by the caller through
    max_fall. Interpolated background represents missing information and is
    especially uncertain in crowded fields. The returned star layer is signed.
    """
    rgb = np.asarray(rgb, dtype=np.float32)
    h, w = rgb.shape[:2]
    lum = rgb[:, :, 0] * 0.24 + rgb[:, :, 1] * 0.54 + rgb[:, :, 2] * 0.22
    small = _star_smooth(lum)
    response = small - _star_smooth(small, 3)
    # Broad clipped stellar cores can show almost no contrast at the small scale.
    wide = small - _star_smooth(small, 7)
    bright = (small > 0.94) & (wide > 0.16) & (response < 0.23)
    response[bright] = np.maximum(response[bright], wide[bright])
    del wide
    mask = np.zeros((h, w), dtype=np.float32)
    taken = np.zeros((h, w), dtype=bool)
    entries = []
    widths = []
    templates = {}
    for n in (6, 10, 17):
        gy, gx = np.ogrid[-n:n+1, -n:n+1]
        rr = gx*gx + gy*gy
        templates[n] = gy, gx, (rr >= (n-2)**2) & (rr <= n**2)
    if threshold_sigma is None:
        threshold_sigma = 4.0 if residual else 4.4
    area_limit = 115 if max_area is None else int(max_area)
    fy, fx = np.ogrid[-9:10, -9:10]
    ring_23 = (fy*fy + fx*fx >= 4) & (fy*fy + fx*fx <= 9)
    ring_79 = (fy*fy + fx*fx >= 49) & (fy*fy + fx*fx <= 81)
    for iy, ix, score, threshold in _star_candidates(small, response, threshold_sigma, valid):
        iy, ix = int(iy), int(ix)
        if taken[iy, ix]:
            continue
        # Clip at boundaries so partial border stars are also handled.
        broad = bool(bright[iy, ix])
        n = 17 if broad else (6 if residual else 10)
        gy, gx, ring = templates[n]
        y0, y1 = max(0, iy-n), min(h, iy+n+1)
        x0, x1 = max(0, ix-n), min(w, ix+n+1)
        cut = (slice(y0-iy+n, y1-iy+n), slice(x0-ix+n, x1-ix+n))
        patch = small[y0:y1, x0:x1]
        annulus = ring[cut]
        if annulus.sum() < 12:
            continue
        floor = float(np.median(patch[annulus]))
        amp = float(small[iy, ix] - floor)
        if amp <= 0 or score < (0.34 if residual else 0.22) * amp:
            continue
        # Restrict measurements to the candidate vicinity to avoid assigning
        # a distant companion to the same stellar core.
        cuty = gy[cut[0], :]
        cutx = gx[:, cut[1]]
        radius2 = cuty*cuty + cutx*cutx
        core = (patch > floor + 0.5*amp) & (radius2 <= (n-2.5)**2)
        if residual and not broad:
            # Keep the peak vicinity and avoid grouping adjacent stars into one core.
            core &= (radius2 <= 3.0**2)
        # Two resolved saturated peaks can share a half-height contour.
        # Fit each bright local maximum inside its own core in that case.
        # Leave isolated plateaus and faint knots to the ordinary checks.
        if broad and not linear and score > .30 and int(core.sum()) > 60:
            peak_core = core & (radius2 <= 4.5**2)
            others = (radius2 >= 5**2) & (radius2 <= 14**2)
            if int(peak_core.sum()) >= 12 and np.any(patch[others] > .93):
                core = peak_core
        area = int(core.sum())
        if not ((3 if residual else 4) <= area <= (410 if broad else area_limit)):
            continue
        cy, cx = np.where(core)
        cy, cx = cy + y0 - iy, cx + x0 - ix
        weights = patch[core] - floor
        sm = weights.sum()
        oy, ox = float(np.dot(cy, weights)/sm), float(np.dot(cx, weights)/sm)
        if ox*ox + oy*oy > (8.0 if broad else 2.5):
            continue
        vx = np.dot((cx-ox)**2, weights) / sm
        vy = np.dot((cy-oy)**2, weights) / sm
        vxy = np.dot((cx-ox)*(cy-oy), weights) / sm
        delta = math.sqrt((vx-vy)**2 + 4*vxy*vxy)
        if (vx+vy+delta) > 3.4 * (vx+vy-delta + 0.10):
            continue
        # The detection image was smoothed with variance one pixel squared.
        sigma = math.sqrt(max(0.34, area / (2.0*math.pi*math.log(2)) - 1.0))
        raw = lum[max(0,iy-2):iy+3, max(0,ix-2):ix+3]
        raw_amp = float(raw.max() - floor)
        if raw_amp <= 0 or amp / raw_amp < 0.235:
            continue  # isolated single-pixel defects
        # Radial fall measured against a fixed 7-9 px ring, independent of the
        # detection template: a knot fills the small residual-pass annulus and
        # would otherwise look as steep as a star.
        far = small[max(0, iy-9):iy+10, max(0, ix-9):ix+10]
        if far.shape == (19, 19):
            ring23, ring79 = far[ring_23], far[ring_79]
        else:
            fy, fx = np.ogrid[max(0, iy-9)-iy:min(h, iy+10)-iy, max(0, ix-9)-ix:min(w, ix+10)-ix]
            fr2 = fy*fy + fx*fx
            ring23 = far[(fr2 >= 4) & (fr2 <= 9)]
            ring79 = far[(fr2 >= 49) & (fr2 <= 81)]
        base = float(np.median(ring79)) if ring79.size >= 20 else floor
        top = float(small[iy, ix]) - base
        fall = (float(np.median(ring23)) - base) / top if ring23.size >= 8 and top > 0 else 0.0
        noise = max(float(threshold) / threshold_sigma, 1e-9) / max(top, 1e-9)
        # Clipped stellar cores are flat-topped and nebular knots are faint:
        # the fall test applies only to faint, unclipped candidates.
        point_test = not broad and float(raw.max()) < 0.60 and raw_amp < 0.35
        if max_fall is not None and point_test and fall > max_fall + 0.6 * noise:
            continue  # broader than the stars of this frame: nebular knot
        x, y = ix+ox, iy+oy
        entries.append((raw_amp, x, y, iy, ix, sigma, not point_test, fall, noise, area))
        exclusion = max(2, min(6, int(0.7*sigma)))
        taken[max(0,iy-exclusion):iy+exclusion+1, max(0,ix-exclusion):ix+exclusion+1] = True
        if (linear and len(widths) < 300 and score > 3.0 * threshold
                and float(rgb[max(0,iy-2):iy+3, max(0,ix-2):ix+3].max()) < 0.96):
            width = _star_fit_width(lum, x, y, floor, raw_amp, sigma)
            if width is not None:
                widths.append(width)
    del small, response, lum, taken, bright
    # First pass: calibrate the point-source fall on the brightest unsaturated
    # stars of this very frame, then drop broader knots before masking.
    point = [e for e in entries if not e[6]]
    fall_ref = None
    if max_fall is None and len(point) >= 30:
        brightest = sorted(point, key=lambda e: -e[0])[:300]
        fall_ref = float(np.median([e[7] for e in brightest]))
        limit = fall_ref + 0.16
        entries = [e for e in entries if e[6] or e[7] <= limit + 0.6 * e[8]]
    sources = []
    areas = []
    for raw_amp, x, y, iy, ix, sigma, broad, fall, noise, area in entries:
        sources.append((raw_amp, x, y))
        if not broad and len(areas) < 400:
            areas.append(area)
        # No synthetic spikes are used to estimate this mask.
        inner = max(1.9, sigma * 2.65)
        outer = min(42.0 if broad else (8.0 if residual else 27.0), max(inner + 1.8, sigma * 4.5 + 1.0))
        n = int(math.ceil(outer + 1.0))
        ya, yb = max(0,iy-n), min(h,iy+n+1)
        xa, xb = max(0,ix-n), min(w,ix+n+1)
        dy, dx = np.ogrid[ya:yb, xa:xb]
        distance = np.sqrt((dy-y)**2 + (dx-x)**2)
        a = np.clip((outer - distance) / (outer - inner), 0.0, 1.0)
        a = a*a*(3.0-2.0*a)
        np.maximum(mask[ya:yb, xa:xb], a, out=mask[ya:yb, xa:xb])
    sources.sort(reverse=True)
    psf = None
    good = []
    if len(widths) >= 6:
        med = np.median(widths)
        dev = np.median(np.abs(np.asarray(widths)-med))
        good = [v for v in widths if abs(v-med) <= max(0.15, 3.0*dev)]
        if (len(good) >= max(6, len(widths)*0.6) and dev/med < 0.25):
            psf = float(np.median(good))
    diagnostics = {'psf_sigma': psf, 'psf_count': len(good),
                   'star_count': len(sources),
                   'star_mask_fraction': float(mask.mean()),
                   'star_area_median': float(np.median(areas)) if areas else None,
                   'star_fall_reference': fall_ref}
    stars = _star_background(rgb, mask) if sources else np.zeros_like(rgb)
    return rgb - stars, stars, [(x, y) for _, x, y in sources], diagnostics


def _wide_saturated_pass(diffuse):
    """Treat only large, nearly circular, saturated residual stellar halos."""
    h, w = diffuse.shape[:2]
    small = _star_smooth(_luma(diffuse))
    response = small - _star_smooth(small, 16)
    mask = np.zeros_like(small)
    centers = []
    n = 88
    gy, gx = np.ogrid[-n:n+1, -n:n+1]
    rr = gx*gx+gy*gy
    ann = (rr >= 74**2) & (rr <= n*n)
    for iy, ix, score, threshold in _star_candidates(small, response):
        iy, ix = int(iy), int(ix)
        if small[iy,ix] < .94 or score < .14 or mask[iy,ix] > .1:
            continue
        # Insist on a full halo and uncontaminated annulus; do not extrapolate at edges.
        if iy < n or ix < n or iy+n >= h or ix+n >= w:
            continue
        patch = small[iy-n:iy+n+1, ix-n:ix+n+1]
        floor = float(np.median(patch[ann]))
        amp = float(small[iy,ix]-floor)
        if amp < .35:
            continue
        positive = np.maximum(patch-floor, 0)
        core = (positive > .65*amp) & (rr < 48**2)
        if core.sum() < 65:
            continue
        yy, xx = np.where(core)
        weight = positive[core]
        ox = float(np.dot(xx-n, weight)/weight.sum())
        oy = float(np.dot(yy-n, weight)/weight.sum())
        if ox*ox+oy*oy > 24**2:
            continue
        r2 = (gx-ox)**2 + (gy-oy)**2
        half = (positive > .50*amp) & (r2 < 46**2)
        area = int(half.sum())
        radius = math.sqrt(area/math.pi)
        if not 6 <= radius <= 34:
            continue
        yy,xx=np.where(half)
        cov=np.cov([xx-n-ox, yy-n-oy], aweights=positive[half])
        eig=np.linalg.eigvalsh(cov)
        if eig[0] <= 0 or eig[1]/eig[0] > 1.65:
            continue
        # The profile must decline smoothly and be azimuthally reasonably symmetric.
        medians=[]
        valid=True
        for scale in (.55, 1.0, 1.45, 1.9):
            radial = np.abs(np.sqrt(r2)-scale*radius) < max(1.5,.12*radius)
            if radial.sum()<12:
                valid=False; break
            lo,mid,hi=np.percentile(positive[radial]/amp, (10,50,90))
            if hi-lo > .34:
                valid=False; break
            medians.append(float(mid))
        if not valid or medians[0] < .58 or medians[-1] > .28 or any(a+.03 < b for a,b in zip(medians,medians[1:])):
            continue
        inner = 1.85*radius
        outer = min(72.0, n-max(abs(ox),abs(oy))-1, 2.65*radius)
        alpha = np.clip((outer-np.sqrt(r2))/max(outer-inner, 1),0,1)
        alpha = alpha*alpha*(3-2*alpha)
        loc=mask[iy-n:iy+n+1, ix-n:ix+n+1]
        np.maximum(loc,alpha,out=loc)
        centers.append((ix+ox,iy+oy))
    if not centers:
        return diffuse, None, centers
    extra = _star_background(diffuse, mask)
    return diffuse-extra, extra, centers


def _box_count(mask, radius):
    """Number of True pixels in a (2r+1)^2 window, via cumulative sums."""
    a = np.asarray(mask, dtype=np.float32)
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (radius + 1, radius)
        c = np.cumsum(np.pad(a, pad, mode='constant'), axis=axis)
        n = 2 * radius + 1
        a = c[n:] - c[:-n] if axis == 0 else c[:, n:] - c[:, :-n]
    return a


def _model_halos(rgb, max_stars=20, level=.94, diagnostics=None):
    """Preserve the original halo API and neutral rejection threshold."""
    return _model_halos_tuned(rgb, max_stars, level, diagnostics, 0.)


def _model_halos_tuned(rgb, max_stars, level, diagnostics, min_drop):
    """Azimuthal model of large saturated stars and of their extended halos.

    For every star with a saturated core of radius >= 2.5 px the 40th percentile
    of each ring around the centroid gives a robust radial profile per channel:
    neighbouring stars and most nebulosity lie above it. The monotone profile
    minus the local background is the halo; inside the core the whole excess
    over the background is assigned to the star, so asymmetric cores leave no
    rim. Returns rgb minus the model, the model, a map with the peak luminance
    of the halo covering each pixel (used by the star reduction) and the
    centroids, brightest first. The partition rgb = work + model is exact.
    """
    rgb = np.asarray(rgb, dtype=np.float32)
    h, w = rgb.shape[:2]
    small = _star_smooth(_luma(rgb))
    lower_threshold = level < .9
    sat = small > level
    if not sat.any():
        return rgb, None, None, []
    # Score by the saturated area in an 11x11 window: the largest cores first
    # (a 7x7 window saturates for every big star and the order became raster order).
    core_small = _box_count(sat, 3)
    count = _box_count(sat, 5)
    score = np.where(core_small >= 20, count + small, 0).astype(np.float32)
    del count, core_small
    work = rgb.copy()
    model = np.zeros_like(rgb)
    peak = np.zeros((h, w), np.float32)
    centers = []
    edges_all = np.concatenate([np.arange(0., 16.), 16. * 1.07 ** np.arange(1, 90)])
    for unused in range(4 * max_stars):
        if len(centers) >= max_stars:
            break
        k = int(np.argmax(score))
        if score.flat[k] <= 0:
            break
        cy, cx = divmod(k, w)
        # Core radius: first ring whose saturated fraction drops below 30 %.
        rb = 64
        ya, yb, xa, xb = max(0, cy-rb), min(h, cy+rb+1), max(0, cx-rb), min(w, cx+rb+1)
        gy, gx = np.mgrid[ya:yb, xa:xb]
        dist = np.hypot(gy - cy, gx - cx)
        box_sat = sat[ya:yb, xa:xb]
        r_core = 1.0
        for r in range(1, rb):
            ring = (dist >= r - 1) & (dist < r)
            if ring.any() and box_sat[ring].mean() < .30:
                r_core = r - .5
                break
        core = box_sat & (dist < r_core + 1.5)
        clear = int(r_core + 3)
        score[max(0, cy-clear):cy+clear+1, max(0, cx-clear):cx+clear+1] = 0
        if r_core < 2.5 or core.sum() < 12:
            continue
        if min_drop > 0. and r_core >= 4.5:
            # At stricter detection settings a saturated galaxy nucleus
            # must not be subtracted as a giant star. Require a measurable
            # drop well outside the core, allowing large stellar discs.
            outer = small[ya:yb, xa:xb][(dist >= 40.) & (dist < 48.)]
            if outer.size >= 300 and small[cy, cx] - np.median(outer) < min_drop:
                if diagnostics is not None:
                    diagnostics['protected_cores'] = diagnostics.get('protected_cores', 0) + 1
                continue
        if lower_threshold:
            # At lower thresholds accept only compact local maxima.
            vicinity = small[ya:yb,xa:xb]
            shoulder = vicinity[(dist>=8.) & (dist<11.)]
            if (r_core>10. or shoulder.size<35 or
                    small[cy,cx]-np.median(shoulder)<.29 or
                    (small[cy,cx]<.91 and np.median(shoulder)>.21*small[cy,cx])):
                if diagnostics is not None and small[cy,cx]>.9:
                    diagnostics['protected_cores'] = diagnostics.get('protected_cores',0)+1
                continue
        ccy, ccx = float(gy[core].mean()), float(gx[core].mean())
        rmax = float(np.clip(10 * r_core + 12, 30, 200))
        rb = int(rmax + 16)
        ya, yb = max(0, int(ccy) - rb), min(h, int(ccy) + rb + 1)
        xa, xb = max(0, int(ccx) - rb), min(w, int(ccx) + rb + 1)
        gy, gx = np.ogrid[ya:yb, xa:xb]
        dist = np.hypot(gy - ccy, gx - ccx).astype(np.float32)
        box = work[ya:yb, xa:xb]
        outer = (dist >= rmax) & (dist < rb)
        if outer.sum() < 200:
            continue
        background = np.percentile(box[outer], 40, axis=0)
        if diagnostics is not None and r_core >= 4.5:
            # A large flat maximum inside a bright asymmetric nebula can
            # mimic a saturated star. Test azimuthal variation in *thin*
            # annuli. A steep but round stellar halo must still pass.
            profile_y = _luma(box)
            unusual = 0
            for scale in (2., 2.8, 3.6, 4.4):
                ring = np.abs(dist-r_core*scale) < 1.25
                if ring.sum() < 24:
                    continue
                q10, med, q90 = np.percentile(profile_y[ring],(10,50,90))
                if med-_luma(background) > .19 and q90-q10 > .235:
                    unusual += 1
            if unusual >= 2:
                diagnostics['protected_cores'] = diagnostics.get('protected_cores',0)+1
                continue
        edges = edges_all[edges_all < rmax]
        inside = dist < rmax
        bins = np.searchsorted(edges, dist[inside], side='right') - 1
        values = box[inside]
        order = np.argsort(bins, kind='mergesort')
        bins, values = bins[order], values[order]
        starts = np.searchsorted(bins, np.arange(len(edges) + 1))
        profile = np.empty((len(edges), 3), np.float32)
        last = None
        for b in range(len(edges)):
            chunk = values[starts[b]:starts[b+1]]
            if len(chunk) >= 3:
                last = np.percentile(chunk, 40, axis=0)
            profile[b] = last if last is not None else 1.0
        profile = np.minimum.accumulate(profile, axis=0)
        centres = np.append(0.0, 0.5 * (edges[1:] + np.append(edges[2:], rmax)))
        halo = np.maximum(profile - background, 0.0)
        halo *= _smoothstep((rmax - centres) / (.30 * rmax))[:, None]
        local = np.stack([np.interp(dist, centres, halo[:, c]) for c in range(3)], axis=-1)
        # In the steep inner halo a fraction of a pixel of asymmetry would leave
        # a bright crescent: there the whole excess over the background goes to
        # the star, with a soft edge.
        radial_y = _luma(halo)
        steep = centres[radial_y >= 0.35 * max(float(radial_y[0]), 1e-9)]
        reach = float(np.clip(steep.max() if steep.size else 0.0, 1.35 * r_core + 1.5, 3.0 * r_core))
        weight = _smoothstep((reach - dist) / max(2.0, 0.25 * reach))[..., None]
        excess = np.maximum(box - background, 0.0)
        # Only light consistent with this star's own profile is transferred:
        # a neighbouring star inside the zone stays whole for the separation.
        excess = np.minimum(excess, 1.3 * local + 0.02)
        local = local * (1.0 - weight) + excess * weight
        np.minimum(local, box, out=local)
        box -= local
        model[ya:yb, xa:xb] += local
        top = float(np.max(_luma(local)))
        covered = _luma(local) > 0
        view = peak[ya:yb, xa:xb]
        np.maximum(view, np.where(covered, top, 0.0).astype(np.float32), out=view)
        centers.append((ccx, ccy))
    if not centers:
        return rgb, None, None, []
    return work, model, peak, centers


def _merge_sources(sources, more, radius=3.0):
    """Append new centroids not already listed within `radius` pixels."""
    cells = {}
    size = max(1.0, radius)
    def cell(x, y): return int(x // size), int(y // size)
    def add(x, y): cells.setdefault(cell(x, y), []).append((x, y))
    unique = list(sources)
    for x, y in sources:
        add(x, y)
    r2 = radius * radius
    for x, y in more:
        u, v = cell(x, y)
        if any((x-a)**2 + (y-b)**2 <= r2 for i in range(u-1, u+2)
               for j in range(v-1, v+2) for a, b in cells.get((i, j), ())):
            continue
        unique.append((x, y))
        add(x, y)
    return unique


def _untouched(stars):
    """Pixels outside every star footprint (the signed layer is exactly zero there)."""
    return ~np.any(stars != 0, axis=2)


def _dense_star_pass(rgb, diffuse, stars, sources, fall_ref=None):
    return _dense_star_pass_at(rgb, diffuse, stars, sources, fall_ref, 1.)


def _dense_star_pass_at(rgb, diffuse, stars, sources, fall_ref, scale):
    """Two residual passes for crowded developed fields, not a neural star remover.

    The residual passes accept only cores that fall off as fast as the stars
    measured in the first pass, so compact nebular knots are not taken for stars.
    """
    diffuse, halo, halos = _wide_saturated_pass(diffuse)
    if halo is not None:
        stars = stars + halo
    max_fall = None if fall_ref is None else fall_ref + 0.14
    diffuse, extra, more, diagnostics = separate_stars(diffuse, linear=False, residual=True,
                                                      threshold_sigma=4.*scale, max_fall=max_fall,
                                                      valid=_untouched(stars))
    stars = stars + extra
    del extra
    # Third pass: fainter, strictly point-like residuals left by the first two.
    faint_fall = None if fall_ref is None else fall_ref + 0.10
    diffuse, extra, faint, faint_diag = separate_stars(diffuse, linear=False, residual=True,
                                                      threshold_sigma=4.*scale, max_fall=faint_fall,
                                                      valid=_untouched(stars))
    stars = stars + extra
    unique = _merge_sources(sources, halos + more + faint)
    return diffuse, stars, unique, dict(
        dense_candidates=diagnostics['star_count'] + faint_diag['star_count'],
        dense_new_sources=len(unique) - len(sources),
        dense_mask_fraction=diagnostics['star_mask_fraction'],
        wide_saturated_count=len(halos))


def _mosaic_wings(diffuse, stars, sources):
    """Refine the masks of resolved wings in otherwise quiet sky.

    Some developed images have defocused stars with a sharp outer edge.
    The initial footprint can leave a ring which is then mistaken for
    faint nebulosity. Require a central peak on a low, quiet background.
    """
    h,w = diffuse.shape[:2]
    n = 16
    u = np.arange(-n,n+1,dtype=np.float32)
    mask = np.zeros((h,w),np.float32)
    count = 0
    for x,y in sources:
        i,j = int(round(y)),int(round(x))
        if min(i,j,h-1-i,w-1-j)<n or _luma(stars[i,j]) < .10:
            continue
        win = np.s_[i-n:i+n+1,j-n:j+n+1]
        radius = np.hypot((u+i-y)[:,None],u+j-x)
        z = _luma(diffuse[win])
        ann = z[(radius>=12.)&(radius<=16.)]
        sky = float(np.median(ann))
        if sky>.13 or _mad(ann)>.010:
            continue
        shoulder = (radius>=4.)&(radius<=7.5)
        if float(np.median(z[shoulder]))-sky < .012:
            continue
        original = z+_luma(stars[win])
        peak = np.max(original[radius<2.])-sky
        visible = original[shoulder]-sky
        if peak<.10 or np.median(visible)<.076*peak:
            continue
        if np.percentile(visible,15)<.018*peak:
            continue
        np.maximum(mask[win],_smoothstep((12.-radius)/4.),out=mask[win])
        count += 1
    if count:
        flux = _star_background(diffuse,mask)
        diffuse -= flux
        stars += flux
    return count


def separate_layers(rgb, linear=False, dense=False, progress=None, mosaic=False):
    """Halo model, first separation and, optionally, the crowded-field passes.

    Returns diffuse, point-star layer (signed), sources (brightest first),
    diagnostics, halo layer (or None) and the halo peak map (or None).
    diffuse + stars + halo reproduces rgb up to float rounding.
    """
    return separate_tuned(rgb, linear, dense, progress, mosaic, {})


def separate_tuned(rgb, linear, dense, progress, mosaic, advanced):
    """Raise the required outer contrast for bright cores at stricter thresholds."""
    rgb = np.asarray(rgb, dtype=np.float32)
    report = {}
    scale = advanced.get('star_threshold', 100) / 100.
    drop = 0. if linear or mosaic else min(.38, max(0., 1.5*(scale-1.)))
    work, halo, halo_peak, halo_centers = _model_halos_tuned(
        rgb, max_stars=20, level=.43 if mosaic and not linear else .94, diagnostics=None if linear else report,
        min_drop=drop)
    report['halo_count'] = len(halo_centers)
    diffuse, stars, sources, fit = separate_stars(work, linear=linear, threshold_sigma=4.4*scale)
    del work
    report.update(fit)
    if dense and not linear:
        if progress:
            progress('Seconda e terza separazione: stelle residue nel campo affollato…')
        diffuse, stars, sources, dense_report = _dense_star_pass_at(
            rgb, diffuse, stars, sources, fit.get('star_fall_reference'), scale)
        report.update(dense_report)
    if mosaic and not linear:
        report['refined_wings'] = _mosaic_wings(diffuse, stars, sources)
    if report.get('protected_cores',0):
        # Keep broad secondary maxima in bright diffuse emission. Restore
        # only supported signal and retain high-contrast point sources.
        guide = _broad(_luma(rgb), 6.)
        support = _smoothstep((guide-.255)/.235)
        support *= 1.-_smoothstep((_luma(rgb)-_broad(_luma(rgb),2.)-.050)/.13)
        for k in range(3):
            part = support*stars[...,k]
            diffuse[...,k] += part
            stars[...,k] -= part
        del guide, support, part
    sources = _merge_sources(halo_centers, sources)
    return diffuse, stars, sources, report, halo, halo_peak


def _compact_halos(halo, peaks, centers, strength):
    """Contract measured wide profiles about their own centroids.

    Restrict the inverse sampling to the existing halo support. A minimum
    with the measured signal prevents brighter neighbours being copied in.
    A small fraction of the broad wings remains around luminous stars.
    """
    y = _luma(halo)
    ratio = np.clip(y / np.maximum(peaks, 1.e-12), 0.0, 1.0)
    out = halo * ((1.0 - 0.15 * strength) * ratio ** (1.7 * strength))[..., None]
    del ratio
    if centers is None or len(centers) == 0:
        return out
    h, w = y.shape
    for cx, cy in centers:
        ix, iy = int(round(cx)), int(round(cy))
        if not (0 <= ix < w and 0 <= iy < h):
            continue
        top = float(peaks[iy, ix])
        if top <= 0:
            continue
        box = (slice(max(0, iy-42), iy+43), slice(max(0, ix-42), ix+43))
        radius = math.sqrt(float(np.sum(y[box] >= top * .5)) / math.pi)
        if radius < 2:
            continue
        reach = min(140, int(4 * radius + 9))
        x0, x1 = max(0, ix-reach), min(w, ix+reach+1)
        y0, y1 = max(0, iy-reach), min(h, iy+reach+1)
        local = out[y0:y1, x0:x1]
        xx, yy = np.meshgrid(np.arange(x0, x1)-cx, np.arange(y0, y1)-cy)
        dist = np.hypot(xx, yy)
        factor = 1 + strength**1.5 * min(6., .55 + radius / 3.9)
        sx, sy = xx*factor + cx-x0, yy*factor + cy-y0
        narrow = _shape_sample(local, sx, sy)
        narrow[(sx<0) | (sy<0) | (sx>x1-x0-1) | (sy>y1-y0-1)] = 0
        narrow = np.minimum(narrow, local)
        mix = _smoothstep((reach-dist) / (.30*reach)) * (.96 * _smoothstep(strength/.85))
        local += (narrow - local) * mix[..., None]
    return out


def reduce_stars(stars, strength, halo=None, halo_peak=None, halo_power=1.6, linear=False,
                 sources=None, input_lum=None, halo_centers=None):
    """Attenuate the measured star layer continuously, including at 100%.

    No catalogue rendering or thresholded dot replacement. A smooth local
    peak controls wing compression. For display data, taper signed noise
    and sharpening rings in weak outer samples. Preserve the linear path.
    """
    strength = float(np.clip(strength, 0.0, 1.0))
    if strength == 0.0:
        return stars if halo is None else stars + halo
    lum = _luma(stars)
    positive = np.maximum(lum, 0.0)
    local_peak = _max_filter(positive, 3)
    ratio = positive / np.maximum(local_peak, 1.e-12)
    if linear:
        faint = 1.0 - 0.45 * strength * (1.0 - _smoothstep(local_peak / 0.35))
        gain = (1.0 - 0.22 * strength) * np.power(ratio, 1.8 * strength) * faint
        gain = np.where(lum < 0, 1.0 - 0.85 * strength, gain).astype(np.float32)
    else:
        bright = _smoothstep((local_peak - .06) / .70)
        # Reserve the upper fifth of the slider for very compact fields.
        tight = float(_smoothstep((strength-.75)/.25))
        core = 1.0 - strength * (.76 - .58 * bright) - tight*(.095 + .038*bright)
        # Separate the high-frequency residual from the wings. Soft gates
        # on amplitude avoid deleting all the stars below one brightness.
        # A second ratio on a slightly softened peak tapers the flat
        # plateaus of saturated cores as well as their noisy shoulders.
        guide = _wave_blur(positive, 1)
        guide /= np.maximum(_max_filter(guide, 3), 1.e-12)
        gain = core * np.power(ratio, 1.70 * strength)
        gain *= np.power(guide, (2.85 + 2.5*tight) * strength**2)
        del guide
        gain *= 1.0 - _smoothstep(strength/.70) * (1-_smoothstep(positive/.075))
        gain = np.where(lum <= 0, (1-strength)**3, gain).astype(np.float32)
        del core, bright
    del local_peak, ratio, positive, lum
    out = stars * gain[..., None]
    del gain
    if halo is not None:
        if linear:
            ratio = np.clip(_luma(halo) / np.maximum(halo_peak, 1.e-12), 0.0, 1.0)
            gain = (1.0 - 0.22 * strength) * np.power(ratio, halo_power * strength)
            out += halo * gain.astype(np.float32)[..., None]
        else:
            out += _compact_halos(halo, halo_peak, halo_centers, strength)
    return out


def _restore_extended_flux(diffuse, stars, sources, fit):
    """Retain broad, unsaturated wings of compact knots on diffuse light.

    Stars and compact knots can share a peak. Test the median brightness
    in an annulus outside the stellar half-maximum radius. Return only a
    fraction of those broad components. Preserve the sum and centroids.
    """
    if len(sources) < 20:
        return 0
    h, w = diffuse.shape[:2]
    sky = float(np.percentile(_luma(diffuse[::5,::5]), 33))
    narrow = float(fit.get('star_fall_reference') or .45)
    min_ratio = max(.22, min(.42, .64*narrow))
    v, u = np.mgrid[-9:10,-9:10].astype(np.float32)
    count = 0
    for x, y in sources[fit.get('halo_count', 0):]:
        i, j = int(round(y)), int(round(x))
        if min(i, j, h-i-1, w-j-1) < 9:
            continue
        backdrop = float(_luma(diffuse[i,j]))
        if backdrop < sky+.06:
            continue
        window = np.s_[i-9:i+10, j-9:j+10]
        d2 = (u+j-x)**2 + (v+i-y)**2
        flux = _luma(stars[window])
        peak = float(np.max(flux[d2 < 3.]))
        if peak < .045 or peak+backdrop > .965:
            continue
        wing = np.median(flux[(d2>=25.) & (d2<49.)]) / peak
        weight = float(_smoothstep((wing-min_ratio)/.16))
        if weight <= 0.:
            continue
        weight *= float(_smoothstep((backdrop-sky-.06)/.11) *
                        _smoothstep((.965-backdrop-peak)/.035))
        # Taper before the edge of the stamp. Never transfer another
        # complete peak or a negative sample into the diffuse field.
        taper = (np.exp(-d2/105.) * _smoothstep((81.-d2)/63.) * (.22*weight))
        extended = np.clip(stars[window], 0., peak) * taper[..., None]
        diffuse[window] += extended
        stars[window] -= extended
        count += 1
    return count


def _compact_photographic_stars(stars, halo, sources, strength, diffuse=None, emission=False):
    """Contract measured display flux around each detected centroid.

    Suppress the signed JPEG residual in stellar wings. Measure colour
    in the shoulders, since clipping can make the cores look white.
    A smooth taper multiplies the observed profile. It cannot create a
    positively lit sample outside the measured stellar signal.
    """
    s = min(1., max(0., float(strength)))
    layer = stars if halo is None else stars + halo
    if s <= 0. or not len(sources):
        return layer
    out = np.zeros_like(layer)
    h, w = layer.shape[:2]
    lum = np.maximum(0., _luma(layer))
    scale = (.86 / max(.06, s))**1.05
    if diffuse is not None:
        sky = float(np.percentile(_luma(diffuse[::8,::8]), 30))
    axis = np.arange(-64, 65, dtype=np.float32)
    def stamp(x, y, n):
        ix, iy = int(round(x)), int(round(y))
        x0, y0 = max(0, ix-n), max(0, iy-n)
        x1, y1 = min(w, ix+n+1), min(h, iy+n+1)
        dy = axis[y0-iy+64:y1-iy+64] + (iy-y)
        dx = axis[x0-ix+64:x1-ix+64] + (ix-x)
        return (slice(y0,y1), slice(x0,x1)), dy[:,None]**2 + dx**2

    for x, y in sources:
        if not (0 <= x < w and 0 <= y < h):
            continue
        box, r2 = stamp(x, y, 9)
        flux = lum[box]
        top = float(flux[r2<=2.25].max())
        if top <= .002:
            continue
        radius = math.sqrt(float(((r2<=81.) & (flux>.5*top)).sum())/math.pi)
        radius = min(9.,max(1.3, radius))
        sigma = scale * (1.095 + .055*max(0.,radius-2.1) + .15*max(0.,radius-4.))
        if emission:
            # Large aperture counts in a crowded field can include a
            # close neighbour. Estimate the half-width locally as well.
            central = float(np.median(flux[(r2>=4.) & (r2<9.)]))/top
            width = float(_smoothstep((central-.33)/.49))
            sigma = scale * (.613+.13*width+.41*width*min(1.,max(0.,(radius-2.0)/2.)))
        n = min(64, max(9, int(math.ceil(sigma*5.5))))
        if n>9:
            box, r2 = stamp(x, y, n)
            flux = lum[box]
        # Average local chromaticity and limit the gain for faint stars.
        usable = (r2 < (1.55*radius)**2) & (flux>=top*.28) & (flux<=top*.86)
        if int(usable.sum()) < 4:
            usable = (r2 < (1.35*radius)**2) & (flux>=top*.40)
        color = layer[box][usable].sum(axis=0)
        if not usable.any():
            color[:] = 1.
        color = color/max(1.e-8,float(_luma(color))) - 1.
        quality = min(1.,.04+1.1*top*top)
        color *= (1.28+3.0*max(0.,radius-2.8)/6.) * quality
        color /= max(1.,float(np.max(np.abs(color)))/.44)
        peak_gain = min(1.,1.-s*(.96 - .71*top**2 -.24*max(0.,radius-3.7)))
        if emission:
            color *= 1.57
            color /= max(1.,float(np.max(np.abs(color)))/.60)
            peak_gain = min(1.,1.-s*(.856 - .83*top**2 -.31*width))
        # Compression depends on excess over the local sky. Keep measured
        # contrast where a bright background makes the same source fainter.
        if diffuse is not None:
            background = float(_luma(diffuse[min(h-1,int(round(y))),min(w-1,int(round(x)))]))
            recover = float(_smoothstep((background-sky)/.30)) * min(1., .50 + 1.55*top)
            if emission:
                recover *= .43+.57*width
            peak_gain += (1.-peak_gain)*recover
        weight = np.exp((-0.5/sigma**2)*r2)
        weight = (.95*weight + .05*np.sqrt(weight) if emission else
                  .90*weight + .10*np.sqrt(weight))
        if s < .5:
            # At lower reduction the aperture is broad enough to include
            # background speckles. Smoothly exclude weak outer samples.
            weight *= 1.-float(_smoothstep((.5-s)/.20))*(1.-_smoothstep(flux/max(.085, .2*top)))
            if n==64:
                weight *= _smoothstep((64.**2-r2)/1024.)
        intensity = flux * weight * peak_gain
        # The very brightest cores remain close to neutral.
        tint = 1.-np.minimum(intensity/.845,1.)**3
        field = intensity[...,None] * (1.+color*tint[...,None])
        np.maximum(out[box], field, out=out[box])
    mix = float(_smoothstep(s/.22))
    if mix < 1:
        out *= mix
        out += (1.-mix)*layer
    return out
