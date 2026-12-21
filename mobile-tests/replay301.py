"""Ripete il percorso del diario del 21 dicembre, senza dipendenze iOS.

Da una shell con psutil, eseguire in due processi nuovi, con gli stessi file.
  python -B mobile-tests/replay301.py --root ../sky300 --m33 IMG_1661.jpeg --orione IMG_6083.TIF --out prima.json
  python -B mobile-tests/replay301.py --m33 IMG_1661.jpeg --orione IMG_6083.TIF --reference prima.json --out dopo.json

Il server usa il vero worker. Solo i pannelli nativi sono simulati. I tempi
di attesa inseriti dal test sono espliciti. La memoria non include iOS o GPU.
Il diario non riportava i quattro valori di fusione: qui cambia l'opacità stelle.
"""

import argparse
from contextlib import closing
from hashlib import sha256
from http.client import HTTPConnection
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import resource
import re
import sys
import tempfile
from threading import Event, Thread, current_thread, main_thread
from types import SimpleNamespace
from time import perf_counter as clock, sleep
from unittest.mock import patch
from urllib.parse import urlencode

import psutil

MIB = 1024**2
PROCESS = psutil.Process()
PAUSE = .25
SAMPLE = .01
OPACITY = (80, 60, 40, 70)


def rss():
    return round(PROCESS.memory_info().rss/MIB, 2)


def high_water():
    units = MIB if sys.platform == 'darwin' else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/units, 2)


def digest(path):
    result = sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            result.update(chunk)
    return result.hexdigest()


def require(ok, message):
    if not ok:
        raise AssertionError(message)


def upload(server, path):
    conn = HTTPConnection('127.0.0.1', server.server_port, timeout=60)
    with closing(conn), path.open('rb') as stream:
        query = urlencode(dict(side=2048, name=path.name))
        conn.request('POST', server.base+'api/upload?'+query, stream,
                     {'Content-Type':'application/octet-stream',
                      'Content-Length':str(path.stat().st_size)})
        response = conn.getresponse()
        reply = json.loads(response.read())
        require(response.status == 200, reply)
        return reply


