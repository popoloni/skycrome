"""Skycrome 3.0.1. Simula pannelli nativi anche quando iOS non risponde."""
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]
from cielo.ui import pythonista
from skymobile import native
from skymobile.session import Session, Superseded


class PickerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.stage = self.root / 'stage'
        self.image = self.root / 'identificativo_privato.png'
        Image.new('RGB', (160,96), (42,23,99)).save(self.image)
        self.file = Mock(return_value=str(self.image).encode())
        self.photo = Mock()
        self.events = []
        self.native_threads = []

        @contextmanager
        def pool():
            ident = threading.current_thread()
            self.native_threads.append(ident)
            try:
                yield
            finally:
                self.native_threads.remove(ident)

        modules = dict(console=SimpleNamespace(open_in=Mock()),
                       dialogs=SimpleNamespace(pick_document=self.file),
                       ui=SimpleNamespace(Image=SimpleNamespace(from_data=Mock())),
                       photos=SimpleNamespace(pick_asset=self.photo, create_image_asset=Mock()),
                       objc_util=SimpleNamespace(ObjCClass=lambda x: SimpleNamespace(
                           isMainThread=lambda:False), autoreleasepool=pool, on_main_thread=lambda f:f))
        for mock in (patch.dict(sys.modules, modules),
                     patch.object(pythonista, '_IOS_SETTLE', 0),
                     patch.object(pythonista, '_IOS_LAST_CLOSE', [0.]),
                     patch.object(native, '_POLL', .02)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_photo_transfer_then_release_before_analysis(self):
        stream = BytesIO(self.image.read_bytes())
        stream.uti = 'public.png'
        caller = threading.current_thread()

        def choose(**kw):
            self.assertTrue(threading.current_thread().daemon)
            self.assertNotEqual(caller, threading.current_thread())
            self.assertIn(threading.current_thread(), self.native_threads)
            self.assertTrue(self.events[-1].startswith('Scegli'))
            return SimpleNamespace(media_type='image', get_image_data=transfer)

        def transfer(original):
            self.assertFalse(original)
            self.assertEqual(self.native_threads, [caller])
            self.assertTrue(self.events[-1].startswith('Selettore Foto chiuso'))
            return stream

        def progress(message):
            self.events.append(message)
            if message.startswith('Trasferimento'):
                self.assertTrue(stream.closed)
            if message.startswith('Immagine caricata'):
                self.assertFalse(self.native_threads)
                self.assertEqual(list(self.stage.iterdir()), [])

        self.photo.side_effect = choose
        pixels, info, stem = native.load('photo', self.stage, 2048, progress)
        ref, meta = pythonista._ios_read_sized(self.image, self.stage, 2048)
        np.testing.assert_array_equal(pixels, ref)
        self.assertEqual((stem, info['bits']), ('Foto', meta['bits']))
        self.assertEqual([x.split()[0] for x in self.events],
                         ['Scegli','Selettore','Trasferimento','Decodifica','Immagine'])

    def test_file_name_private_and_pixels_unchanged(self):
        pixels, info, stem = native.load('file', self.stage, 128, self.events.append)
        ref, meta = pythonista._ios_read_sized(self.image, self.stage, 128)
        np.testing.assert_array_equal(pixels, ref)
        self.assertEqual((stem, info), (self.image.stem, meta))
        self.assertTrue(self.events[1].startswith('Selettore File chiuso'))
        self.assertNotIn(self.image.stem, ' '.join(self.events))
        self.assertTrue(self.image.is_file())
        self.assertFalse(self.native_threads)

    def test_cancel_after_selection_avoids_transfer(self):
        read = Mock()
        self.photo.return_value = SimpleNamespace(media_type='image', get_image_data=read)
        def progress(message):
            if message.startswith('Selettore Foto chiuso'):
                raise Superseded
        with self.assertRaises(Superseded):
            native.load('photo', self.stage, 2048, progress)
        read.assert_not_called()
        self.assertEqual(list(self.stage.iterdir()), [])
        self.assertFalse(self.native_threads)

    def test_cancel_after_transfer_cleans_temporary_copy(self):
        stream = BytesIO(self.image.read_bytes())
        stream.uti = 'public.png'
        self.photo.return_value = SimpleNamespace(media_type='image', get_image_data=lambda **kw:stream)
        def progress(message):
            if message.startswith('Trasferimento'):
                raise Superseded
        with patch.object(pythonista,'_ios_read_sized') as decode:
            with self.assertRaises(Superseded):
                native.load('photo', self.stage, 2048, progress)
            decode.assert_not_called()
        self.assertTrue(stream.closed)
        self.assertEqual(list(self.stage.iterdir()), [])
        self.assertFalse(self.native_threads)

    @contextmanager
    def held(self, picker, result):
        opened, release = threading.Event(), threading.Event()
        threads = []
        def block(**kw):
            threads.append(threading.current_thread())
            opened.set()
            if not release.wait(5):
                raise RuntimeError('Test fermo nel selettore')
            return result
        picker.side_effect = block
        try:
            yield opened
        finally:
            release.set()
            picker.side_effect = None
            for thread in threads:
                thread.join(1)
                self.assertFalse(thread.is_alive())

    def test_cancel_detaches_worker_but_gate_protects_late_native_reply(self):
        read = Mock()
        asset = SimpleNamespace(media_type='image', get_image_data=read)
        with self.held(self.photo, asset) as opened:
            def cancel():
                self.assertTrue(opened.wait(1))
                raise Superseded
            progress = Mock()
            progress.checkpoint = cancel
            with self.assertRaises(Superseded):
                native.load('photo', self.stage, 2048, progress)
            with self.assertRaisesRegex(RuntimeError, 'pannello iOS'):
                native.load('file', self.stage, 2048, self.events.append)
            # main.py crea nuovi moduli se si avvia di nuovo in Pythonista.
            with patch.object(native, '_PANEL', threading.Lock()):
                with self.assertRaisesRegex(RuntimeError, 'pannello iOS'):
                    native.share([self.image], 'share')
            self.file.assert_not_called()
            self.assertEqual(list(self.stage.iterdir()), [])
        read.assert_not_called()
        self.assertFalse(self.native_threads)
        native.load('file', self.stage, 2048, self.events.append)
        self.file.assert_called_once()

    def test_worker_accepts_upload_before_hung_picker_returns(self):
        session = Session(self.root/'archive')
        self.addCleanup(session.close)
        read = Mock()
        ticket = 'a' * 24
        asset = SimpleNamespace(media_type='image', get_image_data=read)
        with self.held(self.photo, asset) as opened:
            session.call('pick', dict(source='photo', ticket=ticket))
            self.assertTrue(opened.wait(2))
            session.call('cancel', dict(ticket=ticket))
            latest = session.upload(self.image, 2048, ticket='b' * 24)['seq']
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                state = session.call('state', {})
                if not state['busy']:
                    break
                time.sleep(.01)
            self.assertFalse(state['busy'], 'La seconda apertura attende ancora il selettore Foto')
            self.assertFalse(state['error'], state['error'])
            self.assertEqual(state['result']['seq'], latest)
        read.assert_not_called()
        self.assertEqual(session.call('state', {})['frame'], state['frame'])
        self.assertEqual(session.completed, 1)

    def test_close_session_during_hung_document_picker(self):
        session = Session(self.root/'archive')
        self.addCleanup(session.close)
        with self.held(self.file, str(self.image)) as opened:
            session.call('pick', dict(source='file'))
            self.assertTrue(opened.wait(2))
            closer = threading.Thread(target=session.close)
            closer.start()
            closer.join(1.5)
            self.assertFalse(closer.is_alive(), 'Chiusura bloccata dal pannello File')
            self.assertFalse(session.work.exists())
        self.assertEqual(session.completed, 0)
        self.assertFalse(self.native_threads)
        self.assertTrue(self.image.is_file())
        self.assertFalse(session.work.exists())


if __name__ == '__main__':
    unittest.main()
