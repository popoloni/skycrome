"""Lettura reale delle immagini con selettori Pythonista simulati."""
from io import BytesIO
from ctypes import c_void_p
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from zipfile import ZipFile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]

from cielo import api
from cielo.ui import pythonista
from skymobile import native


class NativeBridge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / 'staging'
        self.first = self.root / 'risultato.png'
        self.second = self.root / 'stelle.png'
        self.first.write_bytes(b'primo')
        self.second.write_bytes(b'secondo')
        self.progress = Mock()
        self.thread = Mock()
        self.thread.isMainThread.return_value = False
        self.pick = Mock()
        self.asset = Mock()
        self.create = Mock()
        self.send = Mock()
        modules = dict(console=SimpleNamespace(open_in=self.send),
                       dialogs=SimpleNamespace(pick_document=self.pick),
                       ui=SimpleNamespace(Image=SimpleNamespace(from_data=Mock())),
                       photos=SimpleNamespace(pick_asset=self.asset, create_image_asset=self.create),
                       objc_util=SimpleNamespace(ObjCClass=Mock(return_value=self.thread),
                                                 on_main_thread=lambda func:func))
        for mock in (patch.dict(sys.modules, modules),
                     patch.object(pythonista, '_IOS_SETTLE', 0),
                     patch.object(pythonista, '_IOS_LAST_CLOSE', [0.])):
            mock.start()
            self.addCleanup(mock.stop)

    def test_optional_imports_and_thread_guard(self):
        self.assertTrue(native.available())
        with patch.dict(sys.modules, {'photos':None}):
            self.assertFalse(native.available())
            with self.assertRaises(RuntimeError):
                native.load('photo', self.work, 1280, self.progress)
            with self.assertRaises(RuntimeError):
                native.share([self.first], 'share')
        self.thread.isMainThread.return_value = True
        with self.assertRaises(RuntimeError):
            native.load('file', self.work, 1280, self.progress)
        with self.assertRaises(RuntimeError):
            native.share([self.first], 'photo')
        for func in (self.create, self.send, self.asset, self.pick):
            func.assert_not_called()

    def test_tiff_from_file_preserves_16_bit_and_matches_classic(self):
        original = self.root / 'Orione à Milano.tif'
        signal = (np.arange(180*360*3).reshape(180,360,3) % 4096).astype('float32') / 65535.
        api.save_tiff16(signal, original)
        self.pick.return_value = str(original).encode()
        before = original.read_bytes()
        for side in (2048, 128):
            rgb, info, stem = native.load('file', self.work, side, self.progress)
            self.pick.assert_called_with(types=['public.data'])
            self.assertEqual(stem, original.stem)
            self.assertEqual(info['bits'], 16)
            expected, meta = pythonista._ios_read_sized(original, self.work, side)
            np.testing.assert_array_equal(rgb, expected)
            self.assertEqual(info, meta)
            if side == 2048:
                np.testing.assert_array_equal(rgb, signal)
        self.assertEqual(before, original.read_bytes())
        self.assertTrue(self.progress.called)
        self.asset.assert_not_called()

    def test_light_mode_warns_and_invalid_tiff_keeps_its_error(self):
        source = self.root / 'Vespera.tif'
        api.save_tiff16(np.zeros((48,96,3), np.float32), source)
        self.pick.return_value = str(source)
        _, info, _ = native.load('file', self.work, 1280, self.progress)
        self.assertIn('1280 px', info['warnings'][-1])
        source.write_bytes(b'II*\x00' + b'\x00'*32)
        with self.assertRaisesRegex(ValueError, 'TIFF'):
            native.load('file', self.work, 1280, self.progress)
        self.asset.assert_not_called()
        sys.modules['ui'].Image.from_data.assert_not_called()

    def test_photo_uses_edited_asset_and_size_limit(self):
        stream = BytesIO()
        Image.new('RGB', (480,240), '#c08080').save(stream, 'PNG')
        stream.uti = 'public.png'
        read = Mock(return_value=stream)
        self.asset.return_value = SimpleNamespace(media_type='image', get_image_data=read)
        rgb, info, stem = native.load('photo', self.work, 160, self.progress)
        read.assert_called_once_with(original=False)
        self.assertTrue(stream.closed)
        self.assertEqual((stem, info['format'], rgb.shape), ('Foto', 'PNG', (80,160,3)))
        self.pick.assert_not_called()

    def test_cancelled_and_unavailable_sheet(self):
        self.asset.return_value = self.pick.return_value = None
        for source in ('file','photo'):
            with self.assertRaises(native.Cancelled):
                native.load(source, self.work, 2048, self.progress)
        self.pick.side_effect = KeyboardInterrupt
        with self.assertRaises(native.Cancelled):
            native.load('file', self.work, 2048, self.progress)
        self.pick.side_effect = ValueError('already being presented')
        with self.assertRaisesRegex(RuntimeError,'interfaccia classica'):
            native.load('file', self.work, 2048, self.progress)

    def test_invalid_inputs_before_opening_sheets(self):
        for source,side in (('other',2048),('file',-1)):
            with self.assertRaises(ValueError):
                native.load(source, self.work, side, self.progress)
        with self.assertRaises(ValueError):
            native.share([], 'share')
        with self.assertRaises(ValueError):
            native.share([self.first], 'other')
        with self.assertRaises(OSError):
            native.share([self.first,self.root/'missing.png'], 'photo')
        self.pick.assert_not_called()
        self.asset.assert_not_called()
        self.create.assert_not_called()
        self.send.assert_not_called()

    def test_files_count_checked_without_retry(self):
        paths = [self.first,self.second]
        with patch.object(pythonista, '_ios_files_picker', side_effect=[2,0,1]) as picker:
            native.share(paths, 'file')
            picker.assert_called_once_with(paths)
            with self.assertRaises(native.Cancelled):
                native.share(paths, 'file')
            with self.assertRaisesRegex(OSError, '1 di 2'):
                native.share(paths, 'file')
            self.assertEqual(picker.call_count, 3)

    def test_photos_partial_save_and_preflight(self):
        master = self.root / 'master.fits'
        master.write_bytes(b'dati')
        with patch.object(pythonista, '_ios_save_pngs') as commit:
            with self.assertRaises(ValueError):
                native.share([self.first, master], 'photo')
            commit.assert_not_called()
            commit.return_value = 1
            with self.assertRaisesRegex(OSError, '1 di 2'):
                native.share([self.first,self.second], 'photo')
            self.assertEqual(commit.call_count, 1)
            commit.side_effect = KeyboardInterrupt
            with self.assertRaises(native.Cancelled):
                native.share([self.first], 'photo')
        self.create.assert_not_called()

    def _photokit(self, permission=3):
        bridge = sys.modules['objc_util']
        bridge.ObjCBlock = Mock(side_effect=lambda callback, **kw:callback)
        library, request, bundle = Mock(), Mock(), Mock()
        library.authorizationStatusForAccessLevel_.return_value = permission
        commit = library.sharedPhotoLibrary.return_value.performChangesAndWait_error_
        def transact(callback, error):
            callback(None)
            return True
        commit.side_effect = transact
        bridge.ObjCClass.side_effect = {
            'NSThread':self.thread, 'PHPhotoLibrary':library, 'PHAssetChangeRequest':request,
            'NSURL':SimpleNamespace(fileURLWithPath_=Path),
            'NSBundle':SimpleNamespace(mainBundle=lambda:bundle),
        }.__getitem__
        return (library, commit, request.creationRequestForAssetFromImageAtFileURL_, bundle)

    def test_photokit_saves_original_bytes_once_and_cleans_up(self):
        library, commit, request, _ = self._photokit()
        files = []
        def read(path):
            files.append((path, path.read_bytes(), threading.current_thread()))
            return object()
        request.side_effect = read
        # iOS may forbid hard links between the sandbox folders.
        with patch.object(native.os, 'link', side_effect=OSError, create=True):
            native.share([self.first,self.second], 'photo')
        self.assertEqual(commit.call_count, 1)
        self.assertEqual(len(files), 2)
        self.assertEqual([data for _, data, _ in files], [b'primo', b'secondo'])
        self.assertEqual([path.name for path, _, _ in files], [self.first.name, self.second.name])
        for path, _, thread in files:
            self.assertNotEqual(thread, threading.current_thread())
            self.assertFalse(path.exists())
        self.assertTrue(self.first.exists() and self.second.exists())
        library.authorizationStatusForAccessLevel_.assert_called_with(1)
        sys.modules['objc_util'].ObjCBlock.assert_called_with(
            unittest.mock.ANY, restype=None, argtypes=[c_void_p])
        self.create.assert_not_called()

    def test_photokit_denied_restricted_and_missing_privacy_key(self):
        for status in (1, 2, 0):
            with self.subTest(status=status):
                _, commit, request, bundle = self._photokit(status)
                bundle.objectForInfoDictionaryKey_.return_value = None
                with self.assertRaisesRegex(OSError, '0 di 1'):
                    native.share([self.first], 'photo')
                commit.assert_not_called()
                request.assert_not_called()
                self.create.assert_not_called()

    def test_partial_batch_never_replays_committed_images(self):
        _, commit, request, _ = self._photokit()
        request.side_effect = [object(), None]
        with self.assertRaisesRegex(OSError, '1 di 2'):
            native.share([self.first, self.second], 'photo')
        commit.assert_called_once()
        self.assertEqual(request.call_count, 2)
        self.create.assert_not_called()

    def test_photokit_never_retries_unconfirmed_transactions(self):
        for failure in ('nil', 'request-error', 'failed', 'no-block'):
            with self.subTest(failure=failure):
                _, commit, request, _ = self._photokit()
                if failure == 'nil':
                    request.return_value = None
                if failure == 'request-error':
                    request.side_effect = RuntimeError()
                if failure == 'failed':
                    commit.side_effect = lambda callback, error: bool(callback(None))
                if failure == 'no-block':
                    commit.side_effect = lambda callback, error: True
                with self.assertRaisesRegex(OSError, '0 di 1'):
                    native.share([self.first], 'photo')
                commit.assert_called_once()
                self.create.assert_not_called()

    def test_photokit_timeout_holds_lock_and_private_png_until_done(self):
        _, commit, request, _ = self._photokit()
        entered, release = threading.Event(), threading.Event()
        writer = []
        def wait(callback, error):
            writer.append(threading.current_thread())
            callback(None)
            entered.set()
            return release.wait(5)
        commit.side_effect = wait
        try:
            with patch.object(native, '_PHOTO_TIMEOUT', .25):
                with self.assertRaisesRegex(TimeoutError, 'galleria'):
                    native.share([self.first,self.second], 'photo')
            self.assertTrue(entered.is_set())
            self.first.unlink()
            staged = request.call_args_list[0].args[0]
            self.assertEqual(staged.read_bytes(), b'primo')
            self.assertEqual(request.call_args_list[1].args[0].read_bytes(), b'secondo')
            with self.assertRaisesRegex(RuntimeError, 'pannello iOS'):
                native.share([self.second], 'photo')
        finally:
            release.set()
            for thread in writer:
                thread.join(2)
        self.assertFalse(staged.exists())
        self.assertFalse(native._PANEL.locked())
        commit.assert_called_once()

    def test_classic_photos_export_uses_same_bridge(self):
        _, commit, request, _ = self._photokit(0)
        self.assertEqual(pythonista._ios_export([self.first], 'Foto'), 'Foto')
        commit.assert_called_once()
        request.assert_called_once_with(self.first)
        self.create.assert_not_called()

    def test_open_in_direct_and_temporary_zip(self):
        self.send.return_value = 'app.id'
        native.share([self.first], 'share')
        self.send.assert_called_once_with(str(self.first))
        def receive(filename):
            with ZipFile(filename) as bundle:
                self.assertEqual(bundle.namelist(), [self.first.name, self.second.name])
                for path in (self.first,self.second):
                    self.assertEqual(bundle.read(path.name), path.read_bytes())
            return None
        self.send.side_effect = receive
        with self.assertRaises(native.Cancelled):
            native.share([self.first,self.second], 'share')
        self.assertFalse(Path(self.send.call_args.args[0]).exists())
        self.assertTrue(self.first.exists())
        self.assertTrue(self.second.exists())
