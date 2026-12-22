"""Accesso facoltativo a File e Foto dal worker della WebView di Pythonista.

I selettori bloccanti usano un thread separato. Il worker seriale può smettere
di attenderli senza chiudere altri pannelli iOS o avviare una seconda scelta.
"""

from contextlib import contextmanager, nullcontext
from contextvars import copy_context
from cielo.i18n import tr
from cielo.api import native_tiff_size, retain_tiff
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import threading
import time
from zipfile import ZipFile


_PANEL = threading.Lock()
_POLL = .30
_PHOTO_TIMEOUT = 90.
_BUSY = ('Un pannello iOS è ancora aperto. Chiudilo prima di riprovare '
         'oppure importa dalla libreria di sistema.')


class Cancelled(Exception):
    """Il pannello è stato chiuso senza completare l'operazione."""


def available() -> bool:
    """Check capabilities without presenting a sheet or requesting an asset."""
    try:
        from console import open_in
        from dialogs import pick_document
        from objc_util import ObjCClass, on_main_thread
        from photos import pick_asset
        from ui import Image
    except (ImportError, OSError, AttributeError, RuntimeError):
        return False
    return all(callable(func) for func in (open_in, pick_document, ObjCClass,
               on_main_thread, pick_asset, getattr(Image, 'from_data', None)))


def _pool():
    # Il worker rimane vivo per tutta la sessione. Rilascia gli oggetti
    # temporanei di Objective-C sul thread che li ha creati a ogni operazione.
    try:
        from objc_util import autoreleasepool
    except ImportError:
        return nullcontext()
    return autoreleasepool()


@contextmanager
def _panel():
    """Un solo pannello nativo, anche dopo un riavvio in Pythonista."""
    if not _PANEL.acquire(blocking=False):
        raise RuntimeError(_BUSY)
    thread = threading.current_thread()
    try:
        # main.py ricarica skymobile. Un eventuale selettore ancora in attesa
        # della versione precedente non conosce il nuovo lock.
        if any(getattr(t, '_skycrome_panel', False) for t in threading.enumerate()):
            raise RuntimeError(_BUSY)
        thread._skycrome_panel = True
        try:
            yield
        finally:
            del thread._skycrome_panel
    finally:
        _PANEL.release()


@contextmanager
def _worker():
    if not available():
        raise RuntimeError('I selettori nativi richiedono Pythonista su iPhone o iPad.')
    from objc_util import ObjCClass
    from cielo.ui import pythonista
    if ObjCClass('NSThread').isMainThread():
        raise RuntimeError('Il selettore va avviato fuori dal thread grafico di iOS.')
    try:
        with _pool():
            yield pythonista
    except (pythonista._IOSCancelled, KeyboardInterrupt):
        raise Cancelled('Operazione annullata.') from None
    except ImportError as error:
        raise RuntimeError('Un componente di Pythonista non è disponibile.') from error
    except (ValueError, RuntimeError) as error:
        # The classic presenter already retries after sheet transitions.
        if any(s in str(error).lower() for s in ('already being presented', 'animation')):
            raise RuntimeError('Il selettore iOS non si è aperto. Chiudi gli altri pannelli '
                               'e riprova oppure usa l’interfaccia classica.') from error
        raise


def _run_picker(ios, source, done, abandoned, reply):
    """Il thread del selettore non trattiene sessione, raster o cartella temporanea."""
    try:
        with _panel(), _pool():
            if source == 'photo':
                from photos import pick_asset as pick
                label, options = 'Foto', dict(title=tr('Scegli la foto astronomica'))
            else:
                from dialogs import pick_document as pick
                label, options = 'File', dict(types=['public.data'])

            def choose():
                # Anche per eventuali tentativi dopo un'animazione UIKit.
                if abandoned.is_set():
                    raise Cancelled('Scelta annullata.')
                return pick(**options)

            selected = ios._ios_present('Selettore ' + label, choose)
            if not abandoned.is_set():
                reply['selected'] = selected
            del selected
    except (Exception, KeyboardInterrupt) as error:
        reply['error'] = error.with_traceback(None)
    finally:
        done.set()


def _pick(ios, source, progress):
    # Il pannello iOS non consente interruzioni forzate. Se la richiesta è
    # superata, il worker si sgancia e il risultato tardivo viene ignorato.
    done, abandoned = threading.Event(), threading.Event()
    reply = {}
    checkpoint = getattr(progress, 'checkpoint', None)
    thread = threading.Thread(target=copy_context().run, name='Skycrome · selettore iOS',
                              args=(_run_picker, ios, source, done, abandoned, reply), daemon=True)
    thread.start()
    try:
        while not done.wait(_POLL):
            if checkpoint is not None:
                checkpoint()
        if checkpoint is not None:
            checkpoint()
        if 'error' in reply:
            raise reply.pop('error')
        if 'selected' not in reply:
            raise RuntimeError('Il selettore iOS si è interrotto.')
        return reply.pop('selected')
    finally:
        abandoned.set()


