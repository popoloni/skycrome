"""Memoria di una sola scheda di Skycrome con Chromium headless e la demo NGC 2174.

Eseguire su Linux con Playwright, Chromium e psutil
    python mobile-tests/browser_memory.py --output browser_memory.json

CHROME può indicare il binario locale. Il test esclude il server Python e
Playwright dai contatori del browser. Non richiede connessioni esterne.
"""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import platform
import signal
from statistics import median
import subprocess
import sys
import tempfile
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, Error as PlaywrightError
import psutil


ROOT = Path(__file__).resolve().parents[1]
VIEW = dict(width=393, height=852)
GAMMA = '#controlPane input[data-key="finish.gamma"]'
EDITS = (1.08, .93, 1.04, .98, 1.06, 1.02, .97, .92, 1.0)
TIMEOUT = 120000
SAMPLE_S = .25
IDLE_MS = 2500
MIB = 1024**2


@contextmanager
def local_server():
    """Mantiene il token di sessione nel processo del test."""
    with tempfile.TemporaryDirectory() as work:
        env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                   MKL_NUM_THREADS='1', TMPDIR=work, TEMP=work, TMP=work)
        cmd = [sys.executable, '-Bu', 'mobile-app/main.py', '--no-browser',
               '--root', str(Path(work) / 'archivio')]
        with subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE,
                              text=True) as proc:
            try:
                url = proc.stdout.readline().strip()
                if urlsplit(url).hostname != '127.0.0.1':
                    raise RuntimeError('Avvio del servizio locale non riuscito.')
                yield url
            finally:
                if proc.poll() is None:
                    if os.name == 'posix':
                        proc.send_signal(signal.SIGINT)
                    else:
                        proc.terminate()
                    try:
                        proc.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()


def owned_browser(browser):
    """La radice è quella della sessione CDP appena creata, mai un processo per nome."""
    session = browser.new_browser_cdp_session()
    try:
        info = session.send('SystemInfo.getProcessInfo')['processInfo']
        pid, = [item['id'] for item in info if item['type']=='browser']
    finally:
        session.detach()
    root = psutil.Process(pid)
    if os.getpid() not in {p.pid for p in root.parents()}:
        raise RuntimeError('Impossibile verificare il processo avviato dal test.')
    return root


def snapshot(root):
    """Della stessa famiglia di processi conta RSS e PSS una sola volta per PID."""
    rss = pss = count = 0
    proportional = True
    for process in [root] + root.children(recursive=True):
        try:
            if not process.is_running() or process.status()==psutil.STATUS_ZOMBIE:
                continue
            try:
                values = process.memory_full_info()
            except (psutil.AccessDenied, PermissionError, NotImplementedError):
                values = process.memory_info()
            rss += values.rss
            if not hasattr(values, 'pss'):
                proportional = False
            else:
                pss += values.pss
            count += 1
        except (psutil.NoSuchProcess, FileNotFoundError, ProcessLookupError):
            # Chromium può terminare un processo di servizio durante la lettura.
            continue
    if not count:
        raise RuntimeError('Processo del browser non disponibile.')
    return dict(rss_mib=rss/MIB, pss_mib=pss/MIB if proportional else None, processes=count)


@contextmanager
def monitor(root):
    samples, errors = [], []
    stop = Event()

    def collect():
        try:
            while not stop.is_set():
                samples.append((monotonic(),snapshot(root)))
                stop.wait(SAMPLE_S)
        except Exception as error:
            errors.append(error)

    thread = Thread(target=collect, daemon=True)
    thread.start()
    try:
        yield samples
    finally:
        stop.set()
        thread.join()
    if errors:
        raise errors[0]


def js_metrics(devtools):
    result = {}
    try:
        usage = devtools.send('Runtime.getHeapUsage')
        result['js_heap_used_mib'] = round(usage['usedSize']/MIB, 3)
        result['js_heap_total_mib'] = round(usage['totalSize']/MIB, 3)
    except PlaywrightError:
        pass
    try:
        counters = devtools.send('Memory.getDOMCounters')
        result['dom_nodes'] = counters['nodes']
        result['documents'] = counters['documents']
    except PlaywrightError:
        pass
    return result


def wait_ready(page, previous):
    """Aspetta il PNG preciso della nuova revisione, non il primo frame interattivo."""
    page.wait_for_function("""seq => {
        const im = document.querySelector('#exact');
        const status = document.querySelector('#status')?.dataset.stage;
        if (status === 'error') throw Error('Errore di sviluppo');
        return document.body.dataset.ready==='true' && status==='ready' &&
            Number(document.body.dataset.revision)>seq && im?.complete &&
            im.naturalWidth===1536 && im.naturalHeight===864 && im.getClientRects().length>0;
    }""",arg=previous, timeout=TIMEOUT)
    response = page.request.get(page.url+'api/state')
    try:
        if not response.ok:
            raise RuntimeError('Stato del server non disponibile.')
        state = response.json()
    finally:
        response.dispose()
    seq = int(page.locator('body').get_attribute('data-revision'))
    if (not state['demo'] or state['error'] or state['busy'] or state['discarded']
            or state['seq']!=seq or state['result']['seq']!=seq):
        raise RuntimeError('La revisione visualizzata non corrisponde al risultato.')
    return state


