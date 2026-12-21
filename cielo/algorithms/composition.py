"""Ricomposizione sul raster sviluppato. I livelli condividono la stessa griglia."""
import numpy as np

from cielo.algorithms.advanced import active_advanced
from cielo.algorithms.diffuse_edit import edit_diffuse, color_tune
from cielo.algorithms.stellar_edit import edit_stars
from cielo.algorithms.finish import finish_layers, finish_settings, finish_lut


_STAGE_KEYS = ('star_threshold','grid_scale','gradient_protect','preserve_faint',
               'preserve_texture','noise_scale','sky_denoise','psf_scale','ring_guard',
               'deconv_threshold','regularization','fine_detail','medium_detail','large_detail')


def layer_settings(options):
    """Normalise only changed controls. Reject invalid curves before emitting a master."""
    changed = {}
    knobs = active_advanced(options.get('advanced'))
    if knobs:
        changed['advanced'] = knobs
    for key in ('diffuse_finish','stars_finish'):
        curve = finish_settings(options.get(key))
        if curve != finish_settings():
            changed[key] = curve
    return changed


def _needs_composition(settings):
    return bool('diffuse_finish' in settings or 'stars_finish' in settings
                or set(settings.get('advanced',{})).difference(_STAGE_KEYS))


def _layer_tones(values, settings, preview):
    if not settings:
        return
    if not preview:
        finish_layers(values,values,settings)
        return
    # Match the 8-bit working previews with a small lookup table.
    table = finish_lut(settings, size=256)
    for k in range(3):
        data = values[...,k]
        data[:] = table[np.rint(np.clip(data,0.,1.)*255.).astype('uint8'),k]


def _layer_edits(base, stars, sources, knobs, report):
    base = edit_diffuse(base, knobs, report)
    stars = edit_stars(stars, sources, knobs, report)
    if knobs.get('star_temperature') or knobs.get('star_tint'):
        stars = color_tune(stars, dict(temperature=knobs.get('star_temperature',0),
                                       tint=knobs.get('star_tint',0)))
    return base, stars


def _mix_display(base, stars, knobs):
    """Accumulate the composite into the disposable stellar buffer, in strips."""
    a = knobs.get('diffuse_opacity',100)/100.
    b = knobs.get('stars_opacity',100)/100.
    screen = knobs.get('blend','add') == 'screen'
    protect = knobs.get('protect_lights',0)/100.
    for row in range(0,len(base),64):
        diffuse = base[row:row+64]
        add = stars[row:row+64]
        diffuse *= a
        add *= b
        if screen:
            add *= 1.-diffuse
        if protect:
            # Soft knee over the last part of the room above the diffuse field.
            # This can compress over-range stellar additions before final clipping.
            room = 1.-diffuse
            knee = room*.65
            extra = np.maximum(0.,add-knee)
            span = np.maximum(room-knee,1.e-7)
            soft = np.minimum(add,knee) + span*(extra/(span+extra))
            add[:] = (1.-protect)*np.minimum(add,room) + protect*soft
        np.minimum(diffuse+add,1.,out=add)
    return stars,base


def _mix_working(base,stars,sources,settings,report,preview=False):
    knobs = settings.get('advanced',{})
    base, stars = _layer_edits(base, stars, sources, knobs, report)
    _layer_tones(base,settings.get('diffuse_finish'),preview)
    _layer_tones(stars,settings.get('stars_finish'),preview)
    return _mix_display(base,stars,knobs)


def compose_layers(diffuse, stars, sources=(), options=None):
    """Compose two co-registered display RGB layers without modifying the inputs.

    Return float RGB (total, diffuse, effective stellar contribution).
    Use the original frame and render_arrays for pre-stretch adjustments.
    """
    options = {} if options is None else options
    settings = layer_settings(options)
    finish = finish_settings(options.get('finish'))
    base,points = (np.array(a,dtype='f',copy=True) for a in (diffuse,stars))
    if (base.ndim!=3 or base.shape[2]!=3 or base.shape!=points.shape or min(base.shape[:2])<4
            or not np.isfinite(base).all() or not np.isfinite(points).all()):
        raise ValueError('Servono due livelli RGB finiti delle stesse dimensioni.')
    if any(v.min()<0 or v.max()>1 for v in (base,points)):
        raise ValueError('I due livelli di visualizzazione devono essere fra 0 e 1.')
    total,base = _mix_working(base,points,sources,settings,{})
    finish_layers(total,base,finish)
    return total,base,total-base


def _apply_layer_settings(total, base, sources, settings, report, progress):
    if not _needs_composition(settings):
        observe = getattr(progress,"before_raw_layers",None)
        if callable(observe):
            observe(total,base)
        return total,base
    progress('Regolazione separata e fusione di stelle e diffuso…')
    # Reuse the composite buffer. A signed residual is not a displayed star.
    np.clip(total,0.,1.,out=total)
    np.clip(base,0.,total,out=base)
    np.subtract(total,base,out=total)
    observe = getattr(progress,'before_layers',None)
    if callable(observe):
        observe(base,total)
    report.update(settings)
    return _mix_working(base,total,sources,settings,report)
