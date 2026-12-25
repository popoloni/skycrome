"""Skycrome 3. One source, one running operation, at most one waiting revision.

The HTTP threads only submit work or read immutable references. A superseded
revision exits at the next progress checkpoint. It can never become current.
"""
from collections import deque
from contextlib import ExitStack
from pathlib import Path
import gc
import json
import secrets
import shutil
import tempfile
import threading
import time

from PIL import Image
from cielo import api
from cielo.i18n import get_language, preferred_language, set_language, use_language
from .diagnostics import _Journal, _journal_memory, complete_log
from .model import Frame
from . import native

VERSION = '3.2.0-beta6'
DEMO = Path(__file__).resolve().parents[1] / 'demo'
LAYERS = ('final', 'diffuse', 'stars')
NO_PRODUCTS = dict(compare=False, layers=False, png16=False, master=False, solve=False)
UI_EVENTS = ('ready', 'idle-commit', 'unchanged', 'timeout', 'preview-off', 'error')


class Superseded(Exception):
    pass


def _id():
    return secrets.token_hex(10)


def _ticket(value):
    if value is not None and (not isinstance(value, str) or len(value) != 24 or
                              any(ch not in '0123456789abcdef' for ch in value)):
        raise ValueError('Identificatore di apertura non valido.')
    return value


def _clean(value):
    """Normalize scalar metadata only, never serialize the image arrays."""
    return json.loads(json.dumps(value, default=lambda n: n.item(), allow_nan=False))


