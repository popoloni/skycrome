"""Verifica su computer le finestre di Pythonista per la deconvoluzione.
Lanciare con python test_ios_deconv.py percorso/Skycrome_v2_5_0.py
Il flusso di selezione e revisione è reale. Dialoghi e rendering sono simulati.
"""
from contextlib import redirect_stdout
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
script = Path(sys.argv.pop(1))
spec = importlib.util.spec_from_file_location('dwarf', script)
app = importlib.util.module_from_spec(spec)
spec.loader.exec_module(app)
app._IOS_SETTLE = 0

D, S, ON = 'deconv_detail', 'deconv_stars', 'deconvolution'
MODULE = 'Deconvoluzione'
GAL = 'Galassia / equilibrato'
NEB = 'Nebulosa intensa'
MOS = 'Mosaico lineare / cielo urbano'
SCENES = (('JPEG', GAL), ('WEBP', NEB), ('TIFF', MOS))


def metadata(fmt):
    bits = {'TIFF': 16, 'FITS': -32}.get(fmt, 8)
    return dict(format=fmt, bits=bits, linear=fmt in ('TIFF', 'FITS'), warnings=[])


class AdaptiveDialogs(unittest.TestCase):
    def setUp(self):
        self.choices, self.answers, self.forms, self.alerts = [], [], [], []
        dialogs = types.SimpleNamespace(list_dialog=self.select)
        editor = patch.object(app, '_ios_edit_fields', self.form)
        editor.start()
        self.addCleanup(editor.stop)
        console = types.SimpleNamespace(alert=lambda *a, **k: self.alerts.append(a) or 1)
        mocks = patch.dict(sys.modules, {'dialogs': dialogs, 'console': console})
        mocks.start()
        self.addCleanup(mocks.stop)

    def form(self, title, sections):
        items = [f for _, fields, *_ in sections for f in fields]
        fields = {f['key']: f.copy() for f in items}
        self.assertEqual(len(fields), len(items), 'Una chiave compare due volte')
        self.forms.append(fields)
        edit = self.answers.pop(0)
        if edit is None:
            return None
        self.assertFalse(set(edit).difference(fields), 'Campo richiesto non visibile')
        return {**{k: f['value'] for k, f in fields.items()}, **edit}

    def select(self, title, items, **kwargs):
        choice = self.choices.pop(0)
        if isinstance(choice, int):
            return items[choice]
        self.assertIn(choice, items)
        return choice

    def choose(self, fmt, profile, mode, edits=(), module=None):
        info = metadata(fmt)
        self.choices = ([0] if info['linear'] else []) + [profile, mode]
        if module is not None:
            self.choices.append(module)
        self.answers = list(edits)
        result = app._ios_initial_settings(info)
        self.assertEqual(result[:3], (profile, mode, module))
        self.assertFalse(self.choices or self.answers)
        return result[3:]

    def test_auto_on_three_targets(self):
        for fmt, profile in SCENES:
            with self.subTest(fmt=fmt):
                opts, outputs = self.choose(fmt, profile, 'Automatico')
                self.assertIs(opts[ON], True)
                for k in (D, S):
                    self.assertTrue(0 < opts[k] <= 1)
                self.assertEqual(outputs['png16'], fmt == 'TIFF')
        self.assertFalse(self.forms)

    def test_all_profiles_have_valid_controls(self):
        for fmt in ('JPEG', 'FITS', 'TIFF'):
            for profile, defaults in app._profiles_for(metadata(fmt)).items():
                with self.subTest(fmt=fmt, profile=profile):
                    opts, _ = self.choose(fmt, profile, 'Personalizza', [{}])
                    fields = self.forms[-1]
                    self.assertEqual(fields[ON]['type'], 'switch')
                    self.assertIs(opts[ON], defaults[ON])
                    for k in (D, S):
                        self.assertEqual(fields[k]['type'], 'number')
                        self.assertTrue(0 <= opts[k] <= 1)
                        self.assertAlmostEqual(opts[k], defaults[k], places=5)
                    self.assertNotEqual(fields[D]['title'], fields[S]['title'])

    def test_custom_values_off_and_output_layers(self):
        for fmt, profile in SCENES:
            with self.subTest(fmt=fmt):
                opts, outputs = self.choose(fmt, profile, 'Personalizza', [
                    {D: '37,5', S: '61', ON: False, 'layers': True}])
                self.assertIs(opts[ON], False)
                self.assertEqual((opts[D], opts[S]), (.375, .61))
                defaults = app._profiles_for(metadata(fmt))[profile]
                for k in ('star_reduction', 'sharpen', 'contrast'):
                    self.assertEqual(opts[k], defaults[k])
                if fmt == 'TIFF':
                    self.assertEqual(opts['sky_transition'], defaults['sky_transition'])
                    self.assertTrue(outputs['png16'])
                self.assertTrue(outputs['layers'])
                self.assertFalse(outputs['solve'] or outputs['master'])

    def test_independent_zero_and_max(self):
        for d, s in (('100', '0'), ('0', '100'), ('0', '0')):
            opts, _ = self.choose('JPEG', GAL, 'Personalizza', [{ON: True, D: d, S: s}])
            self.assertEqual((opts[D], opts[S]), (float(d)/100, float(s)/100))

    def test_out_of_range_retry(self):
        opts, _ = self.choose('TIFF', MOS, 'Personalizza', [
            {S: '-1', D: '23'}, {S: '42,5', D: '101'}, {D: 'nan'}, {D: '75'}])
        self.assertEqual(len(self.alerts), 3)
        self.assertEqual((opts[D], opts[S]), (.75, .425))

    def test_single_module_only(self):
        for fmt, profile in SCENES + (('FITS', GAL), ('JPEG', 'Delicato')):
            with self.subTest(fmt=fmt, profile=profile):
                opts, outputs = self.choose(fmt, profile, 'Modulo singolo',
                                            [{D:'44', S:'71'}], MODULE)
                self.assertIs(opts[ON], True)
                self.assertEqual((opts[D], opts[S]), (.44, .71))
                expected = {D, S, 'layers', 'compare', 'solve'}
                if fmt in ('TIFF', 'FITS'):
                    expected.update(('stretch', 'png16'))
                if fmt == 'FITS':
                    expected.add('master')
                self.assertEqual(set(self.forms[-1]), expected)
                for k in set(app._IOS_NUMBERS) - {D, S, 'stretch'}:
                    self.assertEqual(opts.get(k, 0), 0, k)
                for k in set(app._IOS_SWITCHES) - {ON}:
                    self.assertFalse(opts.get(k, False), k)
                self.assertFalse(outputs['master'])

    def test_no_deconvolution_in_other_single_modules(self):
        for fmt, profile in SCENES:
            for module in app._IOS_MODULES:
                if module == MODULE or (module == 'Fondo mosaico' and fmt != 'TIFF'):
                    continue
                with self.subTest(fmt=fmt, module=module):
                    opts, _ = self.choose(fmt, profile, 'Modulo singolo', [{}], module)
                    self.assertFalse(opts[ON])
                    self.assertEqual((opts[D], opts[S]), (0, 0))
                    self.assertFalse({D, S, ON}.intersection(self.forms[-1]))

    def test_cancel_does_not_change_default(self):
        with self.assertRaises(app._IOSCancelled):
            self.choose('JPEG', GAL, 'Personalizza', [None])
        opts, _ = self.choose('JPEG', GAL, 'Automatico')
        self.assertTrue(opts[ON])

    def test_review_uses_same_input_and_preserves_choices(self):
        opts, outputs = self.choose('WEBP', NEB, 'Automatico')
        self.choices = ['Regola e riprova', 'Scegli prodotti da salvare',
                        'Regola e riprova', 'Conserva solo in Pythonista']
        self.answers = [{ON: False}, {'layers': True}, {ON: True, D: '28', S: '66'}]
        calls = []
        source = object()

        def run(rgb, info, settings, **kwargs):
            self.assertIs(rgb, source)
            calls.append((settings[ON], settings[D], settings[S]))
            return (None, None, None, [], {'warnings': []})

        with tempfile.TemporaryDirectory() as tmp, patch.object(app, 'process_frame', run), redirect_stdout(io.StringIO()):
            _, changed, saved, _ = app._ios_review(source, metadata('WEBP'), Path(tmp),
                                                     None, opts, outputs)
        self.assertEqual(calls, [(True, opts[D], opts[S]), (False, opts[D], opts[S]),
                                 (True, .28, .66)])
        self.assertEqual(set(self.forms[1]), {'layers', 'compare', 'solve'})
        self.assertEqual((changed[D], changed[S]), (.28, .66))
        self.assertTrue(saved['layers'])
        self.assertFalse(self.choices or self.answers)


if __name__ == '__main__':
    unittest.main(verbosity=2)
