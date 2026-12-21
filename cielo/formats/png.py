"""PNG a 8 e 16 bit."""

import struct
import zlib

from PIL import PngImagePlugin
import numpy as np

from cielo.formats.common import _atomic_stream, _check_product_rgb


def _read_png16(path, spec):
    # Pillow's RGB loader reduces RGB16 to RGB8. Undo PNG byte filters directly.
    w, h, bits, color, compression, filtering, interlace = spec
    channels = {0: 1, 2: 3, 4: 2, 6: 4}.get(color, 0)
    if not channels or bits != 16 or interlace or compression or filtering:
        raise ValueError('PNG 16 bit: richiesto un PNG non interlacciato in grigio o RGB.')
    if w * h > 12500000:
        raise ValueError('PNG 16 bit oltre 12,5 megapixel. Ritaglia il campo prima di importarlo.')
    bpp = channels * 2
    stride = w * bpp
    expected = h * (stride + 1)
    compressed = zlib.decompressobj()
    raw = bytearray()
    with open(path, 'rb') as f:
        f.read(8)
        while True:
            head = f.read(8)
            if len(head) != 8:
                raise ValueError('PNG incompleto.')
            count, tag = struct.unpack('>I4s', head)
            if count > 100000000:
                raise ValueError('Blocco PNG troppo grande.')
            if tag == b'IDAT':
                remaining = count
                checksum = zlib.crc32(tag)
                while remaining:
                    block = f.read(min(remaining, 65536))
                    if not block:
                        raise ValueError('Dati PNG troncati.')
                    checksum = zlib.crc32(block, checksum)
                    remaining -= len(block)
                    raw.extend(compressed.decompress(block, expected + 1 - len(raw)))
                    if len(raw) > expected:
                        raise ValueError('Dimensioni PNG incoerenti.')
                if f.read(4) != struct.pack('>I', checksum & 0xffffffff):
                    raise ValueError('Errore CRC nei dati PNG.')
            else:
                f.seek(count + 4, 1)
            if tag == b'IEND':
                break
    if not compressed.eof or len(raw) != expected:
        raise ValueError('PNG 16 bit incompleto.')
    rows = np.frombuffer(raw, np.uint8).reshape(h, stride + 1)
    prev = np.zeros(stride, dtype=np.uint8)
    for row in rows:
        kind = int(row[0])
        scan = row[1:]
        if kind == 1:
            lane = scan.reshape(-1, bpp)
            np.cumsum(lane, axis=0, dtype=np.uint8, out=lane)
        elif kind == 2:
            scan += prev
        elif kind in (3, 4):
            # Paeth and Average depend on the decoded byte to their left.
            cur, top = memoryview(scan), memoryview(prev)
            for i in range(stride):
                left = cur[i - bpp] if i >= bpp else 0
                upper = top[i]
                if kind == 3:
                    predictor = (left + upper) // 2
                else:
                    corner = top[i - bpp] if i >= bpp else 0
                    pa, pb, pc = abs(upper-corner), abs(left-corner), abs(left+upper-2*corner)
                    predictor = left if pa <= pb and pa <= pc else (upper if pb <= pc else corner)
                cur[i] = (cur[i] + predictor) & 255
        elif kind != 0:
            raise ValueError('Filtro PNG sconosciuto.')
        prev = scan
    samples = rows[:, 1:].copy().view('>u2').reshape(h, w, channels)
    return samples


def save_png(image, path):
    # Tag the display space without carrying EXIF/GPS or the source profile across.
    tags = PngImagePlugin.PngInfo()
    tags.add(b'sRGB', b'\x00')
    image.save(str(path), 'PNG', pnginfo=tags)


def save_png16(rgb, path):
    """Write developed sRGB using the float output, with 16 true bits per channel."""
    data = _check_product_rgb(rgb)
    h, w = data.shape[:2]

    def encode(stream):
        def chunk(tag, block):
            stream.write(struct.pack('>I', len(block)))
            stream.write(tag)
            stream.write(block)
            stream.write(struct.pack('>I', zlib.crc32(block, zlib.crc32(tag)) & 0xffffffff))
        stream.write(b'\x89PNG\r\n\x1a\n')
        chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 16, 2, 0, 0, 0))
        chunk(b'sRGB', b'\x00')
        compressor = zlib.compressobj(5)
        for y in range(h):
            line = np.rint(np.clip(data[y], 0, 1) * 65535).astype('>u2').view(np.uint8).reshape(w, 6)
            delta = line.copy()
            delta[1:] -= line[:-1]
            payload = compressor.compress(b'\x01' + delta.tobytes())
            if payload:
                chunk(b'IDAT', payload)
        chunk(b'IDAT', compressor.flush())
        chunk(b'IEND', b'')
    _atomic_stream(path, encode)
