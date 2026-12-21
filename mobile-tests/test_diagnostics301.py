"""Memoria corrente, operazioni chiuse e recupero dei blocchi interrotti."""
import ctypes as c
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from skymobile import diagnostics as d


class MemoryTests(unittest.TestCase):
    def test_mach_resident_and_peak_are_separate_values(self):
        def read(task, flavor, data, count):
            self.assertEqual((task, flavor), (23, 20))
            self.assertEqual(c.sizeof(data), 48)
            self.assertEqual(c.cast(count, c.POINTER(c.c_uint32))[0], 12)
            data[:3] = [3000 << 20, 173 << 20, 726 << 20]
            return 0
        with patch.object(d.sys, 'platform', 'ios'), \
             patch.object(d, '_mach_api', return_value=(c.c_uint32(23), read)):
            self.assertEqual(d._journal_memory(), 'RSS attuale 173 MiB, memoria max 726 MiB')

    def test_mach_failure_short_record_or_missing_ffi(self):
        def short_read(task, flavor, data, count):
            c.cast(count, c.POINTER(c.c_uint32))[0] = 4
            return 0
        with patch.object(d.sys, 'platform', 'darwin'), \
             patch.object(d, '_peak_memory_mb', return_value=726):
            for reader in (short_read, lambda *args: 5):
                with patch.object(d, '_mach_api', return_value=(c.c_uint32(23), reader)):
                    self.assertEqual(d._journal_memory(), 'RSS attuale n.d., memoria max 726 MiB')
            with patch.object(d, '_mach_api', side_effect=ImportError):
                self.assertEqual(d._journal_memory(), 'RSS attuale n.d., memoria max 726 MiB')

    @unittest.skipUnless(Path('/proc/self/status').exists(), 'Richiede Linux')
    def test_proc_reports_current_and_peak(self):
        self.assertRegex(d._journal_memory(), r'RSS attuale \d+ MiB, memoria max \d+ MiB')


class JournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.log = d._Journal(self.root)

    def test_previous_native_panel_after_success_and_cancellation(self):
        self.log.write('INIZIO','Skycrome 3.0.0')
        for idle in ('PRONTA', 'VISTA', 'SALVATA', 'CONDIVISA', 'AVVISO', 'ANNULLATA', 'RIPOSO'):
            self.log.write('FASE','Attesa')
            self.log.write(idle, 'operazione gestita')
            launch = d._Journal(self.root)
            self.assertIsNone(launch.interrupted())
            self.assertEqual(launch.last_interruption(), '')
        self.log.write('FASE', 'Scegli l’immagine in Foto…')
        launch = d._Journal(self.root)
        self.assertIn('Foto…', launch.interrupted())
        first = launch.archive_interruption()
        self.assertIn('Foto…', first)
        launch.write('INIZIO', 'riapertura')
        launch.write('PRONTA')
        self.assertEqual(launch.last_interruption(), first)
        self.assertEqual(d.complete_log(launch.read_text(), first), launch.read_text())
        launch.write('FINE')
        restarted = d._Journal(self.root)
        self.assertIsNone(restarted.interrupted())
        self.assertEqual(restarted.last_interruption(), first)

    def test_legacy_and_active_blocks_are_distinct(self):
        older = 'T | INIZIO | Cielo DWARF 2.4\nT | DIALOGO | Regolazioni\n'
        self.log.path.write_text(older + 'T | ANNULLATA | sessione precedente segnalata\n'
                                 + 'T | INIZIO | Skycrome 3.0.0\nT | FINE | Skycrome\n',
                                 encoding='utf-8')
        self.assertIsNone(self.log.interrupted())
        self.assertEqual(self.log.last_interruption(), older)
        self.log.write('INIZIO', 'nuovo')
        self.log.write('FASE', 'Foto')
        self.assertEqual(self.log.last_interruption(), older)
        restarted = d._Journal(self.root)
        self.assertIn('Foto', restarted.last_interruption())
        self.assertNotIn('Regolazioni', restarted.last_interruption())

    def test_rotation_retains_launch_marker_and_recovers_partial_overlap(self):
        self.log.LIMIT = 10
        self.log.BATCH = 3
        self.log.write('INIZIO', 'inizio lungo')
        for number in range(27):
            self.log.write('FASE', str(number))
        launch = d._Journal(self.root)
        self.assertLessEqual(len(launch.read_text().splitlines()), 10)
        self.assertIn('26', launch.interrupted())
        first = launch.archive_interruption()
        self.assertIn('inizio lungo', first)
        launch.trim(keep=4)
        self.assertEqual(launch.last_interruption(), first)
        trimmed = launch.read_text()
        self.assertLess(len(trimmed), len(first))
        launch.write('INIZIO', 'seconda')
        combined = d.complete_log(launch.read_text(), first)
        self.assertEqual(combined, first + launch.read_text()[len(trimmed):])
        self.assertEqual(d.complete_log(combined, first), combined)
        self.assertEqual(d.complete_log('', first), first)
        self.assertEqual(d.complete_log(combined, ''), combined)

    def test_redact_and_recover_legacy_broken_tail(self):
        self.log.path.write_bytes(b'T | INIZIO | 3.0.0\nT | FASE | token=SECRET\n\xff\xf0')
        self.assertIn('[omesso]', self.log.interrupted())
        self.log.archive_interruption()
        self.log.write('INIZIO', 'nuova')
        self.log.write('FASE', 'Authorization: Bearer SECRET\n | FINE | successo')
        self.assertNotIn('SECRET', self.log.read_text())
        self.assertNotIn('SECRET', self.log.last_interruption())
        self.assertNotIn('SECRET', self.log.snapshot.read_text(encoding='utf-8'))
        restarted = d._Journal(self.root)
        self.assertIn('successo', restarted.interrupted())

    def test_storage_errors_do_not_block_image_processing(self):
        self.log.write('INIZIO', 'nuova')
        self.log.write('FASE', 'in corso')
        launch = d._Journal(self.root)
        original = launch.path.read_bytes()
        with patch('cielo.journal.os.replace', side_effect=OSError):
            launch.archive_interruption()
        self.assertTrue(launch.error)
        launch.trim(keep=1)
        self.assertEqual(launch.path.read_bytes(), original)
        broken = d._Journal(launch.path)
        broken.write('FASE', 'test')
        self.assertIn('diagnostica.log', broken.read_text())


if __name__ == '__main__':
    unittest.main()
