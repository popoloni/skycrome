"""Fotografie di emissione con filamenti deboli e stelle di luminosità molto diversa."""
import numpy as np

from cielo.algorithms.filters import _broad, _mad, _smoothstep, _wave_blur
from cielo.arrays import _WEIGHTS, _luma


def _filament_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth,
                   report, reliability, cleanup):
    """Measure the sky after star subtraction. Roll off luminance and red excess separately."""
    if max(contrast, boost, sharpen, saturation, halpha, warmth, cleanup) <= 0.:
        return diffuse
    y = _luma(diffuse)
    mid = _broad(y, 5.)
    sample = mid[::3, ::3]
    low, sky, high, upper = map(float, np.percentile(sample, (6, 32, 49, 99.5)))
    sky_sample = (sample >= low) & (sample <= high)
    if not sky_sample.any():
        return diffuse
    wide = _broad(y, 19.)
    noise = max(.002, _mad((sample-wide[::3, ::3])[sky_sample]))
    span = max(.025, upper-sky)
    # Continuous support from both sides of the sky level, without a black point cut.
    support = _smoothstep((mid-sky+noise)/max(10*noise, .053))
    if reliability is not None:
        support *= .45 + .55*reliability
    floor = sky * (1.-.64*contrast*float(_smoothstep(sky/.105)))
    slope = 1.+boost*float(np.clip(.23/span-.32,.12,1.30))
    fine = _wave_blur(y,1)
    structure = _broad(y, 2.7)
    if cleanup > 0.:
        y += cleanup * ((.52-.48*support)*(fine-y) + (.36-.36*support)*(mid-y))
    diff = y-sky
    pos = np.maximum(0.,diff)
    gain = slope/(1.+contrast*2.35*pos)
    lower = 1.-.43*contrast
    weight = (.43+.57*support)
    mapped = floor + lower*diff + weight*(gain-lower)*pos
    mapped += support * (sharpen*1.35*(fine-structure) + contrast*.50*(structure-wide))
    np.clip(mapped, 0., 1.,out=mapped)
    del structure, wide, diff, weight, fine, gain, pos, y
    # Red/green carries most measured emission. Smooth noisier blue/green
    # separately to avoid rotating faint sky fluctuations into magenta.
    rg = diffuse[...,0] - diffuse[...,1]
    gb = diffuse[...,1] - diffuse[...,2]
    neutral = report.get('color_applied', False)
    if neutral:
        rg -= np.median(rg[::3,::3][sky_sample])
        gb -= np.median(gb[::3,::3][sky_sample])
    chroma = min(1., max(cleanup,report.get('denoise_chroma',0.)))
    guide = _broad(rg, 6.)
    rg_noise = max(.002, _mad(guide[::3,::3][sky_sample]))
    rg += (guide-rg)*chroma*(.85-.62*support)
    gb += (_broad(gb, 6.)-gb)*chroma*.80
    red_high = float(np.percentile(guide[::3,::3],99.5))
    color_gain = 1. + saturation*float(np.clip(.57/max(.03, red_high)-.77, .35, 3.35))
    report.update(sky_input_dn=round(255*sky,3), sky_target_dn=round(255*floor,3),
                  midtone_slope=round(slope,3), structure_sigma_dn=round(255*noise,3),
                  red_gain=round(color_gain,3), red_sky_noise_dn=round(255*rg_noise,3))
    out = np.empty_like(diffuse)
    for row in range(0, mapped.shape[0],128):
        win = slice(row,row+128)
        light = mapped[win]
        gate = support[win]
        red = rg[win]
        warm = gb[win]
        reliable = _smoothstep((guide[win]-.55*rg_noise)/max(4.*rg_noise,.025))
        # Smooth shoulders preserve the gradation of the brightest ridges.
        turn = 1./(1.+saturation*4.25*np.maximum(red,0.))
        red = red * (1. + reliable*(color_gain-1.)*turn)
        red *= 1. - cleanup*.46*(1.-reliable)*(1.-.65*gate)
        warm = warm * (1.-cleanup*.70*(1.-gate))
        warm -= halpha*reliable*.59*np.maximum(warm,0.)
        red += .022*warmth*(1.-gate)
        warm -= .015*warmth*(1.-gate)
        _filament_gamut(out[win], light, red, warm)
    return np.clip(out,0.,1.,out=out)


def _filament_star_contrast(stars, strength):
    """Lift only well separated stellar peaks. Leave zero and weak wings alone."""
    mix = float(_smoothstep(strength/.75))
    if mix <= 0.:
        return
    for start in range(0, stars.shape[0], 96):
        strip = stars[start:start+96]
        y = _luma(strip)
        # Recombination has its own soft highlight shoulder.
        lift = 1.+1.30*mix*_smoothstep((y-.06)/.32)
        tint = (.35+.65*_smoothstep((y-.13)/.3)) * mix
        for channel in range(3):
            part = strip[...,channel]
            part += .76*tint*(y-part)
            part *= lift


def _filament_gamut(out, light, red, warm):
    """Compress RGB excursions smoothly, with one shared factor per pixel."""
    g = _WEIGHTS[2]*warm - _WEIGHTS[0]*red
    increments = (g+red, g, g-warm)
    room = np.full_like(light, 1.e4)
    for channel in increments:
        bound = np.where(channel>0,(1.-light)/np.maximum(channel,1.e-9),
                         light/np.maximum(-channel,1.e-9))
        np.minimum(room, bound, out=room)
    shoulder = np.maximum(1.-.78*room,0.)
    factor = 1. - shoulder**2/np.maximum(.22*room+shoulder,1.e-8)
    for k,channel in enumerate(increments):
        out[...,k] = light + factor*channel
