"""Simula con unittest le scelte TIFF della UI Pythonista.
Uso locale: python test_ios_tiff.py Skycrome_v2_5_0.py
"""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

script = Path(sys.argv.pop(1))
spec = spec_from_file_location('dwarf', script)
c = module_from_spec(spec)
spec.loader.exec_module(c)
c._IOS_SETTLE = 0


class TIFFDialog(unittest.TestCase):
    def setUp(self):
        self.choices, self.fields = [], {}
        self.info = {'format': 'TIFF', 'bits': 16, 'linear': True, 'warnings': []}
        self.dialogs = types.SimpleNamespace(list_dialog=self.select)
        editor = patch.object(c, '_ios_edit_fields', self.form)
        editor.start()
        self.addCleanup(editor.stop)
        mocks = patch.dict(sys.modules, {'dialogs': self.dialogs, 'console': types.SimpleNamespace()})
        mocks.start()
        self.addCleanup(mocks.stop)

    def form(self, title, sections):
        self.fields = {elem['key']: elem['value'] for _, elements, _ in sections for elem in elements}
        if hasattr(self, 'transition'):
            self.fields['sky_transition']=self.transition
        return self.fields

    def select(self, title, items, **kwargs):
        answer = self.choices.pop(0)
        if isinstance(answer, int):
            return items[answer]
        self.assertIn(answer, items)
        return answer

    def test_auto_linear_dialog(self):
        self.choices = [0, 0, 'Personalizza']
        profile, _, _, options, outputs = c._ios_initial_settings(self.info)
        self.assertTrue(self.info['linear'])
        self.assertTrue(self.info['tiff_auto_selected'])
        self.assertTrue(options['linear_mosaic'])
        self.assertTrue(outputs['png16'])
        self.assertFalse(outputs['master'])
        for key in ('stretch', 'gradient', 'neutralize', 'mosaic_strength', 'saturation',
                    'star_reduction', 'denoise_luma', 'denoise_chroma','contrast', 'sharpen',
                    'halpha_color','sky_warmth', 'png16','deconvolution','deconv_stars','deconv_detail'):
            self.assertIn(key, self.fields)
        for key in ('master', 'shape_correction', 'stellar_balance', 'boost_signal'):
            self.assertNotIn(key, self.fields)

        self.assertEqual(self.fields['sky_transition'],'85')
        self.assertEqual(options['sky_transition'],.85)

    def test_transition_zero(self):
        self.choices = [0, 0, 'Personalizza']
        self.transition='0'
        _, _, _, options, _ = c._ios_initial_settings(self.info)
        self.assertEqual(options['sky_transition'],0.)

    def test_no_transition_developed(self):
        self.choices = [2, 0, 'Personalizza']
        _, _, _, options, _ = c._ios_initial_settings(self.info)
        self.assertNotIn('sky_transition',self.fields)
        self.assertNotIn('sky_transition',options)

    def test_force_linear(self):
        self.info['linear'] = False
        self.choices = [1, 0, 'Modulo singolo', 'Fondo mosaico']
        _, _, _, options, outputs = c._ios_initial_settings(self.info)
        self.assertTrue(self.info['linear'])
        self.assertFalse(self.info['tiff_auto_selected'])
        self.assertTrue(options['gradient'] and options['neutralize'])
        self.assertFalse(options.get('dense_stars'))
        self.assertTrue(outputs['png16'])
        self.assertNotIn('master', self.fields)
        self.assertIn('mosaic_strength', self.fields)
        self.assertIn('sky_transition',self.fields)

    def test_force_developed(self):
        self.choices = [2, 'Mosaico / cielo urbano', 'Personalizza']
        _, _, _, options, outputs = c._ios_initial_settings(self.info)
        self.assertFalse(self.info['linear'])
        self.assertFalse(self.info['tiff_auto_selected'])
        self.assertNotIn('stretch', self.fields)
        self.assertNotIn('master', self.fields)
        self.assertIn('shape_correction', self.fields)
        self.assertIn('boost_signal', self.fields)
        self.assertTrue(outputs['png16'])

    def test_high_depth_output(self):
        self.choices = [0, 0, 'Automatico']
        _, _, _, opts, outputs = c._ios_initial_settings(self.info)
        self.assertTrue(outputs['png16'])
        c._ios_form(opts, outputs, True, products_only=True, high_depth=True, allow_master=False)
        self.assertIn('png16', self.fields)
        self.assertNotIn('master', self.fields)

    def test_8_bit_unaffected(self):
        self.info.update(bits=8, linear=False)
        self.choices = ['Nebulosa intensa', 'Personalizza']
        _, _, _, options, outputs = c._ios_initial_settings(self.info)
        self.assertNotIn('png16', self.fields)
        self.assertFalse(outputs['png16'])
        self.assertNotIn('tiff_auto_selected', self.info)


if __name__ == '__main__':
    unittest.main(verbosity=2)
