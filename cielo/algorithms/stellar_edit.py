"""Regolazioni del contributo stellare alla luminosità di visualizzazione."""

import math

import numpy as np

from cielo.algorithms.filters import _smoothstep
from cielo.arrays import _luma


def _stellar_peak_map(light, need_radius):
    """Follow strictly brighter neighbours to a peak up to 16 steps away.

    A running maximum across a whole aperture can mistake a faint companion
    for the wing of a bright star. Each resolved peak here belongs to itself,
    even if a much brighter one is only two pixels away. Stop at flat cores.
    """
    h,w = light.shape
    start = np.arange(h*w, dtype=np.int32).reshape(h,w)
    near = start.copy()
    best = light.copy()
    for dy,dx in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
        here = np.s_[max(0,-dy):h-max(0,dy),max(0,-dx):w-max(0,dx)]
        there = np.s_[max(0,dy):h-max(0,-dy),max(0,dx):w-max(0,-dx)]
        higher = light[there] > best[here]
        np.copyto(near[here], start[there], where=higher)
        np.copyto(best[here], light[there], where=higher)
    del best
    for _ in range(4):
        near = near.ravel()[near]
    radius = None
    if need_radius:
        dy,dx = near//w-start//w, near%w-start%w
        radius = np.sqrt((dx*dx+dy*dy).astype(np.float32))
    return light.ravel()[near], radius


def _stellar_relight(tile, y, target, color):
    """Change brightness and saturation about luma. Avoid per-channel clipping."""
    ratio = target/np.maximum(y, 1.e-12)
    if color == 1. and np.max(ratio) <= 1.:
        tile *= ratio[...,None]
        return
    gain = ratio * color
    head = np.maximum(0.,tile.max(axis=2)-y)
    floor = np.maximum(0.,y-tile.min(axis=2))
    np.minimum(gain, (1.-target)/np.maximum(head,1.e-12), out=gain)
    np.minimum(gain, target/np.maximum(floor,1.e-12), out=gain)
    for k in range(3):
        tile[...,k] = target + gain*(tile[...,k]-y)
    np.clip(tile,0.,1.,out=tile)


