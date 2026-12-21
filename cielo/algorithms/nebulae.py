"""Emissione, sfondo urbano e nebulosità diffusa."""

import numpy as np

from cielo.algorithms.filters import _broad, _mad, _smoothstep, _wave_blur
from cielo.arrays import _WEIGHTS, _luma


def _return_red_wings(diffuse, stars, sources, fit):
    """Limit the loss of broad red emission beneath a compact local peak.

    Use a robust annular colour estimate, exclude near-saturation and taper
    the shared flux smoothly. Both layers together retain the original RGB.
    """
    h,w = diffuse.shape[:2]
    u = np.arange(-10,11,dtype=np.float32)
    count = 0
    for x,y in sources[fit.get('halo_count',0):]:
        i,j = int(round(y)),int(round(x))
        if min(i,j,h-1-i,w-1-j)<10:
            continue
        if not .11 < float(_luma(stars[i,j])) < .73:
            continue
        sel = np.s_[i-10:i+11,j-10:j+11]
        profile = stars[sel]
        d2 = (u+j-x)[None,:]**2 + (u+i-y)[:,None]**2
        lum = _luma(profile)
        peak = float(lum[d2<2.5].max())
        if peak + float(_luma(diffuse[i,j])) > .925:
            continue
        m = (d2>=3.5**2)&(d2<6.5**2)
        wing = float(np.median(lum[m]))
        if wing < max(.055,peak*.14):
            continue
        ann = profile[m]
        red = min(float(np.median(ann[:,0]-ann[:,1])),
                  float(np.median(ann[:,0]-ann[:,2])))
        if red <= .015:
            continue
        weight = float(_smoothstep((red-.015)/.023)*_smoothstep((wing/peak-.14)/.095))
        if weight <= .015:
            continue
        # Cap all three channels with the same scalar so the measured
        # chromatic excess survives under a brighter point source.
        neutral = np.maximum(0.,lum-1.6*wing)
        portion = np.maximum(0.,profile-neutral[...,None])
        portion *= (.76*weight*_smoothstep((100.-d2)/75.))[...,None]
        diffuse[sel] += portion
        stars[sel] -= portion
        count += 1
    return count


def _quiet_emission_sky(diffuse, amount, contrast, report):
    """Suppress residual grain and mottling away from supported emission.

    Work on the diffuse layer *after* estimating stellar intensities. A
    broad structure or a coherent colour excess protects faint emission.
    Measure the sky again in display coordinates, so a change of exposure
    also changes the thresholds. Nothing here assumes a centred subject.
    """
    if amount <= 0.:
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 6.)
    sample = mid[::3, ::3]
    low, sky, high = map(float, np.percentile(sample, (4, 33, 56)))
    use = (sample >= low) & (sample <= high)
    if sky < .004 or sky > .6 or not use.any():
        return diffuse
    wide = _broad(y, 20.)
    noise = _mad((sample - wide[::3, ::3])[use])
    # Require supporting pixels around a sample. Cap the influence of a
    # bright neighbour on the quiet sky target to prevent new haloes.
    unit = max(1./255, min(.015, 1.65*noise))
    salience = np.maximum(mid-sky, .63*(wide-sky))
    keep = _smoothstep((salience-2.7*unit)/(9.*unit))
    del salience
    offsets = []
    for k in (0, 2):
        band = _broad(diffuse[...,k]-y, 6.)
        values = band[::3, ::3][use]
        offset = float(np.median(values))
        offsets.append(offset)
        chroma = max(1./255, min(.02, 2.4*_mad(values)))
        keep = np.maximum(keep, _smoothstep((np.abs(band-offset)-1.45*chroma)/(4.7*chroma)))
        del band
    # Preserve the measured shape of strong localized features. The
    # narrow guide is smoothed first so noise spikes cannot self-select.
    guide = _broad(y, 2.)
    keep = np.maximum(keep, _smoothstep((guide-sky-7.*unit)/(13.*unit)))
    del guide
    strength = amount * (1.-keep)
    del keep
    # Avoid treating missing coverage at a rotated stack edge as a sky sample.
    strength *= _smoothstep(y / (.30*sky))
    quiet = sky + .22*np.clip(mid-sky, -12.*unit, 6.*unit)
    quiet += .13*np.clip(wide-sky, -12.*unit, 6.*unit)
    del wide
    # Ease the shadow lift back towards the darker pre-1.7 sky. The
    # contrast slider controls the pedestal. With contrast off we only
    # suppress fluctuations. The change vanishes on the bright object.
    source = report.get('sky_input_dn',0.)/255.
    floor = report.get('sky_target_dn',0.)/255.
    old = source*(1.-.91*contrast*float(_smoothstep((source-.025)/.1))*
                  float(_smoothstep((.84-source)/.45)))
    drop = amount * max(0., min(floor-old, .45*sky, .048))
    delta = (quiet-y)*strength
    if drop > 0.:
        roll = 1.-_smoothstep((mid-sky-.025)/.13)
        delta -= drop * roll * np.minimum(1.,np.maximum(0.,y+delta)/max(sky*.6, 1.e-6))
        del roll
    del quiet, sample, mid
    report.update(sky_cleanup=float(amount), sky_drop_dn=round(drop*255,3),
                  sky_scatter_dn=round(255*noise,3))
    # Also suppress chromatic mottling. Retain the overall sky tint, and
    # preserve the RGB triplet exactly where both corrections are zero.
    cr, cb = offsets
    cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
    result = np.empty_like(diffuse)
    for k, tint in enumerate((cr,cg,cb)):
        plane = diffuse[...,k]
        result[...,k] = plane + delta + .76*strength*(y+tint-plane)
    return np.clip(result,0.,1.,out=result)


