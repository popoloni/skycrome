"""Simula la sessione Pythonista per un TIFF reale di M45.
Esegui python prova_ios_campo.py percorso/IMG_6004.TIF
"""
import sys
import types
from unittest.mock import patch
from pathlib import Path
import tempfile
import json
from PIL import Image

sys.path.append(str(Path(__file__).resolve().parent.parent))
import Skycrome_v2_5_0 as app

def main(src):
    steps=iter(['File','Auto · stack lineare','Campo automatico · M45','Personalizza',
                'Esamina la mappa locale','Conserva solo in Pythonista'])
    def choose(title,items,**kw):
        ans=next(steps)
        assert ans in items,(ans,items)
        return ans
    def form(title,sections):
        values={field['key']:field['value'] for _,opts,*_ in sections for field in opts}
        assert values['star_reduction']=='56' and values['deconv_detail']=='55'
        assert values['sky_transition']=='98'
        values['solve']=True
        return values
    def preview(path):
        with Image.open(path) as im:im.verify()
    dialogs=types.SimpleNamespace(list_dialog=choose,pick_document=lambda types:str(src))
    console=types.SimpleNamespace(quicklook=preview)
    app._IOS_SETTLE=0
    with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)), \
         patch.dict(sys.modules,{'dialogs':dialogs,'console':console}), \
         patch.object(app,'_ios_edit_fields',form), \
         patch.object(app,'annotate_online',side_effect=AssertionError('Rete non prevista')) as remote:
        app._ios_work()
        assert next(steps,None) is None and not remote.called
        path=next((Path(tmp)/'Documents'/'Skycrome').glob('*/elaborazione.json'))
        record=json.loads(path.read_text())
        assert record['risultati']['field_style']=='riflessione'
        assert record['risultati']['transition_model']=='diffuso multiscala'
        assert record['risultati']['astrometry']['target']=='M45'
        assert (path.parent/'astrometria_locale.json').is_file()
        assert len(list(path.parent.glob('*_mappa.png')))==1
        assert len(list(path.parent.glob('*_sviluppo_16bit.png')))==1
        print('OK · Profilo, mappa e salvataggio senza invio di dati')

if __name__=='__main__':main(Path(sys.argv[1]).resolve())
