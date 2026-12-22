"""Interfaccia classica. I moduli iOS si caricano soltanto durante l’uso."""

from PIL import Image
import numpy as np

from cielo.api import (
    app_folder, analyze_frame, read_hints, select_frame_type,
    VERSION, draw_map, profiles_for, save_report, save_session_image, try_solve_field,
    apply_controls, control_fields, single_module_options,
    annotate_online, comparison_image, load_mobile_frame, load_photo_asset, process_frame,
    publish_session, render_revision, save_preview, finish_views, layer_preview,
    native_tiff_size, retain_tiff, prepare_native_export,
)
from cielo.controls import _IOS_MODULES
from cielo.i18n import tr, get_language, set_language, language_options
from cielo.ui.finish_panel import _finish_show, _FinishDraft
from cielo.ui.presets_ui import presets_menu
from cielo.ui.advanced_panel import _MixDraft, _DevelopDraft, advanced_menu
from cielo.journal import _JOURNAL, _Journal, _diary


_IOS_MIX = 'Componi stelle e diffuso'
_IOS_ADVANCED = 'Regolazioni avanzate'
_IOS_TONES = 'Toni dei singoli livelli'
_IOS_PRESETS = 'Preset personali'
_IOS_FINISH = 'Rifinitura · toni e rumore'
_IOS_CHANGE = 'Cambia file o foto'
_IOS_BACK = 'Indietro'
_IOS_KEEP_NEXT = 'Conserva e cambia file o foto'


class _IOSChangeSource(Exception):
    """Unwind the draft before showing the source picker again."""


class _IOSBack(Exception):
    """Resume the previous dialog without loading the input again."""


class _IOSCancelled(Exception):
    """Scelta annullata dall'utente."""


# Space out iOS sheets so an animation cannot interrupt the next presentation.
_IOS_SETTLE = 0.45


_IOS_LAST_CLOSE = [0.0]


def _ios_settle_dialog():
    import time
    wait = _IOS_SETTLE - (time.monotonic() - _IOS_LAST_CLOSE[0])
    if wait > 0:
        time.sleep(wait)


def _ios_present(label, function, *args, **kwargs):
    """Show one iOS sheet at a time, retrying while the previous one animates."""
    import time
    _ios_settle_dialog()
    try:
        for attempt in range(8):
            try:
                _diary('DIALOGO', label)
                result = function(*args, **kwargs)
                _diary('CHIUSO', label)
                return result
            except KeyboardInterrupt:
                _diary('ANNULLA DIALOGO', label)
                raise
            except ValueError as error:
                text = str(error).lower()
                if attempt == 7 or not ('already being presented' in text or 'animation' in text):
                    raise
                _diary('RIPROVA', '{}: {}'.format(label, error))
                time.sleep(_IOS_SETTLE * (attempt + 1) / 2.0)
    finally:
        _IOS_LAST_CLOSE[0] = time.monotonic()


def _ios_progress(message):
    print(tr(message))
    _diary('FASE', message)


class _IOSRenderProgress:
    previews = None
    layers = None
    capture_raw = False
    tried_layers = False

    def before_layers(self,base,points):
        self.tried_layers = True
        try:
            self.layers = (finish_views(base), finish_views(points))
        except Exception as error:
            _diary('AVVISO', 'anteprima livelli: {}'.format(error))

    def before_raw_layers(self,total,base):
        if not self.capture_raw:
            return
        self.tried_layers = True
        try:
            from PIL import ImageChops
            sums = finish_views(total)
            bottoms = tuple(ImageChops.darker(x,y) for x,y in zip(sums,finish_views(base)))
            self.layers = (bottoms,tuple(ImageChops.subtract(x,y) for x,y in zip(sums,bottoms)))
        except Exception as error:
            _diary('AVVISO', 'anteprima livelli: {}'.format(error))

    def before_finish(self, image):
        try:
            self.previews = finish_views(image)
        except Exception as error:
            _diary('AVVISO', 'anteprima neutra: {}'.format(error))

    def __call__(self, message):
        _ios_progress(message)

    def detail(self, message):
        _diary('DETTAGLIO', message)


def _ios_choice(title, items):
    return _ios_choice_labels(title, items, translate=True)


def _ios_choice_labels(title, items, *, translate):
    """Only translate the labels shown to the user. Callers keep stable identifiers."""
    import dialogs
    labels = {}
    for value in items:
        label = tr(value) if translate else value
        # A future locale may use one word for two distinct commands.
        distinct = label
        index = 1
        while distinct in labels:
            index += 1
            distinct = '{} ({})'.format(label, index)
        labels[distinct] = value
    choice = _ios_present(title, dialogs.list_dialog, title=tr(title), items=list(labels))
    if choice is None:
        raise _IOSCancelled()
    return labels[choice]


def _ios_language():
    current = get_language()
    choices = {('✓ ' if code == current else '') + name: code
               for code, name in language_options()}
    try:
        selected = _ios_choice_labels('Lingua', list(choices), translate=False)
        set_language(choices[selected])
    except (_IOSCancelled, KeyboardInterrupt):
        return
    except (ValueError, OSError) as exc:
        import console
        _ios_present('Lingua', console.alert, tr('Impossibile salvare la lingua'),
                     tr(str(exc)), 'OK', hide_cancel_button=True)


def _ios_load(source, workdir):
    return _ios_load_sized(source, workdir, 2048)


def _ios_load_sized(source, workdir, max_side):
    """Acquisisce la foto così come appare in Foto, incluse le modifiche salvate."""
    import os
    from pathlib import Path

    # Keep the actual decoded path, including .img for a Photos asset with an
    # unknown UTI. Do not fetch a different, unedited version from Photos.
    selected = None

    def read(path, directory, side=2048):
        nonlocal selected
        selected = path
        if side == 2048:
            return _ios_read_frame(path, directory)
        return _ios_read_sized(path, directory, side)

    if source == 'File':
        import dialogs
        path = _ios_present('Selettore File', dialogs.pick_document, types=['public.data'])
        if not path:
            raise _IOSCancelled()
        path = Path(os.fsdecode(path))
        rgb, info = read(path, workdir, max_side)
        stem = path.stem
    else:
        import photos
        asset = _ios_present('Selettore Foto', photos.pick_asset, title=tr('Scegli la foto astronomica'))
        if asset is None:
            raise _IOSCancelled()
        if asset.media_type != 'image':
            raise ValueError(tr('Seleziona una fotografia statica.'))
        rgb, info = load_photo_asset(asset, workdir, read, max_side=max_side)
        stem = 'Foto'
    if native_tiff_size(info):
        # Retain before any further panels. A copy failure is an input error,
        # never a reason to retry the Photos decoder at lower precision.
        retain_tiff(selected, workdir, info)
    return rgb, info, stem


def _ios_high_depth(info):
    return (info.get('format') in ('PNG', 'FITS', 'TIFF') and abs(int(info.get('bits', 8))) > 8)