def _mosaic_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth,
                 report, reliability):
    """Preserve the white core of a wide-field exposure and stretch faint
    emission using local luminance and colour evidence above the sky.
    """
    if max(contrast,boost,sharpen,saturation,halpha,warmth) <= 0.:
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 4.)
    wide = _broad(y, 15.)
    sub = mid[::3,::3]
    lo, sky, hi = map(float,np.percentile(sub,(6,40,65)))
    sample = (sub>=lo)&(sub<=hi)
    scatter = _mad((mid-wide)[::3,::3][sample]) if sample.any() else 0.
    noise = max(.0034, min(.025,scatter*1.6))
    # A weak red filament may be almost invisible in the green channel.
    red = _broad(diffuse[...,0]-y, 4.)
    r0 = float(np.median(red[::3,::3][sample])) if sample.any() else 0.
    red -= r0
    detection = np.maximum(mid-sky, .77*red)
    gate = _smoothstep((detection-.95*noise)/max(7.5*noise,.022))
    gate = np.maximum(gate,.25*_smoothstep((wide-sky-2.*noise)/max(8.*noise,.024)))
    if reliability is not None:
        gate *= reliability
    floor = sky
    mapped = y
    if max(contrast,boost)>0.:
        # Restrict the extra slope to the shadows. Bright diffuse features
        # stay on the monotonic part of the curve and roll off gradually.
        amount = max(contrast,boost)
        floor = sky + amount*float(np.clip(.063-sky, -.036, .015))*float(_smoothstep(sky/.024))*float(_smoothstep((.56-sky)/.35))
        x = y-sky
        p = np.maximum(x,0.)
        gain = 1.+3.9*boost*np.exp(-p/.148)
        gain -= .07*contrast*_smoothstep((p-.27)/.57)
        dark = (1.-.65*amount)*x + .29*amount*(mid-sky)
        mapped = floor + dark + gate*(gain*x-dark)
        del x, p, gain, dark
    if max(contrast,sharpen)>0.:
        detail = (1.45*sharpen)*(_wave_blur(y,1)-mid) + (.48*contrast)*(mid-wide)
        limit = .012+.115*np.maximum(0.,mid-sky)
        mapped = mapped + gate*np.clip(detail,-limit,limit)
        del limit, detail
    if max(boost,contrast)>0.:
        high = np.maximum(0.,mapped-.62)
        mix = float(_smoothstep(max(boost,contrast)/.42))
        mapped = mapped - mix*(high-.38*np.tanh(high/.38))
        del high
    report.update(sky_input_dn=round(255*sky,3),sky_target_dn=round(255*floor,3),
                  structure_sigma_dn=round(255*scatter,3))
    del wide, red
    out = np.empty_like(diffuse)
    for row in range(0,y.shape[0],128):
        win = slice(row,row+128)
        light = np.clip(mapped[win],0.,1.)
        w = gate[win]
        cr = diffuse[win,:,0]-y[win]
        cb = diffuse[win,:,2]-y[win]
        if halpha>0:
            # Adjust only orange/red excess, leaving blue reflection
            # nebulae and violet clouds with their own hues.
            angle = np.arctan2(cb,cr)
            hue = _smoothstep((angle+1.50)/.63)*_smoothstep((-.07-angle)/.35)
            hue *= w*_smoothstep(cr/.022)
            angle += halpha*hue*(-.19-angle)
            radius = np.hypot(cr,cb)
            cr,cb = radius*np.cos(angle),radius*np.sin(angle)
        if warmth>0:
            cr += .012*warmth*(1.-w)*np.clip(mid[win]/max(sky,1.e-6),0.,1.)
        cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
        radius = np.maximum(0.,mid[win]-sky)
        gain = 1.+saturation*(w*(1.52+2.55*np.exp(-radius/.155))-1.)
        if reliability is not None:
            gain *= 1.-saturation*(1.-reliability[win])
        # Respect the gamut while retaining colour ratios at bright edges.
        room = np.full_like(light,1.e6)
        for channel in (cr,cg,cb):
            bound = np.where(channel>0,(1.-light)/np.maximum(channel,1.e-9),
                             light/np.maximum(-channel,1.e-9))
            np.minimum(room,bound,out=room)
        shoulder = np.maximum(gain-.70*room,0.)
        gain -= shoulder**2/np.maximum(.30*room+shoulder,1.e-8)
        out[win,:,0] = light + cr*gain
        out[win,:,1] = light + cg*gain
        out[win,:,2] = light + cb*gain
    return np.clip(out,0.,1.,out=out)


