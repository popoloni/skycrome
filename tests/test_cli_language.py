"""Language switches affect terminal text only, across both processing paths."""
import os
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

from cielo import api
from cielo.i18n import get_language
from cielo.ui.cli import main
from tests.test_cli import ROOT, canonical
from tests.test_processing import _scene


class CommandLanguage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def cli(self, *args, status=0, default='it'):
        run = subprocess.run([sys.executable, '-B', str(ROOT / 'Sviluppa.py'), *args],
                             cwd=self.root, capture_output=True, text=True,
                             env={**os.environ, 'HOME': str(self.root), 'SKYCROME_LANG': default})
        self.assertEqual(run.returncode, status, run.stderr)
        return run.stdout if status == 0 else run.stderr

    def test_select_before_help_and_reject_unknown_code(self):
        english = self.cli('--help', '--lang', 'en')
        self.assertIn('Local astrophotography processing', english)
        self.assertIn('--profile galaxy', english)
        self.assertNotIn('--profilo', english)
        self.assertIn('--no-deconvolution', english)
        italian = self.cli('--lang=it', '--help', default='en')
        self.assertIn('Sviluppo astrofotografico locale', italian)
        self.assertIn('--profilo galassia', italian)
        self.assertIn('--lang', self.cli('--lang', 'zz', '--help', status=2))

    def test_language_override_only_lasts_one_call(self):
        language = get_language()
        other = 'en' if language == 'it' else 'it'
        with redirect_stdout(StringIO()), self.assertRaises(SystemExit) as result:
            main(['--lang', other, '--help'])
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(get_language(), language)

    def test_localized_errors_protect_destination(self):
        source = self.root / 'Stelle.png'
        Image.fromarray(np.uint8(_scene() * 255)).save(source)
        protected = self.root / 'Foto'
        protected.mkdir()
        (protected / 'existing').write_bytes(b'data')
        text = self.cli(source, protected, '--lang', 'en', status=2)
        self.assertIn('empty output folder', text)
        self.assertEqual((protected / 'existing').read_bytes(), b'data')
        text = self.cli(source, 'output', '--lang=en', '--profilo', 'galassia',
                        '--stars', '101', status=2)
        self.assertIn('percentage between 0 and 100', text)
        self.assertFalse((self.root / 'output').exists())

    def test_processing_parity(self):
        stack, photo = self.root / 'input.tif', self.root / 'input.png'
        api.save_tiff16(_scene() * .02, stack)
        Image.fromarray(np.uint8(_scene() * 255)).save(photo)
        for src, it, en in [
            (photo, '--profilo galassia --diffuso 73,5 --stelle 22',
             '--profile galaxy --diffuse 73.5 --stars 22'),
            (photo, '--profilo nebulosa', '--profile nebula'),
            (stack, '--profilo mosaico --transizione 42 --mobile --spenta',
             '--profile mosaic --transition 42 --mobile --no-deconvolution'),
            (stack, '--profilo campo --solo-campo', '--profile field --solve-only'),
        ]:
            with self.subTest(profile=en):
                folders = []
                for code, args in [('it', it), ('en', en)]:
                    folder = self.root / (code + en.split()[1])
                    folders.append(folder)
                    output = self.cli(src, folder, '--lang', code, *args.split())
                    if '--solve-only' in en:
                        self.assertIn('catalogue' if code == 'en' else 'catalogo', output)
                        if code == 'en':
                            self.assertNotIn('catalogo', output)
                    else:
                        self.assertIn('Saved to' if code == 'en' else 'Salvato in', output)
                        if code == 'en':
                            self.assertNotIn('stelle', output)
                by_language = [{p.name: canonical(p) for p in f.iterdir()} for f in folders]
                self.assertTrue(by_language[0])
                self.assertEqual(*by_language)