def _ios_edit_number(field, value):
    """Una sola percentuale per volta. Annulla qui lascia intatta la bozza."""
    import console
    title = tr(field['title']).replace(' (%)', '')
    try:
        current = float(str(value).replace(',', '.'))
        if not 0 <= current <= 100:
            raise ValueError()
    except (ValueError, TypeError):
        current = None
    precise = 'Inserisci valore…'
    choices = {}
    if current is not None:
        for step in (1, -1, 5, -5):
            n = round(current + step, 8)
            if 0 <= n <= 100:
                choices['{:+d}   →   {:g}%'.format(step, n)] = '{:g}'.format(n)
    choices.update(('{}%'.format(i), str(i)) for i in range(0, 101, 5))
    try:
        choice = _ios_choice(title, [precise, _IOS_BACK] + list(choices))
        if choice == _IOS_BACK:
            return value
        if choice != precise:
            return choices[choice]
        while True:
            raw = _ios_present('Valore ' + field['key'], console.input_alert, title,
                               tr('Percentuale da 0 a 100'), str(value), 'OK')
            if raw is None:
                return value
            try:
                parsed = str(raw).strip().replace(',', '.')
                if 0 <= float(parsed) <= 100:
                    return parsed
            except (ValueError, OverflowError):
                pass
            _ios_present('Avviso valori', console.alert, tr('Valore fuori scala'),
                         tr('Usa una percentuale da 0 a 100, anche con la virgola.'),
                         tr('Correggi'), hide_cancel_button=True)
    except (_IOSCancelled, KeyboardInterrupt):
        return value


def _ios_edit_fields(title, sections):
    """I menu usano solo stringhe. Gli interruttori modificano la bozza in Python."""
    import console
    import gc
    gc.collect()
    fields = [field for _, group, _ in sections for field in group]
    draft = {field['key']: field['value'] for field in fields}
    last = None
    _diary('BOZZA', title)
    while True:
        rows = {}
        # Tieni visibile l'ultima modifica anche nelle liste più lunghe.
        for field in sorted(fields, key=lambda f: f['key'] != last):
            value = draft[field['key']]
            if field['type'] == 'switch':
                label = tr('Sì') if value else tr('No')
            else:
                label = str(value).replace('.', ',' if get_language() == 'it' else '.') + '%'
            rows[label + ' · ' + tr(field['title']).replace(' (%)', '')] = field
        try:
            choice = _ios_choice(title, ['Applica', 'Annulla'] + list(rows) + ['Guida'])
        except (_IOSCancelled, KeyboardInterrupt):
            choice = 'Annulla'
        if choice == 'Applica':
            _diary('APPLICA', title)
            return draft
        if choice == 'Annulla':
            _diary('SCARTATA', title)
            return None
        if choice == 'Guida':
            for heading, _, help_text in sections:
                _ios_present('Guida', console.alert, tr(heading), help_text, 'OK',
                             hide_cancel_button=True)
            continue
        field = rows[choice]
        key = field['key']
        last = key
        _diary('SELEZIONE', key)
        if field['type'] == 'switch':
            draft[key] = not draft[key]
        else:
            draft[key] = _ios_edit_number(field, draft[key])
        _diary('PARAMETRO', '{}={}'.format(key, draft[key]))


def _ios_form(options, outputs, linear, module=None, products_only=False, high_depth=False,
              allow_master=True):
    """Mostra soltanto le regolazioni applicabili alla modalità corrente."""
    import console

    fields = [] if products_only else control_fields(options, linear, module)

    titles = [('layers', 'Salva anche i due livelli'), ('compare', 'Salva confronto prima/dopo'),
              ('solve', 'Salva mappa del cielo')]
    if high_depth:
        titles.append(('png16', 'Salva PNG sviluppato a 16 bit'))
    if linear and allow_master:
        titles.append(('master', 'FITS di lavoro prima dello stretch'))
    extras = [dict(type='switch', key=key, title=title, value=outputs[key]) for key, title in titles]
    sections = []
    if fields:
        help_text = tr('Intensità da 0 a 100. Lo zero disattiva il singolo ritocco.')
        if 'noise_amount' in options:
            help_text += (tr(' Rifinitura applica il {:g}% ai valori base della pulizia.')
                          .format(100*options['noise_amount']))
        if linear:
            help_text += tr(' Per lo stretch, 0 è lo sviluppo più delicato e 100 il più intenso.')
        if module in (None, 'Deconvoluzione'):
            help_text += (tr(' Deconvoluzione usa stelle isolate del campo. Diffuso recupera contrasto'
                          ' nei dettagli, Stelle concentra i profili. Riduci i valori se vedi aloni.'))
            if not linear:
                help_text += tr(' Su foto già sviluppate la stima è approssimata.')
        if module in (None, 'Fondo mosaico') and options.get('mosaic'):
            if options.get('linear_mosaic'):
                help_text += (tr(' Il fondo viene stimato prima dello stretch. Parti da 100 per il'
                              ' gradiente e abbassalo se le nebulosità estese si attenuano troppo.'
                              ' Transizione cielo regola la sfumatura verso il fondo.'))
                if options.get('field_auto'):
                    help_text += (tr(' Su M31, M45 e IC 2177, 98 ammorbidisce i margini in base al soggetto.'
                                  ' A 0 ritrovi la transizione predefinita della 2.1.0.'))
            else:
                help_text += (tr(' Gradiente del mosaico corregge il fondo per zone. Inizia da 90.'
                              ' Per campi pieni di nebulosità diffusa scendi a 60–75.'
                              ' La neutralizzazione del colore è indipendente.'))
        if module in (None, 'Rumore') and 'sky_cleanup' in options:
            help_text += (tr(' Pulizia del fondo riduce le chiazze del cielo e modera le ombre'
                          ' schiarite dal contrasto. A zero ritrovi la resa della 1.7.0.'))
        if module in (None, 'Stelle'):
            if not options.get('linear_mosaic'):
                help_text += tr(' L’arrotondamento agisce sulle stelle isolate con profilo allungato.')
            help_text += (tr(' La riduzione attenua le stelle rilevate. Controlla i due livelli'
                          ' prima di salvare se il campo è molto affollato.'))
            if options.get('continuum'):
                help_text += (tr(' Gli spike disegnano raggi artificiali sulle stelle più luminose.'
                              ' A zero sono disattivati.'))
        if module in (None, 'Colore'):
            help_text += tr(' Rosso Hα porta il rosso-arancio delle nebulose a emissione verso il cremisi.')
            if options.get('continuum'):
                help_text += (tr(' Tinta malva è un effetto estetico. A zero rimangono i colori'
                              ' della foto con le sole correzioni attive.'))
        sections.append((module or 'Regolazioni', fields, help_text))
    output_help = tr('Il PNG finale a 8 bit è sempre incluso.')
    if high_depth:
        output_help += tr(' Per conservare il PNG a 16 bit scegli Salva in File.')
    output_help += (tr(' Prima si cerca il campo in locale. Solo in caso di insuccesso'
                    ' è disponibile Astrometry.net, con conferma e chiave personale.'))
    sections.append(('Uscite', extras, output_help))
    while True:
        title = 'Prodotti da salvare' if products_only else 'Regolazioni'
        result = _ios_edit_fields(title, sections)
        if result is None:
            return None
        try:
            changed = apply_controls(options, fields, result)
            selected = {key: bool(result.get(key, False)) for key in outputs}
            _diary('CONFERMATE', '{} · stellar_balance={}'.format(title, changed.get('stellar_balance')))
            return changed, selected
        except (KeyError, TypeError, ValueError):
            for field in fields + extras:
                field['value'] = result.get(field['key'], field['value'])
            _ios_present('Avviso valori', console.alert, tr('Valore fuori scala'),
                         tr('Inserisci un numero fra 0 e 100 per ogni intensità.'),
                         tr('Correggi'), hide_cancel_button=True)


