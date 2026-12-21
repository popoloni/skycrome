"""Memoria residente del solo server Python di Skycrome in una sessione riutilizzata.

Dalla radice del progetto con psutil installato per il solo test
    python mobile-tests/memory.py --cono stacked.webp --orione IMG_6083.TIF --out memory.json

Esegue le chiamate HTTP su loopback. Non avvia il browser e non misura
WebView, GPU, selettori nativi, client di misura o salvataggio in archivio.
"""

import argparse
from contextlib import contextmanager
from hashlib import sha256
from http.client import HTTPConnection
from importlib.metadata import version
import io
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
from time import perf_counter as clock, sleep
from urllib.parse import urlencode, urlsplit

from PIL import Image

try:
    import psutil
except ImportError:
    raise SystemExit('Per la sola misura della memoria installa psutil.') from None


ROOT = Path(__file__).resolve().parents[1]
INTERVAL = .025
COOLDOWN = .40
MIB = 1024**2
LAYERS = {'final':'finale', 'diffuse':'senza_stelle', 'stars':'stelle_ridotte'}


class Monitor:
    def __init__(self, pid):
        self.process = psutil.Process(pid)
        self.samples = []
        self.stop = Event()
        self.thread = Thread(target=self.sample, daemon=True)

    def sample(self):
        try:
            while not self.stop.is_set():
                self.samples.append((clock(), self.process.memory_info().rss/MIB))
                self.stop.wait(INTERVAL)
        except psutil.NoSuchProcess:
            return

    def idle(self):
        # Lascia uscire il gestore HTTP e completare la raccolta del worker.
        sleep(COOLDOWN)
        return round(median(rss for _,rss in self.samples[-6:]), 2)


class Client:
    def __init__(self, url):
        self.url = urlsplit(url)
        if self.url.hostname != '127.0.0.1' or self.url.scheme != 'http':
            raise RuntimeError('Avvio del servizio locale non riuscito.')

    def request(self, route, payload=None, stream=None):
        headers = {}
        data = None
        if stream is not None:
            data = stream
            headers = {'Content-Type':'application/octet-stream',
                       'Content-Length':str(os.fstat(stream.fileno()).st_size)}
        elif payload is not None:
            data = json.dumps(payload, allow_nan=False).encode()
            headers = {'Content-Type':'application/json'}
        conn = HTTPConnection(self.url.hostname, self.url.port, timeout=90)
        try:
            conn.request('POST' if data is not None else 'GET', self.url.path+route, data, headers)
            response = conn.getresponse()
            body = response.read()
            if response.status != 200:
                raise RuntimeError(f'HTTP {response.status} · {route.split("/")[0]}')
            return body if route.startswith('media/') else json.loads(body)
        finally:
            conn.close()

    def completed(self, seq):
        deadline = clock() + 180
        while clock() < deadline:
            status = self.request('api/state')
            if status.get('error'):
                raise RuntimeError(status['error'])
            if not status['busy']:
                if (status['seq'] != seq or status['result']['seq'] != seq or
                        status['result']['cached'] or status['discarded']):
                    raise RuntimeError('Risultato non definitivo o revisione saltata.')
                return status['result']
            sleep(.075)
        raise TimeoutError('Sviluppo non concluso entro il tempo del test.')


@contextmanager
def local_server():
    with tempfile.TemporaryDirectory() as work:
        env = os.environ.copy()
        env.update(OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
                   OMP_NUM_THREADS='1', VECLIB_MAXIMUM_THREADS='1', BLIS_NUM_THREADS='1',
                   TMPDIR=work, TEMP=work, TMP=work)
        cmd = [sys.executable, '-Bu', 'mobile-app/main.py', '--no-browser',
               '--root', str(Path(work)/'archivio')]
        child = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, text=True)
        monitor = Monitor(child.pid)
        monitor.thread.start()
        try:
            # L'URL include la chiave temporanea. Non registrarlo nel resoconto.
            yield Client(child.stdout.readline().strip()), monitor
        finally:
            monitor.stop.set()
            monitor.thread.join()
            if child.poll() is None:
                if os.name == 'posix':
                    child.send_signal(signal.SIGINT)
                else:
                    child.terminate()
            try:
                child.wait(timeout=8)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            child.stdout.close()


def measure(client, monitor, target, side, cycle, path, previous, contrast):
    start = clock()
    first = len(monitor.samples)
    if previous is None:
        query = urlencode(dict(side=side, name=path.name))
        with path.open('rb') as src:
            response = client.request('api/upload?'+query, stream=src)
    else:
        recipe = dict(previous['recipe'])
        if contrast:
            recipe['options'] = dict(recipe['options'], finish=dict(contrast=contrast))
        response = client.request('api/render', dict(frame=previous['frame'], recipe=recipe))
    queued = clock()
    result = client.completed(response['seq'])
    ready = clock()
    media = result['media']
    if not set(media).issuperset((*LAYERS, 'original')):
        raise RuntimeError('Anteprime incompiute.')
    # Scarica ciascuna anteprima una volta. Calcola i controlli in questo
    # processo, tenendo la decodifica fuori dal tempo di trasferimento.
    hashes = {}
    transferred = 0
    received = ready
    for name in sorted(media):
        before = clock()
        body = client.request('media/'+media[name])
        received += clock()-before
        transferred += len(body)
        if name in LAYERS:
            with Image.open(io.BytesIO(body)) as image:
                if image.mode != 'RGB' or image.format != 'PNG':
                    raise RuntimeError('Atteso PNG RGB.')
                hashes[LAYERS[name]] = sha256(image.tobytes()).hexdigest()
                size = image.size
        del body
    idle = monitor.idle()
    samples = monitor.samples[first:]
    row = dict(cycle=cycle, field=target, side=side, size=list(size),
               step='upload' if previous is None else ('contrast' if contrast else 'reset'),
               contrast=contrast, seq=response['seq'], profile=result['recipe']['profile'],
               n_media=len(media), bytes_media=transferred,
               request_s=round(queued-start, 3), ready_s=round(ready-start, 3),
               worker_s=result['seconds'], with_media_s=round(received-start, 3),
               samples=len(samples), peak_mib=round(max(v for _,v in samples),2),
               idle_mib=idle)
    print(f"{row['seq']:02d} {target} {side} {row['step']} {contrast or ''} · "
          f"{row['with_media_s']} s · picco {row['peak_mib']} MiB · fine {idle} MiB",
          flush=True)
    return result, hashes, row


