"""Protezione della foto precedente e annullamenti prima dell'invio."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from skymobile.model import Frame
from skymobile.session import Session


class ProtectSource(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.original = np.linspace(0, 1, num=600*720*3, dtype=np.float32).reshape(600,720,3)[:,::-1]
        self.frame = Frame(self.original, {}, {}, 'RGB')

    def test_float_source_mapped_once_including_non_contiguous_values(self):
        self.frame.park(self.root)
        parked = self.frame.rgb
        self.assertIsNot(parked, self.original)
        self.assertEqual(parked.dtype, self.original.dtype)
        self.assertEqual(self.original.tobytes(), parked.tobytes())
        self.frame.park(self.root)
        self.assertIs(self.frame.rgb, parked)
        self.assertFalse(list(self.root.iterdir()))

    def test_no_disk_or_mapping_support_keeps_old_pixels(self):
        for target in ('tempfile.TemporaryFile', 'numpy.memmap'):
            with self.subTest(target=target), patch(target,side_effect=OSError('disco pieno')):
                self.frame.park(self.root)
                self.assertIs(self.frame.rgb, self.original)
                self.assertFalse(list(self.root.iterdir()))

    def test_no_large_file_for_small_inputs(self):
        small = Frame(self.original[:40],{},{},'Piccola')
        with patch('tempfile.TemporaryFile') as temp:
            small.park(self.root)
            temp.assert_not_called()


class Withdrawals(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.s = Session(self.root)
        self.addCleanup(self.s.close)

    def test_cancel_before_post_and_ignore_duplicate_cancel(self):
        first, second = 'a'*24,'b'*24
        self.s.call('cancel', dict(ticket=first))
        with self.assertRaises(RuntimeError):
            self.s.call('demo', dict(ticket=first))
        with self.s.cv:
            seq = self.s.call('demo', dict(ticket=second))['seq']
            self.s.call('cancel',dict(ticket=first))
            self.assertEqual(self.s.queue[0],seq)
            self.assertTrue(self.s.status['busy'])
            self.s.call('cancel',dict(ticket=second))
            self.assertFalse(self.s.status['busy'])
            self.assertIsNone(self.s.queue)
        self.assertIn('ANNULLATA', self.s.log.read_text())

    def test_late_upload_never_reaches_the_worker(self):
        ticket = 'e'*24
        self.s.call('cancel',dict(ticket=ticket))
        source=self.root/'ritardo.png'
        source.write_bytes(b'corpo arrivato dopo annullamento')
        with self.assertRaises(RuntimeError):
            self.s.upload(source,2048,ticket=ticket)
        self.assertFalse(list(self.s.work.iterdir()))
        self.assertEqual(self.s.seq,0)

    def test_bad_id_never_cancels_the_active_selection(self):
        with self.s.cv:
            self.s.call('demo', dict(ticket='a'*24))
            for bad in (False,42,'*'*24, 'a'*100000, {'foo':1}):
                with self.assertRaises(ValueError):
                    self.s.call('cancel',dict(ticket=bad))
            self.assertTrue(self.s.status['busy'])
            self.s.call('cancel', {})
            self.assertFalse(self.s.status['busy'])


if __name__ == '__main__':
    unittest.main()