def _ios_step(title, items, guided, back=True):
    """Keep the original callable behavior for unanalysed input."""
    if not guided:
        return _ios_choice(title, items)
    try:
        answer = _ios_choice(title, list(items) + ([_IOS_BACK] if back else []) + [_IOS_CHANGE])
    except _IOSCancelled:
        answer = _IOS_BACK
    if answer == _IOS_CHANGE or (answer == _IOS_BACK and not back):
        raise _IOSChangeSource()
    if answer == _IOS_BACK:
        raise _IOSBack()
    return answer


def _ios_type_label(info):
    transfer = tr('lineare') if info['linear'] else tr('sviluppata')
    if info['analysis']['linear'] is None and info.get('linear_override') is None:
        transfer += '?'
    coverage = {True: tr('mosaico'), False: tr('singolo'), None: tr('mosaico n.d.')}[info['mosaic_estimate']]
    if (info.get('mosaic_override') is None and info['mosaic_estimate'] is not None
            and info.get('mosaic_hint') is None):
        coverage = '≈ ' + coverage
    return tr('Tipo · {} · {}').format(transfer, coverage)


def _ios_suggested_label(info):
    name = info['suggested_profile']
    target = info.get('field_target')
    if name.startswith('Campo automatico'):
        label = 'Campo automatico' if info['analysis'].get('target') in ('M31', 'M45', 'IC2177') else 'Mosaico lineare'
    else:
        label = {'Pleiadi / nebulosa a riflessione':'Riflessione',
                 'Nebulosa estesa / filtro dual-band':'Nebulosa estesa'}.get(name, name.split(' / ')[0])
    label = tr(label)
    if not target:
        return '★ ' + label + tr(' · soggetto incerto')
    return '★ ' + target + ' · ' + label


def _ios_diagnosis(info):
    import console
    scan = info['analysis']
    if scan['status'] == 'solved':
        field = tr('{} · {} stelle, {} di controllo').format(
            scan.get('target') or tr('Campo risolto'), scan['matches'], scan['check_count'])
        if scan['rms_px'] is not None:
            field += ' · RMS {:.2f} px'.format(scan['rms_px'])
    else:
        field = tr('Campo non risolto. Nessun soggetto assegnato.')
    tone = scan['linear_reason'] if info.get('linear_override') is None else 'Curva scelta manualmente'
    coverage = scan['mosaic_reason'] if info.get('mosaic_override') is None else 'Copertura scelta manualmente'
    text = '{}\n\n{}\n{}. {}.\n\n{}\n{}'.format(
        field, _ios_type_label(info), tr(tone), tr(coverage), tr(info['suggested_profile']), tr(info['suggestion_reason']))
    _ios_present('Analisi locale', console.alert, tr('Analisi locale'), text, 'OK', hide_cancel_button=True)


def _ios_change_type(info):
    """Change one estimate at a time, retaining the other selection and the same WCS."""
    options = ['Stack lineare, prima dello stretch', 'Già sviluppato, con stretch',
               'Mosaico', 'Campo singolo', 'Ripristina stime automatiche']
    try:
        answer = _ios_step('Tipo di immagine', options, True)
    except _IOSBack:
        return
    linear, mosaic = info.get('linear_override'), info.get('mosaic_override')
    if answer in options[:2]:
        linear = answer == options[0]
    elif answer in options[2:4]:
        mosaic = answer == options[2]
    else:
        linear = mosaic = None
    info.update(select_frame_type(info, linear, mosaic))


def _ios_profile_pick(info, guided, back):
    while True:
        profiles = profiles_for(info)
        items = list(profiles)
        if guided:
            label = _ios_suggested_label(info)
            type_label = _ios_type_label(info)
            items = [label, type_label, 'Perché questo profilo?', _IOS_CHANGE] + items
            if back:
                items.append(_IOS_BACK)
        try:
            choice = _ios_choice('Profilo iniziale', items)
        except _IOSCancelled:
            if not guided:
                raise
            choice = _IOS_BACK
        if choice == _IOS_CHANGE or (choice == _IOS_BACK and not back):
            raise _IOSChangeSource()
        if choice == _IOS_BACK:
            raise _IOSBack()
        if guided and choice == type_label:
            _ios_change_type(info)
            continue
        if guided and choice == 'Perché questo profilo?':
            _ios_diagnosis(info)
            continue
        if guided and choice == label:
            choice = info['suggested_profile']
        return choice, profiles[choice]


def _ios_reading(info, guided, is_fits):
    stack = 'Stack lineare, prima dello stretch'
    detected = info['analysis']['default_linear'] if guided else bool(info.get('linear'))
    auto = 'Auto · ' + (tr('stack lineare') if detected else tr('già sviluppato'))
    if is_fits:
        title = 'Come è stato salvato il FITS?'
        items = ([auto] if guided else []) + [stack, 'Ha già uno stretch']
    else:
        title = 'Lettura TIFF a 16 bit'
        items = [auto, stack, 'Già sviluppato, con stretch']
    choice = _ios_step(title, items, guided, back=False)
    if guided:
        override = None if choice == auto else choice == stack
        info.update(select_frame_type(info, override, info.get('mosaic_override')))
    else:
        info['linear'] = detected if choice == auto else choice == stack
        if not is_fits:
            info['tiff_mode'] = 'linear' if info['linear'] else 'developed'
            info['tiff_auto_selected'] = choice == auto


