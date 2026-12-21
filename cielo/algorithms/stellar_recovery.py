"""Verifica dei massimi stellari prima della riduzione fotografica."""

import numpy as np

from cielo.algorithms.filters import _gauss, _mad, _max_filter, _smoothstep
from cielo.arrays import _luma


def _recover_halo_companion(diffuse, stars, x, y, baseline, raw, radii, ring, strength):
    """Check a peak on a steep shoulder against the independent diffuse layer.

    A clipped companion can leave a compact positive residual there. Transfer
    only this measured excess, then compensate for the much smaller available
    display range in the halo. A smooth monotone halo alone cannot pass.
    """
    if baseline < .35 or baseline + raw < .85 or raw < .14:
        return False
    roi = np.s_[y-5:y+6, x-5:x+6]
    data = diffuse[roi]
    color = np.median(data[ring], axis=0)
    excess = np.maximum(0., data-color)
    light = _luma(excess)
    peak = float(np.max(light[radii<=2]))
    if peak < .28*raw or np.median(light[(radii>=9)&(radii<=16)]) > .45*peak:
        return False
    window = _smoothstep((25.-radii)/20.).astype(np.float32)
    excess *= window[...,None]
    data -= excess
    gain = min(3.1, .84/max(.20,1.-baseline))
    stars[roi] += excess*(1.+float(_smoothstep(strength/.60))*(gain-1.))
    return True


