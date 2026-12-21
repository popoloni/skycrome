"""Verifiche della sessione senza display, rete o cartelle reali dell'utente."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from cielo import api
from cielo.ui import pythonista
from tests.reference import Cielo_DWARF_v2_2_0 as old
from tests.test_processing import _scene


class Sessions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pic = Image.fromarray(np.uint8(_scene()*255))

    def test_mobile_decoder(self):
        # The input is intentionally undecodable. Simulate only the UIKit conversion.
        original = io.BytesIO()
        self.pic.save(original, 'PNG')
        for signature in (b'heic', b'heix', b'mif1', b'hevc', b'webp'):
            with self.subTest(signature=signature):
                src = self.root / 'asset.bin'
                data = (b'RIFF0000WEBP' if signature==b'webp' else b'0000ftyp'+signature)+bytes(48)
                src.write_bytes(data)
                events = []
                def native(buf, scale):
                    events.append((buf,scale))
                    return SimpleNamespace(size=self.pic.size, to_png=original.getvalue)
                stub=SimpleNamespace(Image=SimpleNamespace(from_data=native))
                with patch.dict(sys.modules,{'ui':stub}):
                    a,m = old._ios_read_frame(src,self.root)
                    b,n = pythonista._ios_read_frame(src,self.root)
                self.assertEqual(events,[(data,1.),(data,1.)])
                self.assertEqual(m,n)
                self.assertEqual(m['source_format'],'WebP' if signature==b'webp' else 'HEIF')
                self.assertEqual(a.tobytes(),b.tobytes())
                self.assertEqual(np.uint8(np.rint(b*255)).tobytes(),self.pic.tobytes())

    def test_mobile_high_depth_guard(self):
        def forbidden(*args):
            raise AssertionError('No conversion to a preview is allowed')
        for header in (b'II*\x00',b'MM\x00*',b'SIMPLE  ',b'\x89PNG\r\n\x1a\n'):
            with self.subTest(header=header):
                src=self.root/'corrotto'
                src.write_bytes(header+bytes(24))
                with self.assertRaises((ValueError, OSError, SyntaxError)):
                    api.load_mobile_frame(src,self.root,forbidden)

    def test_control_drafts(self):
        a=api.profiles_for(dict(format='JPEG',linear=False))['Nebulosa intensa']
        untouched=a.copy()
        fields=api.control_fields(a,False)
        values={f['key']:f['value'] for f in fields}
        self.assertEqual(api.apply_controls(a,fields,dict(values,contrast='12,5'))['contrast'],.125)
        for value in ('-1','101','nan','inf'):
            with self.assertRaises(ValueError):
                api.apply_controls(a,fields,dict(values,contrast=value))
        self.assertFalse(api.single_module_options(a,False,'Stelle')['deconvolution'])
        self.assertEqual(a,untouched)

    def test_arrays_and_session(self):
        source=_scene()
        info=dict(format='FITS',linear=True,bits=-32)
        options=api.profiles_for(info)['Delicato']
        out=dict(png16=True,master=True,layers=True,compare=True,solve=False)
        final,diff,stars,coords,report=api.render_revision(
            source,info,options,out,self.root,lambda msg:None)
        arrays=api.render_arrays(source,info,options,lambda msg:None)
        for pic,arr in zip((final,diff,stars),arrays):
            self.assertEqual(pic.tobytes(),arr.tobytes())
            self.assertEqual(arr.dtype,np.uint8)
        generated=api.comparison_image(source,info,final,report)
        api.save_preview(generated,self.root/'confronto.png')
        directory=self.root/'jobs'
        job,paths,prefix=api.publish_session(directory,self.root,'a/b','Delicato','Automatico',
                                            None,info,options,out,None,final,diff,stars,report)
        self.assertEqual(len(paths),6)
        self.assertTrue(prefix.startswith('a_b_'))
        self.assertTrue(all(path.is_file() and path.parent==job for path in paths))
        self.assertEqual(list(directory.iterdir()),[job])
        self.assertEqual(json.loads((job/'elaborazione.json').read_text())['opzioni'],options)
        self.assertEqual((job/(prefix+'_master.fits')).read_bytes(),(self.root/'master.fits').read_bytes())

    def test_incomplete_session_is_not_published(self):
        directory=self.root/'jobs'
        out=dict(png16=True,master=False,layers=False,compare=False,solve=False)
        with self.assertRaises(FileNotFoundError):
            api.publish_session(directory,self.root,'image','Delicato','Automatico',None,{}, {},out,
                                None,self.pic,self.pic,self.pic,{})
        self.assertEqual(list(directory.iterdir()),[])

    def test_modular_ui_saved_results_and_opt_out(self):
        src=self.root/'photo.png'
        self.pic.save(src,'PNG')
        steps=iter(['File','Delicato','Personalizza','Conserva solo in Pythonista'])
        def choose(title,items,**kwargs):
            option=next(steps)
            self.assertIn(option,items)
            return option
        def form(title,sections):
            data={f['key']:f['value'] for _,fields,*_ in sections for f in fields}
            return dict(data,solve=True,layers=True,compare=True)
        dialogs=SimpleNamespace(pick_document=lambda types:str(src),list_dialog=choose)
        console=SimpleNamespace(alert=lambda *a,**kw:2)
        with patch.dict(sys.modules,dict(dialogs=dialogs,console=console)), \
             patch.object(pythonista,'_ios_edit_fields',form), \
             patch.object(pythonista,'_IOS_SETTLE',0), patch.object(Path,'home',return_value=self.root), \
             patch('urllib.request.urlopen',side_effect=AssertionError('Rete non prevista')) as remote, \
             redirect_stdout(io.StringIO()):
            pythonista._ios_work()
        self.assertFalse(remote.called)
        self.assertIsNone(next(steps,None))
        job,=(self.root/'Documents'/'Skycrome').iterdir()
        self.assertEqual(len(list(job.glob('*.png'))),4)
        self.assertEqual(json.loads((job/'elaborazione.json').read_text())['profilo'],'Delicato')
