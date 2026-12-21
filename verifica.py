"""Esegui tutti i controlli locali da una cartella estratta. Nessuna rete richiesta."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
from tools.build import artifact

ROOT = Path(__file__).resolve().parent


def run(*args):
    print('\n▶', ' '.join(map(str, args)), flush=True)
    env = dict(os.environ, SKYCROME_LANG='it', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', PYTHONUTF8='1')
    subprocess.run([sys.executable, '-B', *map(str, args)], cwd=ROOT, env=env, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tiff', type=Path, help='Cartella con i quattro TIFF originali Vaonis')
    parser.add_argument('--native', action='store_true', help='Confronta anche i tre campi a risoluzione nativa')
    args=parser.parse_args()
    if args.native and not args.tiff:
        parser.error('--native richiede --tiff')
    run('tools/build.py','--check')
    run('-m','unittest','discover','-v','-s','tests','-t','.')
    for case in ('test_ios_deconv','test_ios_tiff','test_ios_flow','check_core','fits_check',
                 'regressione_moduli','test_tiff'):
        run('verifiche/'+case+'.py', artifact().name)
    run('verifiche/controlli.py')
    if args.tiff:
        directory=args.tiff.resolve()
        fields=[directory/('IMG_'+n+'.TIF') for n in ('4586','6004','6009')]
        orion=directory/'IMG_6083.TIF'
        run('verifiche/verifica_campo.py',directory)
        run('verifiche/prova_ios_campo.py',fields[1])
        run('verifiche/test_tiff.py',artifact().name,orion)
        run('-m','tests.real_frames',*fields,orion)
        if args.native:
            run('-m','tests.real_frames',*fields,'--native')
    print('\nVerifiche completate. I codec opzionali assenti sono indicati come skipped.')

if __name__ == '__main__':
    main()