def _ios_settings_flow(info, resume=False):
    """Picker ← reading ← profile ← mode ← module ← form. No recursive navigation."""
    is_fits = str(info.get('format', '')).upper() == 'FITS'
    tiff16 = info.get('format') == 'TIFF' and int(info.get('bits', 8)) == 16
    guided = 'analysis' in info
    has_reading = is_fits or tiff16
    step = 'read' if has_reading and not resume else 'profile'
    while True:
        if step == 'read':
            _ios_reading(info, guided, is_fits)
            step = 'profile'
        if step == 'profile':
            try:
                profile, defaults = _ios_profile_pick(info, guided, has_reading)
            except _IOSBack:
                step = 'read'
                continue
            linear = bool(info.get('linear', False))
            step = 'mode'
        if step == 'mode':
            try:
                mode = _ios_step('Modalità di elaborazione',
                                 ['Automatico', 'Personalizza', 'Modulo singolo'], guided)
            except _IOSBack:
                step = 'profile'
                continue
            step = 'module' if mode == 'Modulo singolo' else 'form'
        outputs = dict(layers=False, solve=False, compare=False, master=False, png16=tiff16)
        module = None
        options = defaults.copy()
        if step == 'module':
            modules = [k for k in _IOS_MODULES if k != 'Fondo mosaico' or options.get('mosaic')]
            try:
                module = _ios_step('Quale modulo vuoi applicare?', modules, guided)
            except _IOSBack:
                step = 'mode'
                continue
            options = single_module_options(options, linear, module)
        if mode != 'Automatico':
            chosen = _ios_form(options, outputs, linear, module, high_depth=_ios_high_depth(info),
                               allow_master=is_fits)
            if chosen is None:
                if not guided:
                    raise _IOSCancelled()
                step = 'module' if module is not None else 'mode'
                continue
            options, outputs = chosen
        return profile, mode, module, options, outputs


def _ios_initial_settings(info):
    return _ios_settings_flow(info)


def _ios_files_picker(paths):
    """Esporta copie nel selettore File e attende il risultato sul thread dello script."""
    import threading
    import time
    from objc_util import ObjCClass, ObjCInstance, create_objc_class, on_main_thread

    if ObjCClass('NSThread').isMainThread():
        raise RuntimeError(tr('Avvia lo script con ▶ nell’editor di Pythonista.'))
    done = threading.Event()
    state = {'count': 0}

    def documentPicker_didPickDocumentsAtURLs_(_self, _cmd, picker, urls):
        try:
            state['count'] = int(ObjCInstance(urls).count()) if urls else 0
        finally:
            done.set()

    def documentPickerWasCancelled_(_self, _cmd, picker):
        done.set()

    @on_main_thread
    def present():
        app = ObjCClass('UIApplication').sharedApplication()
        window = app.keyWindow()
        if not window:
            for scene in app.connectedScenes().allObjects():
                if (scene.activationState() == 0 and
                        scene.isKindOfClass_(ObjCClass('UIWindowScene'))):
                    window = next((win for win in scene.windows() if win.isKeyWindow()), None)
                    if window:
                        break
        if not window:
            raise RuntimeError(tr('Pythonista non ha una finestra attiva.'))
        presenter = window.rootViewController()
        while presenter.presentedViewController() and not presenter.presentedViewController().isBeingDismissed():
            presenter = presenter.presentedViewController()
        delegate_class = create_objc_class('SkycromeExportDelegate',
            methods=[documentPicker_didPickDocumentsAtURLs_, documentPickerWasCancelled_],
            protocols=['UIDocumentPickerDelegate'])
        urls = [ObjCClass('NSURL').fileURLWithPath_(str(path)) for path in paths]
        picker = ObjCClass('UIDocumentPickerViewController').alloc().initForExportingURLs_asCopy_(urls, True)
        if not picker:
            raise RuntimeError(tr('Il selettore File non è disponibile.'))
        delegate = delegate_class.alloc().init()
        state.update(picker=picker, delegate=delegate)
        picker.setDelegate_(delegate)
        picker.setModalPresentationStyle_(0)  # Schermo intero anche su iPad.
        presenter.presentViewController_animated_completion_(picker, True, None)

    @on_main_thread
    def visible():
        picker = state.get('picker')
        return bool(picker and (picker.presentingViewController() or picker.isBeingPresented()))

    @on_main_thread
    def release():
        picker = state.pop('picker', None)
        delegate = state.pop('delegate', None)
        if picker:
            picker.setDelegate_(None)
            if picker.presentingViewController() and not picker.isBeingDismissed():
                picker.dismissViewControllerAnimated_completion_(False, None)
            picker.release()
        if delegate:
            delegate.release()

    try:
        present()
        while not done.wait(0.6):
            if not visible() and not done.wait(0.4):
                return 0
        until = time.monotonic() + 1.5
        while visible() and time.monotonic() < until:
            time.sleep(0.1)
        return state['count']
    finally:
        release()


def _ios_save_pngs(paths):
    """Submit one PhotoKit transaction and return the confirmed prefix length."""
    import photos  # Load the Photos framework in Pythonista's classic launcher.
    from ctypes import c_void_p
    from objc_util import ObjCBlock, ObjCClass

    if ObjCClass('NSThread').isMainThread():
        raise RuntimeError(tr('Avvia lo script con ▶ nell’editor di Pythonista.'))
    library = ObjCClass('PHPhotoLibrary')
    # PHAccessLevelAddOnly = 1. Never ask for read access to verify a write.
    status = library.authorizationStatusForAccessLevel_(1)
    if status in (1, 2):  # restricted, denied
        raise PermissionError(tr('Foto non ha confermato il salvataggio.'))
    if status == 0:
        # iOS may prompt during the transaction. An app lacking the privacy
        # usage string can be terminated by iOS instead of returning an error.
        bundle = ObjCClass('NSBundle').mainBundle()
        if not bundle.objectForInfoDictionaryKey_('NSPhotoLibraryAddUsageDescription'):
            raise PermissionError(tr('Foto non ha confermato il salvataggio.'))
    nsurl = ObjCClass('NSURL')
    urls = [nsurl.fileURLWithPath_(str(path.absolute())) for path in paths]
    request = ObjCClass('PHAssetChangeRequest')
    submitted = 0

    def changes(_block):
        nonlocal submitted
        try:
            for url in urls:
                if request.creationRequestForAssetFromImageAtFileURL_(url) is None:
                    break
                submitted += 1
        except BaseException:
            # Never unwind a Python exception through an Objective-C callback.
            return

    # Keep the URLs and block alive until PhotoKit is finished. No
    # asynchronous completion calls back into a released Pythonista session.
    block = ObjCBlock(changes, restype=None, argtypes=[c_void_p])
    committed = library.sharedPhotoLibrary().performChangesAndWait_error_(block, None)
    if not committed or not submitted:
        raise OSError(tr('Foto non ha confermato il salvataggio.'))
    return submitted


def _ios_export(paths, destination=None):
    """Compatibility entry point for transfers from an existing archive."""
    return _ios_transfer(paths, destination, archived=True)


