"""Restituzione della cromia misurata nelle stelle di campi misti."""

import numpy as np

from cielo.algorithms.bright import _bright_stamp
from cielo.algorithms.filters import _smoothstep
from cielo.arrays import _luma


def _stellar_shoulder(rgb, x, y, width):
    """Estimate colour from unsaturated wings, relative to a local sky."""
    box, dist = _bright_stamp(rgb.shape, x, y, int(4*width+1))
    outer = (dist >= 3*width) & (dist <= 4*width)
    if outer.sum() < 12:
        return None
    data = rgb[box]
    sky = np.median(data[outer], axis=0)
    light = _luma(data)
    local = light - _luma(sky)
    peak = float(local[dist < 1.6].max())
    if peak < .23:
        return None
    half = (dist < 2*width) & (local > .5*peak)
    size = max(1.3, float(np.sqrt(half.sum()/np.pi)))
    ring = ((dist >= .8*size) & (dist <= 1.55*size) &
            (local > .15*peak) & (data.max(axis=2) < .985))
    if ring.sum() < 6:
        return None
    sample = data[ring] - sky
    color = np.median(sample, axis=0)
    brightness = float(_luma(color))
    if brightness <= .075 or color.min() <= 0.:
        return None
    # Prefer the red-blue baseline. A green excess in compressed stacks
    # otherwise dominates the tint. High dispersion means uncertain hue.
    rb = sample[:,0] - sample[:,2]
    noise = float(np.median(np.abs(rb - np.median(rb))))
    precision = min(2., float(np.sqrt(len(sample)/40.)))
    conf = 1./(1.+(noise/(.21*brightness*max(1., precision)))**2)
    color[1] = .48*min(max(color[0], color[2]), color[1]) + .26*(color[0]+color[2])
    hue = color / float(_luma(color)) - 1.
    return size, hue, conf, sky, peak


def _mixed_star_color(rgb, diffuse, stars, sources, report, amount, saturation):
    """Retint peaks with reliable colours, then adjust the stellar tone curve."""
    report['stellar_color_count'] = 0
    mix = float(_smoothstep(amount/.65))*min(1., saturation/.60)
    if mix <= 0. or not len(sources):
        return
    broad = {(round(s['x']), round(s['y'])): s['radius_px']
             for s in report.get('bright_star_stats', [])}
    h,w = stars.shape[:2]
    # Visit a bounded number of bright peaks, strongest last. The local
    # support of each ordinary star is only a few pixels across.
    points = np.asarray(sources)
    u,v = np.rint(points).astype(int).T
    valid = np.flatnonzero((u>=0)&(u<w)&(v>=0)&(v<h))
    peaks = _luma(stars[v[valid],u[valid]])
    centers = np.zeros((h,w), bool)
    centers[v[valid],u[valid]] = True
    for idx in np.argsort(peaks)[-1800:]:
        level = float(peaks[idx])
        if level <= .54:
            continue
        i = valid[idx]
        x,y = points[i]
        width = broad.get((u[i],v[i]), 3.)
        measure = _stellar_shoulder(rgb, x, y, width)
        if measure is None:
            continue
        size, hue, conf, sky, peak = measure
        box, dist = _bright_stamp(stars.shape, x, y, int(1.8*size+1))
        tile = stars[box]
        light = _luma(tile)
        # Recombine luminance and chromaticity before the highlight roll-off.
        # The dominant colour survives composition even for a clipped centre.
        gain = mix * conf * float(_smoothstep((level-.54)/.87))
        chroma = float(np.max(np.abs(hue)))
        tint = hue * min(2.42, (.80 if width > 3. else .71)/max(chroma, 1.e-6))
        support = _smoothstep((1.8*size-dist)/size)
        if width <= 3.:
            support *= _smoothstep((4.5-dist)/2.5)
        # Exclude companions even if their centres lie within a large
        # primary's halo. Restrict changes to the existing stellar layer.
        near = centers[box]
        if near.sum() > 1:
            cy,cx = np.nonzero(near)
            yy,xx = np.ogrid[:near.shape[0], :near.shape[1]]
            for ny,nx in zip(cy,cx):
                if dist[ny,nx] > 1.:
                    support *= _smoothstep(((yy-ny)**2+(xx-nx)**2)/5.)
        strength = gain*support
        # A low-amplitude wing can survive strong star shrinkage. Only
        # transfer light where the image and the extracted profile agree.
        signal = np.clip(_luma(rgb[box])-_luma(sky), 0., peak)
        wing = np.minimum(.09*signal, 1.5*light)
        wing *= 1. - _smoothstep(light/.32)
        if width > 3.:
            wing /= 1.+(dist/(.48*size))**2
        for k in range(3):
            part = tile[...,k]
            target = (light+wing)*(1.+tint[k])
            part += strength*(target-part)
        report['stellar_color_count'] += 1
    _mixed_star_levels(stars, amount, saturation)


def _mixed_star_levels(stars, amount, saturation):
    """Compress intermediate intensities on the existing stellar layer.

    The monotone curve is the identity for the faintest peaks and returns
    most of the gain to bright star cores. Never threshold away a peak.
    """
    strength = .46 * float(_smoothstep(amount/.81)) * float(_smoothstep(saturation/.22))
    if strength <= 0.:
        return
    for start in range(0, stars.shape[0], 96):
        tile = stars[start:start+96]
        y = _luma(tile)
        fade = strength * _smoothstep((y-.042)/.155) * (1.-.85*_smoothstep((y-.92)/1.20))
        for channel in range(3):
            part = tile[...,channel]
            part += 1.1*saturation*fade*(part-y)
            part *= 1.-fade
            np.maximum(part, 0., out=part)