def _stellar_profile_edit(stars, size, light, color, halo, protect):
    """Change measured profiles without replacing stars with a catalogue.

    Raising a Gaussian normalised to its peak to the power 1/s² scales
    its width by s. Limit amplification at very low wing intensities.
    Real, blended or undersampled profiles follow this only approximately.
    """
    h,w = stars.shape[:2]
    needs_peak = size != 1. or halo > 0. or protect > 0.
    # 16-pixel overlap on both sides. Retain the original upper boundary
    # before an in-place write, so adjacent strips use identical samples.
    previous = None
    rows = max(32,min(128,192000//max(1,w)))
    for top in range(0,h,rows):
        end = min(top+rows,h)
        tile = stars[top:end]
        if needs_peak:
            band = _luma(stars[top:min(h,end+16)])
            if previous is not None:
                band = np.concatenate((previous,band))
            start = top-max(0,top-16)
            stop = start+end-top
            previous = band[max(0,stop-16):stop].copy()
            y = band[start:stop]
            peak, distance = _stellar_peak_map(band,halo>0.)
            peak = peak[start:stop]
            ratio = y/np.maximum(peak,1.e-12)
            weak = protect * np.maximum(0.,1.-peak/.46)**2
            target = y.copy()
            if size != 1.:
                # Preserve the measured peak. Expand only existing samples
                # and bound excessive gains in the outer halo.
                slope = 1./(size*size) - 1.
                gain = np.minimum(6.,np.maximum(ratio,1.e-8)**slope)
                if slope > 0. and protect:
                    gain += weak*(1.-gain)
                target *= gain
            if halo:
                outer = _smoothstep((distance[start:stop]-1.5)/3.)
                outer *= 1.-_smoothstep((ratio-.08)/.31)
                target *= 1.-.94*halo*outer*(1.-weak)
            if protect:
                # Bound the lift on existing faint cores. A zero remains
                # zero, including stars absent from the separated layer.
                target *= 1.+.82*weak
        else:
            y = _luma(tile)
            target = y.copy()
        if light < 1.:
            # At zero the global mute takes precedence over protection.
            gain = light
            if protect:
                gain += weak*light*(1.-light)
            target *= gain
        elif light > 1.:
            # Roll off near white, leaving the highlight colour in gamut.
            target *= light/(1.+(light-1.)*target)
        _stellar_relight(tile,y,np.clip(target,0.,1.),color)


def _stellar_rays(stars, sources, advanced):
    """Decorative four-ray stars at measured positions. Never feed into detection."""
    if not len(sources):
        return 0
    strength = advanced['spike_strength']/100.
    threshold = advanced.get('spike_threshold',80)/100.
    extent = advanced.get('spike_length',100)/100.
    angle = math.radians(advanced.get('spike_angle',0))
    h,w = stars.shape[:2]
    xy = np.asarray(sources,dtype=np.float32)
    ok = (xy[:,0]>=0)&(xy[:,1]>=0)&(xy[:,0]<w)&(xy[:,1]<h)
    xy = xy[ok]
    if not len(xy):
        return 0
    xx,yy = np.rint(xy).astype(int).T
    # Measure all peaks before drawing anything. The strongest 64 candidates
    # suffice for at most a dozen distinct stars, even in a crowded field.
    peak = np.zeros(len(xy),dtype=np.float32)
    for v in (-1,0,1):
        for u in (-1,0,1):
            flux = _luma(stars[np.clip(yy+v,0,h-1),np.clip(xx+u,0,w-1)])
            np.maximum(peak, flux, out=peak)
    bright = float(peak.max())
    if bright < .025:
        return 0
    c,s = math.cos(angle),math.sin(angle)
    length = extent*min(140.,max(18.,max(h,w)/30.))
    drawn = []
    limit = min(12,max(3,round(w*h/175000)))
    for idx in np.argsort(-peak, kind='stable')[:64]:
        relative = float(peak[idx])/bright
        if relative < threshold or len(drawn) >= limit:
            break
        x,y = map(float,xy[idx])
        if any((x-a)**2+(y-b)**2 < max(7.,length*.55)**2 for a,b in drawn):
            continue
        i,j = int(yy[idx]),int(xx[idx])
        dx,dy = max(0,j-2),max(0,i-2)
        core = stars[dy:i+3,dx:j+3]
        light = _luma(core)
        # Reject unconfirmed positions. On a saturated plateau the first
        # maximum may be far from a perfectly valid central position.
        py,px = np.where(light>=.98*light.max())
        if np.min((dx+px-x)**2+(dy+py-y)**2) > 2.5:
            continue
        total = core[light>=.12*peak[idx]].sum(axis=0)
        tint = total/max(1.e-7,float(_luma(total)))
        reach = length*(.55+.45*relative)
        radius = int(math.ceil(reach+3.))
        x0,x1 = max(0,j-radius),min(w,j+radius+1)
        y0,y1 = max(0,i-radius),min(h,i+radius+1)
        u = np.arange(x0,x1,dtype=np.float32)[None,:]-x
        v = np.arange(y0,y1,dtype=np.float32)[:,None]-y
        a,b = np.abs(c*u+s*v),np.abs(c*v-s*u)
        r,d = np.maximum(a,b),np.minimum(a,b)
        beam = np.exp(-.5*(d/(.5+.65*np.exp(-r/4.)))**2)
        beam += .085*np.exp(-.5*(d/2.)**2)
        beam *= _smoothstep((reach-r)/(.62*reach))/(1.+(r/5.)**1.45)
        boost = beam * (.93*strength*float(peak[idx]))
        win = stars[y0:y1,x0:x1]
        for k in range(3):
            win[...,k] += (1.-win[...,k])*np.minimum(1.,boost*tint[k])
        drawn.append((x,y))
    return len(drawn)


def edit_stars(stars, sources, advanced, report):
    """Edit a writable, non-negative RGB display increment in place."""
    size = advanced.get('star_size',100)/100.
    light = advanced.get('star_light',100)/100.
    color = advanced.get('star_color',100)/100.
    halo = advanced.get('halo_reduction',0)/100.
    protect = advanced.get('protect_stars',0)/100.
    if light == 0.:
        stars.fill(0.)
    elif (size,light,color,halo,protect)!=(1.,1.,1.,0.,0.):
        _stellar_profile_edit(stars,size,light,color,halo,protect)
    if advanced.get('spike_strength',0) > 0:
        count = _stellar_rays(stars,sources,advanced) if light else 0
        report.update(advanced_spike_count=count, artificial_spike_count=count)
    return stars
