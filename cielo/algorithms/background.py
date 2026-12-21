"""Modelli del fondo e superficie regolarizzata."""

import numpy as np

from cielo.algorithms.filters import _mad, _smoothstep
from cielo.arrays import _luma, _resize_float


def _sky_surface(values, weights, start, penalty):
    """Fit three smooth surfaces on the small sampling grid, in parallel.

    Minimize weighted residuals plus second differences in x, y and xy.
    Natural edges let the model follow a slope right out to a panel edge.
    The tiny first-difference term stabilizes extrapolation across masks.
    """
    def normal(a):
        b = a * weights[..., None]
        for plane, out in ((a, b), (a.swapaxes(0,1), b.swapaxes(0,1))):
            d = np.diff(plane, axis=0)
            curve = penalty * np.diff(d, axis=0)
            out[2:] += curve
            out[1:-1] -= 2.*curve
            out[:-2] += curve
            d *= .035
            out[1:] += d
            out[:-1] -= d
        twist = (2.*penalty)*np.diff(np.diff(a,axis=0),axis=1)
        b[1:,1:] += twist
        b[1:,:-1] -= twist
        b[:-1,1:] -= twist
        b[:-1,:-1] += twist
        return b

    x = start.copy()
    residual = weights[...,None]*values-normal(x)
    direction = residual.copy()
    power = np.sum(residual*residual)
    for _ in range(165):
        if power < 1.e-10:
            break
        q = normal(direction)
        denom = float(np.sum(direction*q))
        if denom < 1.e-18:
            break
        ratio = power / denom
        x += ratio*direction
        residual -= ratio*q
        new = np.sum(residual*residual)
        direction *= new / power
        direction += residual
        power = new
    return x


def _mosaic_sky(diffuse, gradient, neutralize, strength):
    return _mosaic_sky_tuned(diffuse, gradient, neutralize, strength, None)


