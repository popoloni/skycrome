"""Dosaggio relativo rispetto al profilo scelto o alle regolazioni manuali."""

from cielo.profiles import _option, _profiles_for


def noise_options(options):
    """Resolve the dedicated noise controls once, on a fresh working copy.

    Pass the selected profile *after* applying any field-dependent TIFF
    defaults. Keep the unscaled options for the editor and session file.
    Removing the multiplier from the resolved copy makes this step idempotent.
    A zero value bypasses the dedicated denoiser and sky cleanup. Stellar
    separation, sky estimation, deconvolution and rendering stay independent.
    """
    try:
        amount = _option(options, 'noise_amount', 1.)
    except (ValueError, TypeError, OverflowError):
        raise ValueError('noise_amount deve essere un numero tra 0 e 1.') from None
    work = dict(options)
    work.pop('noise_amount', None)
    if options.get('linear_mosaic'):
        # A caller may also supply a sparse dictionary for a plain mosaic.
        defaults = options
        if 'denoise_luma' not in options or 'denoise_chroma' not in options:
            profiles = _profiles_for(dict(linear=True, format='TIFF', bits=16))
            defaults = profiles['Mosaico lineare / cielo urbano']
        luma, chroma = defaults['denoise_luma'], defaults['denoise_chroma']
    else:
        # Legacy denoise is a fallback for either missing channel.
        luma = chroma = _option(options, 'denoise', .65)
    work['denoise_luma'] = amount * _option(options, 'denoise_luma', luma)
    work['denoise_chroma'] = amount * _option(options, 'denoise_chroma', chroma)
    if 'sky_cleanup' in options:
        work['sky_cleanup'] = amount * _option(options, 'sky_cleanup', 0.)
    return work
