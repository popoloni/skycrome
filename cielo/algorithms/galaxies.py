"""Segnale continuo, bilanciamento del disco e spike opzionali."""

import math

import numpy as np

from cielo.algorithms.filters import _broad, _mad, _median3, _smoothstep, _wave_blur
from cielo.algorithms.noise_structure import _cloud_adjust_plane, _cloud_noise_masks
from cielo.arrays import _WEIGHTS, _luma


def _continuum_balance(y, color, mids, report):
    """Estimate a smooth chroma offset vs brightness, only for a confirmed cast.

    Stars give a first-order white point. A developed stack can still have
    a green/yellow bias that peaks in the middle tones and then falls back
    near the centre. Sample broad structure, never the individual noisy pixel.
    """
    s = y[::3, ::3]
    med = np.median(color[::3, ::3][mids], axis=0)
    gains = report.get('stellar_balance_gains', (1., 1., 1.))
    if not (report.get('stellar_balance_applied') and report.get('color_applied')):
        return 0.
    # Require both a blue deficit in the diffuse light and independent
    # stellar evidence for an upward blue correction before compensating.
    amount = float(_smoothstep((-med[1]-.010)/.024) *
                   _smoothstep((gains[2]-gains[1]-.015)/.045))
    if amount <= 0.:
        return 0.
    bins = np.percentile(s, [2,18,35,52,62,70,76,81,86,90,93,95,97,98.5,99.5,99.9,100])
    xp, offsets = [], []
    for low, high in zip(bins[:-1], bins[1:]):
        sample = (s >= low) & (s < high)
        if int(sample.sum()) < 36:
            continue
        xp.append(float(np.median(s[sample])))
        offsets.append(np.median(color[::3, ::3][sample], axis=0))
    if len(xp) < 5:
        return 0.
    bias = np.clip(np.asarray(offsets), -.13, .13)
    bias[1:-1] = .2*bias[:-2] + .6*bias[1:-1] + .2*bias[2:]
    report['continuum_balance'] = round(amount, 4)
    report['mid_chroma_dn'] = [round(255*float(v), 2) for v in med]
    for k in range(2):
        lut = np.interp(np.linspace(0, 1, 2049), xp, bias[:, k]).astype(np.float32)
        color[..., k] -= amount * lut[np.rint(np.clip(y, 0, 1)*2048).astype(np.int32)]
    return amount


