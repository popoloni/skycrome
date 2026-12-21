"""Profili di sviluppo, limiti delle opzioni e adattamento al campo risolto."""

import numpy as np


def _option(options, key, default):
    v = float(options.get(key, default))
    if not np.isfinite(v) or not 0 <= v <= 1:
        raise ValueError('Parametro fuori intervallo: ' + key)
    return v


def _at_style(target):
    return {'M31':'galassia','M45':'riflessione','IC2177':'emissione'}.get(target,'mosaico')


def _at_options(target):
    style=_at_style(target)
    if style=='mosaico':return {}
    settings=dict(denoise_luma=.94,denoise_chroma=1.,sky_transition=.98,
                  contrast=.55,sharpen=.38,stretch=.80,saturation=.85,halpha_color=0.,
                  star_reduction=.80,deconv_detail=.81,deconv_stars=.65)
    if style=='riflessione':
        settings.update(star_reduction=.56,stretch=.78,contrast=.34,saturation=.73,
                        sharpen=.22,deconv_detail=.55)
    if style=='emissione':
        settings.update(star_reduction=.90,stretch=.80,contrast=.48,saturation=.87,
                        halpha_color=.92,sharpen=.36)
    return settings


def _profiles_for(info):
    modes={}
    if info.get('linear') and info.get('format')=='TIFF' and info.get('bits')==16:
        modes['Mosaico lineare / cielo urbano']=dict(
            linear_mosaic=True,mosaic=True,mosaic_strength=1.,gradient=True,sky_transition=.85,
            neutralize=True,star_reduction=.72,denoise_luma=.90,denoise_chroma=.97,
            contrast=.43,sharpen=.52,stretch=.57,saturation=.79,halpha_color=.53,
            sky_warmth=0.,shape_correction=0.,stellar_balance=False,deconvolution=True,
            deconv_detail=.88,deconv_stars=.68,
            dense_stars=False,boost_signal=0.,continuum=False)
        auto=dict(next(iter(modes.values())),field_auto=True)
        if 'field_target' in info:
            auto.update(_at_options(info['field_target']))
            auto['field_ready']=True
        title='Campo automatico'
        if info.get('field_target'):title+=' · '+info['field_target']
        modes={title:auto,**modes}
    modes.update(standard_profiles(bool(info.get('linear'))))
    evidence = info.get('analysis', {}).get('emission')
    if evidence and not info.get('linear') and not info.get('mosaic_estimate'):
        # Keep every named legacy preset immutable. The new suggestion can
        # also be selected by hand when the profile of the field is uncertain.
        modes['Emissione adattiva'] = _measured_emission(modes['Nebulosa intensa'], evidence)
    return modes


def standard_profiles(linear):
    def profile(star, luma, chroma, sharpen, contrast, stretch, sky, balance, dense=False, boost=0,
                saturation=0.0, halpha=0.0, warmth=0.0):
        return dict(star_reduction=star, shape_correction=0.0, denoise_luma=luma,
                    denoise_chroma=chroma, sharpen=sharpen, contrast=contrast,
                    stretch=stretch, gradient=sky, neutralize=sky, stellar_balance=balance,
                    deconvolution=linear, deconv_detail=.58, deconv_stars=.45,
                    dense_stars=dense and not linear,
                    boost_signal=boost if not linear else 0,
                    saturation=saturation, halpha_color=halpha, sky_warmth=warmth)

    profiles = {
        'Nebulosa intensa': profile(.95, .82, .96, .55, .70, .48, True, False, True,
                                    .53, .82, .64, .0),
        'Galassia / equilibrato': profile(.75, .68, .88, .54, .65, .47, True, True, True,
                                          .53, .49, .0, .0),
        'Delicato': profile(.25, .42, .55, .08, .23, .42, True, False, False, .13, .12),
        'Nebulosa estesa / filtro dual-band': profile(.61, .68, .84, .34, .58, .48,
                                                      False, False, True, .45, .46, .20),
        'Pleiadi / nebulosa a riflessione': profile(.45, .58, .76, .22, .45, .40,
                                                     False, False, True, .35, .29),
    }
    for options in profiles.values():
        options.update(continuum=False, galaxy_tint=0., artificial_spikes=0.)
    if not linear:
        # Developed colour images only. Keep the FITS stretch independent.
        pano = profile(.36,.52,.85,.52,.43,.48,True,False,True,.71,.79,.53)
        pano.update(mosaic=True, mosaic_strength=.90)
        profiles['Mosaico / cielo urbano'] = pano
        profiles['Nebulosa intensa'].update(emission=True, star_reduction=.93,
            denoise_luma=.76, denoise_chroma=.96, sharpen=.47, contrast=.67,
            boost_signal=.56, saturation=.86, halpha_color=.92, sky_cleanup=.85)
        profiles['Nebulosa estesa / filtro dual-band'].update(emission=True,
            star_reduction=.80, denoise_luma=.71, denoise_chroma=.90, sharpen=.34,
            contrast=.57, boost_signal=.46, saturation=.64, halpha_color=.65)
        profiles['Galassia / equilibrato'].update(continuum=True, star_reduction=.85,
            denoise_luma=.87, denoise_chroma=.99, sharpen=.48, contrast=.73, boost_signal=.60,
            saturation=.51, galaxy_tint=.65)
        profiles['Delicato'].update(continuum=True, star_reduction=.43, dense_stars=True,
            denoise_luma=.78, denoise_chroma=.93, sharpen=.18, contrast=.42, boost_signal=.26,
            saturation=.18, stellar_balance=True)
    else:
        for options in profiles.values():
            # Relative linear amplitudes are still very faint before stretch.
            # Limit automatic attenuation and colour gain on this path only.
            options['star_reduction'] = round(options['star_reduction'] * .63, 2)
            options['saturation'] = round(options['saturation'] * .78, 2)
    for key in ('Nebulosa intensa', 'Galassia / equilibrato', 'Nebulosa estesa / filtro dual-band'):
        profiles[key]['shape_correction'] = .32
    if not linear:
        profiles['Galassia / equilibrato'].update(deconvolution=True,deconv_detail=.77,deconv_stars=.65)
        profiles['Nebulosa intensa'].update(deconvolution=True,deconv_detail=.84,deconv_stars=.61)
    return profiles


def _ios_profile_options(linear):
    """Compatibility entry point for scripts from 2.2."""
    return standard_profiles(linear)


def _measured_emission(base, data):
    """All sliders remain percentages. Derive their initial values from the input."""
    def bounded(value, low, high):
        return round(float(np.clip(value, low, high)), 2)
    span, sky = data['span_dn'], data['sky_dn']
    red, noise = data['red_dn'], data['red_noise_dn']
    coverage = data['bright_fraction']
    options = dict(base, adaptive_emission=True,
                star_reduction=bounded(.75+3.3*coverage,.75,.86),
                saturation=bounded(.74-.003*red,.32,.68),
                contrast=bounded(.44+(sky-40)*.003,.24,.55),
                boost_signal=bounded(.50-.0026*span,.15,.49),
                denoise_luma=bounded(.84+.024*noise,.84,.96),
                denoise_chroma=bounded(.93+.02*noise,.93,1.),
                deconv_detail=bounded(.85-.025*noise,.44,.81),
                shape_correction=.28, deconv_stars=.38, sky_warmth=.24,
                sky_cleanup=.80, halpha_color=.25, sharpen=.48)
    if data.get('mixed_emission'):
        options.update(mixed_emission=True, sky_warmth=.43,
                       saturation=bounded(.67-.003*red, .35, .63),
                       sky_cleanup=.84, halpha_color=.38)
    return options
