"""Confronto opzionale con gli stack Vaonis e altre foto locali. Nessun invio di dati."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import numpy as np


def fingerprint(array):
    a = np.ascontiguousarray(array)
    return dict(shape=list(a.shape), dtype=str(a.dtype), sha256=sha256(a.view(np.uint8)).hexdigest())


def measure(app, file, native):
    values = {}
    progress = []
    def display(a):
        if not np.isfinite(a).all():
            raise AssertionError('Valori non finiti')
        values['display'] = fingerprint(a)
        values['rgb16'] = fingerprint(np.rint(a * 65535).astype('<u2'))
    def linear(a):
        values['linear'] = fingerprint(a)
    if native:
        rendered = app.develop_tiff_native(str(file), display_sink=display, progress=progress.append)
    else:
        rgb, info = app.load_frame(str(file), max_side=2048)
        values['input'] = fingerprint(rgb)
        rendered = app.process_frame(rgb, info, progress=progress.append, display_sink=display, linear_sink=linear)
    full, diffuse, stars, sources, report = rendered
    for name, image in [('final',full),('diffuse',diffuse),('stars',stars)]:
        values[name] = fingerprint(image)
    if not np.array_equal(np.asarray(full),np.asarray(diffuse,dtype=np.int16)+np.asarray(stars)):
        raise AssertionError('I due livelli non ricompongono la foto')
    values['sources'] = fingerprint(sources)
    values['progress'] = progress
    report = {k:v for k,v in report.items() if k not in ('version','elapsed_s')}
    serial = json.dumps(report, sort_keys=True, ensure_ascii=False, allow_nan=False,
                        default=lambda a:a.tolist()).encode('utf-8')
    values['metadata'] = sha256(serial).hexdigest()
    values['target'] = (report.get('astrometry') or {}).get('target')
    values['native'] = native
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('images',type=Path,nargs='+')
    parser.add_argument('--native',action='store_true',help='Lettura nativa per stack TIFF a 16 bit')
    parser.add_argument('--reference',type=Path,help='Scrive solo i risultati della 2.3.0')
    parser.add_argument('--compare',type=Path,help='Verifica rispetto a una misura fatta nello stesso ambiente')
    parser.add_argument('--standalone',action='store_true',help='Verifica il file per Pythonista')
    args=parser.parse_args()
    if args.reference and args.compare:
        parser.error('Scegli una sola modalità')
    if not args.compare:
        from tests.reference import Cielo_DWARF_v2_3_0 as reference
    if not args.reference:
        if args.standalone:
            import Skycrome_v2_5_0 as candidate
        else:
            from cielo import api as candidate
    data = json.loads(args.compare.read_text(encoding='utf-8')) if args.compare else {}
    for file in args.images:
        if not args.compare:
            data[file.name] = measure(reference,file,args.native)
        expected = data[file.name]
        if args.reference:
            args.reference.write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
        else:
            actual = measure(candidate,file,expected['native'])
            changes = [k for k in set(expected)|set(actual) if expected.get(k)!=actual.get(k)]
            if changes:
                raise AssertionError(f'{file.name} differisce in {changes}')
        print(file.name,expected['target'],expected['final']['shape'],
              'riferimento' if args.reference else 'identico',flush=True)

if __name__ == '__main__':
    main()
