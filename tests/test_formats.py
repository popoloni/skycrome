"""Confronto dei formati con la 2.2.0, senza download né dati dell'utente."""

import struct
import tempfile
import unittest
import zlib
from pathlib import Path

import numpy as np
from PIL import Image, features

from tests.reference import Cielo_DWARF_v2_2_0 as old
from cielo import api as new


def _fits(samples, bits, **extra):
    """HDU primario indipendente dal codice di esportazione sotto test."""
    cards = dict(SIMPLE='T', BITPIX=bits, NAXIS=samples.ndim)
    cards.update({'NAXIS' + str(i): n for i, n in enumerate(samples.shape[::-1], 1)})
    cards.update(extra)
    header = ''.join(f'{key:<8}= {str(value):>20}'.ljust(80) for key, value in cards.items())
    dtype = {8: 'u1', 16: '>i2', 32: '>i4', -32: '>f4', -64: '>f8'}[bits]
    raw = samples.astype(dtype).tobytes()
    return (header + 'END').ljust(2880).encode('ascii') + raw + b'\0' * (-len(raw) % 2880)


def _png16(samples, extra=()):
    """Crea un PNG con due IDAT, alternando tutti i cinque filtri di riga."""
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    h, w, c = samples.shape
    spec = struct.pack('>IIBBBBB', w, h, 16, {1: 0, 2: 4, 3: 2, 4: 6}[c], 0, 0, 0)
    rows = samples.astype('>u2').view(np.uint8).reshape(h, -1).astype(np.int32)
    top = np.zeros(rows.shape[1], dtype=np.int32)
    payload = bytearray()
    for i, row in enumerate(rows):
        left = np.roll(row, 2*c)
        left[:2*c] = 0
        corner = np.roll(top, 2*c)
        corner[:2*c] = 0
        choices = np.stack((left, top, corner))
        distance = np.abs(choices - (left + top - corner))
        paeth = choices[distance.argmin(axis=0), np.arange(row.size)]
        predictor = (0, left, top, (left + top)//2, paeth)[i % 5]
        payload.append(i % 5)
        payload.extend((row - predictor).astype('u1').tobytes())
        top = row
    raw = zlib.compress(payload)
    split = len(raw)//2
    chunks = [(b'IHDR', spec), *extra, (b'IDAT', raw[:split]), (b'IDAT', raw[split:]), (b'IEND', b'')]
    return b'\x89PNG\r\n\x1a\n' + b''.join(chunk(tag, block) for tag, block in chunks)


def _tiff16(samples, endian='<', orientation=1):
    """TIFF Vaonis simulato, con dati intercalati in una striscia."""
    h, w, c = samples.shape
    raw = samples.astype(endian + 'u2').tobytes()
    fields = {
        256: (4, (w,)), 257: (4, (h,)), 258: (3, (16,)*c), 259: (3, (1,)),
        262: (3, (1 if c == 1 else 2,)), 271: (2, b'VAONIS\0'), 272: (2, b'VESPERA\0'),
        273: (4, (8,)), 274: (3, (orientation,)), 277: (3, (c,)), 278: (4, (h,)),
        279: (4, (len(raw),)), 284: (3, (1,))
    }
    directory = bytearray(struct.pack(endian + 'H', len(fields)))
    ext = bytearray()
    offset = 8 + len(raw) + 2 + 12*len(fields) + 4
    for tag, (kind, values) in sorted(fields.items()):
        directory.extend(struct.pack(endian + 'HHI', tag, kind, len(values)))
        value = values if kind == 2 else struct.pack(endian + ('H' if kind == 3 else 'I')*len(values), *values)
        if len(value) > 4:
            directory.extend(struct.pack(endian + 'I', offset + len(ext)))
            ext.extend(value + b'\0' * (len(value) % 2))
        else:
            directory.extend(value.ljust(4, b'\0'))
    header = (b'II' if endian == '<' else b'MM') + struct.pack(endian + 'HI', 42, 8 + len(raw))
    return header + raw + directory + b'\0'*4 + ext


class Formats(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.src = self.root / 'sorgente'
        self.codes = np.random.RandomState(77).randint(0, 65536, (52, 147, 3)).astype(np.uint16)
        self.codes[0, :3] = [[0, 1, 2], [65533, 65534, 65535], [256, 257, 258]]
        self.rgb = self.codes.astype(np.float32)/65535.
        self.pic = Image.fromarray((self.codes >> 8).astype(np.uint8))

    def compare_read(self, **args):
        data, info = old.load_frame(self.src, **args)
        actual, meta = new.load_frame(self.src, **args)
        self.assertEqual(info, meta)
        self.assertEqual(actual.shape, data.shape)
        self.assertEqual(actual.dtype, data.dtype)
        self.assertEqual(actual.dtype, np.float32)
        self.assertTrue(np.isfinite(actual).all())
        # Confronto della rappresentazione, inclusa la distinzione tra +0 e -0.
        np.testing.assert_array_equal(actual.view(np.uint32), data.view(np.uint32))
        return actual, meta

    def compare_failure(self, operation):
        with self.assertRaises((ValueError, OSError)) as before:
            operation(old)
        with self.assertRaises(type(before.exception)) as after:
            operation(new)
        self.assertEqual(type(after.exception), type(before.exception))
        self.assertEqual(after.exception.args, before.exception.args)

    def test_photos(self):
        for fmt, mode in [('JPEG', 'RGB'), ('JPEG', 'CMYK'), ('PNG', 'L'), ('PNG', 'RGBA'),
                          ('PNG', 'P'), ('TIFF', 'RGB')]:
            with self.subTest(fmt=fmt, mode=mode):
                pic = self.pic.convert(mode)
                if mode == 'RGBA':
                    pic.putalpha(self.pic.getchannel('B'))
                if mode == 'P':
                    pic.info['transparency'] = 1
                pic.save(self.src, fmt)
                self.compare_read(max_side=128)

    @unittest.skipUnless(features.check('webp'), 'Pillow senza WebP')
    def test_webp(self):
        self.pic.save(self.src, 'WEBP')
        self.compare_read()

    def test_available_heif_codecs(self):
        # I codec HEIC/HEIF possono essere registrati esternamente su iOS.
        Image.init()
        codecs = {'HEIF', 'HEIC'}.intersection(Image.OPEN, Image.SAVE)
        if not codecs:
            self.skipTest('Pillow senza codec HEIF/HEIC di lettura e scrittura')
        for codec in sorted(codecs):
            with self.subTest(codec=codec):
                self.pic.save(self.src, codec)
                self.compare_read()

    def test_exif(self):
        for rotation in range(1, 9):
            with self.subTest(rotation=rotation):
                exif = Image.Exif()
                exif[274] = rotation
                self.pic.save(self.src, 'JPEG', exif=exif)
                _, info = self.compare_read(max_side=128)
                self.assertEqual(info['original_size'], (52, 147) if rotation >= 5 else (147, 52))

    def test_png16_filters_and_alpha(self):
        for channels in range(1, 5):
            with self.subTest(channels=channels):
                values = np.concatenate((self.codes, self.codes[..., :1]), axis=2)[..., :channels]
                self.src.write_bytes(_png16(values, [(b'gAMA', struct.pack('>I', 45455))]))
                rgb, info = self.compare_read()
                self.assertEqual(info['bits'], 16)
                self.assertTrue(info['warnings'])
                if channels == 3:
                    np.testing.assert_array_equal(np.rint(rgb*65535), self.codes)
                self.compare_read(max_side=128)

    def test_colour_profiles(self):
        for label in (b'sRGB', b'Display P3', b'unknown'):
            for depth in (8, 16):
                with self.subTest(profile=label, bits=depth):
                    if depth == 8:
                        self.pic.save(self.src, 'PNG', icc_profile=label)
                    else:
                        icc = b'Synthetic\x00\x00' + zlib.compress(label)
                        self.src.write_bytes(_png16(self.codes, [(b'iCCP', icc)]))
                    if label == b'unknown':
                        self.compare_failure(lambda mod: mod.load_frame(self.src))
                    else:
                        self.compare_read()

    def test_tiff16_endian_orientation_modes(self):
        for endian in ('<', '>'):
            for c in (1, 3):
                for rotation in range(1, 9):
                    with self.subTest(endian=endian, channels=c, rotation=rotation):
                        self.src.write_bytes(_tiff16(self.codes[..., :c] % 4096, endian, rotation))
                        for mode in ('auto', 'linear', 'developed'):
                            _, info = self.compare_read(tiff_mode=mode, max_side=128)
                            self.assertEqual(info['linear'], mode != 'developed')
                            self.assertEqual(info['camera_make'], 'VAONIS')
        self.src.write_bytes(_tiff16(self.codes))
        rgb, info = self.compare_read()
        self.assertFalse(info['linear'])
        np.testing.assert_array_equal(np.rint(rgb*65535), self.codes)

    def test_fits_primary(self):
        for bits in (8, 16, 32, -32, -64):
            for planes in (1, 3):
                with self.subTest(bits=bits, planes=planes):
                    values = self.codes.transpose(2, 0, 1).astype(float)
                    if planes == 1:
                        values = values[0]
                    params = dict(BSCALE='2.5D-1', BZERO='512', ROWORDER="'TOP-DOWN'")
                    if bits > 0:
                        params['BLANK'] = 1
                    else:
                        values.flat[:2] = np.nan, np.inf
                    self.src.write_bytes(_fits(values, bits, **params))
                    self.compare_read(max_side=128)
                    self.compare_read()

    def test_fits_unsigned_32bit_precision(self):
        codes = np.arange(4096, dtype=np.int64).reshape(32, 128)
        self.src.write_bytes(_fits(codes - 2**31, 32, BZERO=2**31, ROWORDER="'TOP-DOWN'"))
        rgb, _ = self.compare_read()
        self.assertEqual(np.unique(rgb[..., 0]).size, 4096)
        np.testing.assert_array_equal(np.rint(rgb[..., 0]*4095), codes)

    def test_fits_bayer(self):
        for pat in ('RGGB', 'BGGR', 'GBRG', 'GRBG'):
            for orientation in (None, 'TOP-DOWN', 'BOTTOM-UP'):
                with self.subTest(pattern=pat, orientation=orientation):
                    params = dict(BAYERPAT=repr(pat), XBAYROFF=1, YBAYROFF=1)
                    if orientation:
                        params['ROWORDER'] = repr(orientation)
                    self.src.write_bytes(_fits(self.codes[..., 0], 16, **params))
                    _, info = self.compare_read()
                    self.assertEqual(bool(info['warnings']), orientation is None)

    def test_invalid_inputs(self):
        png = bytearray(_png16(self.codes))
        # Altera il CRC del secondo IDAT senza danneggiare i valori compressi.
        png[png.rindex(b'IEND')-5] ^= 1
        # IFD valido con striscia di pixel fuori dal file.
        tiff = bytearray(_tiff16(self.codes))
        ifd_offset, = struct.unpack_from('<I', tiff, 4)
        strip_offset = tiff.index(struct.pack('<HHI', 273, 4, 1), ifd_offset)
        struct.pack_into('<I', tiff, strip_offset + 8, len(tiff) + 1)
        compressed = bytearray(_tiff16(self.codes))
        compression = compressed.index(struct.pack('<HHI', 259, 3, 1), ifd_offset)
        struct.pack_into('<H', compressed, compression + 8, 5)
        mono = self.codes[..., 0]
        bad = {
            'CRC PNG': png, 'FITS troncato': _fits(mono, 16)[:3000],
            'FITS Bayer': _fits(mono, 16, BAYERPAT="'GGGG'"),
            'FITS a due piani': _fits(self.codes[..., :2].transpose(2, 0, 1), 16),
            'FITS vuoto': _fits(np.full_like(mono, np.nan, dtype=float), -32),
            'FITS senza intestazione completa': b'SIMPLE  ',
            'TIFF striscia mancante': tiff, 'TIFF compresso': compressed,
        }
        for kind, blob in bad.items():
            with self.subTest(kind=kind):
                self.src.write_bytes(blob)
                self.compare_failure(lambda mod: mod.load_frame(self.src))
        self.pic.save(self.src, 'BMP')
        self.compare_failure(lambda mod: mod.load_frame(self.src))
        Image.new('RGB', (12, 31)).save(self.src, 'PNG')
        self.compare_failure(lambda mod: mod.load_frame(self.src))
        self.pic.save(self.src, 'PNG')
        for opts in ({'max_side': 127}, {'max_side': 2561}, {'tiff_mode': 'raw'}):
            with self.subTest(opts=opts):
                self.compare_failure(lambda mod: mod.load_frame(self.src, **opts))

    def test_writes(self):
        for operation, data in [('save_png', self.pic), ('save_png16', self.rgb),
                                ('write_linear_fits', self.rgb)]:
            with self.subTest(operation=operation):
                blobs = []
                for mod in (old, new):
                    if operation == 'write_linear_fits':
                        mod.write_linear_fits(data, self.src, {'linear': True, 'format': 'FITS'})
                    else:
                        getattr(mod, operation)(data, self.src)
                    blobs.append(self.src.read_bytes())
                before, after = blobs
                if operation == 'write_linear_fits':
                    # L'unica differenza ammessa è il nome del programma con versione nella scheda CREATOR.
                    tag = b'CREATOR = '
                    offset = before.index(tag)
                    old_card = before[offset:offset+80]
                    new_card = old_card.replace(b'Cielo DWARF ' + old.VERSION.encode(), b'Skycrome ' + new.VERSION.encode()).ljust(80)
                    self.assertIn(old.VERSION.encode(), old_card)
                    before = before[:offset] + new_card + before[offset+80:]
                self.assertEqual(after, before)
                self.compare_read()

    def test_tiff16_native_round_trip(self):
        # L'esportatore prima risiedeva in Sviluppa.py. Il profilo ICC
        # creato da LittleCMS può includere l'ora di creazione.
        new.save_tiff16(self.rgb, self.src)
        content = self.src.read_bytes()
        with Image.open(self.src) as image:
            self.assertEqual(image.tag_v2[258], (16, 16, 16))
            self.assertEqual(image.tag_v2[259], 1)
            offset, = image.tag_v2[273]
            self.assertEqual(content[offset:], self.codes.astype('<u2').tobytes())
            before, info = old._load_tiff_mode(self.src, max(image.size), {'warnings': []}, image, 'linear')
        actual, meta = new.load_native_tiff(self.src)
        self.assertEqual(info, meta)
        np.testing.assert_array_equal(actual.view(np.uint32), before.view(np.uint32))
        np.testing.assert_array_equal(np.rint(actual*65535), self.codes)
        with self.assertRaises(FileExistsError):
            new.save_tiff16(self.rgb, self.src)
        self.assertEqual(self.src.read_bytes(), content)

    def test_bad_output_does_not_replace_destination(self):
        self.src.write_bytes(b'original')
        for data in (self.rgb[..., 0], np.full_like(self.rgb, np.inf), np.empty((0, 5, 3))):
            self.compare_failure(lambda mod: mod.save_png16(data, self.src))
            self.compare_failure(lambda mod: mod.write_linear_fits(data, self.src, {'linear': True}))
        self.compare_failure(lambda mod: mod.write_linear_fits(-self.rgb, self.src, {'linear': True}))
        self.compare_failure(lambda mod: mod.write_linear_fits(self.rgb, self.src, {'linear': False}))
        self.assertEqual(self.src.read_bytes(), b'original')
        self.assertEqual(list(self.root.iterdir()), [self.src])
