"""Servizi di sviluppo e salvataggio riutilizzabili da più interfacce."""

import time

from PIL import Image

from cielo.formats.fits import write_linear_fits
from cielo.formats.png import save_png16
from cielo.formats.products import write_report, save_session_image
from cielo.i18n import tr
from cielo.formats.tiff import NativeTiffError, load_native_tiff
from cielo.pipeline import _render_standard, _render_stack, render_arrays
from cielo.presentation import _nova_draw_map


def save_report(path, report):
    try:
        write_report(path, report)
    except (TypeError, OSError, ValueError) as error:
        print(tr('Rapporto locale non disponibile: {error}').format(error=error))


def develop_tiff_native(path, display_sink=None, progress=print, options=None):
    """Desktop only. Process the entire uncompressed TIFF, without phone downsizing.
    Use display_sink=lambda a: save_png16(a, 'out.png') for developed 16-bit output.
    This entry point requires a linear stack and several GB of RAM.
    """
    try:
        rgb, info = load_native_tiff(path)
    except NativeTiffError as error:
        raise ValueError(str(error)) from None
    if options is not None and not options.get('linear_mosaic'):
        raise ValueError('Il flusso nativo richiede il profilo Mosaico lineare.')
    return process_frame(rgb,info,options,progress,display_sink=display_sink)


def process_frame(rgb, info, options=None, progress=print, linear_sink=None, display_sink=None, plate=None):
    """Run the interactive preset or explicit options on a load_frame result.

    Default to Campo automatico on linear TIFF16 and Nebulosa intensa otherwise. Scalar intensities range from
    0 to 1. The two RGB8 layers add exactly to the final display. A FITS
    master, if requested, is generated before the display stretch.
    """
    started = time.monotonic()
    result = render_arrays(rgb, info, options, progress, linear_sink, display_sink, plate)
    output = _pillow_layers(result)
    output[4]['elapsed_s'] = round(time.monotonic() - started, 2)
    return output


def _pillow_layers(result):
    return tuple(Image.fromarray(a) for a in result[:3]) + result[3:]


# Legacy low-level entry points keep their original Pillow return type.
def _process_frame(rgb, info, options=None, progress=print, linear_sink=None, display_sink=None):
    return _pillow_layers(_render_standard(rgb, info, options, progress, linear_sink, display_sink))


def _process_tiff_mosaic(rgb, info, opts, progress, display_sink=None, plate=None):
    return _pillow_layers(_render_stack(rgb, info, opts, progress, display_sink, plate))


def publish_session(root, staging, stem, profile, mode, module, info, options,
                    outputs, plate, final, starless, stars, report):
    """Publish an archive, or just prepare files in disposable staging if root is None."""
    from contextlib import nullcontext
    from datetime import datetime
    from pathlib import Path
    import re
    import shutil
    import tempfile
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    stem = re.sub(r'[^\w-]+', '_', stem)[:45].strip('_') or 'Foto'
    prefix = stem + '_' + stamp
    direct = root is None
    if direct:
        job = Path(staging)
        work = nullcontext()
    else:
        job = root / (stamp + '_' + stem)
        root.mkdir(parents=True, exist_ok=True)
        work = tempfile.TemporaryDirectory(dir=str(root), prefix='.in_scrittura_')
    with work as scratch_job:
        ready = job if direct else Path(scratch_job) / 'sessione'
        ready.mkdir(exist_ok=direct)
        paths = []

        def add_png(suffix, image):
            name = prefix + suffix + '.png'
            # The native renderer has already encoded the large products in
            # strips. Keep the astrometry map on the grid used by the solver.
            if report.get('native_export') and suffix in ('_finale','_senza_stelle','_stelle_ridotte'):
                src = staging / ('native' + suffix + '.png')
                if direct:
                    src.replace(ready / name)
                else:
                    shutil.copyfile(src, ready / name)
            else:
                save_session_image(image, ready / name)
            paths.append(job / name)

        add_png('_finale', final)
        if plate is not None:
            if not direct:
                save_report(ready / 'astrometria_locale.json',plate)
            if outputs['solve'] and plate.get('status')=='solved':
                add_png('_mappa',_nova_draw_map(final,plate))
        if outputs['layers']:
            add_png('_senza_stelle', starless)
            add_png('_stelle_ridotte', stars)
        del starless, stars
        extras = [('compare', 'confronto.png', '_confronto.png'),
                  ('png16', 'sviluppo_16bit.png', '_sviluppo_16bit.png'),
                  ('master', 'master.fits', '_master.fits')]
        for key, temporary_name, suffix in extras:
            if outputs[key]:
                name = prefix + suffix
                if direct:
                    # The caller owns a private disposable draft. No second
                    # on-disk copy of a FITS master or 16-bit PNG is needed.
                    (staging / temporary_name).rename(ready / name)
                else:
                    shutil.copyfile(str(staging / temporary_name), str(ready / name))
                paths.append(job / name)
        if not direct:
            save_report(ready / 'elaborazione.json',
                        {'profilo': profile, 'modalita_iniziale': mode, 'modulo': module,
                         'input': info, 'opzioni': options, 'uscite': outputs, 'risultati': report})
            ready.rename(job)
    return job, paths, prefix


def render_revision(rgb, info, options, outputs, staging, progress, plate=None,
                    processor=None):
    """Run one revision with optional high-depth products in the staging folder."""
    def linear_sink(array):
        write_linear_fits(array, str(staging / 'master.fits'), info)

    def display_sink(array):
        save_png16(array, str(staging / 'sviluppo_16bit.png'))

    if processor is None:
        processor = process_frame
    return processor(rgb, info, options, progress=progress,
                     **({'plate':plate} if plate and options.get('field_auto') else {}),
                     linear_sink=linear_sink if outputs['master'] else None,
                     display_sink=display_sink if outputs['png16'] else None)
