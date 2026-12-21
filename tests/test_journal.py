"""Verifica il recupero del diario 2.4.0 e la diagnostica delle sessioni interrotte."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cielo import journal
from cielo.journal import _Journal


class Journal(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.log = _Journal(self.root)

    def test_240_warning_can_be_recovered_after_dismissal(self):
        crash = (
            '2026-12-20 21:15:00 | INIZIO | 2.4.0 | Python 3 | memoria max 219 MB\n'
            '2026-12-20 21:15:09 | DIALOGO | Regolazioni | memoria max 803 MB\n')
        self.log.path.write_text(crash, encoding='utf-8')
        self.assertIn('memoria max 803 MB', self.log.interrupted())
        self.log.write('ANNULLATA', 'sessione precedente segnalata')
        self.log.write('INIZIO', '2.4.0')
        self.log.write('FINE')
        current = _Journal(self.root)
        self.assertIsNone(current.interrupted())
        self.assertEqual(current.archive_interruption(), crash)
        current.write('INIZIO', '2.4.1')
        current.write('DIALOGO', 'Diagnostica')
        self.assertEqual(current.last_interruption(), crash)
        self.assertIn('Diagnostica', current.read_text())
        self.assertEqual(current.snapshot.read_text(encoding='utf-8'), crash)
        current.write('FINE')
        current.trim(keep=2)
        restarted = _Journal(self.root)
        self.assertIsNone(restarted.interrupted())
        self.assertEqual(restarted.last_interruption(), crash)
        self.assertEqual(len(restarted.read_text().splitlines()), 2)

    def test_long_interruption_archived_before_rotation(self):
        rows = ['T | INIZIO | apertura | memoria max 34 MB\n']
        rows += ['T | FASE | {} | memoria max 45 MB\n'.format(n) for n in range(670)]
        self.log.path.write_text(''.join(rows), encoding='utf-8')
        self.log.archive_interruption()
        self.log.trim()
        self.assertEqual(len(self.log.read_text().splitlines()), 600)
        self.assertEqual(self.log.last_interruption(), ''.join(rows))
        self.log.write('INIZIO', 'prossima prova')
        self.log.write('FASE', 'nuovo punto')
        next_launch = _Journal(self.root)
        next_launch.archive_interruption()
        self.assertIn('nuovo punto', next_launch.last_interruption())
        self.assertNotIn('apertura', next_launch.last_interruption())
        self.assertIn('nuovo punto', next_launch.interrupted())

    def test_error_cancel_and_normal_end_are_not_crashes(self):
        self.assertEqual(self.log.last_interruption(), '')
        self.assertEqual(self.log.read_text(), '')
        self.assertIsNone(self.log.interrupted())
        for event in ('ANNULLATA', 'ERRORE', 'FINE'):
            self.log.write('INIZIO', 'prova')
            self.log.write(event, 'qualcosa | INIZIO | altro')
            self.assertIsNone(self.log.interrupted())
            self.assertEqual(self.log.last_interruption(), '')
        self.log.write('INIZIO', 'ultima')
        self.log.write('FASE', 'una cosa | FINE | seconda')
        restarted = _Journal(self.root)
        self.assertIn('seconda', restarted.interrupted())
        self.assertNotIn('qualcosa', restarted.last_interruption())

    def test_partial_utf8_record_and_new_session_stay_separate(self):
        self.log.path.write_bytes(b'T | INIZIO | prova\nT | DIALOGO | Regolazioni\n\xff\xf0')
        self.assertIn('Regolazioni', self.log.interrupted())
        self.log.archive_interruption()
        self.log.write('INIZIO', 'nuovo')
        self.log.write('FINE')
        self.assertIsNone(self.log.interrupted())
        self.assertIn('Regolazioni', self.log.last_interruption())
        self.assertEqual(len(self.log.read_text().splitlines()),5)

    def test_failed_log_access_and_rotation_do_not_erase_original(self):
        self.log.write('INIZIO', 'prima')
        self.log.write('FASE', 'memoria')
        self.log.write('FINE')
        before = self.log.path.read_bytes()
        with patch.object(journal.os, 'replace', side_effect=OSError('full')):
            self.log.trim(keep=1)
        self.assertEqual(self.log.path.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [self.log.path])
        self.assertTrue(self.log.error)
        broken = _Journal(self.log.path)
        broken.write('INIZIO')
        self.assertTrue(broken.error)
        self.assertIn('diagnostica.log', broken.read_text())
        self.assertIsNone(broken.interrupted())
        self.assertEqual(broken.last_interruption(), '')

    def test_named_secrets_in_old_and_new_logs_omitted_from_exports(self):
        self.log.path.write_text('T | INIZIO | prova\nT | FASE | api_key=SECRET\n',
                                 encoding='utf-8')
        self.log.write('FASE', 'Authorization: Bearer SECRET password: SECRET "apikey":"SECRET"')
        self.log.archive_interruption()
        for text in (self.log.read_text(), self.log.last_interruption(),
                     self.log.snapshot.read_text(encoding='utf-8')):
            self.assertNotIn('SECRET', text)
            self.assertIn('[omesso]', text)

    def test_failed_snapshot_preserves_diary_until_next_launch(self):
        self.log.write('INIZIO', 'prima')
        self.log.write('DIALOGO', 'Regolazioni')
        previous = self.log.path.read_bytes()
        launch = _Journal(self.root)
        with patch.object(journal.os, 'replace', side_effect=OSError('full')):
            launch.archive_interruption()
        self.assertTrue(launch.error)
        launch.trim(keep=1)
        self.assertEqual(self.log.path.read_bytes(), previous)
        retry = _Journal(self.root)
        retry.archive_interruption()
        self.assertEqual(retry.snapshot.read_bytes(), previous)

    def test_memory_peak_is_not_reported_as_current_on_ios(self):
        with patch.object(journal.sys,'platform','ios'), patch.object(journal, '_peak_memory_mb', return_value=803):
            self.log.write('DIALOGO', 'Regolazioni')
        detail = self.log.read_text()
        self.assertIn('memoria max 803 MB', detail)
        self.assertNotIn('attuale', detail)
        with patch.object(journal, '_peak_memory_mb', return_value=-1):
            self.assertIn('memoria max n.d.', journal._journal_memory())
