r"""Comparazione offline fra Skycrome 2.5.0 e il modello dell'app 3.0.

Da questa distribuzione, con Python, Pillow e NumPy su Linux o macOS:

    python3 mobile-tests/parity.py --jobs 2 --output summary.json \
        --sources ../originali/Astronomy ../dev24/shots ../upload

Si possono specificare anche i singoli file. Servono i 13 originali di
evidenze/guidata_250.json, riconosciuti per nome e non inclusi nel kit.
Per replicare le impronte storiche servono le stesse versioni delle librerie,
lo stesso decoder e gli stessi font. Ogni esecuzione ricostruisce tutto.

I due percorsi passano dagli adattatori mobile di lettura, analisi, sviluppo
e pubblicazione locale. Il ramo 2.5 usa il vero programma monofile. Non sono
simulati i gesti, la WebView o i decoder nativi. Per ciascun caso ogni motore
viene avviato in un nuovo interprete. I tempi comprendono la scrittura locale
dei prodotti, esclusi import, verifiche e preparazione del FITS di prova.
Il massimo RSS comprende l'interprete, fino alla fine della pubblicazione.
Le immagini pubblicate vengono cancellate dopo il confronto. Codice di uscita
non nullo in caso di differenze o errori.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import resource
import statistics
import subprocess
import sys
import tempfile
from time import perf_counter


ROOT = Path(__file__).resolve().parents[1]
GUIDED_PATH = ROOT / 'evidenze/guidata_250.json'
GUIDED = {r['file']: r for r in json.loads(GUIDED_PATH.read_text(encoding='utf-8'))}
CLASSIC = ROOT / 'Skycrome_v2_5_0.py'
CLASSIC_SHA = 'f73d0a96dd7c355b76db15270cd4a6812ec02961520f0f5fc3e419c1f876b8fa'
ENGINES = ('classic', 'mobile')
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ[key] = '1'


def quiet(_):
    pass


def digest(path):
    with path.open('rb') as f:
        h = sha256()
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def extra(app, options, mode):
    if mode == 'custom':
        return dict(options, stellar_balance=True, noise_amount=.81, star_reduction=.68,
                    advanced=dict(preserve_faint=55, preserve_texture=25, sky_denoise=40,
                                  star_size=92, ring_guard=22, star_color=105),
                    finish=dict(gamma=1.05, contrast=6, red=[32, 65, 132, 195]))
    if mode in ('auto', 'fits'):
        return options
    return app.example_settings(options, mode)


def outputs_for(info, plate):
    return dict(layers=True, compare=True, solve=plate.get('status') == 'solved',
                master=info.get('format') == 'FITS' and bool(info.get('linear')),
                png16=abs(info.get('bits', 8)) > 8)


def classic(src, staging, side, mode, clk):
    app = importlib.import_module('Skycrome_v2_5_0')
    clk['start'] = perf_counter()
    rgb, meta = app._ios_read_sized(src, staging, side)
    if side == 1280:
        # Come _ios_source_session, subito dopo _ios_load_sized.
        meta.setdefault('warnings', []).append(
            'Modalità leggera. Anche il risultato ha il lato lungo limitato a 1280 px.')
    info, plate = app.analyze_frame(rgb, meta, quiet)
    if mode == 'fits':
        info = app.select_frame_type(info, linear=True)
    name = info['suggested_profile']
    options = extra(app, app.profiles_for(info)[name], mode)
    outputs = outputs_for(info, plate)
    clk['read'] = perf_counter()
    result = app.render_revision(rgb, info, options, outputs, staging, quiet, plate)
    app.save_preview(app.comparison_image(rgb, info, result[0], result[-1]), staging/'confronto.png')
    clk['render'] = perf_counter()
    result[-1]['png16_requested'] = outputs['png16']
    selection = 'Automatico' if mode in ('auto','fits') else 'Personalizza'
    job, _, _ = app.publish_session(staging/'out', staging, src.stem, name, selection, None,
                                    info, options, outputs, plate, *result[:3], result[-1])
    clk['publish'] = perf_counter()
    return job


def mobile(src, staging, side, mode, clk):
    from skymobile.model import Frame
    from cielo import api
    clk['start'] = perf_counter()
    frame = Frame.load(src, staging, side, quiet)
    linear = True if mode == 'fits' else None
    draft = frame.describe(linear=linear)
    name = draft['suggested']
    options = extra(api, draft['profiles'][name], mode)
    recipe = dict(profile=name, linear=linear, mosaic=None, module=None, options=options)
    outputs = draft['available']
    clk['read'] = perf_counter()
    result = frame.render(recipe, outputs, staging, quiet)
    clk['render'] = perf_counter()
    job, _, _ = frame.publish(recipe, outputs, staging, result, staging/'out')
    clk['publish'] = perf_counter()
    return job


def read_json(path):
    return json.loads(path.read_text(encoding='utf8'))


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                    encoding='utf8')


def measure(engine, src, side, mode, cache):
    from PIL import Image, __version__ as pil
    import numpy as np
    clk = {}
    with tempfile.TemporaryDirectory() as work:
        entry = {'classic': classic, 'mobile': mobile}[engine]
        job = entry(src, Path(work), side, mode, clk)
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        meta = read_json(job/'elaborazione.json')
        plate = read_json(job/'astrometria_locale.json')
        pngs = ['finale', 'senza_stelle', 'stelle_ridotte', 'confronto']
        outputs = outputs_for(meta['input'], plate)
        if outputs['solve']:
            pngs.append('mappa')
        images, files = {}, {}
        for tag in pngs:
            path, = job.glob('*_' + tag + '.png')
            files[tag] = digest(path)
            with Image.open(path) as im:
                images[tag] = sha256(im.tobytes()).hexdigest()
                if tag == 'finale':
                    size = im.size
        for tag, suffix in (('png16', 'sviluppo_16bit.png'), ('master', 'master.fits')):
            if outputs[tag]:
                path, = job.glob('*_' + suffix)
                files[tag] = digest(path)
        clk['total'] = clk['publish']
        times = {n: round(clk[n] - clk[p], 4) for n, p in
                 (('read', 'start'), ('render', 'read'), ('publish', 'render'), ('total', 'start'))}
        row = dict(file=src.name, mode=mode, side=side, size=size, engine=engine,
                   libraries=dict(python=sys.version.split()[0], pillow=pil, numpy=np.__version__),
                   times=times, max_rss_mib=round(peak/(1024**2 if sys.platform == 'darwin' else 1024), 2),
                   pixels=images, files=files, metadata=meta, plate=plate, source=digest(src))
        write_json(cache, row)


def create_fits(source, target):
    # La serie non contiene FITS. Costruisci un ingresso lineare deterministico
    # separato e uguale per entrambi i programmi, con pixel del mosaico M42.
    app = importlib.import_module('Skycrome_v2_5_0')
    rgb, _ = app.load_frame(str(source), 1280)
    app.write_linear_fits(rgb, str(target), dict(format='FITS', linear=True))


def cases(inputs, fits):
    rows = [(inputs[name], 2048, 'auto') for name in GUIDED]
    for name, mode in (('stacked.webp','NGC2264'), ('stacked(1).webp','IC443'),
                       ('stacked.jpeg','M33'), ('IMG_6083.TIF','M42')):
        rows.append((inputs[name], 2048, mode))
    for side in (1280, 2048):
        rows.append((inputs['stacked.webp'], side, 'custom'))
    rows.append((fits, 1280, 'fits'))
    return rows


def signature(value):
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'),
                           allow_nan=False)
    return sha256(canonical.encode('utf8')).hexdigest()


def compare(first, second):
    differences = []
    for row in (first, second):
        # Non confrontare solo ciò che è presente in entrambi i risultati.
        # Una chiave mancante, un extra, il tipo o il valore sono differenze.
        row['metadata']['risultati'].pop('elapsed_s')
        if row['metadata']['uscite'] != outputs_for(row['metadata']['input'], row['plate']):
            differences.append(row['engine'] + '.uscite')
    for key in ('file','mode','source','side','size','libraries','pixels','files','plate','metadata'):
        if signature(first[key]) != signature(second[key]):
            if isinstance(first[key], dict):
                for part in sorted(set(first[key]) | set(second[key])):
                    if (part not in first[key] or part not in second[key]
                            or signature(first[key][part]) != signature(second[key][part])):
                        differences.append(key + '.' + part)
            else:
                differences.append(key)
    guided = None
    if first['mode'] == 'auto':
        expected = GUIDED[first['file']]
        guided = len(expected['sha256'])
        for row in (first, second):
            hashes = dict(row['files'], **row['pixels'])
            for name, value in expected['sha256'].items():
                if hashes.get(name) != value:
                    differences.append(row['engine'] + '.guidata.' + name)
            if (expected['profile'] != row['metadata']['profilo']
                    or expected['size'] != row['size']
                    or expected['analysis'] != row['metadata']['input']['analysis']):
                differences.append(row['engine'] + '.guidata.analisi')
    meta = second['metadata']
    if max(second['size']) > second['side']:
        differences.append('lato_massimo')
    if first['mode'] == 'fits' and 'master' not in second['files']:
        differences.append('master_assente')
    item = dict(file=second['file'], source_sha256=second['source'], mode=second['mode'],
                side=second['side'], size=second['size'], profile=meta['profilo'],
                target=second['plate'].get('target'), guided_hashes=guided,
                differences=differences, pixels_sha256=second['pixels'], file_sha256=second['files'],
                options_sha256=signature(meta['opzioni']), report_sha256=signature(meta),
                local_solution_sha256=signature(second['plate']))
    for row in (first, second):
        item[row['engine']] = dict(seconds=row['times'], max_rss_mib=row['max_rss_mib'])
    return item


def summarize(cache, jobs):
    rows, libraries = [], None
    for i, (src, side, mode) in enumerate(jobs):
        pair = [read_json(cache / f'{engine}-{i:02}.json') for engine in ENGINES]
        for row, engine in zip(pair, ENGINES):
            if (row['engine'], row['file'], row['side'], row['mode']) != (engine, src.name, side, mode):
                raise ValueError(f'Caso incoerente {i}, {engine}')
        libraries = pair[0]['libraries']
        rows.append(compare(*pair))
    automatic = [r for r in rows if r['mode'] == 'auto']
    measures = {}
    for kind, selection in (('auto',automatic), ('all',rows)):
        measures[kind] = {}
        for engine in ENGINES:
            times = [r[engine]['seconds']['total'] for r in selection]
            peak = [r[engine]['max_rss_mib'] for r in selection]
            measures[kind][engine] = dict(median_s=round(statistics.median(times), 4),
                                          median_rss_mib=round(statistics.median(peak), 2),
                                          peak_rss_mib=max(peak))
    counts = {name: sum(name in row['file_sha256'] for row in rows)
              for name in sorted(set().union(*(row['file_sha256'] for row in rows)))}
    return dict(classic_sha256=digest(CLASSIC), guided_sha256=digest(GUIDED_PATH),
                model_sha256=digest(ROOT/'mobile-app/skymobile/model.py'),
                platform=sys.platform, libraries=libraries, cases=len(rows),
                passed=sum(not row['differences'] for row in rows),
                automatic=len(automatic), guided_hashes=sum(row['guided_hashes'] for row in automatic),
                product_counts=counts, measures=measures,
                notes=[
                    'Confronto 2.5.0 monofile con Frame 3.0. Nessuna WebView o misura su iPhone.',
                    'Un processo per motore e per caso, massimo due in parallelo. BLAS e OpenMP su un thread.',
                    'Tempi di lettura e analisi, elaborazione con confronto, salvataggio e totale.',
                    'RSS massimo fino al salvataggio, incluso interprete. Le durate dipendono dal carico.',
                    'SHA-256 dei PNG sia sui pixel decodificati a 8 bit sia sui file. PNG16 e FITS sui file.',
                    'Metadati JSON canonici confrontati integralmente, tranne risultati.elapsed_s.',
                    'Sono riportate le impronte mobile. differences vuoto indica parità con il classico.',
                    'M42-test.fits è derivato dal TIFF IMG_6083 a 1280 px. Non è un ulteriore scatto.'
                ], results=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--sources', nargs='+', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--jobs', type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    if digest(CLASSIC) != CLASSIC_SHA:
        parser.error('Programma classico diverso da quello di riferimento.')
    inputs = {}
    for item in args.sources:
        for path in (item.iterdir() if item.is_dir() else [item]):
            if path.name in GUIDED and path.is_file():
                if path.name in inputs and inputs[path.name] != path.resolve():
                    parser.error('Nome sorgente ambiguo: ' + path.name)
                inputs[path.name] = path.resolve()
    missing = sorted(set(GUIDED).difference(inputs))
    if missing:
        parser.error('Originali mancanti: ' + ', '.join(missing))
    if args.output.suffix.lower() != '.json' or args.output.resolve() == GUIDED_PATH.resolve():
        parser.error('Scegli una nuova destinazione .json distinta dalla guida.')
    command = [sys.executable, '-B', str(Path(__file__).resolve())]
    with tempfile.TemporaryDirectory() as temp:
        cache = Path(temp)
        fits = cache/'M42-test.fits'
        subprocess.run(command + ['--fits', str(inputs['IMG_6083.TIF']), str(fits)], check=True)
        jobs = cases(inputs, fits)
        def run(task):
            index, engine = task
            src, side, mode = jobs[index]
            dest = cache / f'{engine}-{index:02}.json'
            subprocess.run(command + ['--worker', engine, str(src), str(side), mode, str(dest)], check=True)
            print(f'{index+1:02}/{len(jobs)} {engine} {mode} {src.name} {side}', flush=True)
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            list(pool.map(run, ((i, engine) for i in range(len(jobs)) for engine in ENGINES)))
        summary = summarize(cache, jobs)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    write_json(args.output, summary)
    print(f"Parità in {summary['passed']} prove su {summary['cases']}.")
    return int(summary['passed'] != summary['cases'])


if __name__ == '__main__':
    if sys.argv[1:2] == ['--worker']:
        measure(sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]), sys.argv[5], Path(sys.argv[6]))
    elif sys.argv[1:2] == ['--fits']:
        create_fits(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        sys.exit(main())

