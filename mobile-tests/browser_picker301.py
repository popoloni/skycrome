"""Regressione Foto con tocchi su Chromium, layout iPad e server Skycrome reale.

python mobile-tests/browser_picker301.py --m33 IMG_1661.jpeg --output selettore.json
CHROME può indicare il percorso di Chromium. Le finestre iOS sono simulate.
"""
import argparse
from contextlib import closing, contextmanager
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
from threading import Event, Thread
from types import SimpleNamespace
from unittest.mock import patch

from playwright.sync_api import sync_playwright
from latency import GAMMA

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]
from skymobile import host, native, session


class Picker:
    """Simula soltanto le risposte di photos.pick_asset e del selettore del SO."""
    def __init__(self, path):
        self.path = path
        self.entered, self.release = Event(), Event()
        self.requests, self.read = [], []
        self.thread = None

    def choose(self, **kwargs):
        from threading import current_thread
        self.thread = current_thread()
        call = len(self.requests)
        self.requests.append(call)
        if call == 0:
            self.entered.set()
            assert self.release.wait(90)
        if call == 1:  # Chiusura normale senza scelta.
            return None

        def stream(original):
            self.read.append((call, original))
            data = BytesIO(self.path.read_bytes())
            data.uti = 'public.jpeg'
            return data
        return SimpleNamespace(media_type='image', get_image_data=stream)


@contextmanager
def local_app(picker):
    objc = SimpleNamespace(ObjCClass=lambda name: SimpleNamespace(isMainThread=lambda:False))
    modules = dict(photos=SimpleNamespace(pick_asset=picker.choose), objc_util=objc)
    with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules, modules), \
            patch.object(native, 'available', return_value=True):
        root = Path(tmp)
        old = session._Journal(root)
        old.write('INIZIO', 'prova-interruzione-301')
        old.write('FASE', 'Scegli l’immagine in Foto…')
        with closing(session.Session(root)) as app, host.make_server(app) as server:
            listener = Thread(target=server.serve_forever, args=(.05,), daemon=True)
            listener.start()
            try:
                yield app, server.url
            finally:
                picker.release.set()
                server.shutdown()
                listener.join(5)


