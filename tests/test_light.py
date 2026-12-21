"""Limite di lavoro opzionale su File, Foto e percorsi di decodifica nativi."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

from cielo import api
from cielo.ui import pythonista


class LightMode(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / 'campo.png'
        self.picture = Image.new('RGB', (2560, 240), (15, 16, 22))
        self.picture.save(self.path)

    def test_limit_at_decode_and_no_upscaling(self):
        decode = Mock(side_effect=AssertionError('Decoder nativo inatteso'))
        regular, info = api.load_mobile_frame(self.path, self.root, decode)
        light, reduced = api.load_mobile_frame(self.path, self.root, decode, max_side=1280)
        self.assertEqual(info['working_size'], (2048, 192))
        self.assertEqual(reduced['working_size'], (1280, 120))
        self.assertEqual(reduced['original_size'], self.picture.size)
        self.assertLess(light.nbytes, .4 * regular.nbytes)
        small = self.root / 'piccola.jpg'
        self.picture.resize((100, 160)).save(small)
        rgb, info = api.load_mobile_frame(small, self.root, decode, max_side=1280)
        self.assertEqual(rgb.shape, (160, 100, 3))

    def test_high_depth_remains_high_depth(self):
        data = np.full((240, 2560, 3), 101 / 65535, dtype=np.float32)
        data[..., 2] *= 2
        decode = Mock(side_effect=AssertionError('Conversione a 8 bit'))
        for fmt, save, bits in [('TIFF', api.save_tiff16, 16), ('PNG', api.save_png16, 16),
                                ('FITS', api.write_linear_fits, -32)]:
            with self.subTest(format=fmt):
                path = self.root / ('stack.' + fmt.lower())
                if fmt == 'FITS':
                    save(data, str(path), {'linear': True})
                else:
                    save(data, path)
                rgb, info = api.load_mobile_frame(path, self.root, decode, max_side=1280)
                self.assertEqual((info['format'], info['bits']), (fmt, bits))
                self.assertEqual(rgb.shape, (120, 1280, 3))
                expected = [.5, .5, 1.] if fmt == 'FITS' else data[0, 0]
                np.testing.assert_allclose(rgb[60, 640], expected, atol=1e-7)

    def test_native_webp_and_heif(self):
        path = self.root / 'asset.bin'
        for kind, header in [('WebP', b'RIFF0000WEBP'), ('HEIF', b'0000ftypheic')]:
            with self.subTest(kind=kind):
                path.write_bytes(header + bytes(48))
                decode = Mock(return_value=SimpleNamespace(size=self.picture.size,
                                                           to_png=self.path.read_bytes))
                rgb, info = api.load_mobile_frame(path, self.root, decode, max_side=1280)
                decode.assert_called_once_with(path.read_bytes())
                self.assertEqual(info['source_format'], kind)
                self.assertEqual(rgb.shape, (120, 1280, 3))

    def test_photos_native_fallback(self):
        asset = SimpleNamespace(get_image_data=Mock(return_value=None),
                                get_image=Mock(return_value=self.picture))
        rgb, info = api.load_photo_asset(asset, self.root, None, max_side=1280)
        asset.get_image.assert_called_once_with(original=False)
        self.assertEqual(info['original_size'], self.picture.size)
        self.assertEqual(rgb.shape, (120, 1280, 3))

    def test_manual_edit_saves_reduced_image_and_records_original_size(self):
        steps = ['Modalità leggera · 1280 px', 'File', 'Delicato', 'Personalizza',
                 'Contrasto locale', '15%', 'Applica', 'Conserva solo in Pythonista']

        def choose(title, items):
            step = steps.pop(0)
            if step == 'Contrasto locale':
                step, = [item for item in items if item.endswith(' · Contrasto locale')]
            self.assertIn(step, items, title)
            return step

        dialogs = SimpleNamespace(list_dialog=choose, pick_document=lambda types: str(self.path))
        with patch.dict(sys.modules, dict(dialogs=dialogs, console=SimpleNamespace())), \
                patch.object(Path, 'home', return_value=self.root), \
                patch.object(pythonista, '_IOS_SETTLE', 0), \
                patch.object(pythonista, 'try_solve_field', return_value={'status': 'unsolved'}), \
                redirect_stdout(io.StringIO()):
            pythonista._ios_work()
        self.assertEqual(steps, [])
        report, = self.root.glob('Documents/Skycrome/*/elaborazione.json')
        session = json.loads(report.read_text(encoding='utf-8'))
        self.assertEqual(session['opzioni']['contrast'], .15)
        self.assertEqual(session['input']['original_size'], [2560, 240])
        self.assertEqual(session['input']['working_size'], [1280, 120])
        result, = report.parent.glob('*_finale.png')
        with Image.open(result) as image:
            self.assertEqual(image.size, (1280, 120))

    def test_source_change_resets_limit_before_next_open(self):
        light = 'Modalità leggera · 1280 px'
        change = 'Cambia file o foto'
        steps = [light, 'File', change, light, 'Foto', change,
                 light, None, 'File', change, 'Foto', change, None]
        inputs = []

        def choose(title, items):
            step = steps.pop(0)
            if step is not None:
                self.assertIn(step, items, title)
            if title == 'Apertura a 1280 px':
                self.assertEqual(items, ['File', 'Foto'])
            return step

        def data(original):
            self.assertFalse(original)
            stream = io.BytesIO(self.path.read_bytes())
            stream.uti = 'public.png'
            return stream

        def solve(rgb, progress):
            inputs.append(rgb.shape)
            return {'status': 'unsolved'}

        asset = SimpleNamespace(media_type='image', get_image_data=data)
        dialogs = SimpleNamespace(list_dialog=choose, pick_document=lambda types: str(self.path))
        photos = SimpleNamespace(pick_asset=lambda title: asset)
        with patch.dict(sys.modules, dict(dialogs=dialogs, photos=photos, console=SimpleNamespace())), \
                patch.object(Path, 'home', return_value=self.root), \
                patch.object(pythonista, '_IOS_SETTLE', 0), \
                patch.object(pythonista, 'try_solve_field', solve), redirect_stdout(io.StringIO()), \
                self.assertRaises(pythonista._IOSCancelled):
            pythonista._ios_work()
        self.assertEqual(steps, [])
        self.assertEqual(inputs, [(120, 1280, 3)] * 2 + [(192, 2048, 3)] * 2)


if __name__ == '__main__':
    unittest.main()