def _ios_transfer(paths, destination, *, archived):
    """Esporta i PNG in Foto o File e instrada i master FITS al selettore File."""
    import console

    pending = list(paths)
    album_complete = False
    while pending:
        pngs = [path for path in pending if path.suffix.lower() == '.png']
        if destination == 'Foto' and not pngs:
            destination = 'File'
        if destination not in ('File', 'Foto'):
            choices = ['File']
            if pngs:
                choices += ['Foto', 'Anteprima']
            if archived:
                choices.append('Conserva solo in Pythonista')
            destination = _ios_choice('Dove salvo i prodotti?', choices)
        if destination == 'Anteprima':
            # console.quicklook() with a LIST of paths makes Pythonista quit:
            # preview the final image only, as a single path.
            _ios_present('Anteprima', console.quicklook, str(pngs[0]))
        elif destination == 'Conserva solo in Pythonista':
            return 'Foto' if album_complete else 'Pythonista'
        elif destination == 'File':
            try:
                count = _ios_present('Esporta in File', _ios_files_picker, pending)
                if count == len(pending):
                    print(tr('Esportazione in File confermata da iOS.'))
                    return 'Foto' if album_complete else 'File'
                if archived:
                    print(tr('File ha confermato {} di {} prodotti. La sessione completa è '
                          'nella cartella {} di Pythonista.').format(count, len(pending), app_folder().name))
                else:
                    print(tr('File ha confermato {} di {} prodotti.').format(count, len(pending)))
                return 'Foto' if album_complete else None
            except Exception as error:
                print(tr('Esportazione in File non riuscita:'), tr(str(error)))
                _ios_present('Avviso File', console.alert, tr('File non disponibile'),
                             tr('Riprova o scegli un’altra destinazione.'), 'OK', hide_cancel_button=True)
        elif destination == 'Foto':
            try:
                count = _ios_save_pngs(pngs)
                for path in pngs[:count]:
                    print(tr('Aggiunta a Foto:'), path.name)
                    pending.remove(path)
                if count != len(pngs):
                    raise OSError(tr('Foto non ha confermato il salvataggio.'))
                album_complete = True
                if not pending:
                    return 'Foto'
                print(tr('PNG salvati in Foto. Seleziona in File la cartella per il master FITS.'))
                destination = 'File'
                continue
            except Exception as error:
                print(tr('Salvataggio in Foto non riuscito:'), tr(str(error)))
                _ios_present('Avviso Foto', console.alert, tr('Foto non disponibile'),
                             tr('Restano {} prodotti da esportare. '
                             'Verifica i permessi oppure scegli File.').format(len(pending)),
                             'OK', hide_cancel_button=True)
        destination = None
    return None


def _ios_recover(root):
    jobs = sorted((p for p in root.glob('*') if p.is_dir() and list(p.glob('*_finale.png'))),
                  key=lambda p: p.name, reverse=True)
    if not jobs:
        print(tr('Nessuna elaborazione locale disponibile.'))
        raise _IOSCancelled()
    job = root / _ios_choice_labels('Elaborazioni salvate', [p.name for p in jobs], translate=False)
    import dialogs
    files = sorted(p.name for p in job.iterdir() if p.suffix.lower() in ('.png', '.fits') and not p.name.startswith('.'))
    selection = _ios_present('Seleziona i prodotti da esportare', dialogs.list_dialog,
                             title=tr('Seleziona i prodotti da esportare'), items=files, multiple=True)
    if not selection:
        raise _IOSCancelled()
    _ios_export([job / name for name in selection])


def _ios_finish_numbers(draft):
    """Accessible numeric path using the same draft and bounds as the sliders."""
    import console
    pages = {'Livelli e contrasto':'levels'}
    pages.update((tr('Curva ')+tr(name), key) for name,key in zip(draft.titles,draft.channels))
    if draft.has_noise:
        pages['Riduzione del rumore'] = 'noise'
    while True:
        try:
            choice = _ios_choice('Rifinitura numerica', list(pages)+['Ripristina','Applica','Annulla'])
        except (_IOSCancelled, KeyboardInterrupt):
            return None
        if choice == 'Annulla':
            return None
        if choice == 'Applica':
            return draft.result()
        if choice == 'Ripristina':
            draft.reset()
            continue
        page = pages[choice]
        while True:
            rows = draft.rows(page)
            labels = [tr(title)+'   '+draft.formatted(page,i,val) for i,(title,_,_,val) in enumerate(rows)]
            try:
                label = _ios_choice(choice,labels+[_IOS_BACK])
                if label == _IOS_BACK:
                    break
                i = labels.index(label)
                title,lo,hi,val = rows[i]
                show = lambda n: draft.formatted(page,i,n).rstrip('%')
                steps = {'{:+d}   →   {}'.format(d,draft.formatted(page,i,val+d)):val+d for d in (1,-1,5,-5,10,-10)
                         if lo<=val+d<=hi}
                action = _ios_choice(title,list(steps)+['Inserisci valore…',_IOS_BACK])
                if action == _IOS_BACK:
                    continue
                if action in steps:
                    draft.set_value(page,i,steps[action])
                    continue
                msg = tr('Valore da {} a {}').format(show(lo),show(hi))
                raw = _ios_present('Valore di rifinitura',console.input_alert,tr(title),msg,show(val),'OK')
                if raw is None:
                    continue
                try:
                    parsed = float(str(raw).replace(',','.'))
                    if page=='levels' and i==1:
                        parsed = round(parsed*100,8)
                    if not lo<=parsed<=hi or not parsed.is_integer():
                        raise ValueError()
                except (ValueError,TypeError,OverflowError):
                    _ios_present('Avviso valori', console.alert, tr('Valore fuori scala'),
                                 msg, tr('Correggi'), hide_cancel_button=True)
                    continue
                draft.set_value(page,i,parsed)
            except (_IOSCancelled,KeyboardInterrupt):
                break


def _ios_finish_editor(final, previews, options):
    draft = _FinishDraft(options)
    try:
        # A non-neutral reopening must never bake the previous adjustment twice.
        if previews is None:
            if options.get('finish'):
                raise ValueError(tr('Anteprima di partenza non disponibile'))
            previews = finish_views(final)
        return _ios_present('Rifinitura', _finish_show, previews, draft)
    except (_IOSCancelled,KeyboardInterrupt):
        return None
    except Exception as error:
        _diary('AVVISO', 'rifinitura numerica: {}'.format(error))
        print(tr('Pannello non disponibile. Uso i controlli numerici.'))
        return _ios_finish_numbers(draft)


def _ios_stage_sliders(render,options):
    import console
    try:
        draft = _DevelopDraft(options,render[0].size,())
        views = (finish_views(render[0]),finish_views(render[1]))
        return _ios_present(draft.title,_finish_show,views,draft)
    except (_IOSCancelled,KeyboardInterrupt):
        return None
    except Exception as error:
        _diary('AVVISO','cursori di sviluppo: {}'.format(error))
        _ios_present('Avviso cursori',console.alert,tr('Pannello non disponibile'),
                     tr('Usa i gruppi numerici di Regolazioni avanzate.'),'OK',hide_cancel_button=True)
        return None