def _recover_stellar_peaks(rgb, diffuse, stars, sources, star_level, report):
    """Retain measured point sources inside the shared footprints of neighbours.

    The extraction masks include neighbouring stars even when the shape test
    for an independent centroid failed. The contraction pass tapers to zero
    everywhere except near a centroid. Recheck local maxima before that pass.
    The original catalogue and raw photo are never edited.
    """
    report.update(stellar_recovered=0, stellar_recentered=0, stellar_companions=0)
    if star_level <= 0. or not len(sources) or min(rgb.shape[:2]) < 15:
        return sources
    h, w = rgb.shape[:2]
    # Require a resolved core in the input, not a feature newly created
    # by background interpolation, sharpening or halo subtraction.
    lum = _luma(rgb)
    small = _gauss(lum, .85)
    noise = _mad((lum[::3,::3]-small[::3,::3]))
    lower = max(.125, min(.26, 8.*noise))
    better = small == _max_filter(small, 2)
    # In a crowded mixed field a second star can raise the local blur.
    # Require independent support in the annulus and a nearby measured
    # centre before allowing a lower difference-of-Gaussians response.
    mixed = bool(report.get('mixed_emission'))
    local_peak = small - _gauss(small, 3.)
    better &= local_peak > (lower/3. if mixed else .57*lower)
    crowded = (local_peak <= .57*lower) if mixed else None
    del local_peak
    iy, ix = np.where(better[5:-5,5:-5])
    if not len(ix):
        return sources
    ix, iy = ix+5, iy+5
    if len(ix) > 18000:
        order = np.argpartition(small[iy,ix], -18000)[-18000:]
        ix, iy = ix[order], iy[order]
    # Exclude point sources with an already accurate centroid before
    # measuring any stamps. Avoid an N-by-M distance matrix on mobile.
    known = np.zeros((h,w), bool)
    xy = np.asarray(sources)
    px, py = np.rint(xy).astype(int).T
    valid = (px>=0) & (px<w) & (py>=0) & (py<h)
    known[py[valid],px[valid]] = True
    # Do not drag a valid centroid onto a second peak in a close pair.
    protected = set()
    for dx,dy in ((0,0),(1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
        sx,sy = px+dx,py+dy
        inside = valid & (sx>=0)&(sx<w)&(sy>=0)&(sy<h)
        near = np.flatnonzero(inside)
        close = ((sx[near]-xy[near,0])**2+(sy[near]-xy[near,1])**2 <= 1.05**2)
        ok = better[sy[near],sx[near]] & close
        protected.update(near[ok].tolist())
    if mixed:
        near_known = _max_filter(known, 10)
    del better
    new = ~known[iy,ix]
    iy, ix = iy[new], ix[new]
    result = list(sources)
    cells = {}
    for idx, (x,y) in enumerate(sources):
        cells.setdefault((int(x//3),int(y//3)),[]).append(idx)
    halo_count = report.get('halo_count',0)
    centers = sources[:halo_count]
    yy, xx = np.mgrid[-5:6,-5:6]
    rr = xx**2 + yy**2
    outer = (rr>=16)&(rr<=25)
    middle = (rr>=4)&(rr<=9)
    core = rr<=4
    for start in range(0,len(ix),256):
        x, y = ix[start:start+256], iy[start:start+256]
        idx = y[:,None,None]+yy, x[:,None,None]+xx
        a = lum[idx]
        baseline = np.median(a[:,outer],axis=1)
        raw = np.max(a[:,core],axis=1)-baseline
        amplitude = small[y,x]-baseline
        fall = np.median(a[:,middle],axis=1)-baseline
        # A clipped core is flat, but a broad non-clipped emission knot
        # must not acquire a new centroid from a neighbouring footprint.
        fall_limit = np.where(raw+baseline >= .93, .75, .62)
        ok = (raw>lower)&(amplitude>.45*raw)&(fall<fall_limit*raw)
        # A peak on a straight ridge is not an isolated point. Demand a
        # drop along several independent axes within a few pixels.
        edge = np.stack([small[y+v,x+u]+small[y-v,x-u]
                         for v,u in ((0,3),(3,0),(2,2),(2,-2))])
        # A bright neighbour can fill the outer sample of a real valley.
        # Only accept a shorter baseline when the nearer pair shows two
        # significant drops, and the other three long axes are resolved.
        strong = edge*.5 < small[y,x]-.12*amplitude
        valley = np.stack([np.maximum(small[y+v,x+u],small[y-v,x-u])
                           for v,u in ((0,2),(2,0),(1,1),(1,-1))])
        endpoints = np.stack([np.maximum(lum[y+v,x+u],lum[y-v,x-u])
                              for v,u in ((0,2),(2,0),(1,1),(1,-1))])
        near = (valley < small[y,x]-.10*amplitude) & (endpoints < lum[y,x]-.25*raw)
        ok &= (strong.sum(axis=0)>=3) & np.all(strong | near,axis=0)
        if mixed:
            ok &= ~crowded[y,x] | ((amplitude > .60*lower) & near_known[y,x])
        weights = np.maximum(0.,a[:,core]-(baseline+.20*raw)[:,None])
        total = np.maximum(1.e-6,weights.sum(axis=1))
        dx = (weights*xx[core]).sum(axis=1)/total
        dy = (weights*yy[core]).sum(axis=1)/total
        measured = _luma(stars[idx])
        flux = measured[:,core].max(axis=1)
        for j in np.flatnonzero(ok):
            cx,cy = float(x[j]+dx[j]),float(y[j]+dy[j])
            u,v = int(cx//3),int(cy//3)
            distance, slot = 9., None
            for i in range(u-1,u+2):
                for k in range(v-1,v+2):
                    for n in cells.get((i,k),()):
                        sx,sy = result[n]
                        d = (sx-cx)**2+(sy-cy)**2
                        if d < distance:
                            distance,slot=d,n
            if distance < 1.15**2 or (slot is not None and slot < halo_count):
                continue
            if slot in protected:
                if distance < 2.10**2:
                    continue
                slot = None
            if flux[j] < .45*raw[j]:
                if mixed and crowded[y[j],x[j]]:
                    continue
                if not any(7.**2 < (cx-hx)**2+(cy-hy)**2 < 64.**2 for hx,hy in centers):
                    continue
                if not _recover_halo_companion(diffuse, stars, x[j], y[j], baseline[j],
                                               raw[j], rr, outer, star_level):
                    continue
                report['stellar_companions']+=1
            elif mixed and crowded[y[j],x[j]] and flux[j] < raw[j]:
                # A partially separated peak loses light a second time in
                # contraction. Limit this loss on the measured inner profile.
                # Never fill a zero, and cap the peak at its input contrast.
                patch = stars[y[j]-2:y[j]+3, x[j]-2:x[j]+3]
                core_r2 = rr[3:8,3:8]
                gain = min(1., raw[j]/max(flux[j],1.e-6)-1.)
                gain *= float(_smoothstep(star_level/.8))
                patch *= (1.+gain*np.maximum(0.,np.minimum(1., (4.-core_r2)/2.)))[...,None]
            if slot is not None and distance <= 2.45**2:
                sx,sy = result[slot]
                cells[(int(sx//3),int(sy//3))].remove(slot)
                cells.setdefault((u,v),[]).append(slot)
                result[slot]=(cx,cy)
                protected.add(slot)
                report['stellar_recentered']+=1
            else:
                cells.setdefault((u,v),[]).append(len(result))
                protected.add(len(result))
                result.append((cx,cy))
                report['stellar_recovered']+=1
    return result
