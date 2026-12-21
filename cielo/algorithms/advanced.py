"""Contratto delle regolazioni facoltative. Interi nelle unità dell'editor."""
import numpy as np


# Order is also the portable recipe order. Each triple is min, max, neutral.
ADVANCED_RANGES = {
    'diffuse_opacity': (0,100,100), 'stars_opacity': (0,100,100),
    'protect_lights': (0,100,0),
    'star_size': (50,150,100), 'star_light': (0,200,100), 'star_color': (0,200,100),
    'halo_reduction': (0,100,0), 'protect_stars': (0,100,0),
    'star_temperature': (-100,100,0), 'star_tint': (-100,100,0),
    'spike_strength': (0,100,0), 'spike_length': (20,200,100),
    'spike_angle': (0,89,0), 'spike_threshold': (20,100,80),
    'sky_target': (0,70,0), 'sky_softness': (0,100,0), 'faint_lift': (0,100,0),
    'highlights': (0,100,0), 'local_small': (-100,100,0),
    'local_medium': (-100,100,0), 'local_large': (-100,100,0),
    'color_gain': (0,200,100), 'temperature': (-100,100,0), 'tint': (-100,100,0),
    'vibrance': (-100,100,0), 'suppress_green': (0,100,0),
    'sat_red': (-100,100,0), 'sat_yellow': (-100,100,0), 'sat_green': (-100,100,0),
    'sat_cyan': (-100,100,0), 'sat_blue': (-100,100,0), 'sat_magenta': (-100,100,0),
    'red_hue': (-30,30,0), 'cyan_hue': (-30,30,0),
    'star_threshold': (60,150,100), 'grid_scale': (50,200,100),
    'gradient_protect': (0,100,0), 'preserve_faint': (0,100,0),
    'preserve_texture': (0,100,0), 'noise_scale': (50,200,100), 'sky_denoise': (0,100,0),
    'psf_scale': (60,160,100), 'ring_guard': (0,100,0), 'deconv_threshold': (0,100,0),
    'regularization': (40,200,100), 'fine_detail': (-100,100,0),
    'medium_detail': (-100,100,0), 'large_detail': (-100,100,0),
}


def advanced_settings(data=None):
    """Fill omitted keys, reject unknown controls and validate before any output."""
    if data is None:
        data = {}
    if not isinstance(data, dict) or set(data).difference(ADVANCED_RANGES, ('blend',)):
        raise ValueError('Regolazioni avanzate non riconosciute.')
    blend = data.get('blend','add')
    if not isinstance(blend,str) or blend not in ('add','screen'):
        raise ValueError('Fusione non valida.')
    result = {'blend':blend}
    for key,(lo,hi,default) in ADVANCED_RANGES.items():
        val = data.get(key,default)
        if isinstance(val,bool) or not isinstance(val,(int,np.integer)) or not lo<=val<=hi:
            raise ValueError('Valore intero fuori intervallo per '+key)
        result[key] = int(val)
    return result


def active_advanced(data):
    neutral = advanced_settings()
    return {k:v for k,v in advanced_settings(data).items() if v != neutral[k]}
