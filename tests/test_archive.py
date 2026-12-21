"""Verifica il passaggio a Skycrome con cartelle isolate e un risultato locale."""
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

import Skycrome_v2_5_0 as single
from cielo.ui import pythonista as modular


class Archive(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(Path, 'home', return_value=Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)
        self.old = Path.home() / 'Documents' / 'DwarfMini'
        self.new = self.old.with_name('Skycrome')

    def test_new_install(self):
        for app in (modular, single):
            self.assertEqual(app.app_folder(), self.new)
            self.assertFalse(self.old.exists())

    def test_active_archive_wins_if_both_present(self):
        self.old.mkdir(parents=True)
        self.new.mkdir()
        (self.old / 'diagnostica.log').write_text('precedente')
        for app in (modular, single):
            for name in ('diagnostica.log', 'Preset'):
                marker = self.new / name
                if name == 'Preset':
                    marker.mkdir()
                else:
                    marker.write_text('attuale')
                self.assertEqual(app.app_folder(), self.new)
                marker.rmdir() if marker.is_dir() else marker.unlink()
            self.assertEqual((self.old / 'diagnostica.log').read_text(), 'precedente')

    def test_reopen_old_result_with_new_script_folder(self):
        job = self.old / '20261220_211805'
        job.mkdir(parents=True)
        original = job / 'IC443_finale.png'
        Image.new('RGB', (12, 12), (31, 26, 22)).save(original)
        before = original.read_bytes()
        self.new.mkdir()
        (self.new / 'Skycrome_v2_5_0.py').touch()
        def choose(title, items, **kwargs):
            if title.startswith('Skycrome'):
                self.assertIn('Riapri un risultato', items)
                return 'Riapri un risultato'
            if title == 'Elaborazioni salvate':
                self.assertEqual(items, [job.name])
                return job.name
            self.assertTrue(kwargs['multiple'])
            self.assertEqual(items, [original.name])
            return items
        for app in (modular, single):
            with patch.dict(sys.modules, {'dialogs': SimpleNamespace(list_dialog=choose)}), \
                 patch.object(app, '_ios_export') as export:
                app._ios_work()
            export.assert_called_once_with([original])
            self.assertEqual(original.read_bytes(), before)
            self.assertEqual(len(list(self.new.iterdir())), 1)
