"""Regolazioni del livello diffuso nello spazio RGB di visualizzazione."""

import numpy as np

from cielo.algorithms.filters import _broad, _mad, _smoothstep, _wave_blur
from cielo.arrays import _WEIGHTS, _luma


def _diffuse_gamut(patch, target, red, green, blue, gain):
    """Fit the chroma into display RGB, keeping hue and target luminance."""
    high = np.maximum(np.maximum(red, green), blue)
    low = np.minimum(np.minimum(red, green), blue)
    # A common multiplier avoids either clipping or inverting a single channel.
    allowed = np.minimum((1.-target)/np.maximum(high, 1.e-9), target/np.maximum(-low, 1.e-9))
    factor = np.minimum(gain, allowed)
    for k, residual in enumerate((red,green,blue)):
        patch[...,k] = target + factor*residual
    np.clip(patch, 0., 1., out=patch)


def color_tune(rgb, advanced):
    """Adjust a display RGB layer in place. The original brightness is retained.

    The opponent axes place the six hue anchors at equally spaced angles.
    There are no assumptions about a narrowband filter or spectral calibration.
    """
    temp, tint = (advanced.get(k,0) / 100. for k in ('temperature','tint'))
    green = advanced.get('suppress_green',0) / 100.
    vibrance = advanced.get('vibrance',0) / 100.
    scale = advanced.get('color_gain',100) / 100.
    sectors = ('red','yellow','green','cyan','blue','magenta')
    saturation = np.array([advanced.get('sat_'+key,0) for key in sectors], dtype='f') / 100.
    angles = np.zeros(6, dtype='f')
    angles[0],angles[3] = np.deg2rad([advanced.get('red_hue',0),advanced.get('cyan_hue',0)])
    rotate = bool(angles.any())
    selective = rotate or bool(saturation.any())
    if not (temp or tint or green or vibrance or selective or scale != 1.):
        return rgb
    rgb = np.asarray(rgb, dtype=np.float32)
    if not rgb.flags.writeable:
        rgb = rgb.copy()
    for row in range(0,len(rgb),64):
        patch = rgb[row:row+64]
        r,g,b = (patch[...,k] for k in range(3))
        # Write as differences so an achromatic pixel stays exactly neutral.
        level = g + _WEIGHTS[0]*(r-g) + _WEIGHTS[2]*(b-g)
        if temp or tint:
            r = r*(1.+.23*temp+.09*tint)
            g = g*(1.-.20*tint)
            b = b*(1.-.23*temp+.09*tint)
        if green:
            g = g-green*np.maximum(0.,g-np.maximum(r,b))
        gain = scale
        if vibrance:
            peak = np.maximum(np.maximum(r,g),b)
            trough = np.minimum(np.minimum(r,g),b)
            muted = trough/np.maximum(peak,1.e-7)
            gain = gain*(1.+vibrance*muted*_smoothstep(level/.09))
        if selective:
            x = .5*((r-g)+(r-b))
            y = .8660254037844386*(g-b)
            hue = np.arctan2(y,x)*(3./np.pi)
            start = np.floor(hue)
            part = _smoothstep(hue-start)
            left = start.astype(np.int16) % 6
            right = (left+1) % 6
            gain = gain*(1.+(1.-part)*saturation[left]+part*saturation[right])
            if rotate:
                angle = (1.-part)*angles[left]+part*angles[right]
                ca,sa = np.cos(angle),np.sin(angle)
                u,v = ca*x-sa*y, sa*x+ca*y
                r = (2./3.)*u
                g = (-1./3.)*u+.5773502691896258*v
                b = (-1./3.)*u-.5773502691896258*v
        center = g + _WEIGHTS[0]*(r-g) + _WEIGHTS[2]*(b-g)
        _diffuse_gamut(patch,level,r-center,g-center,b-center,gain)
    return rgb


def _diffuse_floor(y, sky, target):
    """Map the measured sky to target, with zero and upper midtones fixed.

    Join two monotone cubics at sky with a shared slope. The slope is
    bounded on both sides, even if a very dark background is raised.
    """
    end = .72
    slope = min(1., 2.*target/sky, 2.*(end-target)/(end-sky))
    low = np.minimum(y/sky,1.)
    high = np.clip((y-sky)/(end-sky),0.,1.)
    below = low*(target + (target-sky*slope)*low*(1.-low))
    above = target + high*(end-target) + high*(1.-high)*(
            (1.-high)*((end-sky)*slope-(end-target)) - high*(target-sky))
    return np.where(y<sky,below,np.where(y<end,above,y))


