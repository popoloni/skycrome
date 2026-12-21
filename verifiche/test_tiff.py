"""Verifica offline dell'importatore. Uso: python test_tiff.py script.py [IMG_6083.TIF]"""
from pathlib import Path
import runpy
import struct
import sys
import tempfile

import numpy as np
from PIL import Image


def fixture(p, samples, order='<', orient=1, rows=13, photo=None, compression=1, kind=1):
    """Genera strisce disgiunte memorizzate in ordine inverso nel file."""
    h, w, n = samples.shape
    strips = [samples[j:j+rows].astype(order + 'u2').tobytes() for j in range(0, h, rows)]
    image = bytearray(b'II' if order == '<' else b'MM')
    image.extend(struct.pack(order + 'HI', 42, 0))
    offsets = []
    for raw in reversed(strips):
        offsets.insert(0, len(image))
        image.extend(raw + b'\x00\x00')
    if photo is None:
        photo = 2 if n == 3 else 1
    tags = {256: (w,), 257: (h,), 258: (16,)*n, 259: (compression,), 262: (photo,),
            273: offsets, 274: (orient,), 277: (n,), 278: (rows,),
            279: list(map(len, strips)), 284: (1,), 339: (kind,)*n}
    record = bytearray(struct.pack(order + 'H', len(tags)))
    for code, values in sorted(tags.items()):
        dtype, key = (4, 'I') if code in (273, 279) else (3, 'H')
        seq = struct.pack(order + str(len(values)) + key, *values)
        record.extend(struct.pack(order + 'HHI', code, dtype, len(values)))
        if len(seq) > 4:
            record.extend(struct.pack(order + 'I', len(image)))
            image.extend(seq)
        else:
            record.extend(seq.ljust(4, b'\x00'))
    struct.pack_into(order + 'I', image, 4, len(image))
    p.write_bytes(image + record + b'\x00'*4)


def checks(load):
    rng = np.random.RandomState(1050)
    # Incluse differenze di 1 ADU, invisibili dopo una conversione RGB8.
    a = rng.randint(0, 256, (84, 150, 3)).astype(np.uint16)
    a[0, :3] = [65535, 32767, 1]
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / 'fixture.tif'
        expected = [a, a[:, ::-1], a[::-1, ::-1], a[::-1], a.transpose(1, 0, 2),
                    np.rot90(a, -1), a[::-1, ::-1].transpose(1, 0, 2), np.rot90(a, 1)]
        for order in ['<', '>']:
            for orientation in range(1, 9):
                fixture(path, a, order, orientation)
                rgb, info = load(str(path), 256)
                assert rgb.dtype == np.float32
                assert info['bits'] == 16 and info['format'] == 'TIFF'
                assert info['original_size'] == info['working_size'] == rgb.shape[1::-1]
                np.testing.assert_array_equal(np.rint(rgb * 65535), expected[orientation - 1])
            fixture(path, a[..., :1], order, rows=200)
            rgb, info = load(str(path), 256)
            np.testing.assert_array_equal(np.rint(rgb * 65535), np.repeat(a[..., :1], 3, 2))
            fixture(path, a, order, rows=13)
            rgb, info = load(str(path), 128)
            check_area(a, rgb, 200)
        for opts in ({'compression': 5}, {'kind': 2}):
            fixture(path, a, **opts)
            try:
                load(str(path), 256)
            except (ValueError, OSError):
                pass
            else:
                raise AssertionError('Formato non supportato accettato: ' + str(opts))
    print('OK 16 bit, differenze di 1 ADU, RGB e mono, 2 ordinamenti, 8 orientamenti, strisce, formati esclusi.')


def check_area(a, rgb, n=500):
    """Confronto indipendente con l'area geometrica esatta del pixel."""
    rng = np.random.RandomState(188)
    H, W = a.shape[:2]
    h, w = rgb.shape[:2]
    max_error = 0.0
    def weights(j, src, dst):
        left, right = src * j, src * (j + 1)
        ix = np.arange(left // dst, (right + dst - 1) // dst)
        overlap = np.minimum(right, dst * (ix + 1)) - np.maximum(left, dst * ix)
        return ix, overlap / src
    points = [(0, 0), (0, w-1), (h-1, 0), (h-1, w-1)]
    points.extend(zip(rng.randint(0, h, n), rng.randint(0, w, n)))
    points.append(np.unravel_index(rgb[..., 1].argmax(), (h, w)))
    for i, j in points:
        y, wy = weights(i, H, h)
        x, wx = weights(j, W, w)
        val = ((wy[:, None] * wx)[:, :, None] * a[np.ix_(y, x)]).sum(axis=(0, 1))
        err = np.abs(rgb[i, j].astype(float) * 65535 - val).max()
        max_error = max(max_error, err)
        assert err < .005, (err, i, j)
    print('Campioni verificati:', len(points), 'errore massimo in ADU:', max_error)


if __name__ == '__main__':
    load = runpy.run_path(sys.argv[1])['load_frame']
    checks(load)
    if len(sys.argv) > 2:
        path = sys.argv[2]
        with Image.open(path) as im:
            assert im.size == (3443, 7226) and im.tag_v2[273] == (8,)
        raw = np.memmap(path, mode='r', offset=8, dtype='<u2', shape=(7226, 3443, 3))
        for side in (128, 2048, 2560):
            rgb, info = load(path, side)
            print(info['original_size'], '->', info['working_size'])
            check_area(raw, rgb, 5000)
