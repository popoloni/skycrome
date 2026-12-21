"""Stima prudente della codifica e della copertura del campo, senza modificare i dati."""

import numpy as np
from cielo.algorithms.filters import _gauss
from cielo.algorithms.stars import _box_count


def _kind_transfer(rgb, info):
    fmt = str(info.get('source_format') or info.get('format', '')).upper()
    depth = abs(int(info.get('bits', 8)))
    if fmt == 'TIFF' and info.get('tiff_auto_selected') is False:
        return bool(info.get('linear')), 'Modalità TIFF scelta manualmente'
    if fmt in ('JPEG', 'JPG', 'HEIF', 'HEIC', 'WEBP'):
        return False, 'Formato fotografico già sviluppato'
    if 'linear_hint' in info:
        if info['linear_hint'] is None:
            return None, 'Indicazioni discordanti sulla curva dei toni'
        return bool(info['linear_hint']), 'Curva dei toni indicata nel file'
    if fmt == 'FITS':
        if info.get('bayer'):
            return True, 'FITS con matrice Bayer'
        return True, 'FITS trattato come lineare per convenzione'
    if depth <= 8:
        return False, 'Immagine a 8 bit trattata come sviluppata'
    profile = str(info.get('input_profile', '')).lower()
    if 'srgb' in profile or 'display p3' in profile:
        return False, 'Profilo colore sRGB o Display P3'
    # Sample both axes independently to bound cost even for a very long panorama.
    h, w = rgb.shape[:2]
    sample = rgb[::max(1, (h+255)//256), ::max(1, (w+255)//256)]
    if not sample.size or not np.isfinite(sample).all():
        return None, 'Campioni insufficienti'
    median, upper, peak = np.percentile(sample, [50, 95, 99.99])
    if median <= 0 or peak - median <= 1.e-6:
        return None, 'Fondo nullo o segnale insufficiente'
    if (fmt == 'TIFF' and str(info.get('camera_make', '')).strip().upper() == 'VAONIS'
            and median < .04 and profile in ('nessuno', '')):
        return True, 'TIFF Vaonis senza ICC e fondo debole'
    if median < .012 and upper < .035 and peak > max(.012, 8*median):
        return True, 'Fondo molto debole e picchi luminosi a elevata profondità'
    if median > .07 and upper > .18:
        return False, 'Fondo e mezzitoni già luminosi'
    return None, 'Curva dei toni non determinabile con sicurezza'


def _kind_coverage(rgb, info, plate):
    if 'mosaic_hint' in info:
        if info['mosaic_hint'] is None:
            return None, 'Indicazioni discordanti sulla copertura'
        return bool(info['mosaic_hint']), 'Copertura dichiarata nei metadati'
    if info.get('bayer'):
        return False, 'Matrice Bayer del sensore, probabile campo singolo'
    vespera = (info.get('vespera_hint') or
               str(info.get('camera_model', '')).strip().lower().startswith('vespera'))
    if vespera and plate and plate.get('status') == 'solved':
        # The angular area survives rotation and resampling. Use the
        # dimensions paired with the measured scale, never original_size at a
        # different resolution. Allow ample margin over a native Vespera view.
        try:
            w, h = plate.get('working_size', rgb.shape[1::-1])
            scale = float(plate['arcsec_per_pixel'])
            span = np.asarray([w, h], dtype=float) * (scale/3600.)
            if (np.isfinite(span).all() and np.min(span) > 0 and
                    (np.prod(span) > 5.3 or np.max(span) > 3.4)):
                return True, 'Campo risolto di {:.1f}° × {:.1f}° oltre la copertura tipica di Vespera'.format(*span)
        except (KeyError, ValueError, TypeError, OverflowError):
            pass
    return None, 'Nessuna indicazione affidabile sul numero di pannelli'


def classify_frame(rgb, info, plate=None):
    """Return two independent, nullable estimates. Never change pixels or the chosen mode."""
    linear, linear_reason = _kind_transfer(rgb, info)
    mosaic, mosaic_reason = _kind_coverage(rgb, info, plate)
    return dict(linear=linear, linear_reason=linear_reason, mosaic=mosaic,
                mosaic_reason=mosaic_reason)


def _mixed_evidence(grid, y, quiet, sky, upper):
    """Look for coherent cool light embedded in a wider red complex.

    Operate on tile medians in display units. A hot pixel, a bright blue
    core on its own or a blue star far from the red gas should not suffice.
    """
    cyan = (0.5*(grid[...,1]+grid[...,2])-grid[...,0])*255.
    cyan -= np.median(cyan[quiet])
    noise = max(.75, 1.4826*float(np.median(np.abs(cyan[quiet]))))
    cool = _gauss(np.minimum(cyan, 17.), 1.)
    red = _gauss(np.clip(-cyan-noise, 0., 40.), 4.)
    bright = np.clip((_gauss(y, 1.)-sky)/max(10., .33*(upper-sky)), 0., 1.)
    score = (cool-.45*noise)*bright*np.clip(red/6., 0., 1.)
    best = float(score.max())
    i,j = np.unravel_index(score.argmax(), score.shape)
    dy,dx = np.ogrid[:score.shape[0], :score.shape[1]]
    apart = (dy-i)**2 + (dx-j)**2 > 16
    second = float(score[apart].max()) if apart.any() else 0.
    return dict(mixed_emission=bool(best >= 6. and second >= 3. and
                                     np.count_nonzero(score > 3.) >= 5),
                cool_peak_dn=round(best,2), cool_extended_dn=round(second,2))


def _emission_measurements(rgb):
    """Robust colour/brightness from cell medians. A single star cannot select a preset."""
    h, w = rgb.shape[:2]
    if min(h,w) < 120 or max(h,w) > 4096:
        return None
    step = max(6, round(max(w,h)/105))
    nr, nc = h//step, w//step
    if nr*nc < 250:
        return None
    # Limit temporary storage on mobile. Trim the same amount at each edge.
    y0, x0 = (h-nr*step)//2, (w-nc*step)//2
    grid = np.empty((nr,nc,3), np.float32)
    for row in range(nr):
        strip = rgb[y0+row*step:y0+(row+1)*step, x0:x0+nc*step]
        grid[row] = np.median(strip.reshape(step,nc,step,3),axis=(0,2))
    if not np.isfinite(grid).all():
        return None
    y = (grid[...,0]*.2126 + grid[...,1]*.7152 + grid[...,2]*.0722)*255
    sky, mid, upper = map(float,np.percentile(y,(32,45,99.5)))
    if not 2. < sky < 135. or upper-sky < 7.:
        return None
    red = (grid[...,0]-grid[...,1])*255
    quiet = y <= mid
    red -= np.median(red[quiet])
    noise = max(.75,1.4826*float(np.median(np.abs(red[quiet]))))
    peak = float(np.percentile(red,99.5))
    # Coherence at the scale of several cells rejects isolated cool stars
    # and single defects, including broad stellar cores in otherwise grey fields.
    good = (red > max(6.,3.*noise)) & (y > sky + 2.5)
    connected = (good[1:,1:] & good[:-1,1:] & good[1:,:-1] & good[:-1,:-1])
    fraction = float(good.mean())
    if (peak < max(14.,5.*noise) or fraction < .018 or
            int(connected.sum()) < max(3,.003*good.size)):
        return None
    # Require a central saturated area to span at least a few pixels.
    # An 11x11 running count is bounded even when a core clips to white.
    lum = .2126*rgb[...,0]+.7152*rgb[...,1]+.0722*rgb[...,2]
    count = _box_count(lum>.90, 5)
    cy,cx = divmod(int(count.argmax()), w)
    patch = lum[max(0,cy-24):cy+25,max(0,cx-24):cx+25]
    radius = float(np.sqrt(np.sum(patch>.90)/np.pi))
    density = float(np.mean(lum>.60))
    return dict(sky_dn=round(sky,2), span_dn=round(upper-sky,2),
                red_dn=round(peak,2), red_noise_dn=round(noise,2),
                red_fraction=round(fraction,4), bright_fraction=round(density,5),
                core_radius_px=round(radius,2), wide_core=bool(count[cy,cx]>=90 and radius>=6.),
                **_mixed_evidence(grid, y, quiet, sky, upper))