def _ios_layers_editor(render,progress,options,tones):
    """Reuse the existing editor and snapshot only the two display previews."""
    draft = None
    try:
        if tones:
            choice = _ios_choice('Toni del livello',['Diffuso','Stelle',_IOS_BACK])
            if choice==_IOS_BACK:
                return None
            key = 'stars_finish' if choice=='Stelle' else 'diffuse_finish'
            draft = _FinishDraft(dict(denoise_luma=0.,denoise_chroma=0.,finish=options.get(key)))
            draft.title = tr('Toni · ')+tr(choice)
        else:
            draft = _MixDraft(options,render[0].size,render[3])
        try:
            if progress.layers is None:
                if progress.tried_layers:
                    raise ValueError(tr('Anteprima di partenza non disponibile'))
                progress.layers = (finish_views(render[1]),finish_views(render[2]))
            views = progress.layers
            if tones:
                views = tuple(layer_preview(views,i,render[0].size,render[3],options,key)
                              for i in range(2))
            proposed = _ios_present(draft.title,_finish_show,views,draft)
        except Exception as error:
            if isinstance(error,_IOSCancelled):
                return None
            _diary('AVVISO','editor livelli: {}'.format(error))
            print(tr('Pannello non disponibile. Uso i controlli numerici.'))
            if not tones:
                return advanced_menu(options,_ios_choice,_ios_present,_IOSCancelled,mixer=True)
            proposed = _ios_finish_numbers(draft)
        if proposed is None or not tones:
            return proposed
        changed = dict(options)
        if 'finish' in proposed:
            changed[key] = proposed['finish']
        else:
            changed.pop(key,None)
        return changed
    except (_IOSCancelled,KeyboardInterrupt):
        return None


def _ios_review(rgb, info, staging, module, options, outputs, plate=None):
    """Ogni revisione riparte dallo stesso raster di ingresso."""
    import console

    linear = bool(info.get('linear'))
    allow_master = linear and info.get('format') == 'FITS'
    if not allow_master and outputs.get('master'):
        outputs = dict(outputs, master=False)
    master_path = staging / 'master.fits'
    png16_path = staging / 'sviluppo_16bit.png'
    saved_comparison = staging / 'confronto.png'
    destinations = {'Salva in Foto': 'Foto', 'Salva in File': 'File',
                    'Salva in Foto e in archivio': 'Foto e archivio',
                    'Salva in File e in archivio': 'File e archivio',
                    'Conserva solo in Pythonista': 'Pythonista'}
    actions = ['Anteprima finale', _IOS_FINISH, _IOS_MIX, _IOS_TONES, _IOS_ADVANCED,
               _IOS_PRESETS, 'Confronta prima e dopo', 'Esamina i livelli',
               'Regola e riprova']
    if module is None:
        actions.append('Cambia profilo')
    actions += ['Scegli prodotti da salvare', *destinations]
    if plate and plate.get('status')=='solved':
        actions.insert(1,'Esamina la mappa locale')
    guided = 'analysis' in info
    if guided:
        actions += ['Indietro ai profili', _IOS_CHANGE, _IOS_KEEP_NEXT]
        destinations[_IOS_KEEP_NEXT] = 'Pythonista e continua'
    selected_profile = None
    revision = 0
    while True:
        revision += 1
        compare_path = staging / 'confronto_{}.png'.format(revision)
        for path in (master_path, png16_path, saved_comparison, compare_path):
            if path.exists():
                path.unlink()

        import gc
        import json
        _ios_settle_dialog()
        gc.collect()
        _diary('ELABORAZIONE', json.dumps(options, sort_keys=True))
        progress = _IOSRenderProgress()
        progress.capture_raw = bool(options.get("finish"))
        # A native TIFF export always uses the same high-precision tone guide,
        # whether or not the user also wants a 16-bit copy in the output.
        products = dict(outputs, png16=True) if native_tiff_size(info) else outputs
        render = render_revision(rgb, info, options, products, staging, progress,
                                 plate=plate, processor=process_frame)
        final, report = render[0], render[-1]
        if selected_profile is not None:
            report['selected_profile'] = selected_profile
        _diary('COMPLETATA', '{} s, {} sorgenti'.format(report.get('elapsed_s', '?'), report.get('source_count')))
        for warning in report.get('warnings', []):
            if warning not in info.get('warnings', []):
                print(tr(warning))
        print(tr('Deconvoluzione:'), tr(report.get('restoration', 'spenta')))
        if report.get('psf_tiles'):
            print(tr('{} profili stellari · {} zone · FWHM mediana {:.2f} px').format(
                  report['psf_samples'],report['psf_tiles'],report['psf_fwhm_px_p10_med_p90'][1]))

        def ensure_comparison():
            """Build the before/after sheet; on failure report it and go on."""
            if compare_path.exists():
                return True
            try:
                save_preview(comparison_image(rgb, info, final, report), compare_path)
                return True
            except Exception as error:
                import traceback
                traceback.print_exc()
                if compare_path.exists():
                    compare_path.unlink()
                _diary('AVVISO', 'confronto: {}: {}'.format(type(error).__name__, error))
                _ios_present('Avviso confronto', console.alert, tr('Confronto non disponibile'),
                             '{}: {}'.format(type(error).__name__, tr(str(error))), tr('Continua'), hide_cancel_button=True)
                return False

        while True:
            try:
                action = _ios_choice('Verifica ed esporta', actions)
            except _IOSCancelled:
                if not guided:
                    raise
                raise _IOSBack() from None
            if action == _IOS_CHANGE:
                raise _IOSChangeSource()
            if action == 'Indietro ai profili':
                raise _IOSBack()
            if action in destinations:
                if outputs['compare']:
                    if ensure_comparison():
                        compare_path.replace(saved_comparison)
                    else:
                        outputs = dict(outputs, compare=False)
                return render, options, outputs, destinations[action]
            if action=='Esamina la mappa locale':
                preview = staging / 'campo_{}.png'.format(revision)
                try:
                    save_session_image(draw_map(final,plate),preview)
                    _ios_present('Mappa del campo',console.quicklook,str(preview))
                except Exception as error:
                    print(tr('Anteprima non disponibile'),tr(str(error)))
                finally:
                    if preview.exists():preview.unlink()
                continue
            if action in ('Anteprima finale', 'Esamina i livelli'):
                # One path at a time for Quick Look. Distinct filenames prevent a
                # cached thumbnail from a previous set of adjustments resurfacing.
                index = 0
                label = 'Finale'
                if action == 'Esamina i livelli':
                    layers = {'Segnale diffuso': 1, 'Stelle': 2}
                    try:
                        label = _ios_choice('Livello da ingrandire', list(layers))
                    except _IOSCancelled:
                        continue
                    index = layers[label]
                preview = staging / 'anteprima_{}_{}.png'.format(revision, index)
                try:
                    save_session_image(render[index], preview)
                    _ios_present(label, console.quicklook, str(preview))
                except Exception as error:
                    _diary('AVVISO', 'anteprima: {}'.format(error))
                    print(tr('Anteprima non disponibile:'), tr(str(error)))
                finally:
                    if preview.exists():
                        preview.unlink()
                continue
            if action in (_IOS_MIX,_IOS_TONES,_IOS_PRESETS,_IOS_ADVANCED):
                if action==_IOS_PRESETS:
                    suggested = selected_profile or info.get('selected_profile') or info.get('suggested_profile')
                    proposed = presets_menu(options,dict(info,selected_profile=suggested),
                                            _ios_choice,_ios_present,_IOSCancelled,module=module)
                elif action==_IOS_ADVANCED:
                    proposed = advanced_menu(options,_ios_choice,_ios_present,_IOSCancelled,
                                             linear=linear,module=module,
                                             sliders=lambda opt:_ios_stage_sliders(render,opt))
                else:
                    proposed = _ios_layers_editor(render,progress,options,action==_IOS_TONES)
                if proposed is not None and proposed!=options:
                    options = proposed
                    _diary('REGOLAZIONI',action)
                    break
                continue
            if action == _IOS_FINISH:
                proposed = _ios_finish_editor(final, progress.previews, options)
                if proposed is not None and proposed != options:
                    options = proposed
                    _diary('RIFINITURA', 'rumore={:g}% · toni={}'.format(
                        100 * options.get('noise_amount',1.), 'finish' in options))
                    break
                continue
            if action == 'Cambia profilo':
                profiles = profiles_for(info)
                try:
                    choices = list(profiles) + ([_IOS_CHANGE] if guided else [])
                    choice = _ios_choice('Riparti dall’originale con il profilo', choices)
                    if choice == _IOS_CHANGE:
                        raise _IOSChangeSource()
                except _IOSCancelled:
                    continue
                selected_profile = choice
                options = profiles[choice]
                break
            if action == 'Confronta prima e dopo':
                if ensure_comparison():
                    try:
                        _ios_present('Confronto', console.quicklook, str(compare_path))
                    except Exception as error:
                        print(tr('Anteprima non disponibile:'), tr(str(error)))
                        print(tr('Il confronto è in:'), compare_path)
                continue
            changed = _ios_form(options, outputs, linear, module,
                                products_only=(action == 'Scegli prodotti da salvare'),
                                high_depth=_ios_high_depth(info), allow_master=allow_master)
            if changed is None:
                continue
            proposed, outputs = changed
            if (proposed != options or (outputs['master'] and not master_path.exists())
                    or (outputs['png16'] and not png16_path.exists())):
                options = proposed
                break
        if compare_path.exists():
            compare_path.unlink()
        del render, final, report, progress
        gc.collect()


