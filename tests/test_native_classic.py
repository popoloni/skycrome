"""Classic TIFF export keeps the source available after the picker is gone."""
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
from cielo.ui import pythonista as ui


class NativeClassicTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.stack = self.base / 'campo.tif'
        self.size = (132, 2112)
        rgb = np.full((2112, 132, 3), .13, np.float32)
        rgb[50::90, 12::64, :] = .98
        api.save_tiff16(rgb, self.stack)

    def test_photo_retains_the_decoded_tiff_even_when_uti_is_missing(self):
        for uti, side in [('public.tiff', 2048), ('', 1280)]:
            with self.subTest(uti=uti), tempfile.TemporaryDirectory() as tmp:
                work = Path(tmp)
                stream = io.BytesIO(self.stack.read_bytes())
                stream.uti = uti

                def data(original):
                    self.assertFalse(original)
                    return stream

                asset = SimpleNamespace(media_type='image', get_image_data=data)
                photos = SimpleNamespace(pick_asset=lambda title: asset)
                with patch.dict(sys.modules, photos=photos), patch.object(ui, '_IOS_SETTLE', 0):
                    rgb, info, _ = ui._ios_load_sized('Foto', work, side)
                self.assertEqual(rgb.shape[0], side)
                self.assertEqual(api.native_tiff_size(info), self.size)
                self.assertEqual((work / 'original.tif').read_bytes(), self.stack.read_bytes())
                self.assertTrue(stream.closed)

    def test_file_export_after_picker_access_ends(self):
        # A working limit constrains the preview, not the published TIFF products.
        root = self.base / 'Skycrome'
        choices = ['Già sviluppato, con stretch', 'Delicato', 'Automatico',
                   'Conserva solo in Pythonista']

        def choose(title, items):
            step = ui.tr(choices.pop(0))
            self.assertIn(step, items, title)
            return step

        def solve(rgb, progress):
            self.assertEqual(rgb.shape[:2], (1280, 80))
            self.stack.unlink()
            return dict(status='unsolved')

        dialogs = SimpleNamespace(list_dialog=choose, pick_document=lambda types: str(self.stack))
        with patch.dict(sys.modules, dialogs=dialogs, console=SimpleNamespace()), \
                patch.object(ui, '_IOS_SETTLE', 0), patch.object(ui, 'try_solve_field', solve), \
                patch.object(ui, 'prepare_native_export', wraps=api.prepare_native_export) as prepare, \
                redirect_stdout(io.StringIO()):
            self.assertFalse(ui._ios_source_session(root, 'File', max_side=1280))
        self.assertFalse(choices)
        prepare.assert_called_once()
        self.assertFalse(Path(prepare.call_args.args[0]).exists())
        job, = root.iterdir()
        report = json.loads((job / 'elaborazione.json').read_text(encoding='utf-8'))
        self.assertEqual(report['input']['working_size'], [80, 1280])
        self.assertNotIn('limitato a 1280 px', str(report['input'].get('warnings')))
        for suffix, depth in [('_finale.png', 8), ('_sviluppo_16bit.png', 16)]:
            path, = job.glob('*' + suffix)
            with Image.open(path) as output:
                self.assertEqual(output.size, self.size)
                output.verify()
            self.assertEqual(path.read_bytes()[24], depth)

    def test_selecting_the_optional_png16_does_not_change_direct_pngs(self):
        controls = ui._ios_settings_flow
        images = {}
        for enabled in (False, True):
            choices = ['Già sviluppato, con stretch', 'Delicato', 'Automatico', 'Salva in Foto']

            def settings(info, resume):
                result = controls(info, resume)
                result[-1].update(png16=enabled, layers=True)
                return result

            def send(paths):
                images[enabled] = [p.read_bytes() for p in paths]
                return len(paths)

            dialogs = SimpleNamespace(list_dialog=lambda title, items: ui.tr(choices.pop(0)),
                                      pick_document=lambda types: str(self.stack))
            root = self.base / 'Skycrome'
            with patch.dict(sys.modules, dialogs=dialogs, console=SimpleNamespace()), \
                    patch.object(ui, '_IOS_SETTLE', 0), patch.object(ui, '_ios_settings_flow', settings), \
                    patch.object(ui, 'try_solve_field', return_value={'status': 'unsolved'}), \
                    patch.object(ui, '_ios_save_pngs', send), redirect_stdout(io.StringIO()):
                self.assertFalse(ui._ios_source_session(root, 'File', max_side=1280))
            self.assertFalse(root.exists())
            self.assertEqual(len(images[enabled]), 3 + enabled)
            for encoded in images[enabled]:
                with Image.open(io.BytesIO(encoded)) as output:
                    self.assertEqual(output.size, self.size)
        self.assertEqual(images[False], images[True][:3])