def _continuum_denoise(diffuse, luma_amount, chroma_amount, report, noise_scale):
    """Brightness-guided shrinkage for developed, broadband exposures."""
    if max(luma_amount, chroma_amount) == 0 and not report.get('stellar_balance_applied'):
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 11.)
    sample = mid[::3, ::3]
    low, sky, high, p80, p96, top = np.percentile(sample, (3, 29, 55, 80, 96, 99.8))
    mask = (sample >= low) & (sample <= high)
    mids = (sample >= p80) & (sample <= p96)
    noise = _mad((y-mid)[::3, ::3][mask]) if mask.any() else 0.
    report['continuum_noise_dn'] = round(noise*255, 2)
    noisy = float(_smoothstep((noise-.011)/.029))
    span = max(.05, 5.2*noise, float(top-sky))
    guide = _smoothstep((mid-float(sky)-.085*noisy*span)/((.58+.21*noisy)*span))
    # Protect compact concentrations of light when both a fine and
    # a coarser scale support them, even far from the bright centre.
    feature = _broad(y, 4.) - _broad(y, 18.)
    spread = _mad(feature[::3, ::3][mask]) if mask.any() else 0.
    threshold = max(.008, spread*2.35)
    if noise_scale is not None:
        threshold = threshold*noise_scale
    support = _smoothstep((feature-threshold)/(1.65*threshold))
    support *= _smoothstep((mid-float(sky))/max(.05,noise*1.45))
    del feature, threshold
    if luma_amount > 0:
        local = _median3(y)
        delta = y-local
        lim = max(.008, 1.85*noise)
        reject = _smoothstep((np.abs(delta)-lim)/lim)
        plane = y - luma_amount * reject * delta
        report['dark_pixels_repaired'] = int(((reject>.5) & (delta<0)).sum())
        del local, delta, reject
        result = np.zeros_like(plane)
        for index, step in enumerate((1,2,4,8,16)):
            smooth = _wave_blur(plane, step)
            detail = plane - smooth
            plane = smooth
            sigma = _mad(detail[::3, ::3][mask]) if mask.any() else 0.
            if sigma < 1.e-7:
                result += detail
                continue
            # Shrink whole bands in noisy sky. Avoid a hard threshold
            # which would pass isolated, dark holes in the faint arms.
            sky_level = (.024, .028, .068, .18, .46)[index]
            object_level = (.26, .51, .70, .80, 1.)[index]
            rate = sky_level + (object_level-sky_level)*guide
            rate += (1-rate)*support*(.23,.69,.90,.96,1.)[index]
            t = sigma * (4.8, 4.5, 3.9, 3.1, 2.8)[index]
            if noise_scale is not None:
                t = t * noise_scale
            # Narrow, significant structures can emerge above the noise.
            strength = np.minimum(np.abs(detail)/t, 3.)
            rate += (1-rate)*_smoothstep((strength-.62)/1.4) * (.22+.70*guide)
            rate = np.power(rate, (luma_amount/.86)**1.65 * (.64+.36*noisy))
            result += rate * detail
            del rate, detail, strength, t
        lum = result + plane
        del result, plane, smooth
    else:
        lum = y
    masks = _cloud_noise_masks(y,report,noise_scale)
    lum = _cloud_adjust_plane(y,lum,luma_amount,masks)
    color = np.empty(y.shape + (2,), dtype=np.float32)
    for k in (0, 1):
        chroma = diffuse[...,2*k]-y
        if chroma_amount > 0:
            radius = .6 + chroma_amount**2*(5.2+6.6*noisy)
            fine = _broad(chroma, max(.6, radius*.46))
            coarse = _broad(chroma, radius)
            field = _broad(coarse, radius*1.50)
            field += (coarse-field) * (.24+.52*guide)
            field += (fine-coarse) * (.09+.26*guide+.48*support)
            chroma += (field-chroma)*min(1., chroma_amount*1.5)
            del fine, coarse, field
            if masks is not None:
                chroma = _cloud_adjust_plane(diffuse[...,2*k]-y,chroma,chroma_amount,masks,True)
        color[..., k] = chroma
    del chroma,masks
    if mids.any() and top-sky > .08:
        _continuum_balance(mid, color, mids, report)
    if chroma_amount > 0:
        # Desaturate statistical colour fluctuations below the sky floor.
        visible = _smoothstep((mid-float(sky))/max(.04, noise*2.7))
        attenuation = 1.-chroma_amount*(1.-visible)*(.70+.25*noisy)
        attenuation *= 1.-chroma_amount*noisy*(.64-.17*guide-.37*support)
        color *= attenuation[...,None]
        del visible, attenuation
    del support, guide, mid, sample
    out = np.empty_like(diffuse)
    out[...,0] = lum + color[...,0]
    out[...,2] = lum + color[...,1]
    out[...,1] = lum - (_WEIGHTS[0]*color[...,0] + _WEIGHTS[2]*color[...,1])/_WEIGHTS[1]
    return np.maximum(out, 0, out=out)


