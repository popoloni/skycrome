"""Oriented TIFF16 regions and atomic, incremental sRGB PNG products."""

from contextlib import ExitStack
import operator
import os
import struct
import tempfile
import zlib

import numpy as np
from PIL import Image

from cielo.formats.color import _orient, _p3_to_srgb
from cielo.formats.common import _check_product_rgb
from cielo.formats.tiff import _tiff_layout, _tiff_region


class TiffRows:
    """Read only the native pixels needed for an oriented band of rows."""

    def __init__(self, path):
        self.path = os.fspath(path)
        with Image.open(self.path) as im:
            if im.format != 'TIFF':
                raise ValueError('È richiesto un TIFF classico a 16 bit.')
            layout = self._layout = _tiff_layout(self.path, im)
        self.size = (layout.h, layout.w) if layout.orient >= 5 else (layout.w, layout.h)

    def read(self, y0, y1):
        """Return [y0, y1) as normalized, contiguous float32 RGB, as in load_frame."""
        y0, y1 = operator.index(y0), operator.index(y1)
        w, h = self.size
        if not 0 <= y0 < y1 <= h:
            raise ValueError('Intervallo di righe TIFF non valido.')
        count = y1 - y0
        layout = self._layout
        if layout.orient in (3, 4, 7, 8):
            y0, y1 = h - y1, h - y0
        with open(self.path, 'rb') as f:
            if layout.orient >= 5:
                # A rotated image row is a stored column. Read just these
                # columns, not every full-width scanline for each request.
                raw = _tiff_region(f, layout, 0, layout.h, y0, y1)
            else:
                raw = _tiff_region(f, layout, y0, y1)
        values = np.empty((count, w, 3), dtype=np.float32)
        values[:] = _orient(raw, layout.orient)
        del raw
        if layout.photo == 0:
            np.subtract(65535., values, out=values)
        values /= 65535.
        if layout.family == 'Display P3':
            values = _p3_to_srgb(values)
        return values


class _RowPNG:
    """One encoder, with one scanline of additional storage."""

    def __init__(self, stream, width, height, bits):
        if bits not in (8, 16):
            raise ValueError('PNG RGB a 8 o 16 bit richiesto.')
        self.stream, self.width, self.remaining = stream, width, height
        self.bits = bits
        self.compressor = zlib.compressobj(5)
        stream.write(b'\x89PNG\r\n\x1a\n')
        self.chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, bits, 2, 0, 0, 0))
        self.chunk(b'sRGB', b'\x00')

    def chunk(self, tag, data):
        self.stream.write(struct.pack('>I', len(data)))
        self.stream.write(tag)
        self.stream.write(data)
        self.stream.write(struct.pack('>I', zlib.crc32(data, zlib.crc32(tag)) & 0xffffffff))

    def append(self, block):
        values = _check_product_rgb(block)
        if values.shape[1] != self.width or len(values) > self.remaining:
            raise ValueError('Dimensioni PNG incoerenti.')
        direct = self.bits == 8 and values.dtype == np.uint8
        if not direct and values.dtype.kind != 'f':
            raise ValueError('Campioni PNG non validi.')
        self.remaining -= len(values)
        maximum, dtype = (65535, '>u2') if self.bits == 16 else (255, 'u1')
        for row in values:
            if not direct:
                row = np.rint(np.clip(row, 0, 1) * maximum).astype(dtype)
            # PNG Sub operates on bytes, one channel-byte per previous pixel.
            line = np.ascontiguousarray(row).view(np.uint8).reshape(self.width, -1)
            delta = line.copy()
            delta[1:] -= line[:-1]
            payload = self.compressor.compress(b'\x01' + delta.tobytes())
            if payload:
                self.chunk(b'IDAT', payload)

    def finish(self):
        if self.remaining:
            raise ValueError('PNG incompleto.')
        self.chunk(b'IDAT', self.compressor.flush())
        self.chunk(b'IEND', b'')


def write_set(targets, size, blocks):
    """Stream {name: RGB rows} blocks once to {name: (path, bit depth)}.

    Floating-point rows are normalized. For RGB8, uint8 rows are preserved
    exactly. No file is published until the whole batch has encoded and closed.
    Each completed product replaces its destination atomically.
    """
    width, height = map(operator.index, size)
    if min(width, height) < 1 or not targets:
        raise ValueError('Dimensioni PNG incoerenti.')
    pending, encoders = {}, {}
    try:
        with ExitStack() as stack:
            for name, (path, bits) in targets.items():
                target = os.path.abspath(os.fspath(path))
                if target in pending:
                    raise ValueError('Destinazione PNG duplicata.')
                stream = stack.enter_context(tempfile.NamedTemporaryFile(
                    dir=os.path.dirname(target), delete=False))
                pending[target] = stream.name
                encoders[name] = _RowPNG(stream, width, height, bits)
            for group in blocks:
                if group.keys() != encoders.keys():
                    raise ValueError('Prodotti PNG incompleti.')
                for name, encoder in encoders.items():
                    encoder.append(group[name])
                del group
            for encoder in encoders.values():
                encoder.finish()
        for target, staging in pending.items():
            os.replace(staging, target)
    finally:
        for staging in pending.values():
            if os.path.exists(staging):
                os.remove(staging)


def write_rows(path, size, bits, blocks):
    """Write a single PNG from an iterable of native RGB bands."""
    write_set({'png': (path, bits)}, size, ({'png': rows} for rows in blocks))