def exercise(args):
    sys.path[:0] = [str(args.root/'mobile-app'), str(args.root)]
    from skymobile import host, session
    from cielo.ui import pythonista
    names = {'photo':args.m33, 'file':args.orione}
    events = []
    calls = []
    cancelled = False
    shared = []

    def photo_data(original):
        require(original is False, 'Attesa la copia modificata in Foto')
        stream = names['photo'].open('rb')
        stream.uti = 'public.jpeg'
        return stream

    def picker(source):
        start = clock()
        sleep(PAUSE)
        calls.append(dict(source=source, cancel=cancelled, rss_mib=rss(),
                          wait_s=round(clock()-start, 3)))
        if cancelled:
            return None
        if source=='photo':
            return SimpleNamespace(media_type='image', get_image_data=photo_data)
        return str(names['file'])

    def share(paths):
        require(paths and all(p.is_file() for p in paths),
                'Condivisione non valida')
        sleep(PAUSE)
        shared.append(len(paths))
        return len(paths)

    def unexpected(*args, **kwargs):
        raise AssertionError('Operazione iOS non prevista nel test')

    # Si sostituiscono solo le funzioni del sistema operativo. Restano attivi
    # i percorsi effettivi native.load, native.share e il selettore del worker.
    ns_thread = SimpleNamespace(isMainThread=lambda: current_thread() is main_thread())
    modules = dict(console=SimpleNamespace(open_in=unexpected),
                   dialogs=SimpleNamespace(pick_document=lambda **kw: picker('file')),
                   photos=SimpleNamespace(pick_asset=lambda **kw: picker('photo'),
                                          create_image_asset=unexpected),
                   ui=SimpleNamespace(Image=SimpleNamespace(from_data=unexpected)),
                   objc_util=SimpleNamespace(ObjCClass=lambda name: ns_thread,
                                             on_main_thread=lambda func:func))

    def step(tag, action, **data):
        samples = []
        end = Event()

        def sample():
            while not end.is_set():
                samples.append(rss())
                end.wait(SAMPLE)

        thread = Thread(target=sample, daemon=True)
        thread.start()
        index = len(calls)
        start = clock()
        try:
            seq = (upload(server, args.m33) if action=='upload'
                   else app.call(action, data))['seq']
            while clock() - start < 240:
                with app.cv:
                    state = app.call('state', {})
                    if not state['busy'] and app.running is None:
                        break
                sleep(.01)
            else:
                raise TimeoutError('Worker bloccato in '+tag)
            elapsed = clock()-start
        finally:
            end.set()
            thread.join()
        require(state['seq']==seq and not state['error'], state.get('error') or tag)
        view = state['result']
        require(view and (action not in ('pick','render','demo','upload') or
                          cancelled or view['seq']==seq), 'Risultato non valido in '+tag)
        hashes = {key:digest(app.media(token)) for key,token in view['media'].items()}
        if action=='export':
            for item in state['saved']['files']:
                if item['name'].lower().endswith('.png'):
                    suffix = re.sub(r'^.*_\d{8}_\d{6}_\d{6}_', '', item['name'])
                    hashes['export/'+suffix] = digest(app.media(item['id']))
            require(sum(k.startswith('export/') for k in hashes)==6, 'Esportazione incompleta')
        sleep(.1)
        desc = app.call('describe', dict(frame=state['frame']))
        row = dict(step=tag, seq=seq, target=desc['target'], work_px=[desc['width'],desc['height']],
                   matches=desc['matches'], profile=view['recipe']['profile'],
                   elapsed_s=round(elapsed,3), peak_sample_mib=max(samples or [rss()]),
                   idle_mib=rss(), high_water_mib=high_water(), png_sha256=hashes)
        if len(calls)>index:
            row.update(picker=calls[-1], excluding_picker_s=round(elapsed-calls[-1]['wait_s'],3))
        if view['seq']==seq:
            row['view_s']=view['seconds']
            if 'selection_seconds' in view:
                measured = view['selection_seconds']
                row['reported_picker_s'] = measured
                if action=='pick':
                    require(measured >= PAUSE-.001, 'Attesa del pannello assente')
                    require(view['seconds']+measured <= elapsed+.01, 'Attesa conteggiata due volte')
                else:
                    require(measured==0, 'Attesa attribuita a una vista senza selettore')
        events.append(row)
        print(tag, desc['target'], row['elapsed_s'], row['peak_sample_mib'], row['idle_mib'],
              row.get('picker',''), flush=True)
        return state

    with tempfile.TemporaryDirectory() as folder, \
            patch.dict(sys.modules, modules), \
            patch.object(pythonista,'_ios_files_picker',share), \
            patch.object(pythonista,'_IOS_SETTLE',0), \
            closing(session.Session(Path(folder))) as app, host.make_server(app) as server:
        listener = Thread(target=server.serve_forever,args=(.05,),daemon=True)
        listener.start()
        try:
            initial = app.call('state', {})
            base = rss()
            step('demo','demo')
            m33 = step('foto_m33','pick',source='photo')
            auto = m33['result']['recipe']
            for opacity in OPACITY:
                changes = dict(auto['options'], advanced=dict(stars_opacity=opacity))
                step('stelle_'+str(opacity),'render',frame=m33['frame'],
                     recipe=dict(auto, options=changes))
            require(len({e['png_sha256']['final'] for e in events[1:]})==5,
                    'Una delle variazioni è rimasta senza effetto')
            m42 = step('file_m42','pick',source='file')
            result = m42['result']
            saved = step('salva','export',frame=m42['frame'],recipe=result['recipe'],
                         outputs=dict(compare=True,layers=True,png16=True,solve=True))
            ids = [f['id'] for f in saved['saved']['files']]
            step('condividi','share',ids=ids,destination='file')
            require(shared==[len(ids)], 'Non tutti i file condivisi')
            cancelled = True
            after = step('foto_annulla','pick',source='photo')
            cancelled = False
            require(after['frame']==m42['frame'] and after['result']==result and
                    events[-1]['png_sha256']==events[-2]['png_sha256'],
                    'La cancellazione ha alterato Orione')
            # Verifica il raster di lavoro dopo il rientro, non solo il PNG già pronto.
            step('ripeti_m42','render',frame=m42['frame'],recipe=result['recipe'])
            require(events[-1]['png_sha256']==events[-2]['png_sha256'], 'M42 alterata al rientro')
            step('foto_riprova','pick',source='photo')
            step('upload_http','upload')
            require(events[-1]['png_sha256']==events[-2]['png_sha256']==events[1]['png_sha256'],
                    'M33 alterata al rientro o via upload')
            require(events[1]['target']=='M33' and events[6]['target']=='M42', 'Campi inattesi')
            report = dict(version=initial['version'],engine=initial['engine'],
                          platform=platform.system()+' '+platform.machine(),
                          python=platform.python_version(), numpy=version('numpy'),
                          pillow=version('Pillow'), psutil=psutil.__version__, blas_threads=1,
                          method='Sessione Python locale. File reali. Pannelli Foto, File e condivisione '
                                 'simulati con una pausa di 250 ms. Ultimo invio via HTTP locale. '
                                 'Nessuna WebView, GPU o libreria fotografica iOS. '
                                 'RSS in MiB del processo, inclusi gli strumenti di prova. '
                                 'Picco per passo campionato ogni 10 ms, cumulativo da getrusage. '
                                 'Confronto SHA-256 dei file PNG completi, esclusi i tempi dei rapporti.',
                          opacity=OPACITY, input_sha256={k:digest(v) for k,v in names.items()},
                          initial_mib=base, peak_mib=high_water(),
                          picker_wait_s=round(sum(c['wait_s'] for c in calls),3),
                          shared=len(ids), events=events)
        finally:
            server.shutdown()
            listener.join()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--m33',type=Path,required=True)
    parser.add_argument('--orione',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--reference',type=Path)
    args = parser.parse_args()
    for name in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS',
                 'BLIS_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
        os.environ[name]='1'
    report = exercise(args)
    if args.reference:
        first=json.loads(args.reference.read_text(encoding='utf-8'))
        require(report['input_sha256']==first['input_sha256'], 'Ingressi diversi')
        require(len(first['events'])==len(report['events']), 'Passi diversi')
        count = 0
        views = exports = 0
        for a,b in zip(first['events'],report['events']):
            for key in ('step','target','work_px','profile','matches','png_sha256'):
                require(a[key]==b[key], a['step']+' diverso in '+key)
            count += len(a['png_sha256'])
            if 'view_s' in a:
                views += len(a['png_sha256'])
            exports += sum(k.startswith('export/') for k in a['png_sha256'])
        report['comparison'] = dict(version=first['version'],equal_png_checks=count,
                                    equal_preview_files=views, equal_exports=exports,
                                    repeated_checks=count-views-exports,
                                    peak_delta_mib=round(report['peak_mib']-first['peak_mib'],2))
        print(report['comparison'])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
    print('Picco MiB', report['peak_mib'])


if __name__ == '__main__':
    main()