def _mosaic_sky_tuned(diffuse, gradient, neutralize, strength, report):
    """Robust curved RGB sky for a developed panorama. Work on the diffuse
    layer so that reducing the background cannot enlarge the star profiles.
    """
    h,w = diffuse.shape[:2]
    if not gradient or strength <= 0. or min(h,w) < 120:
        result, info = _sky_model_tuned(diffuse, gradient and strength>0., neutralize, report)
        info['mosaic_surface'] = False
        return result, info
    advanced = (report or {}).get('advanced', {})
    scale = advanced.get('grid_scale',100)/100.
    protection = advanced.get('gradient_protect',0)/100.
    step = max(10.,min(h,w)/30.,max(h,w)/84.)*scale
    ny,nx = max(4,round(h/step)),max(4,round(w/step))
    # Uniformly spaced tile centres keep interpolated pixels registered.
    # Work with medians of RGB triples from the middle of the distribution.
    xs = np.linspace(0,w,nx+1).round().astype(int)
    ys = np.linspace(0,h,ny+1).round().astype(int)
    tiles = np.zeros((ny,nx,3),float)
    valid = np.zeros((ny,nx),bool)
    stride = max(1,int(step/18.))
    for j in range(ny):
        for i in range(nx):
            t = diffuse[ys[j]:ys[j+1]:stride,xs[i]:xs[i+1]:stride]
            lum = _luma(t)
            p, q = np.percentile(lum,(16,73))
            if q <= 0. or p>.9:
                continue
            tiles[j,i] = np.mean(t[(lum>=p)&(lum<=q)],axis=0)
            valid[j,i] = True
    def fallback():
        result, info = _sky_model_tuned(diffuse, gradient, neutralize, report)
        info['mosaic_surface'] = False
        return result, info
    if valid.sum() < max(16, .33*nx*ny):
        return fallback()
    gray = _luma(tiles)
    y0 = np.median(gray[valid])
    sy = max(.009,_mad(gray[valid]))
    # Exclude bright nebulae and strong colour departures before the fit.
    # Use one weight per RGB triple, even where one channel is very faint.
    mask = valid & (gray <= y0+max(.044,3.55*sy))
    for k in (0,2):
        color = tiles[...,k]-gray
        mid = np.median(color[valid])
        scatter = _mad(color[valid])
        mask &= np.abs(color-mid) < max(.023, 3.2*scatter)
    if (mask.sum()<.27*nx*ny or np.mean(mask.any(axis=0)) < .55
            or np.mean(mask.any(axis=1)) < .55):
        return fallback()
    centre = np.median(tiles[mask],axis=0)
    surface = np.broadcast_to(centre,tiles.shape)
    wt = mask.astype(float)
    if protection and mask.any():
        weight = _cloud_sky_weight(tiles,mask,protection)
        wt *= weight
    for iteration in range(4):
        surface = _sky_surface(tiles,wt,surface,2.1*(1.+3.*protection))
        if iteration==3:
            break
        residual = tiles-surface
        err = _luma(residual)
        scale = max(.004, _mad(err[mask]))
        tint = np.max(np.abs(residual-err[...,None]),axis=2)
        cscale = max(.005, _mad(tint[mask]))
        # Bright outliers get a lower threshold than dark variations.
        dev = np.maximum(np.abs(err)/np.where(err>0,3.3*scale,5.*scale),tint/(4.*cscale))
        wt = mask * (1.-np.minimum(1.,dev)**2)**2
        if protection:
            wt *= weight
        if wt.sum()<.19*nx*ny:
            return fallback()
    if not (wt>.2).any():
        return fallback()
    lo, hi = np.percentile(tiles[wt>.2], (1,99), axis=0)
    surface = np.clip(surface, np.maximum(0.,lo-.015), hi+.015)
    # Anchor to the median sky and taper the adjustment near white.
    centre = np.median(tiles[wt>.2],axis=0)
    shift = strength*(surface-centre)
    if neutralize:
        shift += centre-_luma(centre)
    protected = 1.-_smoothstep((_luma(diffuse)-.58)/.40)
    out = np.empty_like(diffuse)
    for k in range(3):
        curve = _resize_float(shift[...,k],(w,h))
        out[...,k] = diffuse[...,k]-curve*protected
    np.clip(out,0.,1.,out=out)
    return out, dict(mosaic_surface=True, mosaic_grid=[nx,ny], mosaic_strength=strength,
                     background_tiles=int((wt>.2).sum()), sky_rgb=centre.tolist(),
                     gradient_applied=True, color_applied=bool(neutralize))


def _sky_model(diffuse, gradient, neutralize):
    return _sky_model_tuned(diffuse, gradient, neutralize, None)