def _ios_work():
    import gc
    from pathlib import Path

    root = app_folder()
    while True:
        light = 'Modalità leggera · 1280 px'
        source = _ios_choice('Skycrome · Per i TIFF scegli File',
                             ['File', 'Foto', 'Riapri un risultato', 'Diagnostica', light, 'Lingua / Language'])
        if source == 'Lingua / Language':
            _ios_language()
            continue
        if source == 'Diagnostica':
            _ios_diagnostics(_JOURNAL[0] or _Journal(root))
            continue
        reduced = source == light
        if reduced:
            try:
                source = _ios_choice('Apertura a 1280 px', ['File', 'Foto'])
            except _IOSCancelled:
                continue
            _diary('LIMITE', '1280 px')
        _diary('SORGENTE', source)
        if source == 'Riapri un risultato':
            try:
                _ios_recover(root)
            except _IOSCancelled:
                continue
            return
        try:
            if reduced:
                again = _ios_source_session(root, source, max_side=1280)
            else:
                again = _ios_source_session(root, source)
        except _IOSChangeSource:
            _diary('CAMBIO', 'Ritorno alla scelta File o Foto')
            again = True
        if not again:
            return
        # The previous source frame and traceback are now out of scope.
        gc.collect()


def _ios_source_session(root, source, max_side=2048):
    import console
    import shutil
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as temporary:
        staging = Path(temporary)
        try:
            if max_side == 2048:
                rgb, info, stem = _ios_load(source, staging)
            else:
                rgb, info, stem = _ios_load_sized(source, staging, max_side)
            original = native_tiff_size(info)
            if max_side == 1280 and not original:
                info.setdefault('warnings', []).append(
                    'Modalità leggera. Anche il risultato ha il lato lungo limitato a 1280 px.')
        except _IOSCancelled:
            raise _IOSChangeSource() from None
        except (ValueError, SyntaxError, OSError) as error:
            _ios_present('Avviso lettura', console.alert, tr('Immagine non disponibile'),
                         tr(str(error)), tr('Cambia file o foto'), hide_cancel_button=True)
            raise _IOSChangeSource() from None
        _diary('CARICATA', '{} {} × {}, {}'.format(info.get('format'), rgb.shape[1], rgb.shape[0],
                                                  info.get('input_profile')))
        for warning in info.get('warnings', []):
            print(tr(warning))
        print(tr('Dimensioni di lavoro: {} × {} pixel').format(rgb.shape[1], rgb.shape[0]))
        if original:
            print(tr('PNG finale'), '·', '{} × {} px'.format(*original))
        if info.get('format') == 'TIFF' and _ios_high_depth(info):
            print(tr('TIFF a 16 bit. Il PNG a 16 bit è attivo. Per conservarlo scegli Salva in File.'))
        plate = try_solve_field(rgb, _ios_progress)
        info, plate = analyze_frame(rgb, info, _ios_progress, plate=plate)
        print(_ios_type_label(info), '·', _ios_suggested_label(info))
        resume = False
        while True:
            profile, mode, module, options, outputs = _ios_settings_flow(info, resume)
            # Quick Look can cache by URL. Never share preview paths between drafts.
            draft = Path(tempfile.mkdtemp(dir=str(staging), prefix='bozza_'))
            try:
                render, options, outputs, destination = _ios_review(
                    rgb, info, draft, module, options, outputs, plate)
                break
            except _IOSBack:
                shutil.rmtree(str(draft))
                resume = True
        again = destination == 'Pythonista e continua'
        if again:
            destination = 'Pythonista'
        final, starless, stars, sources, report = render
        report['png16_requested'] = bool(outputs.get('png16'))
        profile = report.get('selected_profile', profile)
        if original:
            prepare_native_export(staging / 'original.tif', rgb, info, options,
                                  outputs, draft, render, _ios_progress)
        del rgb, render
        archived = destination not in ('File', 'Foto')
        destination = destination.removesuffix(' e archivio')
        job, paths, prefix = publish_session(root if archived else None, draft, stem, profile, mode, module, info,
                                     options, outputs, plate, final, starless, stars, report)
        del starless, stars
        if archived:
            print(tr('Cartella in Pythonista: ') + root.name + '/' + job.name)
            print(tr('Per riesportare, avvia lo script e scegli “Riapri un risultato”.'))
        if destination != 'Pythonista':
            destination = _ios_transfer(paths, destination, archived=archived)
        _ios_finish_map(job, prefix, destination, outputs, plate, final, sources, archived=archived)
    return again