def _continuum_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth,
                    tint, report, reliability):
    """Diffuse tone with a soft shoulder and separate small-scale contrast."""
    if max(contrast, boost, sharpen, saturation, halpha, warmth, tint) <= 0:
        return diffuse
    y = _luma(diffuse)
    guide = _broad(y, 9.)
    sub = guide[::3, ::3]
    sky, top = (float(v) for v in np.percentile(sub, (29,99.85)))
    noise = report.get('continuum_noise_dn', 0.)/255
    gate = _smoothstep((guide-sky)/max(.060,noise*2.7))
    if reliability is not None:
        gate *= reliability
    mapped = y
    floor = sky
    if max(contrast, boost) > 0 and sky < .85:
        floor = sky-contrast*max(0., sky-.040)*.90*float(_smoothstep((.84-sky)/.45))
        excess = y-sky
        pos = np.maximum(excess, 0.)
        gain = 1.+boost*float(np.clip(.52/max(top-sky,.02),.72,4.2))
        knee = .236 + .225*(1.-contrast)
        # Separate the large-scale compression from the local detail path.
        soft = (.18+(gain-.18)/np.sqrt(1+(pos/knee)**2))
        toe = max(.01, 1.14*noise)
        w = (1.-.86*contrast) + .86*contrast*_smoothstep((guide-sky+toe*.20)/(toe*2.))
        mapped = floor + (.4+.6*(1-contrast))*excess
        # Fade out the shoulder continuously at the low end of the controls.
        curve = float(_smoothstep(max(contrast,boost)/.60))
        soft = gain + curve*(soft-gain)
        mapped += w * (soft-(.4+.6*(1-contrast))) * pos
        report.update(sky_input_dn=round(255*sky,3), sky_target_dn=round(255*floor,3),
                      midtone_slope=round(gain,3))
        del pos, excess, soft, w
    if max(sharpen, contrast) > 0:
        s = _wave_blur(y,1)
        local = _broad(y, 3.6)
        wide = _broad(y, 28.)
        band = (s-local)*sharpen*2.35 + (local-wide)*contrast*.42
        limit = np.maximum(.016, .24*(guide-sky))
        mapped = mapped + gate * np.clip(band, -limit, limit)
        del s, local, wide, band, limit
    mapped = np.clip(mapped, 0, 1)
    out = np.empty_like(diffuse)
    # A user-adjustable aesthetic tint. Do not colour monochrome stacks.
    if tint > 0 and np.max(np.ptp(diffuse[::4, ::4], axis=2)) < 1.e-5:
        tint = 0.
    report['galaxy_tint'] = tint
    for row in range(0, y.shape[0], 128):
        win = slice(row, row+128)
        target = mapped[win]
        weight = gate[win]
        cr = diffuse[win,:,0] - y[win]
        cb = diffuse[win,:,2] - y[win]
        scale = (1.+saturation*(1.85*weight-.25))
        if halpha > 0:
            angle = np.arctan2(cb, cr)
            sector = _smoothstep((angle+1.48)/.70) * _smoothstep((.32-angle)/.32)
            angle += halpha * weight * sector * (-.22-angle)
            radius = np.hypot(cr, cb)
            cr, cb = radius*np.cos(angle), radius*np.sin(angle)
        cr *= scale
        cb *= scale
        # Coherent bright ridges retain local colour even in a noisy
        # broadband image. Avoid boosting single-pixel colour noise.
        if saturation > 0:
            local_peak = _smoothstep((y[win]-guide[win]) / max(.038, 1.15*noise))
            local_peak *= weight * saturation
            cr += local_peak * np.clip(cr, -.032, .032)
            cb += local_peak * np.clip(cb, -.032, .032)
        # Suppress the last isolated green excess for the tinted look.
        if tint > 0:
            cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
            excess = np.maximum(0., cg - np.maximum(cr,cb))
            cr += .52 * tint * excess
            cb += .52 * tint * excess
        if tint > 0:
            value = np.maximum(target-floor, 0.)
            strength = tint * (1.-np.exp(-value/.127)) * _smoothstep((1-target)/.55)
            cr += strength*.062
            cb += strength*(.052-.035*_smoothstep((target-.28)/.36))
        if warmth > 0:
            warm = .014 * warmth * (1-weight) * np.clip(guide[win]/max(sky, 1.e-6), 0, 1.3)
            cr += warm
            cb -= .09*warm
        cg = -(_WEIGHTS[0]*cr+_WEIGHTS[2]*cb)/_WEIGHTS[1]
        out[win,:,0] = target + cr
        out[win,:,1] = target + cg
        out[win,:,2] = target + cb
    return np.clip(out, 0, 1, out=out)


