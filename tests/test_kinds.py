"""Codifica e copertura sono stime indipendenti, con uno stato incerto esplicito."""

import json
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from cielo.algorithms.kind import classify_frame
from cielo.formats.hints import read_hints


class FrameKind(unittest.TestCase):
    def setUp(self):
        self.dark = np.full((96, 192, 3), .002, dtype=np.float32)
        self.dark[20:23, 35:38] = .86
        self.tiff = dict(format='TIFF', bits=16, linear=True, tiff_auto_selected=True,
                         camera_make='VAONIS', camera_model='vespera', input_profile='nessuno')

    def test_solved_angular_coverage(self):
        for size, expected in (((976, 2048), True), ((2048, 976), True), ((780, 610), None)):
            plate = dict(working_size=size, arcsec_per_pixel=10.6, status='solved')
            data = dict(self.tiff, original_size=(9999, 18000))
            result = classify_frame(self.dark, data, plate)
            self.assertIs(result['linear'], True)
            self.assertIs(result['mosaic'], expected)
            self.assertEqual(json.loads(json.dumps(result)), result)
        self.assertIsNone(classify_frame(self.dark, self.tiff, dict(plate, working_size=(4000, 4000),
                                                                     status='unsolved'))['mosaic'])
        self.assertIsNone(classify_frame(self.dark, self.tiff, {'status':'solved'})['mosaic'])

    def test_field_unknown_with_unidentified_camera_or_generic_shape(self):
        plate = dict(working_size=(976, 2048), arcsec_per_pixel=10.6, status='solved')
        for fmt in ('JPEG', 'WEBP', 'HEIC', 'HEIF', 'PNG', 'TIFF'):
            info = dict(format=fmt, bits=8, original_size=(8000, 1280))
            result = classify_frame(self.dark, info, plate)
            self.assertIs(result['linear'], False)
            self.assertIsNone(result['mosaic'])
        self.assertIsNone(classify_frame(self.dark, self.tiff)['mosaic'])
        self.assertIs(classify_frame(self.dark, dict(self.tiff, mosaic_hint=False), plate)['mosaic'], False)

    def test_mode_override_and_ambiguous_light_levels(self):
        original = self.dark.copy()
        manual = dict(self.tiff, tiff_auto_selected=False, linear=False)
        self.assertIs(classify_frame(self.dark, manual)['linear'], False)
        data = dict(format='TIFF', bits=16, input_profile='nessuno')
        self.assertIs(classify_frame(self.dark, data)['linear'], True)
        self.assertIs(classify_frame(self.dark, dict(data, input_profile='sRGB'))['linear'], False)
        self.assertIs(classify_frame(np.linspace(.1, .9, self.dark.size).reshape(self.dark.shape),
                                     data)['linear'], False)
        for level in (.0, .04, np.nan):
            self.assertIsNone(classify_frame(np.full_like(self.dark, level), data)['linear'])
        self.assertEqual(data, dict(format='TIFF', bits=16, input_profile='nessuno'))
        np.testing.assert_array_equal(original, self.dark)

    def test_fits_primary_flags_and_ambiguous_headers(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'test.fits'
            def read(**keywords):
                cards = [('SIMPLE','T'), *keywords.items()]
                text = ''.join((key.ljust(8)+'= '+value).ljust(80) for key,value in cards)
                path.write_bytes((text+'END').ljust(2880).encode('ascii'))
                return read_hints(path)

            self.assertEqual(read(MOSAIC='F', LINEAR='T'), dict(mosaic_hint=False, linear_hint=True))
            self.assertEqual(read(NPANELS='3', STRETCH='T'), dict(mosaic_hint=True, linear_hint=False))
            self.assertEqual(read(STRETCH="'ASINH'"),dict(linear_hint=False))
            self.assertEqual(read(MOSAIC='T', NPANELS='1'), dict(mosaic_hint=None))
            self.assertEqual(read(NCOMBINE='923', CTYPE1="'LINEAR'", BAYERPAT="'RGGB'"), {})
            result = classify_frame(self.dark, dict(format='FITS', bayer='RGGB', bits=16))
            self.assertIs(result['mosaic'], False)
            self.assertIs(result['linear'], True)
            self.assertIsNone(classify_frame(self.dark, dict(format='FITS', bits=16,
                                  **read(LINEAR='T', STRETCH='T')))['linear'])

    def test_photo_headers_privacy_and_missing_decoder(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'mosaic.png'
            self.assertEqual(read_hints(path), {})
            path.write_bytes(b'unknown data')
            self.assertEqual(read_hints(path), {})
            for text, expected in [('Mosaic mode, 120 exposures', True), ('CovalENS', True),
                                   ('Mosaic mode: off', False), ('Mosaico', True), ('CovalENS=0', False),
                                   ('Bayer mosaic', None), ('No mosaic', False), ('M31', None)]:
                tags = PngInfo()
                tags.add_text('Description', text)
                tags.add_text('Author', 'Private text')
                Image.new('RGB',(16,16)).save(path,pnginfo=tags)
                self.assertEqual(read_hints(path),{} if expected is None else dict(mosaic_hint=expected))
            dest = path.with_suffix('.tiff')
            Image.new('RGB',(8,8)).save(dest, tiffinfo={272:'vespera-private-id',270:'Mosaic mode'})
            self.assertEqual(read_hints(dest),dict(vespera_hint=True, mosaic_hint=True))