class Session:
    def __init__(self, root=None, *, browser_only=False):
        self.root = Path(root) if root is not None else api.app_folder()
        self.root.mkdir(parents=True, exist_ok=True)
        self.scratch = tempfile.TemporaryDirectory(prefix='skycrome-live-')
        self.work = Path(self.scratch.name)
        self.cv = threading.Condition()
        self.language = None
        self.frame, self.frame_id, self.result = None, None, None
        self.queue = self.running = None
        self.closed = False
        self.seq = self.discarded = self.completed = 0
        # A browser can cancel before an upload has reached the Python queue.
        self.withdrawn = deque(maxlen=64)
        self.entries, self.files, self.saved = deque(), {}, {}
        self.downloads = None
        self.log = _Journal(self.root)
        notice = self.log.interrupted()
        if notice:
            self.log.archive_interruption()
        self.log.trim()
        self.log.write('INIZIO', 'Skycrome ' + VERSION + ' · motore ' + api.VERSION)
        # A Pythonista process on Mac can expose iOS modules even when
        # the editor and its file pickers are running in Safari.
        self.browser_only = browser_only
        self.status = dict(version=VERSION, engine=api.VERSION, native=self._native_panels(),
                           frame=None, seq=0, kind='', busy=False, cancellable=False, message='',
                           error='', result=None, notice=notice, saved=None, ticket=None)
        self.thread = threading.Thread(target=self._worker, name='Skycrome', daemon=True)
        self.thread.start()

    def _native_panels(self):
        return not self.browser_only and native.available()

    def close(self):
        with self.cv:
            self.closed = True
            self.queue = None
            self.cv.notify_all()
        # The launcher restores Pythonista's modules when this returns. Wait on
        # the script thread, outside the lock, until cleanup and FINE have run.
        if threading.current_thread() is not self.thread:
            self.thread.join()

    def display_language(self, hint=None):
        with self.cv:
            if self.language is None:
                self.language = preferred_language(self.root, hint)
            return self.language

    def media(self, key):
        with self.cv:
            # Only the annotation changes. Keep the confirmed image, recipe,
            # preview history and outstanding render queue entirely intact.
            if (self.result and key == self.result[0]['media'].get('map')
                    and self.language != self.map_language):
                use_language(self.language)
                final = self.files[self.result[0]['media']['final']]
                path = self.files[key].parent / ('map-' + self.language + '.png')
                if not path.exists():
                    with Image.open(final) as image:
                        self.frame.map([image]).save(path, format='PNG', compress_level=1)
                return path
            return self.files.get(key) or self.saved.get(key)

    def _submit(self, kind, payload):
        with self.cv:
            if self.closed:
                raise RuntimeError('Sessione terminata.')
            ticket = _ticket(payload.get('ticket'))
            if ticket is not None and ticket in self.withdrawn:
                raise RuntimeError('Apertura già annullata.')
            # Only a provisional render may be superseded. A share already
            # refers to saved files, and an export carries its own recipe.
            if self.status['busy'] and self.status['kind'] != 'render':
                raise RuntimeError('Attendi la conclusione dell’operazione corrente.')
            self.seq += 1
            if self.queue:
                self.discarded += 1
            self.queue = (self.seq, kind, payload)
            self.status.update(seq=self.seq, busy=True, kind=kind, error='', ticket=ticket,
                               cancellable=bool(payload.get('native')),
                               message='Preparazione…', saved=None)
            if kind == 'render':
                # Use only the validated percentage, including a reset to neutral.
                green = payload['recipe']['options'].get('advanced', {}).get('suppress_green', 0)
                self.log.write('RENDER', f'Revisione {self.seq} · Riduci verde {green}%')
            self.cv.notify()
            return dict(seq=self.seq)

    def upload(self, path, side, ticket=None):
        if side not in (1280,2048):
            raise ValueError('Dimensione non valida.')
        folder = Path(tempfile.mkdtemp(dir=str(self.work)))
        try:
            target = folder / Path(path).name
            shutil.move(str(path), str(target))
            return self._submit('load', dict(path=target, side=side, ticket=ticket))
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise

    def _check(self, seq):
        if self.closed or self.seq != seq:
            raise Superseded()

    def _worker(self):
        try:
            while True:
                with self.cv:
                    self.cv.wait_for(lambda:self.closed or self.queue is not None)
                    if self.closed:
                        return
                    seq, kind, data = self.queue
                    self.queue = None
                    self.running = seq
                try:
                    use_language(self.display_language())
                    self._perform(seq, kind, data)
                except (Superseded, native.Cancelled) as exc:
                    if isinstance(exc, native.Cancelled):
                        self.log.write('ANNULLATA', str(exc) or kind)
                    with self.cv:
                        self.discarded += 1
                        if seq == self.seq:
                            self.status.update(busy=False, cancellable=False, message='Annullato', kind='cancel')
                except Exception as exc:
                    message = ('Memoria insufficiente. Riprova a 1280 px.' if isinstance(exc,MemoryError)
                               else str(exc)[:320] or 'Operazione non riuscita.')
                    if kind=='online' and not data.get('annotated'):
                        message = 'Astrometry.net non ha restituito una mappa. Controlla chiave e connessione.'
                    self.log.write('AVVISO', kind + ' · ' + type(exc).__name__ + ' · ' + message)
                    with self.cv:
                        if seq == self.seq:
                            self.status.update(busy=False,cancellable=False,error=message,message='')
                finally:
                    if kind=='load' and 'path' in data:
                        shutil.rmtree(data['path'].parent, ignore_errors=True)
                    # Foto already consumed the files and drained its own
                    # autorelease pool. Never run global Python finalizers on
                    # this background thread immediately after that handoff.
                    photo = data.get('destination') == 'photo'
                    data.clear()
                    if not photo:
                        gc.collect()
                    if kind in ('load', 'export', 'share', 'online'):
                        self.log.write('RIPOSO', 'Risorse temporanee rilasciate')
                    self.running = None
        finally:
            self.frame = self.result = None
            self.log.write('FINE','Skycrome ' + VERSION)
            self.scratch.cleanup()

    def _deliver(self, paths, destination, progress):
        progress('Foto · invio dei PNG…' if destination=='photo' else 'Apertura della destinazione…')
        native.share(paths, destination)
        self.log.write('CONDIVISA', destination)

    def _perform(self, seq, kind, data):
        started = time.monotonic()
        wait_s = 0.
        def checkpoint():
            with self.cv:
                self._check(seq)

        def selected(elapsed):
            nonlocal wait_s
            wait_s = elapsed

        def progress(msg):
            with self.cv:
                self._check(seq)
                self.status.update(message=str(msg))
            self.log.write('FASE', str(msg))
        progress.checkpoint = checkpoint
        progress.selected = selected

        if kind == 'share':
            self._deliver(data['paths'], data['destination'], progress)
            with self.cv:
                self._check(seq)
                self.status.update(message='Operazione completata',busy=False)
            return
        frame = self.frame
        demo = False
        stage = Path(tempfile.mkdtemp(dir=str(self.work)))
        keep = False
        try:
            if kind=='load':
                checkpoint()
                if frame is not None:
                    frame.park(self.work)
                source, side = data.get('source'), data['side']
                progress('Lettura della foto…' if source else 'File ricevuto dalla pagina · decodifica…')
                demo = source=='demo'
                if source in ('file','photo'):
                    rgb, info, stem = native.load(source,stage,side,progress)
                    frame = Frame.from_rgb(rgb,info,stem,progress)
                    del rgb, info
                else:
                    path = DEMO / 'NGC2174.png' if demo else data['path']
                    frame = Frame.load(path,stage,side,progress)
                    # Uploaded files are already private. Take ownership before
                    # the HTTP upload directory is destroyed.
                    if api.native_tiff_size(frame.info):
                        path.replace(stage / 'original.tif')
                original = api.native_tiff_size(frame.info)
                if original:
                    frame.native_path = stage / 'original.tif'
                    if not frame.native_path.is_file():
                        raise ValueError('TIFF originale non disponibile. Riapri il file.')
                    self.log.write('TIFF', '{} × {} px · anteprima {} × {} px'.format(
                        *original, *frame.info['working_size']))
                meta = frame.describe()
                profile = meta['suggested']
                recipe = dict(profile=profile, linear=None, mosaic=None, module=None,
                              options=meta['profiles'][profile])
                frame_id = _id()
                progress('Sviluppo automatico…')
            else:
                recipe = data['recipe']
                frame_id = self.frame_id
                demo = self.status.get('demo', False)
            self._check(seq)
            if kind in ('export','online'):
                self._export(seq,kind,frame,recipe,stage,data,progress)
                return
            # The packaged example has precomputed PNGs only for the first view.
            # Exports never use the example cache. They always run the full engine.
            cache = False
            if demo and kind == 'load' and data['side']==2048 and (DEMO/'sample.json').is_file():
                preset = json.loads((DEMO/'sample.json').read_text(encoding='utf-8'))
                cache = (preset['profile']==profile and preset['options']==recipe['options']
                         and all((DEMO/(k+'.png')).is_file() for k in LAYERS))
            if cache:
                with ExitStack() as stack:
                    images = [stack.enter_context(Image.open(DEMO/(k+'.png'))) for k in LAYERS]
                    render = tuple(im.convert('RGB') for im in images) + ([],{})
            else:
                render = frame.render(recipe, NO_PRODUCTS, stage, progress)
            progress('Preparazione dei livelli…')
            images = dict(zip(LAYERS,render[:3]))
            images['original'] = frame.original(recipe.get('linear'))
            if frame.plate.get('status')=='solved':
                images['map'] = frame.map(render)
            media, paths = {}, {}
            for name, image in images.items():
                self._check(seq)
                file = stage/(name+'.png')
                if cache and name in LAYERS:
                    file = DEMO/(name+'.png')
                else:
                    image.save(str(file),format='PNG',compress_level=1)
                key = _id()+'.png'
                paths[key] = file
                media[name] = key
            duration = round(time.monotonic()-started-wait_s,3)
            result = _clean(dict(seq=seq,frame=frame_id,recipe=recipe,media=media,seconds=duration,
                                selection_seconds=round(wait_s,3),
                                warnings=render[-1].get('warnings',[]),cached=cache))
            with self.cv:
                self._check(seq)
                if kind == 'load':
                    # Preview history rotates on every edit. Only swap the
                    # retained TIFF after the new load and render both succeed.
                    if frame.native_path is not None:
                        frame.native_path = frame.native_path.replace(self.work / (frame_id + '.tif'))
                    previous = getattr(self.frame, 'native_path', None)
                    if previous is not None:
                        try:
                            previous.unlink(missing_ok=True)
                        except OSError:
                            pass  # The session scratch directory owns it until close.
                    self._expire_downloads()
                self.frame, self.frame_id = frame, frame_id
                self.files.update(paths)
                self.result = (result, render[3], render[4])
                self.map_language = get_language()
                self.status.update(busy=False,frame=frame_id,result=result,demo=demo,
                                   message='Sviluppo completato')
                self.entries.append((stage,paths))
                self.completed += 1
                keep = True
                # Allow time for any in-flight image requests from the last view.
                while len(self.entries) > 2:
                    old, keys = self.entries.popleft()
                    for key in keys:
                        self.files.pop(key,None)
                    shutil.rmtree(old, ignore_errors=True)
            timing = 'Revisione {} · elaborazione {:.3f} s'.format(seq,duration)
            if wait_s:
                timing += ' · selezione {:.3f} s'.format(wait_s)
            self.log.write('VISTA', timing)
        finally:
            if not keep:
                shutil.rmtree(stage, ignore_errors=True)

    def _export(self, seq, kind, frame, recipe, stage, data, progress):
        outputs = data['outputs']
        result, sources, report = self.result
        progress('Preparazione del salvataggio…')
        full = data['native']
        if full:
            # Always use the current recipe's high-precision tone reference,
            # even if the user requests only the final 8-bit PNG.
            render = frame.render(recipe,dict(outputs, png16=True),stage,progress)
            info, options = frame.resolve(recipe)
            api.prepare_native_export(frame.native_path, frame.rgb, info, options,
                                      outputs, stage, render, progress)
            with self.cv:
                self._check(seq)
                self.status.update(cancellable=False)
        elif (result['recipe'] != recipe or result['cached'] or outputs['png16'] or
                outputs['master'] or outputs['compare'] or kind=='online'):
            render = frame.render(recipe,outputs,stage,progress)
        else:
            # Reload *lossless* display layers from the confirmed revision, never
            # a browser canvas, a resized image or the provisional GPU preview.
            with ExitStack() as stack:
                images = [stack.enter_context(Image.open(self.media(result['media'][k]))) for k in LAYERS]
                render = tuple(im.convert('RGB') for im in images) + (sources, report)
        if kind=='online':
            annotated, calibration = api.annotate_online(render[0],render[3],data.pop('key'),progress)
            data['annotated'] = True
        archive, destination = data['archive'], data.get('destination')
        progress('Scrittura dell’archivio…' if archive else 'Preparazione dei file…')
        # A direct export lives only for the duration of this operation. The
        # browser and individual-file picker need one longer-lived set of URLs.
        root = self.root if archive else (None if destination else self.work)
        job, paths, prefix = frame.publish(recipe,outputs,stage,render,root)
        del render  # release full-size layers before presenting a native panel
        try:
            if kind=='online':
                path = job/(prefix+'_mappa_online.png')
                api.save_session_image(annotated,path)
                del annotated
                if archive or not destination:
                    api.save_report(job/'astrometria.json',calibration)
                paths.append(path)
            if archive:
                self.log.write('SALVATA',job.name)
            if destination:
                # The publisher returns the final PNG and only the requested
                # images/master. JSON reports stay out of direct transfers.
                self._deliver(paths,destination,progress)
            with self.cv:
                self._check(seq)
                self._expire_downloads()
                saved = None
                if destination:
                    message = ('Esportazione completata e salvata in archivio' if archive
                               else 'Esportazione completata')
                else:
                    saved = self._products(job)
                    if archive:
                        message = 'Salvato in '+self.root.name
                    else:
                        self.downloads = job
                        saved.update(temporary=True,folder='')
                        message = 'File pronti'
                self.status.update(busy=False,saved=saved,message=message)
        finally:
            if not archive and not destination and job != self.downloads:
                shutil.rmtree(job, ignore_errors=True)

    def _expire_downloads(self):
        """Invalidate only temporary product links, never previews or archives."""
        if self.downloads is not None:
            for key, path in list(self.saved.items()):
                if path.parent == self.downloads:
                    del self.saved[key]
            shutil.rmtree(self.downloads, ignore_errors=True)
            self.downloads = None

    def _products(self, job):
        links = []
        for f in sorted(job.iterdir(),key=lambda f:('_finale.' not in f.name,f.name)):
            if (not f.is_file() or f.is_symlink() or f.name.startswith('.') or
                    f.suffix.lower() not in ('.png','.fits','.json')):
                continue
            key = _id()+f.suffix
            self.saved[key] = f
            links.append(dict(id=key,name=f.name,size=f.stat().st_size))
        while len(self.saved)>256:
            del self.saved[next(iter(self.saved))]
        return dict(folder=job.name,files=links)

    def _jobs(self):
        for d in self.root.iterdir():
            if (not d.name.startswith('.') and not d.is_symlink() and d.is_dir()
                    and any(p.is_file() and not p.is_symlink() for p in d.glob('*_finale.png'))):
                yield d

    def _presets(self,action,payload,frame):
        folder = self.root/'Preset'
        recipe = payload['recipe']
        info, options = frame.resolve(recipe)
        module = recipe.get('module')
        if action=='example':
            return dict(options=api.example_settings(options,payload.get('target')))
        warnings = []
        rows = api.list_presets(info,folder=folder,warnings=warnings)
        old = next((p for p in rows if p['id']==payload.get('id')),None)
        if payload.get('id') and not old:
            raise ValueError('Preset non trovato.')
        if action=='apply':
            if not old:
                raise ValueError('Seleziona un preset.')
            return dict(options=api.apply_preset(options,info,old,module,payload.get('extras',False)))
        if action=='store':
            if old and payload.get('confirm') is not True:
                raise ValueError('Conferma la sostituzione del preset.')
            api.save_preset(options,info,payload.get('name'),payload.get('scope'),payload.get('family'),
                            folder=folder,module=module,replace=old)
        if action=='delete':
            if not old or payload.get('confirm') is not True:
                raise ValueError('Conferma la rimozione del preset.')
            api.delete_preset(old,folder=folder)
        if action in ('store','delete'):
            rows = api.list_presets(info,folder=folder)
        return dict(presets=[{k:v for k,v in p.items() if k!='options'} for p in rows],
                    warnings=warnings,tags=list(api.preset_hints(info)))

    def call(self,action,payload):
        if not isinstance(payload,dict):
            raise ValueError('Richiesta non valida.')
        with self.cv:
            if self.closed:
                raise RuntimeError('Sessione terminata.')
            if action=='state':
                return dict(self.status,completed=self.completed,discarded=self.discarded)
            if action=='ui':
                # Late WebView events are diagnostic only. Never accept arbitrary
                # text, URLs, filenames or error objects from the browser here.
                event, seq = payload.get('event'), payload.get('seq')
                if (set(payload) != {'event','seq'} or event not in UI_EVENTS
                        or type(seq) is not int or not 0 <= seq <= 2147483647):
                    raise ValueError('Richiesta non valida.')
                self.log.write('UI', f'Revisione {seq} · {event}')
                return dict(ok=True)
            if action=='language':
                if set(payload) != {'code'}:
                    raise ValueError('Richiesta non valida.')
                try:
                    set_language(payload['code'], self.root)
                except OSError as error:
                    raise RuntimeError('Impossibile salvare la lingua') from error
                self.language = payload['code']
                return dict(language=self.language)
            if action=='diagnostics':
                last = self.log.last_interruption()
                text = complete_log(self.log.read_text(),last)
                file=self.work/'Skycrome_diagnostica.txt'
                draft=file.with_suffix('.tmp')
                draft.write_text(text,encoding='utf-8')
                draft.replace(file)
                self.files['diagnostica.txt']=file
                return dict(log=text,last=last,path=str(self.log.path),
                            memory=_journal_memory(),completed=self.completed,discarded=self.discarded)
            if action=='archive':
                return dict(jobs=sorted((d.name for d in self._jobs()),reverse=True))
            if action=='products':
                job = next((d for d in self._jobs() if d.name==payload.get('folder')),None)
                if job is None:
                    raise ValueError('Sessione non disponibile.')
                return self._products(job)
            if action=='share':
                ids=payload.get('ids')
                destination=payload.get('destination')
                if not self._native_panels() or destination not in ('file','share','photo'):
                    raise ValueError('Destinazione non disponibile.')
                # The diary has its own ID. Never include it with other files.
                if ids==['diagnostica.txt'] and destination=='file' and 'diagnostica.txt' in self.files:
                    return self._submit('share',dict(paths=[self.files['diagnostica.txt']],destination='file'))
                if not isinstance(ids,list) or not ids or not all(isinstance(k,str) and k in self.saved for k in ids):
                    raise ValueError('Seleziona i prodotti da condividere.')
                paths=[self.saved[k] for k in ids]
                if destination=='photo':
                    paths=[p for p in paths if p.suffix.lower()=='.png']
                    if not paths:
                        raise ValueError('Seleziona almeno un PNG.')
                return self._submit('share',dict(paths=paths,destination=destination))
            if action in ('demo','pick'):
                side=payload.get('side',2048)
                if side not in (1280,2048):
                    raise ValueError('Lato non valido.')
                source='demo' if action=='demo' else payload.get('source')
                if action=='pick' and (not self._native_panels() or source not in ('file','photo')):
                    raise ValueError('Usa il selettore del browser.')
                return self._submit('load',dict(source=source,side=side,ticket=payload.get('ticket')))
            if action=='cancel':
                if 'seq' in payload:
                    # Reject delayed taps once publishing or native handoff has begun.
                    if (type(payload['seq']) is int and self.seq == payload['seq']
                            and self.status['busy'] and self.status['cancellable']
                            and self.status['kind'] in ('export','online')):
                        self.log.write('ANNULLATA', 'Esportazione TIFF')
                        self.seq += 1
                        self.queue = None
                        self.status.update(seq=self.seq, busy=False, cancellable=False,
                                           kind='cancel', message='Annullato', error='')
                    return dict(seq=self.seq)
                ticket = _ticket(payload.get('ticket'))
                if ticket is not None:
                    if ticket not in self.withdrawn:
                        self.withdrawn.append(ticket)
                    if ticket != self.status['ticket']:
                        # The transfer hasn't arrived yet or a newer selection won.
                        return dict(seq=self.seq)
                if self.status['busy'] and self.status['kind'] in ('load','render'):
                    self.log.write('ANNULLATA', 'Richiesta utente · ' + self.status['kind'])
                    if self.queue:
                        self.discarded+=1
                    if self.queue and 'path' in self.queue[2]:
                        shutil.rmtree(self.queue[2]['path'].parent,ignore_errors=True)
                    self.seq+=1
                    self.queue=None
                    self.status.update(seq=self.seq,busy=False,kind='cancel',message='Annullato',error='')
                return dict(seq=self.seq)
            frame=self.frame
            if not frame or payload.get('frame')!=self.frame_id:
                raise RuntimeError('La foto è cambiata. Riapri la vista.')
            if action=='describe':
                return _clean(frame.describe(payload.get('linear'),payload.get('mosaic')))
            if not isinstance(payload.get('recipe'),dict):
                raise ValueError('Specificare le regolazioni.')
            if action in ('presets','apply','store','delete','example'):
                return self._presets(action,payload,frame)
            if action in ('render','export','online'):
                info, options = frame.resolve(payload['recipe'])
                recipe = dict(payload['recipe'],options=options)
                data=dict(recipe=recipe)
                if action!='render':
                    data['outputs']=frame._outputs(info,payload.get('outputs',{}))
                    # Preserve archive-only calls from the previous web client.
                    archive = payload.get('archive', 'destination' not in payload)
                    if type(archive) is not bool:
                        raise ValueError('Richiesta non valida.')
                    data['archive'] = archive
                    can_native = getattr(frame, 'native_path', None) is not None
                    full = payload.get('native', can_native)
                    if type(full) is not bool or (full and not can_native):
                        raise ValueError('Risoluzione originale non disponibile per questa immagine.')
                    data['native'] = full
                    if 'destination' in payload:
                        dest = payload['destination']
                        if dest not in ('file','photo','share') or not self._native_panels():
                            raise ValueError('Destinazione non disponibile.')
                        if dest == 'photo' and data['outputs']['master']:
                            raise ValueError('Per Foto seleziona solo PNG. Per gli altri prodotti scegli File.')
                        data['destination'] = dest
                if action=='online':
                    if (payload.get('confirm') is not True or not isinstance(payload.get('key'),str)
                            or not payload['key'].strip()):
                        raise ValueError('Conferma l’invio delle posizioni e indica una chiave.')
                    data['key']=str(payload['key']).strip()
                return self._submit(action,data)
            raise ValueError('Comando sconosciuto.')
