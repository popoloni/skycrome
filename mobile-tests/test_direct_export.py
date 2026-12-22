"""Real session and small FITS input. Only the iOS bridge and network are mocked."""
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from skymobile import session


class DirectExportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        available = patch.object(session.native, 'available', return_value=True)
        self.available = available.start()
        self.addCleanup(available.stop)
        self.s = session.Session(self.base/'Skycrome')
        self.addCleanup(self.s.close)
        self.sent = []

        def send(paths, destination):
            # Capture before the worker releases its temporary files.
            self.assertIs(threading.current_thread(), self.s.thread)
            self.sent.append((destination, {p: p.read_bytes() for p in paths}))

        bridge = patch.object(session.native, 'share', side_effect=send)
        self.share = bridge.start()
        self.addCleanup(bridge.stop)
        self.load()

    def load(self):
        path = self.base/'campo.fits'
        rgb = np.linspace(.001, .08, 64*48*3, dtype=np.float32).reshape(48,64,3)
        session.api.write_linear_fits(rgb, str(path), dict(format='FITS', linear=True))
        self.s.upload(path, 2048)
        result = self.wait()['result']
        self.request = dict(frame=result['frame'], recipe=result['recipe'])

    def wait(self, error=False):
        # Wait for the worker's finally block too, so disk assertions are reliable.
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            with self.s.cv:
                state = self.s.call('state', {})
                if not state['busy'] and self.s.running is None:
                    self.assertEqual(bool(state['error']), error, state['error'])
                    return state
            time.sleep(.005)
        self.fail('Export worker did not finish')

    def jobs(self):
        return self.s.call('archive', {})['jobs']

    def export(self, error=False, **kwargs):
        self.s.call('export', dict(self.request, **kwargs))
        return self.wait(error)

    def test_direct_uses_exact_final_png_and_only_requested_products(self):
        before = set(self.s.work.iterdir())
        finals = []
        for dest, options, expected in (
                ('file', {}, ['_finale.png']),
                ('photo', dict(layers=True), ['_finale.png', '_senza_stelle.png', '_stelle_ridotte.png']),
                ('share', dict(png16=True, master=True), ['_finale.png', '_sviluppo_16bit.png', '_master.fits'])):
            with self.subTest(destination=dest):
                state = self.export(archive=False, destination=dest, outputs=options)
                self.assertIsNone(state['saved'])
                self.assertEqual(self.jobs(), [])
                self.assertEqual(set(self.s.work.iterdir()), before)
                actual, files = self.sent.pop()
                self.assertEqual(actual, dest)
                self.assertEqual(len(files), len(expected))
                for suffix in expected:
                    self.assertTrue(any(p.name.endswith(suffix) for p in files))
                for path in files:
                    self.assertIn(self.s.work, path.parents)
                    self.assertFalse(path.exists())
                finals.append(next(data for p,data in files.items() if p.name.endswith('_finale.png')))
        self.assertEqual(self.share.call_count, 3)
        # Legacy clients omit archive. Their final file must be identical.
        saved = self.export()['saved']
        self.assertEqual(self.jobs(), [saved['folder']])
        self.assertEqual(finals, [self.s.media(saved['files'][0]['id']).read_bytes()] * 3)

    def test_direct_destination_defaults_to_no_archive_and_expires_old_downloads(self):
        older = self.export(archive=False)['saved']['files'][0]['id']
        path = self.s.media(older)
        self.export(destination='photo')
        self.share.assert_called_once()
        self.assertEqual(self.jobs(), [])
        self.assertFalse(path.exists())
        self.assertIsNone(self.s.media(older))

    def test_archive_and_send_once_keeps_report_private(self):
        state = self.export(archive=True, destination='file')
        self.assertIsNone(state['saved'])
        job, = self.jobs()
        folder = self.s.root/job
        final, = folder.glob('*_finale.png')
        self.assertTrue((folder/'elaborazione.json').is_file())
        self.share.assert_called_once()
        self.assertEqual(list(self.sent[0][1].values()), [final.read_bytes()])

    def test_photo_returns_to_idle_without_forcing_finalizers(self):
        # Both field logs ended between CONDIVISA photo and RIPOSO, even for
        # one PNG from an existing archive. Exercise both entry points.
        product = self.export()['saved']['files'][0]['id']
        with patch.object(session, 'gc') as collector:
            self.s.call('share', dict(ids=[product], destination='photo'))
            self.wait()
            self.export(destination='photo', archive=False)
            collector.collect.assert_not_called()
        events = [line.split(' | ')[1:3] for line in self.s.log.read_text().splitlines()]
        returns = [i for i, event in enumerate(events) if event == ['CONDIVISA', 'photo']]
        self.assertEqual(len(returns), 2)
        for i in returns:
            self.assertEqual(events[i+1][0], 'RIPOSO')
        self.export(destination='file', archive=False)
        self.assertEqual([dest for dest, _ in self.sent], ['photo', 'photo', 'file'])

    def test_direct_transfer_skips_session_reports_and_extra_copies(self):
        def verify(paths, destination):
            folder = paths[0].parent
            self.assertEqual(set(folder.iterdir()), set(paths))
            self.assertEqual(folder.parent, self.s.work)
        self.share.side_effect = verify
        self.export(destination='file', archive=False, outputs=dict(master=True, png16=True))
        self.share.assert_called_once()

    def test_cancel_or_error_cleans_staging_and_keeps_session_usable(self):
        before = set(self.s.work.iterdir())
        with patch.object(session.native, 'share',
                          side_effect=[session.native.Cancelled(), OSError('denied')]) as failed:
            self.assertEqual(self.export(destination='file', archive=False)['kind'], 'cancel')
            self.export(destination='photo', archive=False, error=True)
            self.assertEqual(failed.call_count, 2)
        self.assertEqual(set(self.s.work.iterdir()), before)
        self.assertEqual(self.jobs(), [])
        self.export(destination='photo', archive=False)
        self.share.assert_called_once()
        with patch.object(session.native, 'share', side_effect=session.native.Cancelled()):
            self.assertEqual(self.export(destination='file', archive=True)['kind'], 'cancel')
        job, = self.jobs()
        self.assertTrue((self.s.root/job/'elaborazione.json').is_file())

    def test_temporary_downloads_can_be_sent_and_expire_on_replacement_or_close(self):
        saved = self.export(archive=False)['saved']
        self.assertTrue(saved['temporary'])
        self.assertEqual(saved['folder'], '')
        self.assertTrue(any(f['name'] == 'elaborazione.json' for f in saved['files']))
        key = saved['files'][0]['id']
        path = self.s.media(key)
        self.assertIn(self.s.work, path.parents)
        self.s.call('share', dict(ids=[key], destination='photo'))
        self.wait()
        self.share.assert_called_once_with([path], 'photo')
        def expired(token, file):
            self.assertFalse(file.exists())
            self.assertIsNone(self.s.media(token))
            with self.assertRaises(ValueError):
                self.s.call('share', dict(ids=[token], destination='file'))

        second = self.export(archive=False)['saved']['files'][0]['id']
        expired(key, path)
        path2 = self.s.media(second)
        self.assertTrue(path2.is_file())
        self.load()
        expired(second, path2)
        last = self.export(archive=False)['saved']['files'][0]['id']
        path3 = self.s.media(last)
        self.assertEqual(self.jobs(), [])
        self.s.close()
        self.assertFalse(path3.exists())

    def test_online_download_can_be_temporary(self):
        output = Image.new('RGB', (64,48)), {'status':'ok'}
        with patch.object(session.api, 'annotate_online', return_value=output) as solve:
            self.s.call('online', dict(self.request, archive=False, confirm=True, key='test'))
            saved = self.wait()['saved']
            solve.assert_called_once()
        self.assertTrue(saved['temporary'])
        self.assertTrue(any(f['name'].endswith('_mappa_online.png') for f in saved['files']))
        self.assertEqual(self.jobs(), [])

    def test_reject_invalid_requests_before_side_effects(self):
        for args in (dict(archive=1), dict(archive='false'), dict(archive=None),
                     dict(destination='unknown'), dict(destination='photo', outputs={'master':True})):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.s.call('export', dict(self.request, **args))
        self.available.return_value = False
        with self.assertRaises(ValueError):
            self.s.call('export', dict(self.request, destination='file', archive=False))
        self.share.assert_not_called()
        self.assertEqual(self.jobs(), [])
