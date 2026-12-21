"""Verifiche desktop. Interfaccia iOS simulata, elaborazione e salvataggi locali reali.
Uso: python test_ios_flow.py Skycrome_v2_5_0.py
"""
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

script = Path(sys.argv.pop(1))
spec = importlib.util.spec_from_file_location('dwarf', script)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
c._IOS_SETTLE = 0


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.answers, self.previews, self.alerts, self.forms = [], [], [], []
        self.saved_images = []
        self.source = self.root / 'sorgente.png'
        rng = np.random.default_rng(319)
        y, x = np.indices((88, 125))
        field = .07 + .24 * np.exp(-((x - 55) ** 2 + (y - 43) ** 2) / 400)
        rgb = field[..., None] * np.array([1.2, 1, .95]) + rng.normal(0, .01, (88, 125, 3))
        self.raw = np.rint(rgb * 255).astype(np.uint8)
        Image.fromarray(self.raw).save(self.source)
        self.dialogs = types.SimpleNamespace(list_dialog=self.select,
                                             pick_document=lambda types: str(self.source))
        editor = patch.object(c, '_ios_edit_fields', self.form)
        editor.start()
        self.addCleanup(editor.stop)
        self.console = types.SimpleNamespace(quicklook=self.quicklook,
                                             alert=lambda *a, **k: self.alerts.append(a) or 2)
        self.photos = types.SimpleNamespace(create_image_asset=self.save_asset)
        self.mocks = patch.dict(sys.modules, {'dialogs': self.dialogs,
                                             'console': self.console, 'photos': self.photos})
        self.mocks.start()
        self.addCleanup(self.mocks.stop)

    def form(self, title, sections):
        opts = {field['key']:field['value'] for _, fields, *_ in sections for field in fields}
        updates = self.forms.pop(0)
        self.assertTrue(set(updates).issubset(opts))
        opts.update(updates)
        return opts

    def select(self, title, items, **kwargs):
        answer = self.answers.pop(0)
        if answer is not None:
            self.assertIn(answer, items)
        return answer

    def save_asset(self, path):
        self.assertTrue(Path(path).exists())
        self.saved_images.append(path)
        return object()

    def quicklook(self, path):
        self.assertIsInstance(path, str)
        with Image.open(path) as im:
            self.previews.append((Path(path).name, np.array(im)))

    def test_preview_profile_then_save(self):
        profiles = list(c._ios_profile_options(False))
        self.answers = ['File', profiles[0], 'Automatico',
                        'Anteprima finale', 'Esamina i livelli', 'Segnale diffuso',
                        'Esamina i livelli', 'Stelle', 'Confronta prima e dopo',
                        'Cambia profilo', None, 'Esamina i livelli', None,
                        'Cambia profilo', profiles[-1], 'Anteprima finale',
                        'Confronta prima e dopo', 'Scegli prodotti da salvare',
                        'Conserva solo in Pythonista']
        self.forms = [dict(layers=True, compare=True, solve=True)]
        with patch.object(Path, 'home', return_value=self.root), \
                patch.object(c, 'annotate_online', side_effect=AssertionError('Nessun consenso')) as online:
            c._ios_work()
            self.assertFalse(online.called)
        self.assertFalse(self.answers or self.forms)
        records = list((self.root / 'Documents' / 'Skycrome').glob('*/elaborazione.json'))
        self.assertEqual(len(records), 1)
        record = json.loads(records[0].read_text())
        self.assertEqual(record['profilo'], profiles[-1])
        self.assertEqual(record['opzioni'], c._ios_profile_options(False)[profiles[-1]])
        self.assertEqual(len(self.previews), 6)
        self.assertEqual(len({name for name, _ in self.previews}), 6)
        frames = [im for name, im in self.previews]
        self.assertTrue(all(frames[i].shape == self.raw.shape for i in [0, 1, 2, 4]))
        np.testing.assert_array_equal(frames[0], frames[1].astype(int) + frames[2].astype(int))
        for suffix, i in [('_finale.png', 4), ('_confronto.png', 5)]:
            with Image.open(next(records[0].parent.glob('*' + suffix))) as im:
                np.testing.assert_array_equal(np.array(im), frames[i])
        rgb, info = c.load_frame(str(self.source))
        final = c.process_frame(rgb, info, record['opzioni'], progress=lambda _: None)[0]
        np.testing.assert_array_equal(np.array(final), frames[4])

    def test_webp_fallback_and_non_webp_guard(self):
        # Decoder iOS simulato. Il caricatore PNG e il controllo del formato sono reali.
        fake = b'RIFF' + b'\x00' * 4 + b'WEBP' + b'VP8 ' + bytes(20)
        payload = self.source.read_bytes()
        self.source = self.root / 'stacked.webp'
        self.source.write_bytes(fake)
        calls = []
        def native(data, scale):
            calls.append((data == fake, scale))
            return types.SimpleNamespace(size=(125, 88), to_png=lambda:payload)
        def photo_data(original):
            data = io.BytesIO(fake)
            data.uti = 'org.webmproject.webp'
            return data
        self.photos.pick_asset = lambda title:types.SimpleNamespace(media_type='image', get_image_data=photo_data)
        load = c.load_frame
        def no_webp(path, max_side):
            if str(path).endswith('.webp'):
                raise OSError('Codec WebP assente')
            return load(path, max_side=max_side)
        with patch.dict(sys.modules, {'ui': types.SimpleNamespace(Image=types.SimpleNamespace(from_data=native))}), \
                patch.object(c, 'load_frame', side_effect=no_webp):
            for src in ('File', 'Foto'):
                rgb, info, stem = c._ios_load(src, self.root)
                np.testing.assert_array_equal(np.rint(rgb * 255), self.raw)
                self.assertEqual(info['source_format'], 'WebP')
            self.source.write_bytes(b'SIMPLE  ' + bytes(60))
            with self.assertRaises(OSError):
                c._ios_load('File', self.root)
            self.assertEqual(calls, [(True,1.0), (True,1.0)])

    def test_color_profile_and_validation(self):
        profiles = c._ios_profile_options(False)
        neutral = next((name for name,v in profiles.items() if not v['halpha_color'] and not v['sky_warmth']), None)
        self.assertIsNotNone(neutral)
        self.answers = [neutral, 'Modulo singolo', 'Colore']
        self.forms = [{'saturation': 'nan'}, {'saturation': '12,5'}]
        *_, opts, outputs = c._ios_initial_settings({'format':'PNG','linear':False})
        self.assertEqual(len(self.alerts), 1)
        self.assertEqual(opts['saturation'], .125)
        self.assertEqual(opts['halpha_color'], 0)
        self.assertEqual(opts['sky_warmth'], 0)
        self.assertFalse(any(opts[k] for k in c._IOS_SWITCHES))

    def test_fits_export_and_recalculation(self):
        self.answers = ['Scegli prodotti da salvare','Regola e riprova','Salva in Foto']
        self.forms = [dict(master=True,png16=True,compare=True),dict(stretch='30')]
        rgb = self.raw.astype(np.float32)/255
        info = dict(format='FITS', linear=True, bits=-32, warnings=[])
        options = list(c._ios_profile_options(True).values())[-1]
        outputs = dict(master=False,png16=False,layers=False,compare=False,solve=False)
        render, opts, outputs, dest = c._ios_review(rgb, info, self.root, None, options, outputs)
        self.assertEqual(opts['stretch'],.30)
        self.assertEqual(dest,'Foto')
        self.assertTrue((self.root / 'confronto.png').exists())
        png, fits = self.root / 'sviluppo_16bit.png', self.root / 'master.fits'
        self.assertEqual(c.load_frame(str(png))[1]['bits'], 16)
        self.assertTrue(c.load_frame(str(fits))[1]['linear'])
        with patch.object(c, '_ios_files_picker', return_value=1) as picker:
            self.assertEqual(c._ios_export([png,fits], dest), 'Foto')
            picker.assert_called_once_with([fits])
            self.assertEqual(self.saved_images,[str(png)])

    def test_continuum_defaults_and_controls(self):
        for profile in ('Galassia / equilibrato','Delicato'):
            self.answers = [profile, 'Automatico']
            *_, opts, outputs = c._ios_initial_settings({'format':'JPEG','linear':False})
            self.assertTrue(opts['continuum'])
            self.assertEqual(opts['artificial_spikes'],0.)
            self.assertEqual(opts['galaxy_tint'],.65 if profile.startswith('Galassia') else 0.)
            self.answers = [profile, 'Personalizza']
            self.forms = [dict(galaxy_tint='0',artificial_spikes='80',layers=True)]
            *_, opts, outputs = c._ios_initial_settings({'format':'JPEG','linear':False})
            self.assertEqual(opts['galaxy_tint'],0.)
            self.assertEqual(opts['artificial_spikes'],.8)
            self.assertTrue(outputs['layers'])
            self.assertFalse(c._ios_profile_options(True)[profile]['continuum'])
        self.answers=['Galassia / equilibrato','Modulo singolo','Stelle']
        self.forms = [dict(artificial_spikes='40')]
        *_, opts, outputs = c._ios_initial_settings({'format':'JPEG','linear':False})
        self.assertEqual(opts['artificial_spikes'],.4)
        self.assertEqual(opts['galaxy_tint'],0.)
        self.assertFalse(any(opts[k] for k in c._IOS_SWITCHES))

    def test_sky_cleanup(self):
        for linear in (False, True):
            for name, defaults in c._ios_profile_options(linear).items():
                has_control = not linear and name == 'Nebulosa intensa'
                self.assertEqual('sky_cleanup' in defaults, has_control)
                if has_control:
                    self.assertEqual(defaults['sky_cleanup'],.85)
        info = {'format':'WEBP','linear':False}
        self.answers=['Nebulosa intensa', 'Personalizza']
        self.forms = [dict(sky_cleanup='101'),dict(sky_cleanup='0')]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['sky_cleanup'],0.)
        self.assertEqual(len(self.alerts),1)
        self.answers=['Nebulosa intensa','Modulo singolo','Rumore']
        self.forms = [dict(sky_cleanup='55,5')]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['sky_cleanup'],.555)
        self.assertEqual(opts['contrast'],0.)
        self.answers=['Nebulosa intensa','Modulo singolo','Stelle']
        self.forms = [{}]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['sky_cleanup'],0.)

    def test_urban_mosaic(self):
        mosaic = 'Mosaico / cielo urbano'
        self.assertNotIn(mosaic,c._ios_profile_options(True))
        info={'format':'WEBP','linear':False}
        self.answers=[mosaic,'Automatico']
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['mosaic_strength'],.9)
        self.assertTrue(opts['gradient'] and opts['neutralize'])
        self.answers=[mosaic,'Personalizza']
        self.forms=[dict(mosaic_strength='101'),dict(mosaic_strength='62,5')]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['mosaic_strength'],.625)
        self.assertEqual(len(self.alerts),1)
        self.answers=[mosaic,'Modulo singolo','Fondo mosaico']
        self.forms=[{}]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertTrue(opts['gradient'] and opts['neutralize'] and opts['dense_stars'])
        for key in c._IOS_NUMBERS:
            if key not in ('mosaic_strength','stretch'):
                self.assertEqual(opts.get(key,0),0.)
        self.answers=[mosaic,'Modulo singolo','Stelle']
        self.forms=[{}]
        *_, opts, _ = c._ios_initial_settings(info)
        self.assertEqual(opts['mosaic_strength'],0.)
        self.assertFalse(opts['gradient'])

    def test_cancel_and_retry(self):
        self.answers = [None]
        with self.assertRaises(c._IOSCancelled):
            c._ios_choice('Annulla', ['Uno'])
        results = [ValueError('animation is in progress'), 'OK']
        def present():
            v = results.pop(0)
            if isinstance(v, Exception):
                raise v
            return v
        self.assertEqual(c._ios_present('Test',present),'OK')


if __name__ == '__main__':
    unittest.main(verbosity=2)
