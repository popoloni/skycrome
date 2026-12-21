"""Suggerimenti, interpretazione modificabile e ripristino senza una seconda analisi."""
import hashlib
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from cielo import api, advice
from cielo.catalog import _AT_TARGETS
from cielo.ui import pythonista as ui
from tests.reference import Cielo_DWARF_v2_3_0 as old


class Advice(unittest.TestCase):
    def setUp(self):
        self.pixel = np.full((80,120,3), .002, dtype=np.float32)
        self.pixel[20:23,30:33] = .8
        self.tiff = dict(format='TIFF',bits=16,camera_make='VAONIS',input_profile='nessuno')
        self.photo = dict(format='JPEG',bits=8)

    def analyzed(self, target, info, **extra):
        plate = dict(status='solved' if target else 'unsolved',target=target,
                     matches=32,check_count=9,rms_px=.37)
        original = self.pixel.copy()
        result, solution = api.analyze_frame(self.pixel, dict(info,**extra),plate=plate)
        self.assertIs(solution, plate)
        np.testing.assert_array_equal(original,self.pixel)
        return result

    def test_suggested_profiles_are_true_230_presets(self):
        self.assertEqual(hashlib.sha256(Path(old.__file__).read_bytes()).hexdigest(),
                         'e8f032721acfe30dde6271a2795788fd9a0b2795c5519bddee42e251b2dcf463')
        for target in list(_AT_TARGETS) + [None]:
            for meta in (self.tiff,self.photo,dict(format='FITS',bits=-32)):
                data = self.analyzed(target,meta)
                for panels in (False,True,None):
                    adjusted = api.select_frame_type(data, mosaic=panels)
                    name = adjusted['suggested_profile']
                    self.assertEqual(api.profiles_for(adjusted)[name],old._profiles_for(adjusted)[name])
                    self.assertIsNone(data.get('mosaic_override'))

    def test_subjects_and_coverage(self):
        fits = dict(format='FITS',bits=-32,mosaic_hint=True)
        for target,meta,expected in (
                ('M31',self.tiff,'Campo automatico · M31'),
                ('M42',dict(self.tiff,mosaic_hint=True),'Campo automatico · M42'),
                ('M33',self.photo,'Galassia / equilibrato'),
                ('M45',self.photo,'Pleiadi / nebulosa a riflessione'),
                ('IC2177',self.photo,'Nebulosa intensa'),
                ('NGC2174',self.photo,'Nebulosa intensa'),
                ('IC443',self.photo,'Nebulosa intensa'),
                ('M13',self.photo,'Delicato'),
                ('M42',fits,'Nebulosa intensa'),
                ('M45',fits,'Pleiadi / nebulosa a riflessione'),
                ('M42',dict(fits,linear_hint=False),'Mosaico / cielo urbano'),
                (None,self.photo,'Delicato')):
            with self.subTest(target=target,meta=meta):
                self.assertEqual(self.analyzed(target,meta)['suggested_profile'], expected)

    def test_every_format_attempts_local_analysis_even_when_unsolved(self):
        for fmt in ('FITS','PNG','TIFF','JPEG','WEBP','HEIF','HEIC'):
            with self.subTest(fmt=fmt), patch.object(advice,'solve_field',
                    return_value=dict(status='unsolved',target='M31')) as solve, \
                    patch.object(advice,'retry_field',return_value=dict(status='unsolved')) as retry:
                info, plate=api.analyze_frame(self.pixel,dict(format=fmt,bits=16),progress=lambda m:None)
                solve.assert_called_once()
                retry.assert_called_once()
                self.assertIsNone(info['field_target'])
                self.assertEqual(plate['status'],'unsolved')

    def test_uncertain_input_or_failed_solver_does_not_block_processing(self):
        with patch.object(advice,'solve_field',side_effect=MemoryError()):
            data,plate = api.analyze_frame(self.pixel,self.photo,lambda m:None)
        self.assertEqual(plate['status'],'unsolved')
        self.assertIsNone(data['mosaic_estimate'])
        self.assertEqual(data['suggested_profile'],'Delicato')
        self.assertIn('Nebulosa intensa', api.profiles_for(data))

    def test_change_type_in_dialog(self):
        info = self.analyzed('M33',self.photo)
        steps = iter(['Perché questo profilo?', 'Tipo', 'Mosaico', 'Tipo',
                      'Stack lineare, prima dello stretch','Tipo','Campo singolo',
                      'Tipo','Ripristina stime automatiche','★','Automatico'])
        visible, messages = [], []
        def select(title,items):
            action=next(steps)
            if title=='Profilo iniziale':
                visible.append(items[0])
            return next(x for x in items if x.startswith(action))
        with patch.object(ui,'_IOS_SETTLE',0), patch.object(ui,'try_solve_field') as solve, \
            patch.dict(sys.modules,dict(dialogs=SimpleNamespace(list_dialog=select),
               console=SimpleNamespace(alert=lambda *a,**kw:messages.append(a[1])))):
            result = ui._ios_initial_settings(info)
        solve.assert_not_called()
        self.assertIn('M33',messages[0])
        self.assertIn('32 stelle',messages[0])
        self.assertIn('Mosaico',visible[2])
        self.assertIn('Galassia',visible[-1])
        self.assertEqual(result[0],'Galassia / equilibrato')
        self.assertEqual(result[3],old.standard_profiles(False)[result[0]])
        self.assertFalse(info['linear'])
        self.assertIsNone(info['mosaic_estimate'])
        self.assertIsNone(next(steps,None))

    def test_reading_back_forced_tiff_and_auto_restore(self):
        info = self.analyzed('M45', self.tiff)
        steps=iter(['Già sviluppato, con stretch','Indietro','Auto · stack lineare',
                    'Campo automatico · M45','Automatico'])
        def select(title,items):
            choice=next(steps)
            self.assertIn(choice,items)
            return choice
        with patch.object(ui,'_IOS_SETTLE',0), patch.dict(sys.modules,dict(dialogs=SimpleNamespace(
                list_dialog=select))):
            result = ui._ios_initial_settings(info)
        self.assertTrue(info['linear'])
        self.assertTrue(info['tiff_auto_selected'])
        self.assertTrue(result[3]['field_auto'])
        self.assertEqual(result[3]['sky_transition'], .98)


if __name__ == '__main__':
    unittest.main()
