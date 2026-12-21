"""Protezione del segnale debole nei filtri di luminanza e crominanza."""
import numpy as np

from cielo.algorithms.filters import _broad, _mad, _smoothstep


def _cloud_noise_masks(light, settings, ratio=None, unit=1.):
    """Estimate structure on the star-subtracted observation before smoothing.

    A broad excess and coherent narrow ridges can independently support a
    filament. Robust local band energy distinguishes texture from isolated
    noisy pixels. A noisy stack border reduces confidence in both estimates.
    """
    advanced = (settings or {}).get('advanced',{})
    faint = advanced.get('preserve_faint',0)/100.
    texture = advanced.get('preserve_texture',0)/100.
    scale = advanced.get('noise_scale',100)/100.
    sky = advanced.get('sky_denoise',0)/100.
    if scale == 1. and max(faint,texture,sky) <= 0.:
        return None
    size = float(np.clip(unit,.70,2.50))
    if scale < 1. and max(faint,texture,sky) <= 0.:
        return (size,scale,sky,None,None,None)
    mid = _broad(light,3.8*size)
    large = _broad(mid,9.*size)
    sample = large[::3,::3]
    floor,level = (float(v) for v in np.percentile(sample,(30,60)))
    quiet = sample <= level
    # Fixed floor only prevents division by zero for constant planes.
    sigma = max(1.e-8, _mad((mid[::3,::3]-sample)[quiet]))
    trend = max(sigma, _mad(sample[quiet]))
    del sample
    confidence = _smoothstep((large-floor-1.6*trend)/(4.5*trend))
    ridge = _smoothstep((mid-large-1.6*sigma)/(2.9*sigma))
    signal = np.maximum(confidence, ridge, out=confidence)
    del ridge, confidence
    faint_gate = None
    if faint:
        # Keep the faint branch away from luminous cores. Suppress response
        # on bare sky unless neighbouring scales support a real structure.
        faint_gate = signal*(1.-_smoothstep((large-floor-10.*trend)/(30.*trend)))
        faint_gate *= faint
        if ratio is not None:
            faint_gate /= ratio
    del large
    if scale <= 1. and not sky and not texture:
        return (size,scale,sky,None,faint_gate,None)
    # Reduce the influence of single bright excursions before integration.
    # This gate depends on contrast at 1-4 px, not on absolute brightness.
    detail = _broad(light,1.15*size)-mid
    del mid
    noise = max(1.e-8,_mad(detail[::3,::3][quiet]))
    np.abs(detail,out=detail)
    np.minimum(detail,6.*noise,out=detail)
    energy = _broad(detail,2.25*size)
    structure = _smoothstep((energy/noise-1.18)/1.85)
    del detail,energy
    sky_gate = None
    if scale > 1. or sky:
        sky_gate = np.maximum(signal,structure,out=signal)
        np.subtract(1.,sky_gate,out=sky_gate)
    texture_gate = None
    if texture:
        texture_gate = structure
        texture_gate *= texture
        if ratio is not None:
            texture_gate /= ratio
    return (size,scale,sky,sky_gate,faint_gate,texture_gate)


def _cloud_adjust_plane(raw, clean, amount, masks, chroma=False):
    """Return only selected scales from the discarded residual, before stretch.

    Fine uncorrelated grain is excluded from the faint branch. Additional
    smoothing of empty sky is attenuated wherever the input has support.
    """
    if masks is None or amount<=0.:
        return clean
    unit,scale,sky,sky_gate,faint,texture = masks
    # A smaller characteristic scale keeps coarser coefficients. A larger
    # scale extends cleaning to colour mottling and broad sky variations.
    radius = unit*(1.55 if chroma else 1.)
    if scale<1. or faint is not None or texture is not None:
        residual = raw-clean
        if scale<1.:
            clean += (1.-scale)*amount*_broad(residual,1.8*radius*scale)
        if faint is not None:
            # Weighted low-pass residual recovers real structure including
            # dark lanes, without injecting the native one-pixel noise.
            gain = amount*(.46 if chroma else .67)*min(scale,1.)
            clean += gain*faint*_broad(residual,1.50*radius)
        if texture is not None:
            gain = amount*(.22 if chroma else .58)*min(scale,1.)
            band = _broad(residual,.72*radius)
            band -= _broad(residual,2.6*radius)
            clean += gain*texture*band
            del band
        del residual
    if scale>1.:
        gain = amount*(scale-1.)*(.09+.49*sky_gate)
        clean += gain*(_broad(clean,3.*radius*scale)-clean)
    if sky:
        clean += .82*amount*sky*sky_gate*(_broad(clean,3.5*radius*scale)-clean)
    return clean