def _decorative_spikes(stars, sources, amount, report):
    """Optional display effect on the brightest measured stars only.

    The centre and mean colour come from each detected source. The four
    rays are synthetic and are recorded as such in the output report.
    """
    if amount <= 0. or not len(sources):
        return stars
    h, w = stars.shape[:2]
    ranked = []
    for x, y in sources[:400]:
        j, i = int(round(x)), int(round(y))
        if min(j,i,w-j-1,h-i-1) < 7:
            continue
        stamp = stars[i-7:i+8,j-7:j+8]
        ystar = _luma(stamp)
        if ystar[6:9,6:9].max() < .61:
            continue
        use = np.maximum(ystar-.09, 0)
        light = float(use.sum())
        if light < 3.:
            continue
        color = np.maximum(stamp[ystar>.09], 0.).sum(axis=0)
        color /= max(1.e-6, float(_luma(color)))
        ranked.append((light, x, y, color))
    if not ranked:
        return stars
    ranked.sort(key=lambda t: -t[0])
    out = stars.copy()
    limit = min(9, max(2, round(h*w/440000)))
    mixed = report.get('mixed_emission',False)
    if mixed:
        # A large halo would otherwise exclude every compact star. Keep
        # only a few isolated peaks and compress their relative weights.
        limit = min(9, max(2, round(h*w/190000)))
    done = []
    c, s = math.cos(.20), math.sin(.20)
    for light,x,y,color in ranked:
        relative = light/ranked[0][0]
        if mixed:
            relative = relative**.24
        if len(done) >= limit or relative < .68:
            break
        if any((x-a)**2+(y-b)**2 < 48**2 for a,b in done):
            continue
        length = (14.+amount*50.) * relative**2
        n = int(math.ceil(length+2))
        j, i = int(round(x)), int(round(y))
        x0, x1 = max(0,j-n), min(w,j+n+1)
        y0, y1 = max(0,i-n), min(h,i+n+1)
        u = np.arange(x0,x1,dtype=np.float32)[None,:]-x
        v = np.arange(y0,y1,dtype=np.float32)[:,None]-y
        a, b = np.abs(c*u+s*v), np.abs(c*v-s*u)
        d, r = np.minimum(a,b), np.maximum(a,b)
        beam = np.exp(-.5*(d/(.55+1.50*np.exp(-r/5.)))**2)
        beam += .14*np.exp(-.5*(d/2.5)**2)
        beam *= (1./(1.+(r/6.)**1.40)) * _smoothstep((length-r)/(.62*length))
        tint = np.clip(1.+2.45*(color-1.),.2,1.9)
        out[y0:y1,x0:x1] += (1.24*amount*relative**2*beam)[...,None]*tint
        done.append((x,y))
    report['artificial_spike_count'] = len(done)
    return out


def _compose_continuum(diffuse, stars, star_level):
    """Make room for stellar cores without changing the diffuse exposure.

    Use a soft shoulder on the stellar contribution in bright pixels.
    At zero reduction the original additive partition is preserved.
    """
    total = np.empty_like(diffuse)
    mix = float(_smoothstep(star_level/.22))
    for row in range(0, diffuse.shape[0], 128):
        win = slice(row, row+128)
        base = np.clip(diffuse[win], 0., 1.)
        signal = stars[win]
        # Keep low-amplitude disc stars visible. Compress only bright cores.
        headroom = np.maximum(0., 1.-base)
        ratio = np.maximum(0.,signal)/np.maximum(headroom, 1.e-6)
        add = signal / (1. + ratio**4)**.25
        total[win] = np.clip(base + (mix*add+(1.-mix)*signal), 0., 1.)
    return total