def _read_selection(ios, source, staging, side, progress):
    label = 'File' if source == 'file' else 'Foto'
    progress('Scegli l’immagine in ' + label + '…')
    start = time.monotonic()
    selected = _pick(ios, source, progress)
    if callable(getattr(progress, 'selected', None)):
        progress.selected(time.monotonic() - start)
    if selected is None or (source == 'file' and not selected):
        raise Cancelled('Scelta in ' + label + ' annullata.')
    if source == 'file':
        progress('Selettore File chiuso · decodifica del file…')
        path = Path(os.fsdecode(selected))
        rgb, info = ios._ios_read_sized(path, staging, side)
        if native_tiff_size(info):
            retain_tiff(path, staging.parent, info)
        from . import preferences
        personal = preferences.match(path, info)
        if personal:
            info = dict(info, _private_vote=personal)
        return rgb, info, path.stem
    progress('Selettore Foto chiuso · trasferimento della foto…')
    if selected.media_type != 'image':
        raise ValueError('Seleziona una fotografia statica.')

    selected_path = None

    def decode(path, directory, max_side=side):
        nonlocal selected_path
        # load_photo_asset arriva qui solo a stream chiuso, con la versione
        # modificata della foto. Conserva il fallback e i codec della classica.
        progress('Trasferimento da Foto completato · decodifica dell’immagine…')
        selected_path = path
        return ios._ios_read_sized(path, directory, max_side)

    rgb, info = ios.load_photo_asset(selected, staging, decode, max_side=side)
    if native_tiff_size(info):
        # A failed copy must never activate the decoder's 8-bit iOS fallback.
        retain_tiff(selected_path, staging.parent, info)
    return rgb, info, 'Foto'


def load(source: str, staging: Path, side: int, progress) -> tuple:
    """Return the classic float raster, metadata and stem without a WebView re-encode."""
    if source not in ('file', 'photo'):
        raise ValueError('Scegli File o Foto.')
    if type(side) is not int or not 128 <= side <= 2560:
        raise ValueError('Il lato di lavoro deve essere fra 128 e 2560 pixel.')
    with _worker() as ios:
        staging = Path(staging)
        staging.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=str(staging), prefix='ingresso-') as folder:
            rgb, info, stem = _read_selection(ios, source, Path(folder), side, progress)
            progress('Decodifica completata · rilascio delle risorse di importazione…')
    if side == 1280 and not native_tiff_size(info):
        info.setdefault('warnings', []).append(
            'Modalità leggera. Anche il risultato ha il lato lungo limitato a 1280 px.')
    progress('Immagine caricata · {} × {} px'.format(rgb.shape[1], rgb.shape[0]))
    return rgb, info, stem


def _write_photos(ios, paths, abandoned, reply):
    """Keep the native lock and PNGs until PhotoKit releases the transaction."""
    try:
        with _panel(), _pool(), TemporaryDirectory(prefix='skycrome-photo-') as work:
            batch = []
            for path in paths:
                if abandoned.is_set():
                    return
                # The export session may end or time out during an iOS prompt.
                # A private link keeps the PNG alive without decoding/re-encoding.
                staged = Path(work) / path.name
                try:
                    os.link(path, staged)
                except (AttributeError, NotImplementedError, OSError):
                    shutil.copyfile(path, staged)
                batch.append(staged)
            if abandoned.is_set():
                return
            count = 0
            try:
                count = ios._ios_save_pngs(batch)
                if count != len(batch):
                    raise OSError('Salvataggio non confermato.')
            except Exception as error:
                raise OSError('Foto ha confermato {} di {} immagini. Verifica i permessi '
                              'prima di riprovare.'.format(count, len(paths))) from error
    except (Exception, KeyboardInterrupt) as error:
        reply['error'] = error.with_traceback(None)


def _save_photos(ios, paths):
    if any(p.suffix.lower() != '.png' for p in paths):
        raise ValueError('Per Foto seleziona solo PNG. Per gli altri prodotti scegli File.')
    abandoned, reply = threading.Event(), {}
    thread = threading.Thread(target=copy_context().run, name='Skycrome · Foto',
                              args=(_write_photos, ios, paths, abandoned, reply), daemon=True)
    thread.start()
    try:
        thread.join(_PHOTO_TIMEOUT)
        if thread.is_alive():
            raise TimeoutError('Foto non ha ancora confermato il salvataggio. '
                               'Controlla la galleria prima di riprovare.')
        if 'error' in reply:
            raise reply.pop('error')
    finally:
        abandoned.set()


def _open_in(ios, paths):
    from console import open_in

    def send(path):
        if not ios._ios_present('Condivisione', open_in, str(path)):
            raise Cancelled('Condivisione annullata o nessuna app compatibile.')

    if len(paths) == 1:
        send(paths[0])
        return
    # Pythonista accepts only one file per Open In sheet. Stream the products
    # to disk, avoiding full-size image copies in the WebView and Python heap.
    with TemporaryDirectory() as work:
        bundle = Path(work) / 'Skycrome.zip'
        with ZipFile(bundle, 'w') as archive:
            for path in paths:
                archive.write(path, path.name)
        send(bundle)


def share(paths: list[Path], destination: str) -> None:
    """Export the selected products once, without starting the classic UI loop."""
    if destination not in ('file', 'photo', 'share'):
        raise ValueError('Scegli File, Foto o Condividi.')
    selected = [Path(p).absolute() for p in paths]
    if not selected:
        raise ValueError('Seleziona almeno un prodotto.')
    if any(path.is_symlink() or not path.is_file() for path in selected):
        raise OSError('Uno dei prodotti selezionati non è disponibile.')
    if (len({p.name.casefold() for p in selected}) != len(selected)
            or any('\\' in p.name for p in selected)):
        raise ValueError('Controlla i nomi dei file selezionati.')
    with _worker() as ios:
        if destination == 'photo':
            return _save_photos(ios, selected)
        with _panel():
            if destination == 'share':
                return _open_in(ios, selected)
            count = ios._ios_present('Esporta in File', ios._ios_files_picker, selected)
            if not count:
                raise Cancelled('Esportazione annullata.')
            if count != len(selected):
                raise OSError('File ha confermato {} di {} prodotti.'.format(count, len(selected)))