def _diffuse_light(base, advanced, evidence):
    """Work on supported scales of the diffuse luminance before rebalance."""
    target = advanced.get('sky_target',0)/255.
    soft = advanced.get('sky_softness',0)/100.
    lift = advanced.get('faint_lift',0)/100.
    small,medium,large = (advanced.get('local_'+k,0)/100. for k in ('small','medium','large'))
    if not any((target,soft,lift,small,medium,large)):
        return
    y = _luma(base)
    unit = max(.60,min(4.,max(y.shape)/1536.))
    # Estimate the pedestal from the diffuse field. Empty mosaic padding
    # should never force a nonzero sky or enter the support estimate.
    mid = _broad(y,3.8*unit)
    step = max(1,max(y.shape)//500)
    tile = mid[::step,::step]
    nonempty = y[::step,::step] > 0.
    if not nonempty.any():
        return
    pool = tile[nonempty]
    low,sky,high = map(float,np.percentile(pool,(5,29,53)))
    sky = max(0.,sky)
    evidence['sky_measured_dn'] = round(255.*sky,3)
    # A full-frame bright object or an already clipped background does
    # not supply a usable estimate for this absolute sky control.
    if target:
        apply_sky = .0001 < sky < .42
        evidence['sky_target_applied'] = apply_sky
        if not apply_sky:
            target = 0.
    if not any((target,soft,lift,small,medium,large)):
        return
    spatial = any((soft,lift,small,medium,large))
    if spatial:
        wide = _broad(y,15.*unit)
        quiet = nonempty & (tile>=low) & (tile<=high)
        noise = _mad((tile-wide[::step,::step])[quiet]) if quiet.any() else 0.
        noise = max(.0012,noise)
        if not (medium or large):
            del wide
    if soft:
        # Keep hard cores out of *both* terms of a normalized blur. Limiting
        # only the final correction would leave a bright ring around a core.
        weights = 1.-_smoothstep((y-sky-.065)/.085)
        weights[y<=0.] = 0.
        norm = _broad(weights,8.*unit)
        edges = _broad(y*weights,8.*unit)
        edges /= np.maximum(norm,.02)
        del weights
    fine = _wave_blur(y,1) if small else None
    far = _broad(y,50.*unit) if large else None
    for row in range(0,len(y),64):
        rows = slice(row,row+64)
        patch = base[rows]
        original = y[rows]
        lum = original.copy()
        local = mid[rows]
        if spatial:
            positive = np.maximum(local-sky,0.)
            if soft:
                # A limited exchange between neighbouring scales only in
                # low-contrast outskirts. Strong cores and dark lanes are gated.
                zone = 1.-_smoothstep((original-sky-.050)/.100)
                zone *= _smoothstep((edges[rows]-sky-noise)/max(.017,4.*noise))
                zone *= _smoothstep(norm[rows]/.72)
                lum += .60*soft*zone*np.clip(edges[rows]-original,-.044,.044)
            if small or medium or large:
                # Independent band gains. Limit both signs to avoid dark
                # rims at high-contrast boundaries or colour in dead pixels.
                band = 0.
                support = _smoothstep((positive-noise)/max(.028,6.*noise))
                if small:
                    band += .88*small*(fine[rows]-local)
                if medium:
                    band += .67*medium*(local-wide[rows])
                if large:
                    band += .52*large*(wide[rows]-far[rows])
                bound = .24*np.maximum(.007,np.minimum(lum,1.-lum))
                lum += support*bound*np.tanh(band/bound)
            if lift:
                # Do not let a single hot pixel trigger the faint signal lift.
                weak = _smoothstep((positive-noise)/max(.014,4.*noise))
                excess = np.maximum(0.,lum-sky)
                lum += .70*lift*weak*excess/(1.+(excess/.083)**2)*(
                       1.-_smoothstep((excess-.14)/.22))
        np.clip(lum,0.,1.,out=lum)
        if target:
            lum = _diffuse_floor(lum,sky,target)
        lum[original<=0.] = 0.
        gain = np.minimum(lum/np.maximum(original,1.e-8),1.45)
        _diffuse_gamut(patch,lum,patch[...,0]-original,patch[...,1]-original,
                       patch[...,2]-original,gain)


def edit_diffuse(base, advanced, report):
    """Edit a nonnegative diffuse display layer, keeping its coordinates.

    The caller validates integer controls and owns the layer. The neutral
    path does not change any sample or add fields to the historical report.
    """
    base = np.asarray(base,dtype=np.float32)
    if not base.flags.writeable:
        base = base.copy()
    evidence = {}
    _diffuse_light(base, advanced, evidence)
    base = color_tune(base, advanced)
    strength = advanced.get('highlights',0)/100.
    if strength:
        # A monotone shoulder follows the brightest component. Scaling all
        # channels together preserves chromaticity in the protected cores.
        for row in range(0,len(base),64):
            patch = base[row:row+64]
            peak = np.max(patch,axis=2)
            roll = np.maximum(0.,peak-.48)
            factor = 1.-strength*roll**2/((1.+strength*roll)*np.maximum(peak,.48))
            patch *= factor[...,None]
        evidence['highlight_knee_dn'] = 122.4
    if evidence and report is not None:
        report['diffuse_adjustments'] = evidence
    return base