def checkpoint(page, devtools, samples, first, label, idle_ms=IDLE_MS):
    # Nessuna garbage collection forzata. Campioni di riposo a fine finestra.
    page.wait_for_timeout(idle_ms)
    end = len(samples)
    block = samples[first:end]
    tail = [row for stamp,row in block if stamp >= monotonic()-1.5]
    if len(tail) < 2:
        raise RuntimeError('Campioni di memoria insufficienti per il periodo di riposo.')
    result = dict(stage=label, idle_ms=idle_ms, samples=len(block), idle_samples=len(tail),
                  processes=tail[-1]['processes'], **js_metrics(devtools))
    for key in ('rss_mib','pss_mib'):
        vals = [row[key] for _,row in block]
        result[key] = (round(median(r[key] for r in tail),2)
                       if all(r[key] is not None for r in tail) else None)
        result['peak_'+key] = round(max(vals),2) if None not in vals else None
    print(label, result, flush=True)
    return result


def run(browser, url):
    root = owned_browser(browser)
    page = browser.new_page(viewport=VIEW, is_mobile=True, has_touch=True, device_scale_factor=1)
    errors = []
    page.on('pageerror', lambda error: errors.append(type(error).__name__))
    devtools = page.context.new_cdp_session(page)
    rows = []
    with monitor(root) as samples:
        # Una scheda vuota già aperta include il costo base del renderer.
        rows.append(checkpoint(page,devtools,samples,0,'about:blank'))
        first = len(samples)
        page.goto(url)
        state = wait_ready(page, 0)
        slider = page.locator(GAMMA)
        slider.wait_for(state='visible',timeout=TIMEOUT)
        backend = page.evaluate("""() => {
            const gl = document.querySelector('#photo').getContext('webgl2');
            if (!gl) return 'Canvas 2D';
            const ext = gl.getExtension('WEBGL_debug_renderer_info');
            return gl.getParameter(ext?.UNMASKED_RENDERER_WEBGL || gl.RENDERER);
        }""")
        rows.append(dict(checkpoint(page,devtools,samples,first,'demo'),
                         revision=state['seq'], cached=state['result']['cached']))
        for number, gamma in enumerate(EDITS,1):
            first = len(samples)
            previous = state['seq']
            slider.fill(format(gamma, 'g'))
            state = wait_ready(page, previous)
            result = state['result']
            if (state['seq']!=previous+1 or result['cached'] or
                    result['recipe']['options']['finish']['gamma']!=gamma or
                    float(slider.input_value())!=gamma):
                raise RuntimeError('La modifica di gamma non è stata applicata.')
            rows.append(dict(checkpoint(page,devtools,samples,first,'edit_'+str(number)),
                             revision=state['seq'], gamma=gamma, cached=False))
        rows.append(checkpoint(page,devtools,samples,len(samples),'idle', idle_ms=7000))
        if errors or len(browser.contexts)!=1 or len(page.context.pages)!=1:
            raise RuntimeError('Sessione non valida o errori JavaScript.')
    for row in rows:
        for index,label in ((0,'blank'),(1,'demo')):
            for key in ('rss_mib','pss_mib','js_heap_used_mib'):
                a,b = row.get(key), rows[index].get(key)
                if a is not None and b is not None:
                    row[f'delta_{label}_{key}'] = round(a-b,3)
    return dict(version=state['version'],engine=state['engine'],platform=platform.system(),
                architecture=platform.machine(),chrome=browser.version,renderer=backend,
                viewport=VIEW,device_scale_factor=1,field='NGC2174',size=[1536,864],
                method='Una scheda di Chromium headless, senza ricaricare la pagina. '
                       'Le nove variazioni di gamma attendono il PNG definitivo e una pausa. '
                       'I valori a riposo sono le mediane degli ultimi 1,5 s di ogni pausa. '
                       'La pausa finale aggiunge 7 s dopo la nona modifica, senza forzare la '
                       'raccolta della memoria. I delta usano come basi la scheda vuota o la demo. '
                       'RSS somma anche pagine condivise più volte. PSS ripartisce il costo fra tutti i processi che le condividono. '
                       'I picchi campionati possono perdere eventi brevi. Il processo Python, '
                       'il driver Playwright e la memoria di un dispositivo iOS sono esclusi. '
                       'La memoria heap JavaScript della pagina è già inclusa nel totale.',
                sample_count=len(samples),
                median_sample_interval_ms=round(1000*median(b[0]-a[0] for a,b in zip(samples,samples[1:])),2),
                snapshots=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    with local_server() as url, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get('CHROME') or None,
                headless=True, args=['--use-angle=swiftshader','--enable-unsafe-swiftshader'])
        try:
            report = run(browser,url)
        finally:
            browser.close()
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n', encoding='utf8')


if __name__ == '__main__':
    main()
