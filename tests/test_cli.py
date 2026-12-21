"""Confronto fra i due programmi da terminale, compresi codici d'uscita e prodotti."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from cielo import api
from tests.test_processing import _scene, _catalogue_scene

ROOT = Path(__file__).resolve().parents[1]


def canonical(file):
    if file.suffix == '.json':
        record = json.loads(file.read_text(encoding='utf-8'))
        record.pop('version',None)
        record.pop('elapsed_s',None)
        return record
    if file.suffix == '.tif':
        # The creation time of the embedded LittleCMS profile can vary.
        with Image.open(file) as im:
            offset, = im.tag_v2[273]
            return (im.size,im.tag_v2[258],bool(im.info.get('icc_profile')),file.read_bytes()[offset:])
    return file.read_bytes()


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root=Path(folder.name)
        self.tif=self.root/'sorgente.tif'
        self.photo=self.root/'sorgente.png'
        api.save_tiff16(_scene()*.02, self.tif)
        Image.fromarray(np.uint8(_scene()*255)).save(self.photo)

    def compare(self, name, source, args, expected=0, populated=False):
        folders=[]
        results=[]
        for i,program in enumerate((ROOT/'tests/reference/Sviluppa.py', ROOT/'Sviluppa.py')):
            out=self.root/(name+str(i))
            folders.append(out)
            if populated:
                out.mkdir()
                (out/'esistente').write_bytes(b'abc')
            result=subprocess.run([sys.executable,'-B',str(program),str(source),str(out),*args],
                                  cwd=self.root, capture_output=True, text=True,
                                  env={**os.environ, 'HOME': str(self.root), 'SKYCROME_LANG': 'it'})
            self.assertEqual(result.returncode,expected,result.stderr)
            results.append((result.stdout.replace(str(out),'OUT'),result.stderr))
        self.assertEqual(*results)
        products=[sorted(p.name for p in f.iterdir()) if f.exists() else [] for f in folders]
        self.assertEqual(*products)
        for key in products[0]:
            with self.subTest(product=key):
                self.assertEqual(*(canonical(f/key) for f in folders))
        return products[0]

    def test_profiles(self):
        for name,src,args in [('automatico',self.tif,[]),
                              ('mosaico',self.tif,['--profilo','mosaico','--mobile','--spenta','--transizione','29']),
                              ('galassia',self.photo,['--profilo','galassia','--diffuso','73','--stelle','29']),
                              ('nebulosa',self.photo,['--profilo','nebulosa'])]:
            with self.subTest(profile=name):
                files=self.compare(name,src,args)
                self.assertTrue({'finale.png','stelle.png','diffuso.png','profilo.json'}<=set(files))

    def test_solved(self):
        scene=self.root/'campo.tif'
        api.save_tiff16(.006+_catalogue_scene('M31')*.15,scene)
        self.assertEqual(self.compare('posizione',scene,['--solo-campo']),['astrometria.json'])
        self.assertIn('mappa.png',self.compare('campo',scene,['--mobile']))

    def test_errors(self):
        for i,(src,args) in enumerate([(self.photo,[]),(self.tif,['--diffuso','101']),
                                     (self.photo,['--profilo','galassia','--transizione','50'])]):
            self.assertEqual(self.compare('e'+str(i),src,args,2),[])
        self.assertEqual(self.compare('protetto',self.tif,[],2,True),['esistente'])
