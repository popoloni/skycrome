"""Verifica con selettori Pythonista simulati, ingressi e file di uscita reali."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import Skycrome_v2_5_0 as app


def exercise(path,case):
    steps = iter(['Preset personali','Scegli prodotti da salvare','Conserva solo in Pythonista'])
    def choose(title,items,**kwargs):
        if title in ('Lettura TIFF a 16 bit','Profilo iniziale'):
            return items[0]
        if title=='Verifica ed esporta':
            action = next(steps)
        elif title=='Esempi 2.5.0':
            action = next(x for x in items if x.startswith(case['campo']+' ·'))
        elif title=='Prodotti da salvare':
            label='No · Salva anche i due livelli'
            action = label if label in items else 'Applica'
        else:
            action = {'Skycrome · Per i TIFF scegli File':'File','Modalità di elaborazione':'Automatico',
                      'Preset personali':'Esempi 2.5.0'}[title]
        assert action in items
        return action

    def alert(title,body,*choices,**kw):
        assert title.startswith(case['campo']+' ·') and choices==('Annulla','Applica')
        return 2

    ios = dict(dialogs=SimpleNamespace(pick_document=lambda types:str(path),list_dialog=choose),
               console=SimpleNamespace(alert=alert))
    with tempfile.TemporaryDirectory() as tmp:
        with patch.object(Path,'home',return_value=Path(tmp)),patch.dict(sys.modules,ios), \
                patch.object(app,'_IOS_SETTLE',0),patch.object(app,'try_solve_field',wraps=app.try_solve_field) as local, \
                patch('urllib.request.urlopen',side_effect=AssertionError('Rete')),redirect_stdout(io.StringIO()):
            app.run_ios()
            local.assert_called_once()
        folder=Path(tmp)/'Documents'/'Skycrome'
        diary=(folder/'diagnostica.log').read_text(encoding='utf-8')
        assert diary.count(' | COMPLETATA | ')==2 and ' | ERRORE | ' not in diary
        meta,=folder.glob('*/elaborazione.json')
        record=json.loads(meta.read_text(encoding='utf-8'))
        assert record['profilo']==case['profilo']
        assert record['opzioni']==dict(case['opzioni_auto'],**case['modifiche'])
        for suffix,key in [('finale','finale'),('senza_stelle','diffuso'),('stelle_ridotte','stelle')]:
            image,=meta.parent.glob('*_'+suffix+'.png')
            with Image.open(image) as saved:
                actual = sha256(saved.tobytes()).hexdigest()
                assert actual==case['personalizzato']['sha256_rgb'][key], (case['campo'],suffix)
        print(case['campo'],case['profilo'],'OK · 3 raster verificati',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--foto',required=True,type=Path)
    parser.add_argument('--tiff',required=True,type=Path)
    args=parser.parse_args()
    for case in json.loads((ROOT/'esempio_250/comparison.json').read_text(encoding='utf8'))['immagini']:
        exercise(((args.tiff if case['lineare'] else args.foto)/case['file']).resolve(),case)
