"""Regole dei controlli condivise fra interfacce. Nessun widget o stato di sessione."""


_IOS_NUMBERS = {
    'star_reduction': 'Riduzione stelle (%)',
    'saturation': 'Saturazione colore (%)',
    'galaxy_tint': 'Tinta malva della galassia (%)',
    'artificial_spikes': 'Spike artificiali (%)',
    'halpha_color': 'Rosso Hα cremisi (%)',
    'sky_warmth': 'Fondo cielo caldo (%)',
    'shape_correction': 'Arrotonda stelle isolate (%)',
    'mosaic_strength': 'Gradiente del mosaico (%)',
    'sky_transition': 'Transizione cielo (%)',
    'sky_cleanup': 'Pulizia del fondo (%)',
    'denoise_luma': 'Rumore luminanza (%)',
    'denoise_chroma': 'Rumore cromatico (%)',
    'deconv_detail': 'Deconvoluzione diffuso (%)',
    'deconv_stars': 'Deconvoluzione stelle (%)',
    'sharpen': 'Nitidezza dettagli (%)',
    'contrast': 'Contrasto locale (%)',
    'boost_signal': 'Evidenzia segnale diffuso (%)',
    'stretch': 'Intensità stretch (%)',
}


_IOS_SWITCHES = {
    'gradient': 'Correggi il gradiente',
    'dense_stars': 'Seconda separazione (campi affollati)',
    'neutralize': 'Neutralizza il fondo cielo',
    'stellar_balance': 'Bilancia i colori sulle stelle',
    'deconvolution': 'Deconvoluzione adattiva',
}


_IOS_MODULES = {
    'Fondo mosaico': ('mosaic_strength', 'sky_transition'),
    'Rumore': ('denoise_luma', 'denoise_chroma', 'sky_cleanup'),
    'Stelle': ('star_reduction', 'shape_correction', 'artificial_spikes'),
    'Deconvoluzione': ('deconv_detail', 'deconv_stars'),
    'Dettaglio': ('sharpen', 'boost_signal'),
    'Colore': ('saturation', 'galaxy_tint', 'halpha_color', 'sky_warmth'),
}


def control_fields(options, linear, module=None):
    """Describe the active controls in presentation order, without touching the model.

    Numerical values are percentages in the form and fractions in the engine.
    Each call builds a new list so drafts can be edited without changing a profile.
    """
    fields = []
    active = _IOS_MODULES.get(module, tuple(_IOS_NUMBERS))
    for key, title in _IOS_NUMBERS.items():
        if options.get('linear_mosaic') and key == 'shape_correction':
            continue
        if key in ('mosaic_strength','sky_cleanup','sky_transition') and key not in options:
            continue
        if key in ('galaxy_tint', 'artificial_spikes') and not options.get('continuum'):
            if key != 'artificial_spikes' or not options.get('mixed_emission'):
                continue
        if (key == 'stretch' and not linear) or (key == 'boost_signal' and linear):
            continue
        if key in active or key == 'stretch':
            value = '{:g}'.format(round(100 * options[key], 3))
            fields.append(dict(type='number', key=key, title=title, value=value))
    if module is None or module == 'Stelle':
        for key, title in _IOS_SWITCHES.items():
            if options.get('linear_mosaic') and key == 'stellar_balance':
                continue
            if module == 'Stelle' and key != 'dense_stars':
                continue
            if key == 'dense_stars' and linear:
                continue
            if key == 'deconvolution' and not linear:
                title = 'Deconvoluzione su foto sviluppata'
            fields.append(dict(type='switch', key=key, title=title, value=options[key]))

    return fields


def single_module_options(options, linear, module):
    """Create an independent working copy with only the requested module active."""
    options = options.copy()
    active = _IOS_MODULES[module]
    for key in _IOS_NUMBERS:
        if key in options and key not in active and key != 'stretch':
            options[key] = 0.0
    options.update(dict.fromkeys(_IOS_SWITCHES, False))
    options.pop('field_auto',None)
    options.pop('field_ready',None)
    if module == 'Deconvoluzione':
        options['deconvolution'] = True
    if module == 'Fondo mosaico':
        options.update(gradient=True, neutralize=True, dense_stars=not linear)
    if module == 'Stelle' and not options.get('linear_mosaic'):
        options['shape_correction'] = .30
    if module == 'Colore' and not any(options.get(key) for key in active):
        # Start gently on neutral profiles, without imposing a crimson sky.
        options['saturation'] = .20
    return options


def apply_controls(options, fields, result):
    """Validate a draft atomically. Accept decimal commas as well as points."""
    changed = options.copy()
    for field in fields:
        key = field['key']
        if key in _IOS_NUMBERS:
            value = float(str(result[key]).replace(',', '.')) / 100.0
            if not 0.0 <= value <= 1.0:
                raise ValueError()
            changed[key] = value
        else:
            changed[key] = bool(result[key])
    return changed
