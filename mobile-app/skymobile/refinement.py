"""Opt-in paired TIFF developments. All blend parameters stay in the local index."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
import time

import numpy as np
from PIL import Image

from cielo import api
from cielo.algorithms.refinement import merge, precond
from cielo.learning.refinements import checked


def require(frame, request):
    """The web client selects a revision. It cannot provide a mask or secondary recipe."""
    try:
        if frame.info.get('format') != 'TIFF' or frame.info.get('bits') != 16:
            raise ValueError
        spec = checked(frame._personal, request.get('refine'))
        base = spec['recipe']
        if (list(frame.rgb.shape[1::-1]) != spec['size']
                or request.get('profile') != base['profile']
                or request.get('linear') is not base.get('linear')
                or request.get('mosaic') is not None or request.get('module') is not None):
            raise ValueError
        return spec
    except (TypeError, KeyError, ValueError, AttributeError):
        raise ValueError('Perfezionamento non disponibile per questa ripresa.') from None


def proposal(frame, linear, mosaic, version):
    if not frame._personal or mosaic is not None or linear is False:
        return None
    try:
        item = checked(frame._personal, version)
        recipe = dict(item['recipe'], refine=version)
        if linear is not None and recipe.get('linear') is not linear:
            return None
        _, options = frame.resolve(recipe)
        if item['kind'] != 'settings':
            frame.resolve(item['sky'])
        return dict(kind='chosen', choice=frame._personal['choice'], paired=item['kind'] != 'settings',
                    recipe=dict(recipe, options=options))
    except (TypeError, KeyError, ValueError, ArithmeticError, AttributeError, MemoryError, RecursionError):
        return None


def sky_recipe(frame, spec, user):
    """Propagate only changes from the original profile into the second pass."""
    if spec['sky'] == spec['recipe']:
        return dict(spec['sky'], options=deepcopy(user))
    reference = frame.resolve(spec['recipe'])[1]
    out = deepcopy(spec['sky'])
    info, target = frame.resolve(out)
    fields = {a['key'] for a in api.control_fields(target, info['linear'], None)}
    for k, v in user.items():
        old = reference.get(k)
        if v == old:
            continue
        if k in ('advanced', 'finish', 'stars_finish', 'diffuse_finish'):
            clean = api.advanced_settings if k == 'advanced' else api.finish_settings
            orig, change = clean(old), clean(v)
            edit = {key: value for key, value in change.items() if value != orig[key]}
            if edit:
                target[k] = dict(target.get(k, {}), **edit)
        elif k in fields or k == 'noise_amount':
            if isinstance(v, bool) or old is None or k not in target or v in (0, 1):
                target[k] = v
            else:
                target[k] = max(0., min(1., target[k] + (v - old)))
    out['options'] = target
    return out


def _stash(folder, role, take_stars):
    """Store the unquantized layers in strips, only for a high-depth export."""
    def capture(total, base):
        with ExitStack() as stack:
            diffuse_file = stack.enter_context((folder / (role + '.bin')).open('wb'))
            if take_stars:
                stars_file = stack.enter_context((folder / 'stars.bin').open('wb'))
            for start in range(0, len(total), 64):
                rows = slice(start, start + 64)
                whole = np.clip(total[rows], 0, 1)
                diffuse = np.minimum(whole, np.maximum(base[rows], 0))
                diffuse_file.write(np.asarray(diffuse * 255, dtype=np.float32).tobytes())
                if take_stars:
                    stars_file.write(np.asarray((whole - diffuse) * 255, dtype=np.float32).tobytes())
    return capture


def develop(frame, spec, info, opts, outputs, stage, progress):
    """Render both passes serially from one immutable input. Clean scratch on cancellation."""
    start = time.monotonic()
    sky_stars = spec['kind'] == 'classic-core'
    depth = outputs['png16']
    aux = sky_recipe(frame, spec, opts)
    info2, opts2 = frame.resolve(aux)
    blend = dict(kind=spec['kind'], rgb=frame.rgb)
    if 'amount' in spec:
        blend['amount'] = spec['amount']

    with tempfile.TemporaryDirectory(dir=str(stage)) as work:
        root = Path(work)

        def run(rgb, meta, settings, role, keep_stars):
            _, d, s, sources, report = api.render_arrays(
                rgb, meta, settings, progress=progress,
                plate=dict(frame.plate) if settings.get('field_auto') else None,
                layer_sink=_stash(root, role, keep_stars) if depth else None)
            return d, s if keep_stars else None, sources, report

        d0, s0, sources, report = run(frame.rgb, info, opts, 'subject', not sky_stars)
        progress('Secondo sviluppo del cielo…')
        clean = precond(frame.rgb, **spec['precondition'])
        d1, s1, other, report2 = run(clean, info2, opts2, 'sky', sky_stars)
        del clean
        if sky_stars:
            sources = other
        report.update(source_count=len(sources), sky_profile=aux['profile'], sky_options=opts2,
                      sky_precondition=spec['precondition'], display_sink_bits=16 if depth else None,
                      display_sink_type='float32' if depth else None)
        report['warnings'] = list(dict.fromkeys(list(report.get('warnings', [])) +
                                               list(report2.get('warnings', []))))
        progress('Fusione dei due sviluppi…')
        # Preserve the reviewed image from its independently quantized layer pairs.
        total, base = merge(d0, d1, s1 if sky_stars else s0, **blend)
        del d0, d1, s0, s1
        final = np.uint8(np.clip(total + .5, 0, 255))
        diffuse = np.minimum(final, np.uint8(np.clip(base + .5, 0, 255)))
        del total, base

        if depth:
            progress('Fusione a 16 bit…')

            def read(name):
                return np.fromfile(str(root / (name + '.bin')), dtype=np.float32).reshape(frame.rgb.shape)

            total, base = merge(read('subject'), read('sky'), read('stars'), **blend)
            del base
            total /= 255.
            api.save_png16(np.clip(total, 0., 1., out=total), str(stage / 'sviluppo_16bit.png'))

    report['elapsed_s'] = round(time.monotonic() - start, 2)
    return Image.fromarray(final), Image.fromarray(diffuse), Image.fromarray(final - diffuse), sources, report
