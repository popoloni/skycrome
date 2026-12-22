"""Regression cases for native TIFF strips and incremental PNG exports."""

from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from cielo.formats.color import _orient, _p3_to_srgb
from cielo.formats.native_rows import TiffRows, write_rows, write_set
from cielo.formats.png import _read_png16
from cielo.formats.reader import load_frame
from tests.test_formats import _tiff16


def _strip_tiff(codes, orientation):
    """Place strips in reverse file order, with gaps and a partial final strip."""
    data = bytearray(_tiff16(codes, orientation=orientation))
    start, = struct.unpack_from('<I', data, 4)
    data[8:start] = bytes(start - 8)
    width = 17
    offsets, counts = [], []
    for row in reversed(range(0, len(codes), width)):
        data.extend(b'gap!')
        offsets.insert(0, len(data))
        part = codes[row:row+width].astype('<u2').tobytes()
        data.extend(part)
        counts.insert(0, len(part))
    for pos in range(start + 2, start + 2 + struct.unpack_from('<H', data, start)[0]*12, 12):
        tag, = struct.unpack_from('<H', data, pos)
        if tag in (273, 279):
            seq = offsets if tag == 273 else counts
            struct.pack_into('<II', data, pos+4, len(seq), len(data))
            data.extend(struct.pack('<' + 'I'*len(seq), *seq))
        elif tag == 278:
            struct.pack_into('<I', data, pos+8, width)
    return data


class NativeRows(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'native.tif'
        self.codes = np.random.RandomState(24).randint(0, 65536, (53, 147, 3)).astype(np.uint16)
        self.codes[12, 11] = (0, 1, 65535)
        self.size = (147, 53)
        self.rgb = self.codes.astype(np.float32)/65535.

    def assert_regions(self, reference):
        source = TiffRows(self.path)
        self.assertEqual(source.size, reference.shape[1::-1])
        for a,b in [(3, 42), (0, 1), (len(reference)-1, len(reference)), (15, 18)]:
            band = source.read(a, b)
            self.assertEqual(band.dtype, np.float32)
            self.assertTrue(band.flags.c_contiguous)
            np.testing.assert_array_equal(band, reference[a:b])

    def test_native_axes_byte_order_and_strip_boundaries(self):
        for orientation in range(1, 9):
            for endian in ('<', '>'):
                with self.subTest(orientation=orientation, endian=endian):
                    data = (_strip_tiff(self.codes, orientation) if endian == '<' else
                            _tiff16(self.codes, endian=endian, orientation=orientation))
                    self.path.write_bytes(data)
                    ref = _orient(self.rgb, orientation)
                    self.assert_regions(ref)
                    np.testing.assert_array_equal(load_frame(self.path)[0], ref)

    def test_grayscale(self):
        gray = self.codes[..., :1]
        data = bytearray(_tiff16(gray, orientation=6))
        self.path.write_bytes(data)
        expected = np.repeat(_orient(self.rgb[..., :1], 6), 3, axis=2)
        self.assert_regions(expected)
        tag = data.index(struct.pack('<HHI', 262, 3, 1), 8+gray.nbytes)
        struct.pack_into('<H', data, tag + 8, 0)
        self.path.write_bytes(data)
        self.assert_regions(np.repeat(_orient(65535-gray, 6), 3, axis=2).astype(np.float32)/65535.)

    def test_display_p3(self):
        self.path.write_bytes(_tiff16(self.codes))
        with patch('cielo.formats.tiff._profile_family', return_value='Display P3'):
            self.assert_regions(_p3_to_srgb(self.rgb))

    def test_invalid_bounds_and_truncated_data(self):
        self.path.write_bytes(_strip_tiff(self.codes, 1))
        reader = TiffRows(self.path)
        for a, b in [(-1, 2), (0, 0), (52, 54), (4, 1)]:
            with self.assertRaises(ValueError):
                reader.read(a,b)
        with self.path.open('r+b') as handle:
            handle.truncate(8)
        with self.assertRaises(ValueError):
            reader.read(0, 1)

    def test_stream_float_and_exact_uint8_layers(self):
        preview = self.root/'preview.png'
        developed = self.root/'developed.png'
        final = self.root/'final.png'
        expected = np.rint(self.rgb*255).astype(np.uint8)
        unscaled = expected[:, ::-1]
        targets = {'small': (preview, 8), 'deep': (developed, 16), 'direct': (final, 8)}
        def blocks():
            for rows in (slice(0,1), slice(1,17), slice(17,None)):
                self.assertFalse(any(path.exists() for path, _ in targets.values()))
                yield {'small': self.rgb[rows], 'deep': self.rgb[rows], 'direct': unscaled[rows]}
        write_set(targets, self.size, blocks())
        for path, bits in targets.values():
            with Image.open(path) as im:
                self.assertEqual(im.size, self.size)
                self.assertEqual(im.info['srgb'], 0)
                im.verify()
            spec = struct.unpack('>IIBBBBB', path.read_bytes()[16:29])
            self.assertEqual(spec[2], bits)
            if bits == 16:
                np.testing.assert_array_equal(_read_png16(path, spec), self.codes)
            else:
                with Image.open(path) as im:
                    np.testing.assert_array_equal(np.asarray(im), unscaled if path == final else expected)

    def test_atomic_cleanup_and_validation(self):
        destination = self.root/'product.png'
        destination.write_bytes(b'old')
        other = self.root/'other.png'
        def interrupted():
            yield {'a':self.rgb[:12], 'b':self.rgb[:12]}
            raise RuntimeError('stop')
        with self.assertRaises(RuntimeError):
            write_set({'a':(destination, 8), 'b':(other, 16)}, self.size, interrupted())
        for rows in ([], [self.rgb[:-1]], [self.rgb, self.rgb], [self.rgb[:,1:]],
                     [np.full_like(self.rgb, np.nan)], [self.codes]):
            with self.assertRaises(ValueError):
                write_rows(destination, self.size, 16, rows)
        self.assertEqual(list(self.root.iterdir()), [destination])
        self.assertEqual(destination.read_bytes(), b'old')
        write_rows(destination, self.size, 16, [self.rgb])
        np.testing.assert_array_equal(_read_png16(destination, (147, 53, 16, 2, 0, 0, 0)), self.codes)
