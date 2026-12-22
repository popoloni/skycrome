"""Elaborazione in memoria. I prodotti intermedi passano solo attraverso callback."""

import numpy as np

from cielo.algorithms.astrometry import _at_try
from cielo.algorithms.background import _mosaic_sky_tuned, _sky_model_tuned
from cielo.algorithms.composition import _apply_layer_settings, layer_settings
from cielo.algorithms.bright import _refine_bright_stars, _split_bright_halos
from cielo.algorithms.filaments import _filament_star_contrast, _filament_tone
from cielo.algorithms.finish import finish_layers, finish_settings
from cielo.algorithms.noise_control import noise_options
from cielo.algorithms.deconvolution import _adaptive_setup, _inverse_rgb, _inverse_stars
from cielo.algorithms.denoise import _broadband_gains, _denoise, _developed_denoise
from cielo.algorithms.filters import (
    _border_noise_weight, _broad, _noise_ratio_map, _smoothstep, _wave_blur,
)
from cielo.algorithms.galaxies import (
    _compose_continuum, _continuum_denoise, _continuum_tone, _decorative_spikes,
)
from cielo.algorithms.gradient import _lin_grid, _lin_map
from cielo.algorithms.linear import _lin_render
from cielo.algorithms.linear_stars import _lin_points_tuned, _lin_stars
from cielo.algorithms.nebulae import (
    _emission_tone, _mosaic_tone, _quiet_emission_sky, _return_red_wings,
)
from cielo.algorithms.mixed import _mixed_tone
from cielo.algorithms.ridges import _ridge_observation, _restore_ridges
from cielo.algorithms.stellar_color import _mixed_star_color
from cielo.algorithms.stellar_recovery import _recover_stellar_peaks
from cielo.algorithms.shapes import correct_star_shapes
from cielo.algorithms.stars import (
    _compact_photographic_stars, _restore_extended_flux, _untouched, reduce_stars,
    separate_tuned,
)
from cielo.algorithms.tone import (
    _broadband_residual, _display_parameters, _display_tone, _linear_partition,
    _local_contrast, _render_linear_layers, _sharpen_structures,
)
from cielo.arrays import _luma
from cielo.profiles import (
    _at_options, _at_style, _option, _profiles_for, standard_profiles,
)
from cielo.version import VERSION


def _finish_display(total, base, settings, report, progress):
    """Transform the two display images together. The FITS master has left the pipeline."""
    if settings == finish_settings():
        return
    observe = getattr(progress, 'before_finish', None)
    if callable(observe):
        observe(total)
    progress('Livelli, contrasto globale e curve RGB…')
    finish_layers(total, base, settings)
    report['finish'] = settings


