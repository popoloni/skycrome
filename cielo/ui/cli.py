"""Local processing from the command line."""

import argparse
from contextvars import copy_context
from pathlib import Path

from cielo import api as app
from cielo.i18n import get_language, language_options, tr, use_language


# The report, profile lookup and output paths keep their historical identifiers.
_PROFILES = {'campo': 'Campo automatico', 'mosaico': 'Mosaico lineare / cielo urbano',
             'galassia': 'Galassia / equilibrato', 'nebulosa': 'Nebulosa intensa'}
_ALIASES = {'field': 'campo', 'mosaic': 'mosaico', 'galaxy': 'galassia', 'nebula': 'nebulosa'}


def _percentage(value):
    try:
        return float(value.replace(',', '.'))
    except ValueError:
        raise argparse.ArgumentTypeError(tr('Scegli una percentuale compresa tra 0 e 100.')) from None


def _parse(argv):
    # Resolve the transient language first, even when --help precedes --lang.
    # This also keeps the original usage line intact for existing scripts.
    early = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    codes = [code for code, _ in language_options()]
    early.add_argument('--lang', choices=codes)
    language, rest = early.parse_known_args(argv)
    if language.lang:
        use_language(language.lang)

    italian = get_language() == 'it'
    labels = _PROFILES if italian else _ALIASES
    profile_flag = '--profilo galassia' if italian else '--profile galaxy'
    epilog = (f"--lang {{{','.join(codes)}}}  "
              f"{tr('Lingua per questo comando')}\n\n{tr('Esempi')}\n"
              f"  python Sviluppa.py M31.tif output --lang {get_language()}\n"
              f"  python Sviluppa.py M33.jpg output {profile_flag}")
    parser = argparse.ArgumentParser(
        description='Skycrome ' + app.VERSION + ' · ' + tr('Sviluppo astrofotografico locale'),
        add_help=False, formatter_class=argparse.RawDescriptionHelpFormatter, epilog=epilog)
    files = parser.add_argument_group(tr('Sorgente e destinazione'))
    flags = parser.add_argument_group(tr('Opzioni'))
    files.add_argument('sorgente', metavar=tr('sorgente'), type=Path,
                       help=tr('Stack TIFF lineare a 16 bit o foto già sviluppata'))
    files.add_argument('cartella', metavar=tr('cartella'), type=Path,
                       help=tr('Cartella dei risultati, nuova o vuota'))
    flags.add_argument('-h', '--help', action='help', help=tr('Mostra la guida ed esci'))

    def option(it, en, help, **kwargs):
        # Advertise only this locale's spelling but accept both in scripts.
        primary, alias = (it, en) if italian else (en, it)
        dest = it.replace('-', '_')
        if not italian and kwargs.get('type') is _percentage:
            kwargs['metavar'] = en.upper()
        flags.add_argument('--' + primary, dest=dest, help=help, **kwargs)
        flags.add_argument('--' + alias, dest=dest, help=argparse.SUPPRESS, **kwargs)

    option('profilo', 'profile', choices=[*_PROFILES, *_ALIASES],
           metavar='{' + ','.join(labels) + '}', default='campo',
           help=tr('Campo e mosaico richiedono un TIFF lineare. Galassia e nebulosa richiedono una foto già sviluppata.'))
    option('solo-campo', 'solve-only', action='store_true', help=tr('Salva solo la soluzione JSON'))
    flags.add_argument('--mobile', action='store_true', help=tr('Limita il lato maggiore a 2048 px'))
    option('spenta', 'no-deconvolution', action='store_true', help=tr('Disattiva deconvoluzione'))
    option('diffuso', 'diffuse', type=_percentage, help=tr('Deconvoluzione del diffuso in percentuale'))
    option('stelle', 'stars', type=_percentage, help=tr('Deconvoluzione delle stelle in percentuale'))
    option('transizione', 'transition', type=_percentage,
           help=tr('Transizione cielo 0–100. Nei tre campi dedicati, 0 ripristina la resa di serie della 2.1.0.'))
    args = parser.parse_args(rest)
    args.profilo = _ALIASES.get(args.profilo, args.profilo)
    return parser, args


def _progress(message):
    print(tr(message))


def main(argv=None):
    # --lang must not leak into another run in the same interpreter.
    return copy_context().run(_run, argv)


def _run(argv):
    parser, args = _parse(argv)
    try:
        _process(parser, args)
    except (OSError, ValueError) as exc:
        parser.error(tr(str(exc)))


def _process(parser, args):
    src = args.sorgente
    out = args.cartella
    tiff = args.profilo in ('campo', 'mosaico')
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(tr('Scegli una nuova cartella o una cartella vuota per evitare sovrascritture.'))
    if tiff and not args.mobile:
        try:
            rgb, info = app.load_native_tiff(str(src))
        except app.NativeTiffError:
            parser.error(tr('Serve un TIFF lineare a 16 bit entro 32 megapixel.'))
    else:
        rgb, info = app.load_frame(str(src), 2048, tiff_mode='linear' if tiff else 'auto')
        if tiff and (info.get('format') != 'TIFF' or info.get('bits') != 16):
            parser.error(tr('Occorre un TIFF lineare a 16 bit.'))
        if not tiff and info.get('linear'):
            parser.error(tr('Galassia e nebulosa richiedono una fotografia sviluppata.'))
    sol = app.solve_field(rgb, progress=_progress) if args.profilo == 'campo' or args.solo_campo else None
    if sol is not None:
        info['field_target'] = sol.get('target')
    profiles = app.profiles_for(info)
    key = next(iter(profiles)) if args.profilo == 'campo' else _PROFILES[args.profilo]
    options = profiles[key].copy()
    if args.spenta:
        options['deconvolution'] = False
    if not tiff and args.transizione is not None:
        parser.error(tr('Transizione cielo è disponibile su mosaico lineare.'))
    for value, k in ((args.diffuso, 'deconv_detail'), (args.stelle, 'deconv_stars'),
                     (args.transizione, 'sky_transition')):
        if value is not None:
            if not 0. <= value <= 100.:
                parser.error(tr('Scegli una percentuale compresa tra 0 e 100.'))
            options[k] = value / 100.
    out.mkdir(parents=True, exist_ok=True)
    if sol is not None:
        app.write_json(out / 'astrometria.json', sol)
        if sol['status'] != 'solved':
            print(tr('Nessuna identificazione affidabile nel catalogo locale.'))
    if args.solo_campo:
        return

    def salva16(arr):
        app.save_tiff16(arr, out / 'sviluppo_16bit.tif')
        app.save_png16(arr, str(out / 'sviluppo_16bit.png'))

    result = app.process_frame(rgb, info, options, progress=_progress,
                               display_sink=salva16 if tiff else None, plate=sol)
    for name, pic in zip(['finale.png', 'diffuso.png', 'stelle.png'], result[:3]):
        app.save_png(pic, str(out / name))
    if sol and sol['status'] == 'solved':
        app.save_png(app.draw_map(result[0], sol), str(out / 'mappa.png'))
    report = dict(result[-1], profilo=key)
    app.write_json(out / 'profilo.json', report)
    print(tr('Salvato in'), out.resolve())


if __name__ == '__main__':
    main()