def run(cone, orion, cycles):
    guided = json.loads((ROOT/'evidenze/guidata_250.json').read_text(encoding='utf8'))
    historic = {item['analysis']['target']:item for item in guided
                if item['file'] in ('stacked.webp','IMG_6083.TIF')}
    rows, reference = [], {}
    started = clock()
    with local_server() as (client, monitor):
        status = client.request('api/state')
        startup = round(clock()-started,3)
        initial = monitor.idle()
        for cycle in range(1,cycles+1):
            # Il medesimo processo serve entrambi i formati a entrambe le taglie.
            for side in (1280,2048):
                for target, path in (('NGC2264',cone), ('M42',orion)):
                    auto = None
                    for contrast in (None, 6, -6, 0):
                        result, hashes, row = measure(client, monitor, target, side, cycle,
                                                       path, auto, contrast)
                        key = f'{target}_{side}'
                        if auto is None:
                            auto = result
                            reference.setdefault(key, hashes)
                        if not contrast:
                            if hashes != reference[key]:
                                raise AssertionError('I livelli sono cambiati dopo il ripristino.')
                            if side == 2048:
                                ref = historic[target]
                                if any(v != ref['sha256'][k] for k,v in hashes.items()):
                                    raise AssertionError('Risultato diverso dal riferimento 2.5.0.')
                            row['auto_identical'] = True
                        elif hashes['finale'] == reference[key]['finale']:
                            raise AssertionError('Il contrasto non ha modificato il risultato.')
                        rows.append(row)
        final = client.request('api/state')
        samples = list(monitor.samples)
        if final['completed'] != len(rows) or final['discarded']:
            raise AssertionError('Conteggio delle revisioni incoerente.')
    summary = []
    for side in (1280,2048):
        for target in ('NGC2264','M42'):
            block = [r for r in rows if r['field']==target and r['side']==side]
            load = [r for r in block if r['step']=='upload']
            edits = [r for r in block if r['step']!='upload']
            idle = [r['idle_mib'] for r in block if r['step']=='reset']
            summary.append(dict(field=target, side=side, size=block[0]['size'],
                                peak_mib=max(r['peak_mib'] for r in block),
                                idle_after_reset_mib=idle,
                                median_upload_to_media_s=round(median(r['with_media_s'] for r in load),3),
                                median_edit_to_media_s=round(median(r['with_media_s'] for r in edits),3)))
    intervals = [(b[0]-a[0])*1000 for a,b in zip(samples,samples[1:])]
    return dict(version=status['version'], engine=status['engine'], server_only=True,
                platform=platform.system()+' '+platform.machine(),
                python=platform.python_version(), numpy=version('numpy'),
                pillow=version('Pillow'), psutil=psutil.__version__, blas_threads=1,
                method='Un solo server locale senza browser. RSS campionata sul PID del server. '
                       'Esclusi client di misura, WebView, GPU, selettori nativi ed esportazione. '
                       'Ogni ciclo cambia fotogramma, applica contrasto finale +6 e −6, poi ripristina '
                       'il profilo. Le durate con trasferimento includono tutte le anteprime, la '
                       'richiesta e l’attesa del risultato finale, senza decodifica del client. '
                       'La RSS a riposo è la mediana delle ultime sei misure dopo 400 ms di pausa. '
                       'I picchi campionati possono sottostimare massimi molto brevi.',
                interval_ms=INTERVAL*1000, median_interval_ms=round(median(intervals),2),
                max_interval_ms=round(max(intervals),2), samples=len(samples),
                startup_s=startup, initial_mib=initial, peak_mib=round(max(r for _,r in samples),2),
                cycles=cycles, completed=final['completed'], discarded=final['discarded'],
                equality='Confronto RGB degli strati finale, diffuso e stellare a ogni ripristino '
                         'e ricarica. Con limite 2048 anche confronto con la 2.5.0.',
                summary=summary, auto_sha256=reference, events=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cono', type=Path, required=True)
    parser.add_argument('--orione', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--cycles', type=int, default=3)
    args = parser.parse_args()
    if args.cycles < 1:
        parser.error('Serve almeno un ciclo.')
    report = run(args.cono, args.orione, args.cycles)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report['summary'],ensure_ascii=False,indent=2),flush=True)


if __name__ == '__main__':
    main()