def _sky_model_tuned(diffuse, gradient, neutralize, report):
    diag = {'background_tiles': 0, 'gradient_applied': False, 'color_applied': False}
    if not gradient and not neutralize:
        return diffuse, diag
    h, w = diffuse.shape[:2]
    advanced = (report or {}).get('advanced', {})
    scale = advanced.get('grid_scale',100)/100.
    protection = advanced.get('gradient_protect',0)/100. if gradient else 0.
    def divisions(length):
        return min(max(3, length//8),max(3,round(min(12, max(3,length//20))/scale)))
    ny,nx = divisions(h), divisions(w)
    if scale != 1.:
        diag['background_grid'] = [nx,ny]
    records, colors = [], []
    for ys in np.array_split(np.arange(h), ny):
        for xs in np.array_split(np.arange(w), nx):
            tile = diffuse[ys[0]:ys[-1]+1:2, xs[0]:xs[-1]+1:2]
            lum = _luma(tile)
            if np.mean(lum <= 0) > .18:
                continue
            low, high = np.percentile(lum, (20, 60))
            take = (lum >= low) & (lum <= high)
            if take.sum() < 8:
                continue
            records.append([1, (xs.mean() + .5) / w - .5, (ys.mean() + .5) / h - .5])
            colors.append(np.median(tile[take], axis=0))
    if len(records) < 9:
        return diffuse, diag
    grid, samples = np.array(records), np.array(colors)
    good = np.ones(len(records), dtype=bool)
    for i in range(5):
        fit = np.linalg.lstsq(grid[good], samples[good], rcond=None)[0]
        residual = samples - grid @ fit
        err = _luma(residual)
        center = float(np.median(err[good]))
        tol = max(_mad(err[good]), 1e-7)
        mask = (err > center - 3.2 * tol) & (err < center + 2.2 * tol)
        if protection:
            # Protect low-contrast diffuse light, including emission concentrated
            # in only one colour channel. Never fit a rank-deficient remainder.
            med = np.median(residual[good], axis=0)
            scatter = np.maximum(1.e-7, 1.4826*np.median(np.abs(residual[good]-med),axis=0))
            protect = mask & (err < center + (2.2-.60*protection)*tol)
            protect &= np.max((residual-med)/scatter,axis=1) < 4.5-2.25*protection
            if (protect.sum() >= max(9,len(records)//3)
                    and np.min(np.ptp(grid[protect,1:],axis=0)) >= .47
                    and np.linalg.matrix_rank(grid[protect]) >= 3):
                mask = protect
        if mask.sum() < max(9, len(records) // 4) or np.array_equal(good, mask):
            break
        good = mask
    if np.min(np.ptp(grid[good, 1:], axis=0)) < .47 or np.linalg.matrix_rank(grid[good]) < 3:
        return diffuse, diag
    fit = np.linalg.lstsq(grid[good], samples[good], rcond=None)[0].astype(np.float32)
    diag['background_tiles'] = int(good.sum())
    diag['sky_rgb'] = fit[0].tolist()
    result = diffuse.copy()
    if gradient:
        xpos = (np.arange(w, dtype=np.float32) + .5) / w - .5
        ypos = (np.arange(h, dtype=np.float32) + .5) / h - .5
        for k in range(3):
            result[..., k] -= xpos[None, :] * fit[1, k] + ypos[:, None] * fit[2, k]
        diag['gradient_applied'] = True
    if neutralize:
        sky = np.maximum(fit[0], 0)
        offset = sky - _luma(sky)
        result -= .90 * offset
        diag['color_applied'] = True
    return np.maximum(result, 0, out=result), diag


def _cloud_sky_weight(tiles, eligible, amount):
    """Estimate a soft rejection mask on the tile grid, independent of subject.

    Fit a broad robust trend. Coherent positive residuals in *any* channel
    are possible diffuse emission, even where the luminance is near sky.
    Retain coverage if a very large object leaves too little clear sky.
    """
    ny, nx = eligible.shape
    weights = np.ones_like(eligible, dtype=float)
    if amount <= 0. or eligible.sum() < 12:
        return weights
    x,y = np.meshgrid(np.linspace(-1.,1.,nx),np.linspace(-1.,1.,ny))
    design = np.stack((np.ones_like(x),x,y,x*y,x*x,y*y),axis=-1)
    if np.linalg.matrix_rank(design[eligible]) < 6:
        return weights
    for _ in range(4):
        w = weights[eligible,None]
        fit = np.linalg.lstsq(design[eligible]*w, tiles[eligible]*w, rcond=None)[0]
        residual = tiles - design @ fit
        mid = np.median(residual[eligible],axis=0)
        sigma = np.maximum(1.e-7, 1.4826*np.median(np.abs(residual[eligible]-mid),axis=0))
        excess = np.max((residual-mid)/sigma,axis=2)
        weights = 1.-.98*_smoothstep((excess-1.)/2.)
    weights = 1.-amount*(1.-weights)
    kept = eligible & (weights>.30)
    if (kept.sum() < .60*eligible.sum()
            or np.sum(kept.any(axis=0)) < .80*np.sum(eligible.any(axis=0))
            or np.sum(kept.any(axis=1)) < .80*np.sum(eligible.any(axis=1))):
        return np.ones_like(weights)
    return weights
