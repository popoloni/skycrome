"""Luce di colori diversi nello stesso complesso nebulare. Solo immagini sviluppate."""
import numpy as np
from cielo.algorithms.filaments import _filament_gamut
from cielo.algorithms.filters import _broad, _mad, _smoothstep, _wave_blur
from cielo.arrays import _luma


def _mixed_tone(diffuse, contrast, boost, sharpen, saturation, halpha, warmth,
                report, reliability, cleanup):
    """Separate the extended colour field from small-scale luminance.

    A cyan reflection and red emission can have similar surface brightness.
    Their difference crosses zero within the cloud as well as in empty sky.
    Use the wider colour field there, without selecting a single hue by sign.
    """
    if max(contrast, boost, sharpen, saturation, halpha, warmth, cleanup) <= 0.:
        return diffuse
    scale = float(np.clip(max(diffuse.shape[:2])/1536., .55, 2.5))
    light = _luma(diffuse)
    mid = _broad(light, 5.*scale)
    sample = mid[::3, ::3]
    lo, sky, hi, upper = map(float, np.percentile(sample, (6,32,49,99.5)))
    quiet = (sample >= lo) & (sample <= hi)
    if not quiet.any():
        return diffuse
    wide = _broad(light, 19.*scale)
    noise = max(.002, _mad((sample-wide[::3, ::3])[quiet]))
    span = max(.025, upper-sky)
    # Preserve the measured brightness across the colour transition.
    support = _smoothstep((mid-sky+noise)/max(10.*noise, .057))
    if reliability is not None:
        support *= .45 + .55*reliability
    floor = sky*(1.-.81*contrast*float(_smoothstep(sky/.105)))
    slope = 1.+boost*float(np.clip(.23/span-.26, .12, 1.24))
    fine = _wave_blur(light,1)
    structure = _broad(light, 2.6*scale)
    light += cleanup*((.54-.37*support)*(fine-light) + (.39-.32*support)*(mid-light))
    light -= sky
    bright = np.maximum(0., light)
    gain = slope/(1.+contrast*2.95*bright)
    lower = 1.-.43*contrast
    light *= lower
    light += floor + (.26+.74*support)*(gain-lower)*bright
    # Fine texture is driven by the restored luminance. A wider band
    # strengthens cloud boundaries without sharpening individual sky pixels.
    light += support*(sharpen*.91*(fine-structure)+contrast*.50*(structure-wide))
    light += contrast*.46*(.35+.65*support)*(mid-_broad(mid,34.*scale))
    np.clip(light,0.,1.,out=light)
    del fine, structure, bright, wide, gain
    rg = diffuse[...,0] - diffuse[...,1]
    gb = diffuse[...,1] - diffuse[...,2]
    if report.get('color_applied'):
        rg -= np.median(rg[::3,::3][quiet])
        gb -= np.median(gb[::3,::3][quiet])
    chroma = min(1.,max(cleanup,report.get('denoise_chroma',0.)))
    guide = _broad(rg, 6.*scale)
    rg_noise = max(.002, _mad(guide[::3,::3][quiet]))
    rg += (guide-rg)*chroma*(.90-.45*support)
    gb += (_broad(gb, 8.*scale)-gb)*chroma*.87
    surround = _broad(guide, 35.*scale)
    red_high = float(np.percentile(guide[::3,::3],99.5))
    color_gain = 1.+saturation*float(np.clip(.29/max(.03,red_high)-.42,.35,2.1))
    report.update(sky_input_dn=round(255*sky,3), sky_target_dn=round(255*floor,3),
                  midtone_slope=round(slope,3), structure_sigma_dn=round(255*noise,3),
                  red_gain=round(color_gain,3), red_sky_noise_dn=round(255*rg_noise,3))
    # Narrow dust lanes are darker than adjacent gas. Test the surrounding
    # cloud rather than the lane itself. The red image retains their edge
    # when the green luminance is already close to the sky level.
    red_mid = _broad(diffuse[...,0], 15.*scale)
    edge = _broad(diffuse[...,0], 1.8*scale)-red_mid
    gas = _broad(guide, 15.*scale)
    gas = _smoothstep((gas-max(.018,2.*rg_noise))/max(.05,5.*rg_noise))
    gas *= _smoothstep((red_mid-sky)/max(.067,10*noise))
    if reliability is not None:
        gas *= reliability
    del red_mid
    out = np.empty_like(diffuse)
    for row in range(0,len(light),96):
        win = slice(row,row+96)
        gate = support[win]
        # Interpolate between local and broad colour in bright, cool regions.
        # The neighbour term vanishes in a field without surrounding emission.
        field = surround[win]
        red = rg[win]
        warm = gb[win]
        glow = _smoothstep((mid[win]-sky)/max(.07,.65*span))
        cooler = glow*_smoothstep((field-guide[win]+.035)/.072)
        coherent = _smoothstep((field+rg_noise)/max(5.*rg_noise,.035))
        red = red + chroma*(.070+.70*cooler*coherent)*(field-red)
        signal = _smoothstep((guide[win]+2.*rg_noise)/max(7.*rg_noise,.052))
        confidence = .35+.65*np.maximum(signal,gate)
        red *= 1.+confidence*(color_gain-1.)/(1.+saturation*9.*np.abs(red))
        red *= 1.-.42*cleanup*(1.-gate)*(1.-signal)
        red += .053*warmth*(1.-.25*gate)
        red += .65*contrast*signal*(guide[win]-field)
        red += saturation*.063*cooler*coherent
        light[win] -= contrast*(.013*gate + .008*signal)
        # Raise faint emission progressively when there is also local
        # luminance support. No change to a grey sky or an isolated hot pixel.
        light[win] += boost*.017*signal*_smoothstep((mid[win]-sky)/.04)
        local = edge[win]
        shadow = _smoothstep((light[win]-.40*floor)/max(.09,.95*floor))
        detail = sharpen*gas[win]*shadow*local/(1.+6.*np.abs(local))
        red += 1.45*detail - .29*saturation*gas[win]*np.maximum(0., guide[win])
        light[win] += .65*detail
        light[win] += contrast*.85*np.maximum(0., .84*floor-light[win])
        np.clip(light[win],0.,1.,out=light[win])
        warm *= 1.-cleanup*.69*(1.-gate)
        warm -= halpha*.67*signal*np.maximum(warm,0.)
        warm -= saturation*cooler*(1.24*warm+.024)
        warm -= .008*warmth*(1.-gate)
        _filament_gamut(out[win],light[win],red,warm)
    return np.clip(out,0.,1.,out=out)