def _render_stack(rgb, info, opts, progress, display_sink=None,plate=None, layer_sink=None):
    if not (info.get('format')=='TIFF' and info.get('bits')==16 and info.get('linear')):
        raise ValueError('Mosaico lineare richiede uno stack TIFF lineare a 16 bit.')
    finish = finish_settings(opts.get('finish'))
    settings = layer_settings(opts)
    advanced = settings.get('advanced',{})
    opt=_profiles_for(info)['Mosaico lineare / cielo urbano']
    field=bool(opts.get('field_auto'))
    if field:
        if plate is None:plate=_at_try(rgb,progress)
        if not opts.get('field_ready'):
            changed={k:v for k,v in opts.items() if k not in opt or opt[k]!=v}
            opts={**opt,**_at_options(plate.get('target')),**changed}
    else:plate=None
    for key,default in list(opt.items()):
        opt[key]=bool(opts.get(key,default)) if isinstance(default,bool) else _option(opts,key,default)
    if 'noise_amount' in opts:
        opt = noise_options(dict(opt, noise_amount=opts['noise_amount']))
    h,w=rgb.shape[:2]
    unit=float(np.clip(max(h,w)/1806.,.60,5.))
    report=dict(info)
    if advanced:
        opt['advanced'] = advanced
    report.update(opt)
    if 'noise_amount' in opts:
        report['noise_amount'] = float(opts['noise_amount'])
    report.update(version=VERSION,working_size=(w,h),restoration='spenta',output_bits=8,
                  warnings=list(info.get('warnings',[])))
    style=_at_style(plate.get('target')) if plate else 'mosaico'
    opt['_style']=style
    if plate is not None:
        report.update(astrometry=plate,field_auto=True,field_style=style)
        if plate['status']!='solved':
            report['warnings'].append('Campo non risolto. Sviluppo Mosaico lineare standard.')
        progress('Profilo del campo · '+style)
    progress('Fondo lineare del mosaico, esclusione delle sorgenti luminose…')
    a=rgb*65535.
    transition=opt['sky_transition'] if opt['gradient'] and opt['mosaic_strength']>0. else 0.
    if style!='mosaico':report['sky_refit']=False
    t,surface,weights,noise,_=_lin_grid(a,plate,transition,report)
    mask=weights>.25
    if mask.sum()<.25*mask.size or not np.isfinite(surface).all():
        raise ValueError('Stima del fondo instabile. Prova il profilo Delicato.')
    centre=np.median(t[mask],axis=0)
    sky=float(np.median(centre))
    g=opt['mosaic_strength'] if opt['gradient'] else 0.
    model=g*(surface-centre)
    # When part of the gradient is retained, avoid a hard black clip
    # across the dark end. A common black point keeps colour differences.
    offset=centre if opt['neutralize'] else np.full(3,np.min(centre))
    low=np.percentile(surface,1,axis=(0,1))-centre
    model+=offset+(1.-g)*(low if opt['neutralize'] else np.min(low))
    for k in range(3):
        a[...,k]-=_lin_map(model[...,k],(w,h))
    # Approximate noise at a common angular scale for resized inputs.
    dark=float(np.clip(np.median(noise)/min(3.,1.07+.55*unit),.16,2000.))
    report.update(tiff_sky_level_adu=sky,sky_rgb_adu=centre.tolist(),
                  background_tiles=int(mask.sum()),mosaic_grid=list(mask.shape[::-1]),
                  mosaic_surface=g>0,gradient_applied=g>0,linear_signal_scale_adu=dark,
                  sky_tile_sigma_adu=noise.tolist(),
                  sky_residual_adu_p95=np.percentile(np.abs((t-model)[mask]),95,axis=0).tolist())
    progress('Separazione delle stelle e protezione delle nebulose…')
    mask,peaks,sources=_lin_points_tuned(a,unit,dark,advanced)
    star=_lin_stars(a,mask,unit)
    del mask
    err=0.
    for i in range(0,h,192):
        patch=a[i:i+192]
        s=star[i:i+192]
        tmp=patch-s
        err=max(err,float(np.max(np.abs(tmp+s-patch)))/65535.)
        patch[:]=tmp
    report.update(source_count=len(sources),separation_max_abs_error=err)
    progress('Riduzione del rumore per scala e compressione delle alte luci…')
    opt['_mono']=info.get('tiff_channels')==1
    grid=_adaptive_setup(rgb,sources,opt,True,report,progress)
    if grid is not None:
        progress('Deconvoluzione locale dello stack prima dello stretch…')
        star=_inverse_stars(star,grid,opt['deconv_stars'],True,adu=True)
    total,base=_lin_render(a,peaks,star,opt,unit,dark,grid,report)
    del a,peaks,star
    total,base = _apply_layer_settings(total,base,sources,settings,report,progress)
    _finish_display(total, base, finish, report, progress)
    if plate is not None:
        report['display_sink_bits']=16 if display_sink is not None else None
        report['display_curve']='sRGB di visualizzazione, non fotometrico'
    report['display_sink_type']=str(total.dtype) if display_sink is not None else None
    if layer_sink is not None:
        layer_sink(total, base)
    if display_sink is not None:
        display_sink(total)
    whole=np.rint(total*255.).astype('uint8')
    layer=np.minimum(whole,np.rint(base*255.).astype('uint8'))
    return whole, layer, whole-layer,sources,report


