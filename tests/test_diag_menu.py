"""Diagnostica in Pythonista. Selettori simulati, diario su disco temporaneo."""

from contextlib import redirect_stdout, redirect_stderr
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cielo.journal import _Journal
from cielo.ui import pythonista as ui


SOURCE = 'Skycrome · Per i TIFF scegli File'
MENU = 'Diagnostica'
CRASH = 'Ultima interruzione'
FULL = 'Registro completo'
PATH = 'Percorso del registro'
SAVE = 'Salva in File (.txt)'
BACK = 'Indietro'
COPY = 'Copia testo'
SHOW = 'Mostra'
OLD = ('2026-12-20 21:15:00 | INIZIO | Cielo DWARF 2.4.0 | memoria max 224 MB\n'
       '2026-12-20 21:15:50 | DIALOGO | Regolazioni | memoria max 803 MB\n')


class DiagnosticMenu(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home / 'Documents' / 'DwarfMini'
        self.folder.mkdir(parents=True)
        self.log = _Journal(self.folder)
        self.log.path.write_text(OLD, encoding='utf-8')
        self.alerts, self.copies, self.files = [], [], []

    def drive(self, steps, startup=None, picker=1, copy_error=False):
        """Esegue i menu reali, simulando le chiamate a Pythonista."""
        dialogs, scripted = [], list(steps)

        def select(title, items, **kwargs):
            if not scripted:
                raise AssertionError(('Menu inatteso', title))
            supposed, answer = scripted.pop(0)
            dialogs.append((title, list(items)))
            self.assertEqual(title, supposed)
            if title == MENU:
                self.assertEqual(list(items), [CRASH, FULL, PATH, BACK])
            if title in (CRASH, FULL):
                self.assertEqual(list(items), [SHOW, COPY, SAVE, BACK])
            if answer is not None:
                self.assertIn(answer, items)
            return answer

        def alert(title, message='', *buttons, **kwargs):
            self.alerts.append((title, message, buttons))
            if title == 'Chiusura inattesa':
                return 1 if startup is None else startup
            return 1

        def copy(text):
            if copy_error:
                raise RuntimeError('Appunti non disponibili')
            self.copies.append(text)

        def choose_path(paths):
            path, = paths
            self.assertIsInstance(path, Path)
            self.assertTrue(path.is_file())
            self.assertEqual(path.suffix, '.txt')
            self.assertIn(Path(tempfile.gettempdir()).resolve(), path.resolve().parents)
            self.assertNotIn(self.home, path.parents)
            self.files.append((path, path.read_text(encoding='utf-8')))
            if isinstance(picker, Exception):
                raise picker
            return picker

        mocks = dict(dialogs=SimpleNamespace(list_dialog=select),
                     console=SimpleNamespace(alert=alert), clipboard=SimpleNamespace(set=copy))
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(sys.modules, mocks), patch.object(Path, 'home', return_value=self.home), \
                patch.object(ui, '_IOS_SETTLE', 0), patch.object(ui, '_ios_files_picker', choose_path), \
                patch.object(ui, '_ios_load', side_effect=AssertionError('Lettura foto')) as load, \
                patch('urllib.request.urlopen', side_effect=AssertionError('Connessione')) as network, \
                redirect_stdout(stdout), redirect_stderr(stderr):
            if startup is not None:
                ui.run_ios()
            else:
                ui._ios_diagnostics(self.log)
        self.assertEqual(stderr.getvalue(), '')
        self.assertEqual(scripted, [], dialogs)
        self.assertEqual(len(dialogs), len(steps))
        load.assert_not_called()
        network.assert_not_called()
        for path, _ in self.files:
            self.assertFalse(path.exists(), 'Il file temporaneo va eliminato dopo il selettore')
        if startup is not None:
            self.assertIsNone(ui._JOURNAL[0])
            self.assertNotIn(' | ERRORE | ', self.log.read_text())
        return stdout.getvalue()

    def test_startup_shortcut_and_copy_before_source_selection(self):
        self.drive([(MENU, CRASH), (CRASH, COPY), (MENU, BACK), (SOURCE, None)], startup=2)
        warning, = [a for a in self.alerts if a[0] == 'Chiusura inattesa']
        self.assertIn('Regolazioni', warning[1])
        self.assertIn('803', warning[1])
        self.assertEqual(warning[2][:2], ('Continua', MENU))
        self.assertEqual(self.copies, [OLD])
        self.assertEqual(self.log.snapshot.read_text(encoding='utf-8'), OLD)
        self.assertIsNone(self.log.interrupted())

    def test_continue_then_open_from_source_menu(self):
        text = self.drive([(SOURCE, MENU), (MENU, CRASH), (CRASH, SHOW), (MENU, BACK),
                           (SOURCE, None)], startup=1)
        self.assertIn(OLD.strip(), text)
        self.assertTrue(any('Regolazioni' in message for title, message, _ in self.alerts
                            if title != 'Chiusura inattesa'))

    def test_already_dismissed_in_240_can_still_be_exported(self):
        self.log.write('ANNULLATA', 'sessione precedente segnalata')
        self.log.write('INIZIO', '2.4.0')
        self.log.write('FINE')
        self.drive([(SOURCE, MENU), (MENU, CRASH), (CRASH, SAVE), (MENU, FULL), (FULL, COPY),
                    (MENU, PATH), (MENU, BACK), (SOURCE, None)], startup=1)
        self.assertFalse(any(title == 'Chiusura inattesa' for title, _, _ in self.alerts))
        self.assertEqual(len(self.files), 1)
        self.assertEqual(self.files[0][1], OLD)
        self.assertIn('sessione precedente segnalata', self.copies[0])
        self.assertNotIn(' | DIALOGO | Diagnostica | ', self.copies[0])
        self.assertTrue(any(str(self.log.path) in message for _, message, _ in self.alerts))

    def test_first_launch_has_no_interruption_to_share(self):
        self.log.path.unlink()
        self.drive([(SOURCE, MENU), (MENU, CRASH), (MENU, BACK), (SOURCE, None)], startup=1)
        self.assertFalse(any(title == 'Chiusura inattesa' for title, _, _ in self.alerts))
        self.assertTrue(any('Nessuna interruzione' in text for _, text, _ in self.alerts))
        self.assertEqual(self.files, [])
        self.assertEqual(self.copies, [])

    def test_menu_cancellation_never_saves_or_copies(self):
        self.drive([(MENU, FULL), (FULL, None), (MENU, CRASH), (CRASH, BACK), (MENU, None)])
        self.assertEqual(self.files, [])
        self.assertEqual(self.copies, [])
        self.assertEqual(self.log.read_text(), OLD)

    def test_cancelled_and_failed_exports_leave_source_available(self):
        for result in (0, OSError('Esportazione non riuscita')):
            with self.subTest(result=result):
                self.files.clear()
                self.copies.clear()
                self.alerts.clear()
                self.drive([(MENU, FULL), (FULL, SAVE), (MENU, FULL), (FULL, COPY), (MENU, BACK)],
                           picker=result)
                self.assertEqual(len(self.files), 1)
                self.assertIn('non confermato' if result == 0 else 'non riuscita', self.alerts[0][1])
                self.assertEqual(self.copies, [OLD])
                self.assertEqual(self.log.read_text(), OLD)

    def test_unavailable_clipboard_does_not_close_menu(self):
        self.drive([(MENU, FULL), (FULL, COPY), (MENU, CRASH), (CRASH, SAVE), (MENU, BACK)],
                   copy_error=True)
        self.assertEqual(self.copies, [])
        self.assertIn('non riuscita', self.alerts[0][1])
        self.assertEqual(len(self.files), 1)
        self.assertEqual(self.files[0][1], OLD)
