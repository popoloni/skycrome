"""Full-size TIFF exports through the same worker used by the mobile editor."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from tests.test_formats import _tiff16
from cielo.formats.png import _read_png16
from skymobile import session


SIZE = (2560, 120)


def field(phase):
    # Both phases have identical 2x2 area averages at 1280. Move the fine
    # filament one native column inside the same pair of source pixels.
    y, x = np.mgrid[:SIZE[1], :SIZE[0]]
    glow = np.exp(-((x - 1280)**2 / 80000 + (y - 60)**2 / 1800))
    data = 700 + np.rint(glow[..., None] * [9000, 5800, 4900])
    data[38:82, 1280 + phase] += 4200
    data += np.rint(38000*np.exp(-((x - 913)**2 + (y - 74)**2)/6))[..., None]
    return data.astype(np.uint16)


def pixels(path):
    with Image.open(path) as image:
        return np.array(image, dtype=np.int16)


class NativeResolutionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.s = session.Session(self.base/'Skycrome')
        self.addCleanup(self.s.close)

    def wait(self, error=False):
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            with self.s.cv:
                state = self.s.call('state', {})
                if not state['busy'] and self.s.running is None:
                    self.assertEqual(bool(state['error']), error, state['error'])
                    self.assertTrue(self.s.thread.is_alive())
                    return state
            time.sleep(.005)
        self.fail('Worker timed out: ' + state['message'])

    def load(self, side=1280, phase=0):
        src = self.base/'stack.tif'
        src.write_bytes(_tiff16(field(phase)))
        self.s.upload(src, side)
        result = self.wait()['result']
        self.request = dict(frame=result['frame'], recipe=result['recipe'])
        desc = self.s.call('describe', {'frame':result['frame']})
        self.assertEqual(desc['nativeSize'], list(SIZE))
        self.assertTrue(desc['linear'])
        self.assertEqual((desc['width'], desc['height']), (side, SIZE[1]*side//SIZE[0]))
        self.assertTrue(self.s.frame.native_path.is_file())
        self.assertNotIn(str(self.s.frame.native_path), json.dumps(desc))
        return result

    def export(self, **args):
        self.s.call('export', dict(self.request, archive=True,
                                   outputs=dict(layers=True, png16=True), **args))
        state = self.wait()
        saved = state['saved']
        self.assertIn(saved['folder'], self.s.call('archive', {})['jobs'])
        folder = self.s.root/saved['folder']
        for item in saved['files']:
            self.assertEqual(self.s.media(item['id']), folder/item['name'])
        return folder

    def check_native(self, folder):
        report = json.loads((folder/'elaborazione.json').read_text(encoding='utf-8'))
        self.assertEqual(report['risultati']['export_size'], list(SIZE))
        final, diffuse, stars = (pixels(next(folder.glob('*_'+suffix+'.png')))
                                 for suffix in ('finale', 'senza_stelle', 'stelle_ridotte'))
        self.assertEqual(final.shape, (SIZE[1], SIZE[0], 3))
        np.testing.assert_array_equal(diffuse + stars, final)
        deep = next(folder.glob('*_sviluppo_16bit.png'))
        with deep.open('rb') as f:
            spec = struct.unpack('>IIBBBBB', f.read(29)[16:29])
        self.assertEqual(spec[:4], (*SIZE, 16, 2))
        codes = _read_png16(deep, spec)
        self.assertTrue(np.any(codes % 257), '16-bit file only carries 8-bit codes')
        return codes

    def test_native_reads_details_lost_in_the_preview(self):
        previews = []
        detail = []
        for phase in (0, 1):
            view = self.load(phase=phase)
            previews.append(pixels(self.s.media(view['media']['final'])))
            # The first call uses the default resolution, the second is explicit.
            folder = self.export(**({'native':True} if phase else {}))
            deep = self.check_native(folder)
            detail.append(deep[42:78, 1280:1282].astype(float))
        np.testing.assert_array_equal(*previews)
        # Upsampling either identical preview cannot produce this phase reversal.
        change = detail[0] - detail[1]
        self.assertGreater(change[:,0].mean(), 0)
        self.assertLess(change[:,1].mean(), 0)

    def test_revisions_keep_private_tiff_and_export_never_replaces_the_view(self):
        view = self.load(side=2048)
        source = self.s.frame.native_path
        # Outlive the two most recent preview folders.
        for value in (.35, .63, .8):
            recipe = dict(view['recipe'], options=dict(view['recipe']['options'], noise_amount=value))
            self.request['recipe'] = recipe
            self.s.call('render', self.request)
            view = self.wait()['result']
            self.assertTrue(source.is_file())
        key = view['media']['final']
        before = self.s.media(key).read_bytes()
        self.check_native(self.export(native=True))
        preview = self.export(native=False)
        self.assertEqual(self.s.call('state', {})['result'], view)
        self.assertEqual(self.s.media(key).read_bytes(), before)
        expected = pixels(self.s.media(key))
        np.testing.assert_array_equal(pixels(next(preview.glob('*_finale.png'))), expected)
        with Image.open(next(preview.glob('*_sviluppo_16bit.png'))) as image:
            self.assertEqual(image.size, expected.shape[1::-1])
        self.s.close()
        self.assertFalse(source.exists())

    def test_missing_original_is_not_silently_replaced_by_preview(self):
        view = self.load()
        self.s.frame.native_path.unlink()
        for flags in ({}, {'native':True}):
            try:
                self.s.call('export', dict(self.request, archive=True, **flags))
            except (OSError, ValueError, RuntimeError):
                pass  # Validation can also reject before queuing the export.
            else:
                status = self.wait(error=True)
                self.assertIsNone(status['saved'])
            self.assertEqual(self.s.call('archive', {})['jobs'], [])
        self.assertEqual(self.s.call('state', {})['result'], view)
        preview = self.export(native=False)
        self.assertEqual(pixels(next(preview.glob('*_finale.png'))).shape[:2], (60,1280))

    def test_replacing_tiff_with_rgb_clears_the_native_option(self):
        self.load()
        source = self.s.frame.native_path
        path = self.base/'stack.png'
        Image.new('RGB', (64,48), (22,25,30)).save(path)
        self.s.upload(path, 2048)
        result = self.wait()['result']
        self.assertFalse(source.exists())
        self.assertIsNone(self.s.frame.native_path)
        self.assertIsNone(self.s.call('describe', {'frame':result['frame']})['nativeSize'])
        with self.assertRaises(ValueError):
            self.s.call('export', dict(frame=result['frame'], recipe=result['recipe'], native=True))
        self.assertEqual(self.s.call('archive', {})['jobs'], [])

    def test_interrupted_encoding_discards_partial_png_and_allows_retry(self):
        from threading import Event
        from unittest.mock import patch
        from cielo.formats.native_rows import write_set

        self.load()
        before = set(self.s.work.rglob('*'))
        entered, resume = Event(), Event()

        def delayed(targets, size, blocks):
            def pause_after_one_strip():
                stream = iter(blocks)
                yield next(stream)
                entered.set()
                if not resume.wait(10):
                    raise RuntimeError('Test rendezvous failed')
                yield from stream
            write_set(targets, size, pause_after_one_strip())

        with patch('cielo.resolution.write_set', side_effect=delayed):
            flags = dict(layers=True, png16=True)
            seq = self.s.call('export', dict(self.request, archive=True, outputs=flags))['seq']
            try:
                self.assertTrue(entered.wait(10))
                self.assertEqual(self.s.call('cancel', {'seq': seq-1})['seq'], seq)
                self.assertTrue(self.s.call('state', {})['busy'])
                self.assertGreater(self.s.call('cancel', {'seq': seq})['seq'], seq)
            finally:
                resume.set()
            self.assertEqual(self.wait()['kind'], 'cancel')
        self.assertEqual(self.s.call('archive', {})['jobs'], [])
        self.assertFalse(set(self.s.work.rglob('*')) - before)
        self.assertTrue(self.s.frame.native_path.is_file())
        self.check_native(self.export())

    def test_resolution_request_is_strictly_boolean(self):
        self.load()
        for value in (1, 'false', None, []):
            with self.assertRaises(ValueError):
                self.s.call('export', dict(self.request, archive=True, native=value))
        self.assertFalse(self.s.call('state', {})['busy'])