def _ios_finish_map(job, prefix, destination, outputs, plate, final, sources, *, archived=True):
    import console
    if not outputs['solve'] or (plate and plate.get('status')=='solved'):
        return
    if not destination:
        print(tr('Esportazione non confermata. La mappa è stata saltata.'))
        return
    choice = _ios_present('Consenso Astrometry.net', console.alert, tr('Mappa con Astrometry.net'),
        tr('Il campo non è stato risolto localmente. Per riprovare verranno inviate a nova.astrometry.net le posizioni '
        'in pixel delle sorgenti stellari e le dimensioni dell’immagine. '
        'La chiave personale serve per accedere al servizio. Procedere?'),
        tr('Invia le coordinate'), tr('Termina'), hide_cancel_button=True)
    if choice != 1:
        return
    api_key = _ios_present('Chiave Astrometry.net', console.password_alert, 'Astrometry.net',
        tr('Chiave API personale da nova.astrometry.net/api_help. Usata solo per questa richiesta.'),
        '', tr('Continua'))
    api_key = (api_key or '').strip()
    if not api_key:
        print(tr('Mappa saltata. I PNG elaborati sono disponibili.'))
        return
    try:
        _diary('FASE', 'Astrometry.net')
        annotated, calibration = annotate_online(final, sources, api_key, progress=_ios_progress)
    except Exception as error:
        print(tr('Mappa non disponibile:'), tr(str(error)))
        return
    finally:
        del api_key
    path = job / (prefix + '_mappa.png')
    save_session_image(annotated, path)
    if archived:
        save_report(job / 'astrometria.json', calibration)
    if destination != 'Pythonista':
        _ios_transfer([path], destination, archived=archived)
    else:
        print(tr('Mappa salvata nella stessa cartella in Pythonista.'))


def _ios_diagnostics(journal):
    """Nessun invio automatico. Le copie da condividere sono normali file di testo."""
    import console
    import tempfile
    from pathlib import Path

    def notice(title, message):
        _ios_present('Avviso diagnostica', console.alert, tr(title), message,
                     'OK', hide_cancel_button=True)

    # Freeze before presenting more sheets, so navigation does not pollute exports.
    last = journal.last_interruption()
    full = journal.read_text()
    while True:
        try:
            section = _ios_choice('Diagnostica', ['Ultima interruzione', 'Registro completo',
                                                   'Percorso del registro', _IOS_BACK])
        except (_IOSCancelled, KeyboardInterrupt):
            return
        if section == _IOS_BACK:
            return
        if section == 'Percorso del registro':
            print(journal.path)
            notice('Registro di Pythonista', str(journal.path) + '\n' + tr(journal.error))
            continue
        interrupted = section == 'Ultima interruzione'
        body = last if interrupted else full
        if not body.strip():
            notice(section, tr(journal.error) or (tr('Nessuna interruzione recuperabile.') if interrupted
                                            else tr('Il registro è vuoto.')))
            continue
        try:
            action = _ios_choice(section, ['Mostra', 'Copia testo', 'Salva in File (.txt)', _IOS_BACK])
            if action == _IOS_BACK:
                continue
            if action == 'Mostra':
                print(body)
                notice(section, tr('Ultima voce\n') + body.rstrip().splitlines()[-1][:270] +
                       tr('\n\nIl testo completo è nella console di Pythonista.'))
            elif action == 'Copia testo':
                import clipboard
                clipboard.set(body)
                notice(section, tr('Testo copiato negli appunti.'))
            elif action == 'Salva in File (.txt)':
                with tempfile.TemporaryDirectory() as temp:
                    path = Path(temp) / ('ultima_interruzione.txt' if interrupted else 'diagnostica.txt')
                    path.write_text(body, encoding='utf-8')
                    count = _ios_present('Esporta diagnostica', _ios_files_picker, [path])
                if count != 1:
                    notice(section, tr('Salvataggio non confermato. Puoi usare Copia testo.'))
        except (_IOSCancelled, KeyboardInterrupt):
            continue
        except Exception as error:
            notice('Diagnostica', tr('Operazione non riuscita ({}). Puoi scegliere un altro metodo.')
                   .format(type(error).__name__))


def _ios_check_previous(journal):
    """The final recorded step and peak memory are clues, not a crash report."""
    last = journal.interrupted()
    if not last:
        return None
    parts = [part.strip() for part in last.split(' | ')]
    # Translate the summary only. Keep the saved diagnostic record intact.
    where = ' '.join(tr(p) for p in parts[1:3]) if len(parts) >= 3 else last
    memory = tr(parts[-1]) if len(parts) >= 4 else ''
    message = (tr('Ultima voce registrata\n{}\n{}\n\nIl picco di memoria è cumulativo. '
               'Per recuperare il testo scegli Diagnostica e poi Ultima interruzione.')
               .format(where[:180], memory))
    print(message)
    try:
        import console
        choice = _ios_present('Avviso sessione precedente', console.alert, tr('Chiusura inattesa'), message,
                              tr('Continua'), tr('Diagnostica'), hide_cancel_button=True)
        if choice == 2:
            _ios_diagnostics(journal)
    except (_IOSCancelled, KeyboardInterrupt):
        pass
    except Exception as error:
        print(tr('Diagnostica disponibile dal menu iniziale.'), type(error).__name__)
    journal.write('ANNULLATA', 'sessione precedente segnalata')
    return message


def run_ios():
    """Avvia dal tasto ▶ dell’editor di Pythonista 3 su iPhone o iPad."""
    try:
        import dialogs
    except ImportError:
        print(tr('Skycrome · Apri questo script nell’editor di Pythonista 3 su iOS e premi ▶.'))
        return
    from pathlib import Path
    import platform
    journal = _Journal(app_folder())
    journal.archive_interruption()
    _ios_check_previous(journal)
    journal.trim()
    _JOURNAL[0] = journal
    journal.write('INIZIO', 'Skycrome {} | Python {} | NumPy {} | Pillow {} | {}'.format(
        VERSION, platform.python_version(), np.__version__, getattr(Image, '__version__', '?'),
        platform.machine()))
    if journal.error:
        print(tr(journal.error))
    try:
        _ios_work()
        journal.write('FINE')
    except (_IOSCancelled, KeyboardInterrupt):
        journal.write('ANNULLATA')
        print(tr('Annullato. Le sessioni già salvate sono disponibili in “Riapri un risultato”.'))
    except Exception as error:
        import traceback
        frames = traceback.extract_tb(error.__traceback__)[-5:]
        where = ' < '.join('{}:{}'.format(f.name, f.lineno) for f in reversed(frames))
        journal.write('ERRORE', '{}: {} | {}'.format(type(error).__name__, error, where))
        print(tr('Elaborazione interrotta:'), tr(str(error)))
        try:
            import console
            _ios_present('Errore', console.alert, tr('Elaborazione interrotta'), tr(str(error)), 'OK',
                         hide_cancel_button=True)
        except Exception:
            pass
    finally:
        _JOURNAL[0] = None


def _ios_read_frame(path, workdir):
    return _ios_read_sized(path, workdir, 2048)


def _ios_read_sized(path, workdir, max_side):
    def decode(payload):
        import ui
        return ui.Image.from_data(payload, 1.0)
    rgb, info = load_mobile_frame(path, workdir, decode, max_side=max_side)
    info.update(read_hints(path))
    return rgb, info
