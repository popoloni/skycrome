"""Ingressi FITS e master lineare."""

import os

import numpy as np

from cielo.arrays import _dimensions, _resize_float
from cielo.formats.common import _atomic_stream, _check_product_rgb
from cielo.version import VERSION


def _header_value(card):
    raw = card[10:].strip()
    if raw.startswith("'"):
        return raw[1:].split("'")[0].strip()
    return raw.split('/')[0].strip()


def _fits_plane_blur(plane):
    def axis(data, dim):
        padding = [(0, 0), (0, 0)]
        padding[dim] = (1, 1)
        padded = np.pad(data, padding, mode='edge')
        if dim == 0:
            return (padded[:-2] + 2 * data + padded[2:]) * 0.25
        return (padded[:, :-2] + 2 * data + padded[:, 2:]) * 0.25
    return axis(axis(plane, 0), 1)


def _fits_rgb(path, max_side, info):
    with open(path, 'rb') as f:
        hdr = {}
        for unused in range(1024):
            block = f.read(2880)
            if len(block) != 2880:
                raise ValueError('Intestazione FITS incompleta.')
            end = False
            for pos in range(0, 2880, 80):
                card = block[pos:pos + 80].decode('ascii', errors='replace')
                key = card[:8].strip()
                if key == 'END':
                    end = True
                    break
                if card[8:10] == '= ':
                    hdr[key] = _header_value(card)
            if end:
                break
        else:
            raise ValueError('Intestazione FITS troppo lunga.')
        offset = f.tell()
    naxis = int(hdr.get('NAXIS', '0'))
    if hdr.get('SIMPLE') != 'T' or naxis not in (2, 3) or hdr.get('GROUPS') == 'T':
        raise ValueError('Serve uno stack FITS con immagine primaria non compressa (mono o RGB).')
    w, h = int(hdr['NAXIS1']), int(hdr['NAXIS2'])
    n = int(hdr['NAXIS3']) if naxis == 3 else 1
    bits = int(hdr['BITPIX'])
    dtype = {8: 'u1', 16: '>i2', 32: '>i4', -32: '>f4', -64: '>f8'}.get(bits)
    if n not in (1, 3) or not dtype or w * h > 12500000 or min(w, h) < 24:
        raise ValueError('FITS: richiesti 1 o 3 piani, da 24 pixel a 12,5 megapixel per piano.')
    size = _dimensions(w, h, max_side)
    if os.path.getsize(path) < offset + w * h * n * np.dtype(dtype).itemsize:
        raise ValueError('Dati FITS troncati: manca una parte del piano immagine.')
    buf = np.memmap(path, dtype=dtype, offset=offset, mode='r', shape=(n, h, w))
    scale = float(hdr.get('BSCALE', '1').replace('D', 'E'))
    zero = float(hdr.get('BZERO', '0').replace('D', 'E'))
    blank = int(hdr['BLANK']) if 'BLANK' in hdr and bits > 0 else None
    pat = hdr.get('BAYERPAT', '').upper().strip()
    if n == 1 and pat and pat not in ('RGGB', 'GRBG', 'GBRG', 'BGGR'):
        raise ValueError('Matrice colore FITS non riconosciuta: ' + pat)
    # File row zero is interpreted according to ROWORDER when present.
    top_down = hdr.get('ROWORDER', '').upper().replace(' ', '') in ('TOP-DOWN', 'TOPDOWN')
    def plane(i):
        # For unsigned 32-bit FITS a BZERO of 2**31 cancels the large
        # negative stored integer. Applying it after a cast to float32 would
        # quantize the faintest 128 ADU into a single code. Scale in short
        # float64 stripes to avoid another full-resolution image on iOS.
        v = np.empty((h, w), np.float32)
        for start in range(0, h, 128):
            rows = slice(start, start + 128)
            stripe = buf[i, rows].astype(np.float64)
            stripe *= scale
            stripe += zero
            v[rows] = stripe
        invalid = ~np.isfinite(v)
        if blank is not None:
            invalid |= buf[i] == blank
        if np.any(invalid):
            if np.all(invalid):
                raise ValueError('Il piano FITS non contiene campioni validi.')
            v[invalid] = np.median(v[~invalid])
        return v
    if n == 1 and pat:
        data = plane(0)
        ox, oy = int(hdr.get('XBAYROFF', 0)), int(hdr.get('YBAYROFF', 0))
        if not top_down:
            oy += (h - 1) % 2
        if 'ROWORDER' not in hdr:
            info['warnings'].append('FITS Bayer senza ROWORDER. Assunte righe dal basso e matrice del sensore dall’alto.')
        channels = []
        for letter in 'RGB':
            mask = np.zeros((h, w), np.float32)
            for j in range(2):
                for i in range(2):
                    if pat[((j+oy) % 2)*2 + (i+ox) % 2] == letter:
                        mask[j::2, i::2] = 1
            values = _fits_plane_blur(data * mask) / np.maximum(_fits_plane_blur(mask), 1e-8)
            values[mask > 0] = data[mask > 0]
            channels.append(_resize_float(values, size))
        rgb = np.stack(channels, axis=-1)
    elif n == 1:
        rgb = np.repeat(_resize_float(plane(0), size)[..., None], 3, axis=2)
    else:
        rgb = np.stack([_resize_float(plane(i), size) for i in range(3)], axis=-1)
    if not top_down:
        rgb = np.ascontiguousarray(rgb[::-1])
    if not np.isfinite(rgb).all():
        raise ValueError('Scala FITS non valida.')
    lo = min(0.0, float(np.min(rgb)))
    hi = float(np.max(rgb))
    rgb -= lo
    rgb /= max(hi - lo, 1e-15)
    info.update(format='FITS', linear=True, original_size=(w, h), bits=bits,
                bayer=pat if n == 1 else '', input_profile='FITS', working_size=size)
    return rgb, info


def write_linear_fits(rgb, path, info):
    """Write normalized processed RGB before the display stretch, as 32-bit FITS."""
    if not info.get('linear') or info.get('format', 'FITS') != 'FITS':
        raise ValueError('Il FITS di lavoro richiede uno stack FITS dichiarato lineare.')
    data = _check_product_rgb(rgb)
    if np.min(data) < 0:
        raise ValueError('Il FITS di lavoro richiede campioni di segnale non negativi.')
    h, w = data.shape[:2]
    def encode(stream):
        def card(key, value):
            field = value.ljust(20) if value.startswith("'") else value.rjust(20)
            return (key.ljust(8) + '= ' + field).ljust(80)
        header = [
            card('SIMPLE', 'T'), card('BITPIX', '-32'), card('NAXIS', '3'),
            card('NAXIS1', str(w)), card('NAXIS2', str(h)), card('NAXIS3', '3'),
            card('EXTEND', 'T'), card('ROWORDER', "'TOP-DOWN'"),
            card('BUNIT', "'relative'"), card('CREATOR', "'Skycrome " + VERSION + "'"),
            'HISTORY Processed RGB, planes R G B, before the display stretch.'.ljust(80),
            'HISTORY Normalized data; see elaborazione.json for processing settings.'.ljust(80),
            'HISTORY No source WCS or photometric calibration propagated.'.ljust(80),
            'END'.ljust(80),
        ]
        block = ''.join(header).encode('ascii')
        stream.write(block + b' ' * ((-len(block)) % 2880))
        for c in range(3):
            for y in range(0, h, 128):
                stream.write(np.asarray(data[y:y+128, :, c], dtype='>f4').tobytes())
        stream.write(b'\x00' * ((-(w * h * 3 * 4)) % 2880))
    _atomic_stream(path, encode)
