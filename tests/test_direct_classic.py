"""Classic exporter: real decode, review, publication and file lifetime."""
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from cielo.ui import pythonista
import Skycrome_v2_5_0 as bundle


class DirectClassicTests(unittest.TestCase):
    def run_flow(self, app, action, destination, archive):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        root = base/'Skycrome'
        root.mkdir()
        source = base/'campo.png'
        Image.new('RGB', (64,48), (13,24,29)).save(source)
        answers = ['Delicato', 'Automatico', action]
        sent = []

        def choose(title, items):
            self.assertTrue(answers, title)
            label = app.tr(answers.pop(0))
            self.assertIn(label, items, title)
            return label

        def send(where, paths):
            for path in paths:
                sent.append((where, path, path.read_bytes()))
            return len(paths)

        native = dict(console=SimpleNamespace(),
                      dialogs=SimpleNamespace(pick_document=lambda types: str(source),
                                              list_dialog=choose))
        with patch.dict(sys.modules, native), patch.object(app, '_IOS_SETTLE', 0), \
                patch.object(app, '_ios_save_pngs', side_effect=lambda paths: send('Foto', paths)), \
                patch.object(app, '_ios_files_picker', side_effect=lambda paths: send('File', paths)), \
                redirect_stdout(io.StringIO()):
            self.assertFalse(app._ios_source_session(root, 'File'))

        self.assertFalse(answers)
        self.assertEqual(len(sent), int(destination is not None))
        if destination:
            where, path, data = sent[0]
            self.assertEqual(where, destination)
            self.assertTrue(path.name.endswith('_finale.png'))
            with Image.open(io.BytesIO(data)) as im:
                self.assertEqual(im.size, (64,48))
                im.verify()
        if archive:
            folder, = root.iterdir()
            self.assertTrue((folder/'elaborazione.json').is_file())
            final, = folder.glob('*_finale.png')
            if destination:
                self.assertEqual(path, final)
                self.assertEqual(data, final.read_bytes())
            return final.read_bytes()
        self.assertEqual(list(root.iterdir()), [])
        self.assertFalse(path.exists())
        return data

    def test_direct_and_archived_files_are_identical(self):
        for app in (pythonista, bundle):
            for dest in ('Foto', 'File'):
                with self.subTest(app=app.__name__, destination=dest):
                    action = 'Salva in ' + dest
                    direct = self.run_flow(app, action, dest, False)
                    kept = self.run_flow(app, action + ' e in archivio', dest, True)
                    self.assertEqual(direct, kept)

    def test_keep_only_in_pythonista_never_calls_native_export(self):
        for app in (pythonista, bundle):
            with self.subTest(app=app.__name__):
                self.run_flow(app, 'Conserva solo in Pythonista', None, True)