def run(page, url, app, picker):
    checks, errors, uploads = [], [], []
    page.on('pageerror', lambda e:errors.append(str(e)))
    page.on('request', lambda r:uploads.append(r.url) if '/api/upload?' in r.url else None)
    page.set_default_timeout(10000)
    loc = page.locator
    tap = lambda s: loc(s).tap()
    select = lambda label: loc('#content').get_by_text(label,exact=True).tap()
    state = lambda: app.call('state', {})

    def verify(title):
        checks.append(title)
        print('OK', title, flush=True)

    def ready(previous=-1):
        page.wait_for_function("""n=> document.querySelector('#status').dataset.stage==='error' ||
          (document.body.dataset.ready==='true' && Number(document.body.dataset.revision)>n &&
           document.querySelector('#status').dataset.stage==='ready' &&
           document.querySelector('#exact').complete && document.querySelector('#exact').naturalWidth>0)""",
            arg=previous, timeout=90000)
        assert loc('#status').get_attribute('data-stage')=='ready', loc('#message').inner_text()
        return int(loc('body').get_attribute('data-revision'))

    def choose_web(path):
        tap('#open')
        with page.expect_file_chooser() as chooser:
            select('Foto')
        assert chooser.value.element.get_attribute('id')=='photos'
        assert not loc('#loading').is_visible() and not state()['busy']
        chooser.value.set_files(path)

    def choose_native():
        tap('#open')
        select('Foto con Pythonista')

    def final_digest():
        data = app.media(state()['result']['media']['final']).read_bytes()
        return sha256(data).hexdigest()

    page.goto(url)
    initial = ready()
    assert state()['demo'] and state()['native']
    loc('#sheet').wait_for()
    tap('#close')
    tap('#status')
    journal = loc('#content pre').inner_text()
    assert journal.count('prova-interruzione-301')==1, journal
    tap('#close')
    verify('Il pannello include una sola copia della sessione interrotta')

    choose_web([])
    page.wait_for_timeout(200)
    if loc('#sheet').is_visible():
        tap('#close')
    assert not uploads and not picker.requests and ready()==initial
    assert not loc('#loading').is_visible() and loc('#save').is_enabled()
    verify('Chiusura di Foto senza selezione, nessun invio o blocco')

    choose_web(str(picker.path))
    rev = ready(initial)
    assert len(uploads)==1 and not picker.requests
    frame = state()['frame']
    desc = app.call('describe', dict(frame=frame))
    assert (desc['target'],desc['width'],desc['height'])==('M33',1290,1290)
    m33 = final_digest()
    verify('Foto apre M33 dal selettore della pagina con il motore reale')

    # La richiesta può essere ancora in viaggio al momento del tocco.
    first, resume, stopped, rejected = Event(), Event(), Event(), Event()
    original = app.call

    def held_pick(action, payload):
        if action=='pick':
            first.set()
            assert resume.wait(20)
            try:
                return original(action, payload)
            except RuntimeError:
                rejected.set()
                raise
        reply = original(action, payload)
        if action=='cancel':
            stopped.set()
        return reply

    with patch.object(app, 'call', held_pick):
        try:
            choose_native()
            assert first.wait(5)
            loc('#cancel').tap(timeout=1500)
            loc('#loading').wait_for(state='hidden', timeout=650)
            assert stopped.wait(3)
        finally:
            resume.set()
        assert rejected.wait(3)
    assert not picker.requests and ready()==rev and state()['frame']==frame
    verify('X attiva prima della conferma del server, nessuna apertura tardiva')

    # Ritarda la risposta HTTP dopo che il motore ha ricevuto il comando.
    # L’interfaccia deve tornare operativa a prescindere dal tempo di ritorno.
    received, release = Event(), Event()

    def paused(action, payload):
        reply = original(action, payload)
        if action=='cancel':
            received.set()
            assert release.wait(25)
        return reply

    with patch.object(app, 'call', paused):
        try:
            choose_native()
            assert picker.entered.wait(5)
            page.wait_for_selector('#cancel:visible:enabled')
            page.evaluate("""() => {
              const box=document.getElementById('loading');
              document.getElementById('cancel').addEventListener('click', () => {
                const t=performance.now();
                const observer=new MutationObserver(() => {
                  if(box.hidden){window.hideTime=performance.now()-t; observer.disconnect()}
                });
                observer.observe(box,{attributes:true,attributeFilter:['hidden']});
              },{capture:true,once:true});
            }""")
            tap('#cancel')
            loc('#loading').wait_for(state='hidden', timeout=650)
            dismiss = page.evaluate('window.hideTime')
            assert dismiss is not None and dismiss < 500, dismiss
            assert received.wait(3)
            assert loc('#save').is_enabled() and loc('#open').is_enabled()
            loc(GAMMA).fill('1.12')
            page.wait_for_selector('#photo:visible', timeout=1200)
            assert picker.thread.is_alive()
        finally:
            release.set()
    verify('X chiude il caricamento e Gamma risponde mentre la risposta di annullamento è sospesa')

    edited = ready(rev)
    assert state()['frame']==frame
    assert state()['result']['recipe']['options']['finish']['gamma']==1.12
    assert picker.thread.is_alive() and not picker.read
    verify('Lo sviluppo definitivo termina anche con il vecchio pannello ancora bloccato')

    choose_web(str(picker.path))
    current = ready(edited)
    assert state()['frame']!=frame and final_digest()==m33 and len(uploads)==2
    assert picker.thread.is_alive()
    current_frame = state()['frame']
    picker.release.set()
    picker.thread.join(5)
    page.wait_for_timeout(350)
    assert not picker.thread.is_alive() and not picker.read
    assert ready()==current and state()['frame']==current_frame
    verify('Riapertura con Foto e scarto della selezione nativa tardiva prima della lettura')

    choose_native()
    page.wait_for_function("()=>!document.querySelector('#loading').offsetWidth && !document.querySelector('#open').disabled")
    assert len(picker.requests)==2 and not picker.read and ready()==current
    assert state()['frame']==current_frame
    verify('Annullamento normale dal selettore Pythonista, ultima immagine conservata')

    choose_native()
    ready(current)
    assert picker.read==[(2,False)]
    assert state()['frame']!=current_frame and final_digest()==m33
    assert not errors, errors
    verify('Riapertura con Pythonista, PNG finale identico e nessuna eccezione JavaScript')
    return dict(checks=checks, click_to_hidden_ms=round(dismiss,2), sha256_m33=m33,
                viewport=page.viewport_size, simulated='Selettori, ambiente iOS e attese HTTP')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--m33', type=Path, required=True)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    picker = Picker(args.m33.resolve(strict=True))
    with patch.dict(os.environ, SKYCROME_LANG='it'), local_app(picker) as (app, url), sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROME'),
                                     args=['--disable-webgl','--disable-gpu'])
        try:
            page = browser.new_page(viewport=dict(width=834,height=1194), is_mobile=True,has_touch=True,locale='it-IT')
            result = run(page, url, app, picker)
            result['chromium'] = browser.version
            print('Chiusura X in', result['click_to_hidden_ms'], 'ms')
            if args.output:
                args.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        finally:
            browser.close()