def _emission_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth,
                   report, reliability):
    """Tone curve and display colour for developed emission fields.

    Use the diffuse dynamic range to distinguish a weak field from a stack
    whose midtones have already been stretched. Resolve detail locally
    after the broad tone curve. Keep the red-hue control independent of Y.
    """
    if max(contrast, boost, sharpen, saturation, halpha, warmth) <= 0.:
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 7.)
    wide = _broad(y, 25.)
    sub = mid[::3, ::3]
    low, sky, high, upper = [float(z) for z in np.percentile(sub, (4,33,57,99.3))]
    sample = (sub >= low) & (sub <= high)
    spread = _mad((mid-wide)[::3, ::3][sample]) if sample.any() else 0.
    span = max(.01, upper-sky)
    developed = float(_smoothstep((span-.128)/.136))
    # Lift the toe gradually over several noise sigmas without creating
    # a boundary at the point where emission first becomes visible.
    weight = _smoothstep((mid-sky-.8*spread)/max(.041,8.*spread))
    weight = np.maximum(weight, .58*_smoothstep((wide-sky-1.6*spread)/max(.047,9.*spread)))
    if reliability is not None:
        weight *= reliability
    mapped = y
    floor = sky
    if max(contrast, boost) > 0 and sky < .85:
        floor = sky*(1.-contrast*(.81-.252*developed)*float(_smoothstep((sky-.015)/.10))*
                     float(_smoothstep((.84-sky)/.45)))
        slope = 1.+boost*float(np.clip(.34/span-.81, .18, 4.25))*(1.+.80*(1.-developed))
        excess = y-sky
        pos = np.maximum(excess, 0)
        lower = min(1.,floor/max(sky,1.e-7)) * (1.-.52*contrast)
        # Roll off high signals softly to protect the brightest rim.
        shoulder = (1.+((1.48+.12*developed)*contrast+.45*boost)*pos)
        gain = .32+(slope-.32)/shoulder
        w = (1.-contrast*.84) + contrast*.84*_smoothstep((mid-sky+spread)/max(.025,7.*spread))
        if reliability is not None:
            w *= reliability
        mapped = floor + lower*excess + w*(gain-lower)*pos
        report.update(sky_input_dn=round(255*sky,3), sky_target_dn=round(255*floor,3),
                      midtone_slope=round(slope,3), structure_sigma_dn=round(255*spread,3))
        del excess, pos, gain, w, shoulder
    if max(sharpen,contrast) > 0.:
        # Keep small ridges and dark lanes separate from the global stretch.
        fine = _wave_blur(y,1)
        core = _broad(y,3.8)
        detail = fine-core
        sigma = _mad(detail[::3, ::3][sample]) if sample.any() else 0.
        detail *= (.25+.75*_smoothstep(np.abs(detail)/max(.0001,2.1*sigma)))
        detail *= 1.28*sharpen
        detail += contrast*(.61-.442*developed)*(core-wide)
        limit = np.maximum(.019, .19*(mid-sky))
        mapped = mapped + weight*np.clip(detail,-limit,limit)
        del core, fine, detail, limit
    del wide
    mapped = np.clip(mapped,0.,1.)
    out = np.empty_like(diffuse)
    for row in range(0,y.shape[0],128):
        win = slice(row,row+128)
        target = mapped[win]
        gate = weight[win]
        cr = diffuse[win,:,0] - y[win]
        cb = diffuse[win,:,2] - y[win]
        if halpha > 0.:
            # Bring orange-red closer to crimson where the red excess is
            # reliable. Keep warmer outer rims and cooler bright interiors.
            angle = np.arctan2(cb,cr)
            red = _smoothstep((angle+1.52)/.67)*_smoothstep((.39-angle)/.35)
            red *= _smoothstep(cr/max(.012,2.8*spread))
            core = _smoothstep((mid[win]-sky-1.45*cr)/max(.092, .60*span))
            desired = -.251 + .196*core
            angle += halpha*red*gate*(desired-angle)
            radius = np.hypot(cr,cb)
            cr, cb = radius*np.cos(angle), radius*np.sin(angle)
        if warmth > 0.:
            cr += .014*warmth*(1-gate)*np.clip(mid[win]/max(sky,1.e-6),0.,1.3)
        cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
        excess = saturation*.72*np.maximum(0.,cg-np.maximum(cr,cb))
        cr += _WEIGHTS[1]*excess
        cb += _WEIGHTS[1]*excess
        cg -= (1.-_WEIGHTS[1])*excess
        multiplier = 1. + saturation*(3.00*gate-.67)
        multiplier *= 1.+saturation*(1.-developed)*gate*.65
        # Do not amplify weak green and blue colour casts in stellar haloes.
        if halpha > 0.:
            multiplier *= 1.-.47*halpha*developed*(1.-_smoothstep(cr/.027))
        if reliability is not None:
            multiplier *= .3+.7*reliability[win]
        # Smooth chroma roll-off. Preserve hue and headroom in all channels.
        color = np.hypot(cr,cb)
        amplitude = multiplier*color
        above = np.maximum(0.,amplitude-(.145+.11*(1.-developed)))
        multiplier -= saturation*above**2 / np.maximum((.158+above)*color,1.e-8)
        room = np.full_like(target,1.e6)
        for channel in (cr,cg,cb):
            bound = np.where(channel>0,(1.-target)/np.maximum(channel,1.e-9),
                             target/np.maximum(-channel,1.e-9))
            np.minimum(room,bound,out=room)
        shoulder = np.maximum(multiplier-.76*room,0.)
        multiplier -= shoulder**2/np.maximum(.24*room+shoulder,1.e-8)
        out[win,:,0] = target + cr*multiplier
        out[win,:,1] = target + cg*multiplier
        out[win,:,2] = target + cb*multiplier
    return np.clip(out,0.,1.,out=out)