def _render_standard(rgb, info, options=None, progress=print, linear_sink=None, display_sink=None, layer_sink=None):
    """Return final, processed diffuse, reduced stars, original centroids, and diagnostics."""
    linear = bool(info.get('linear'))
    # Headless no-options calls use the first preset offered on iOS.
    opts = (dict(next(iter(standard_profiles(linear).values())))
            if options is None else dict(options))
    finish = finish_settings(opts.get('finish'))
    settings = layer_settings(opts)
    advanced = settings.get('advanced',{})
    star_level = _option(opts, 'star_reduction', .40)
    noise_requested = 'noise_amount' in opts
    noise_amount = opts.get('noise_amount', 1.)
    opts = noise_options(opts)
    opts['advanced'] = advanced
    luma_amount = opts['denoise_luma']
    chroma_amount = opts['denoise_chroma']
    sharpen = _option(opts, 'sharpen', 0)
    stretch = _option(opts, 'stretch', .5)
    shape_amount = _option(opts, 'shape_correction', 0)
    contrast = _option(opts, 'contrast', .45)
    boost_signal = _option(opts, 'boost_signal', 0)
    saturation = _option(opts, 'saturation', 0)
    halpha = _option(opts, 'halpha_color', 0)
    warmth = _option(opts, 'sky_warmth', 0)
    sky_cleanup = _option(opts, 'sky_cleanup', 0.)
    if 'sky_transition' in opts:
        _option(opts, 'sky_transition', 0.)  # Validate even outside TIFF mode.
    continuum = bool(opts.get('continuum', False)) and not linear
    emission = bool(opts.get('emission', False)) and not linear and not continuum
    adaptive = emission and bool(opts.get('adaptive_emission'))
    mixed = adaptive and bool(opts.get('mixed_emission'))
    mosaic = bool(opts.get('mosaic',False)) and not (linear or continuum or emission)
    curve_amount = _option(opts,'mosaic_strength',.90)
    tint = _option(opts, 'galaxy_tint', 0)
    spikes = _option(opts, 'artificial_spikes', 0)
    dense = bool(opts.get('dense_stars', False)) and not linear
    gradient = bool(opts.get('gradient', True))
    neutralize = bool(opts.get('neutralize', True))
    report = dict(info)
    report['warnings'] = list(info.get('warnings', []))
    if advanced:
        report['advanced'] = advanced
    if advanced.get('spike_strength'):
        spikes = 0.
    if noise_requested:
        report['noise_amount'] = float(noise_amount)
    progress('Aloni, misura delle stelle e separazione dei livelli…')
    diffuse, stars, sources, fit, halo, halo_peak = separate_tuned(rgb, linear, dense, progress, mosaic, advanced)
    report.update(fit)
    report['dense_stars_applied'] = dense
    report['continuum'] = continuum
    report['emission'] = emission
    report['mosaic'] = mosaic
    if emission and star_level > 0.:
        report['red_wings_count'] = _return_red_wings(diffuse, stars, sources, fit)
    if continuum and star_level > 0.:
        report['extended_flux_count'] = _restore_extended_flux(diffuse, stars, sources, fit)
    error = 0.0
    for i in range(0, rgb.shape[0], 192):
        rebuilt = diffuse[i:i+192] + stars[i:i+192]
        if halo is not None:
            rebuilt += halo[i:i+192]
        error = max(error, float(np.max(np.abs(rebuilt - rgb[i:i+192]))))
    report['separation_max_abs_error'] = error
    del rebuilt
    valid = _untouched(stars)
    noise_scale = None
    noise_map = None
    border = None
    if not linear and max(luma_amount, chroma_amount) > 0:
        y = _luma(diffuse)
        noise_map = np.clip(_noise_ratio_map(_luma(rgb)) / 1.22, 1.0, 5.0)
        # Measured on the input too: in a very noisy strip the separation can
        # take the noise for stars and leave a deceptively smooth diffuse layer.
        border = np.maximum(_border_noise_weight(y), _border_noise_weight(_luma(rgb)))
        del y
        if float(noise_map.max()) > 1.05:
            noise_scale = noise_map
    if halo is not None:
        valid &= halo_peak <= 0
        if linear:
            # Photon noise of a removed halo stays in the diffuse layer: in
            # linear data its variance grows with the halo level (Poisson),
            # so the noise threshold is raised accordingly there.
            sky_level = max(float(np.percentile(_luma(diffuse)[::4, ::4], 30)), 1e-6)
            noise_scale = np.sqrt(1.0 + np.maximum(_luma(halo), 0.0) / sky_level)
            noise_scale = np.minimum(noise_scale, 8.0).astype(np.float32)
    stars, shape_report = correct_star_shapes(stars, sources, shape_amount, original=rgb)
    report.update(shape_report)
    report['stellar_balance_applied'] = False
    if opts.get('stellar_balance', neutralize):
        # A caller can opt in to fine-grained diagnostics without changing
        # the ordinary progress stream, also used by the desktop CLI.
        detail = getattr(progress, 'detail', None)
        if callable(detail):
            detail('Bilanciamento stellare · misura dei colori…')
        gains, samples = _broadband_gains(rgb, stars, sources, linear)
        report['stellar_balance_samples'] = samples
        report['stellar_balance_gains'] = gains.tolist()
        if np.any(gains != 1):
            # Keep the same global gains and clipped-pixel protection. Only
            # the temporary masks are local, bounded to 64 rows on iPhone.
            for start in range(0, rgb.shape[0], 64):
                rows = slice(start, start + 64)
                protect = 1.0 - _smoothstep((rgb[rows].max(axis=2) - 0.80) / 0.17)
                for k in range(3):
                    g = (1.0 + (float(gains[k]) - 1.0) * protect).astype(np.float32)
                    diffuse[rows, :, k] *= g
                    stars[rows, :, k] *= g
                    if halo is not None:
                        halo[rows, :, k] *= g
                del protect, g
            report['stellar_balance_applied'] = True
            status = 'applicato'
        elif samples < 25:
            report['warnings'].append('Campione stellare insufficiente per bilanciare i colori.')
            status = 'campione insufficiente'
        else:
            status = 'colori già bilanciati'
        if callable(detail):
            detail('Bilanciamento stellare · {} · campioni {}'.format(status, samples))
    progress('Stima del cielo e riduzione del rumore…')
    if mosaic:
        diffuse, sky = _mosaic_sky_tuned(diffuse, gradient, neutralize, curve_amount, report)
        if gradient and curve_amount > 0. and not sky['mosaic_surface'] and sky['gradient_applied']:
            report['warnings'].append('Campioni insufficienti per il fondo curvo. Usata la correzione piana.')
    else:
        diffuse, sky = _sky_model_tuned(diffuse, gradient, neutralize, report)
    report.update(sky)
    if not sky['background_tiles'] and (gradient or neutralize):
        report['warnings'].append('Campioni di cielo insufficienti. Correzione del fondo saltata.')
    observation = None
    if adaptive and opts.get('deconvolution') and _option(opts, 'deconv_detail', .65) > 0.:
        # Keep just one channel of pre-denoise evidence for the inverse.
        observation = _ridge_observation(diffuse)
    reliability = None
    if linear:
        diffuse = _denoise(diffuse, luma_amount, chroma_amount, valid, report, noise_scale)
    else:
        if border is not None and float(border.max()) > .05:
            # Increase noise thresholds along thin, low-exposure stack borders.
            # Do not paint over the border or delete real stars in these strips.
            edge = _wave_blur(_wave_blur(border, 1), 3)
            report['noisy_border_fraction'] = float((edge > .5).mean())
            noise_scale = np.maximum(noise_map, 1+7*edge)
            # Confidence drops smoothly at noisy, low-coverage borders.
            # Only the enhancement fades; the original sky remains.
            reliability = 1 - _smoothstep((_broad(edge, 6.)-.02)/.52)
            del edge
        if continuum:
            diffuse = _continuum_denoise(diffuse, luma_amount, chroma_amount, report, noise_scale)
        else:
            diffuse = _developed_denoise(diffuse, luma_amount, chroma_amount, valid, report, noise_scale, emission)
    del valid, noise_scale, noise_map, border
    if not linear and not continuum and report['stellar_balance_applied'] and neutralize:
        # A broadband image can retain a cast after aperture balancing.
        # Only damp it when the stellar colours and extended midtones agree
        # on a large bias. Do not apply a grey-world assumption to emission.
        diffuse = _broadband_residual(diffuse, report)
    grid = _adaptive_setup(rgb,sources,opts,linear,report,progress)
    if grid is not None:
        progress('Deconvoluzione locale con protezione del fondo…')
        if adaptive:
            diffuse = _restore_ridges(diffuse, observation, grid, report['deconv_detail'],
                                      luma_amount, report, reliability)
        else:
            diffuse = _inverse_rgb(diffuse,grid,report['deconv_detail'],linear,report,reliability)
    del observation
    progress('Contrasto, riduzione delle stelle e ricomposizione…')
    if linear:
        diffuse = _sharpen_structures(diffuse, sharpen)
        diffuse = _local_contrast(diffuse, contrast)
    elif continuum:
        diffuse = _continuum_tone(diffuse, contrast, boost_signal, sharpen,
                                  saturation, halpha, warmth, tint, report, reliability)
    elif mosaic:
        diffuse = _mosaic_tone(diffuse, contrast, boost_signal, sharpen,
                               saturation, halpha, warmth, report, reliability)
    elif adaptive:
        report['adaptive_emission'] = True
        report['denoise_chroma'] = chroma_amount
        if mixed:
            report['mixed_emission'] = True
            progress('Separazione cromatica della luce diffusa e delle regioni rosse…')
        tone = _mixed_tone if mixed else _filament_tone
        diffuse = tone(diffuse, contrast, boost_signal, sharpen, saturation,
                       halpha, warmth, report, reliability, sky_cleanup)
    elif emission:
        diffuse = _emission_tone(diffuse, contrast, boost_signal, sharpen,
                                 saturation, halpha, warmth, report, reliability)
    else:
        diffuse = _display_tone(diffuse, contrast, boost_signal, sharpen,
                                saturation, halpha, warmth, report, reliability)
    # In linear data a strongly reduced halo would uncover its own photon
    # noise, which the stretch then amplifies: reduce it more gently there.
    if continuum or emission or mosaic:
        compact_sources = sources
        if adaptive:
            bright_halos = _split_bright_halos(halo, sources, star_level, report)
            compact_sources = _recover_stellar_peaks(rgb, diffuse, stars, sources, star_level, report)
        stars = _compact_photographic_stars(stars, halo, compact_sources, star_level, diffuse, emission or mosaic)
        if mosaic and halo is not None and star_level>0.:
            # Keep a small measured blue/amber aureole on the brightest stars.
            portion = .30*(1.-star_level)*float(_smoothstep(star_level/.25))
            for k in range(3):
                stars[...,k] += portion*halo[...,k]*np.clip(1.-stars[...,k]/.66,0.,1.)
        if (emission or mosaic) and not mixed:
            spikes = 0.
        report.update(artificial_spikes=spikes, artificial_spike_count=0)
        if grid is not None:
            taper = None
            if star_level > .04:
                taper = (.71 if emission or mosaic else 1.14)*(.86/star_level)**1.05
            stars = _inverse_stars(stars,grid,report['deconv_stars'],False,taper)
        if spikes > 0. and not mixed:
            stars = _decorative_spikes(stars, sources, spikes, report)
    else:
        stars = _inverse_stars(stars,grid,report['deconv_stars'],linear)
        stars = reduce_stars(stars, star_level, halo, halo_peak, 0.7 if linear else 1.6, linear, sources,
                             halo_centers=sources[:fit.get('halo_count', 0)])
    if adaptive:
        _filament_star_contrast(stars, star_level)
        _refine_bright_stars(stars, bright_halos, star_level, report)
        del bright_halos
        if mixed:
            _mixed_star_color(rgb, diffuse, stars, compact_sources, report, star_level, saturation)
            if spikes > 0.:
                stars = _decorative_spikes(stars, sources, spikes, report)
        report['sky_cleanup'] = sky_cleanup
    del reliability, halo, halo_peak
    if emission and not adaptive and sky_cleanup > 0.:
        # Keep the original star measurements independent of the sky adjustment.
        progress('Pulizia del fondo e protezione del segnale diffuso…')
        diffuse = _quiet_emission_sky(diffuse, sky_cleanup, contrast, report)
    if linear:
        # The display curve below needs a non-negative stellar increment.
        diffuse, stars = _linear_partition(diffuse, stars)
    protected_blend = (continuum or emission or mosaic) and (star_level > 0. or spikes > 0.)
    if protected_blend:
        total = _compose_continuum(diffuse, stars, star_level)
    else:
        total = np.maximum(diffuse + stars, 0)
    if linear_sink is not None and linear and info.get('format', 'FITS') == 'FITS':
        linear_sink(total)
    if linear:
        # Stretch the diffuse field independently. Applying the brightness gain
        # of a bright star to the sky below it would imprint a ghost in that layer.
        full_y = _luma(total)
        base_y = _luma(diffuse)
        params = _display_parameters(full_y, stretch)
        report['display_parameters'] = [float(value) for value in params]
        total, diffuse = _render_linear_layers(diffuse, stars, full_y, base_y, params)
        if saturation > 0 or halpha > 0 or warmth > 0:
            increment = total - diffuse
            diffuse = _display_tone(diffuse, 0, 0, 0, saturation, halpha, warmth, report)
            total = diffuse + increment
            del increment
            gain = 1 / np.maximum(1, total.max(axis=2))
            total *= gain[..., None]
            diffuse *= gain[..., None]
    elif not protected_blend:
        gain = 1 / np.maximum(1, total.max(axis=2))
        total *= gain[..., None]
        diffuse *= gain[..., None]
    del stars
    total,diffuse = _apply_layer_settings(total,diffuse,sources,settings,report,progress)
    _finish_display(total, diffuse, finish, report, progress)
    if layer_sink is not None:
        layer_sink(total, diffuse)
    if display_sink is not None:
        display_sink(np.clip(total, 0, 1))
    whole = np.rint(np.clip(total, 0, 1) * 255).astype(np.uint8)
    base = np.minimum(whole, np.rint(np.clip(diffuse, 0, 1) * 255).astype(np.uint8))
    # Integer partition: the delivered PNG layers recombine exactly in additive mode.
    stellar = whole - base
    report.update(source_count=len(sources), star_reduction=star_level,
                  denoise_luma=luma_amount, denoise_chroma=chroma_amount, sharpen=sharpen,
                  shape_correction=shape_amount, stretch=stretch if linear else None, version=VERSION,
                  boost_signal=boost_signal if not linear else None,
                  saturation=saturation, halpha_color=halpha, sky_warmth=warmth,
                  contrast=contrast, output_bits=8, working_size=(whole.shape[1], whole.shape[0]))
    return whole, base, stellar, sources, report


def render_arrays(rgb, info, options=None, progress=print, linear_sink=None,
                  display_sink=None, plate=None, layer_sink=None):
    """Process in memory. Inputs are RGB floats and metadata from any adapter.

    Return three RGB uint8 arrays (whole, diffuse, stellar contribution),
    the catalogue of sources and diagnostics. The optional callbacks receive
    full-precision samples before display quantization. Consume them immediately.
    """
    if options is None:
        options = next(iter(_profiles_for(info).values()))
    if options.get('linear_mosaic'):
        return _render_stack(rgb, info, options, progress, display_sink, plate, layer_sink)
    return _render_standard(rgb, info, options, progress, linear_sink, display_sink, layer_sink)
