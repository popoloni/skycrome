"""Stack TIFF16 e scrittura del prodotto RGB16."""

from collections import namedtuple
import os
import struct

from PIL import Image
import numpy as np

from cielo.arrays import _dimensions
from cielo.formats.color import _orient, _p3_to_srgb, _profile_family


_TiffLayout = namedtuple('_TiffLayout', 'w h dw dh channels photo orient family rows offsets stride dtype')


def _tiff_layout(path, im, max_side=None):
    """Validate strip bounds once for both the interactive and native readers."""
    tags = im.tag_v2

    def numbers(tag, default=()):
        value = tags.get(tag, default)
        return tuple(int(k) for k in np.atleast_1d(value))

    # Stored dimensions precede any orientation applied by Pillow.
    w, h = int(tags[256]), int(tags[257])
    if max(w, h) > 24000 or w * h > 70000000:
        raise ValueError('TIFF troppo grande per questo flusso su iPhone.')
    dw, dh = _dimensions(w, h, max_side if max_side is not None else max(w, h))
    channels = int(tags.get(277, 1))
    photo = int(tags.get(262, -1))
    orient = int(tags.get(274, 1))
    if tags.get(259, 1) != 1 or 324 in tags or tags.get(284, 1) != 1:
        raise ValueError('Esporta un TIFF 16 bit non compresso, a strisce, con canali intercalati.')
    if ((channels, photo) not in ((1, 0), (1, 1), (3, 2)) or
            numbers(258) != (16,) * channels or
            numbers(339, 1) not in ((1,), (1,) * channels) or
            tags.get(266, 1) != 1 or tags.get(317, 1) != 1 or
            orient not in range(1, 9)):
        raise ValueError('Serve un TIFF RGB o grigio a 16 bit interi senza segno, senza canale alfa.')
    family = _profile_family(im.info.get('icc_profile'))
    if family == 'altro ICC':
        raise ValueError('Profilo ICC del TIFF sconosciuto. Esporta in sRGB o usa uno stack FITS.')
    rows = int(tags.get(278, h))
    offsets, counts = numbers(273), numbers(279)
    stride = 2 * channels * w
    if rows < 1 or len(offsets) != (h + rows - 1) // rows or len(counts) != len(offsets):
        raise ValueError('Tabella delle strisce TIFF incompleta.')
    length = os.path.getsize(path)
    for i, (start, count) in enumerate(zip(offsets, counts)):
        if start < 8 or count != min(rows, h - i * rows) * stride or start + count > length:
            raise ValueError('Striscia TIFF troncata o dimensioni incoerenti.')
    end = 0
    for start, count in sorted(zip(offsets, counts)):
        if start < end:
            raise ValueError('Strisce TIFF sovrapposte.')
        end = start + count

    with open(path, 'rb') as f:
        dtype = {b'II*\0': '<u2', b'MM\0*': '>u2'}.get(f.read(4))
        if not dtype:
            raise ValueError('È richiesto un TIFF classico a 16 bit.')
    return _TiffLayout(w, h, dw, dh, channels, photo, orient, family, rows, offsets, stride, dtype)


def _tiff_region(f, layout, top, bottom, left=0, right=None):
    """Read the requested stored rectangle, even across nonadjacent strips."""
    if right is None:
        right = layout.w
    width = right - left
    raw = np.empty((bottom - top, width, layout.channels), dtype=layout.dtype)
    line = top
    while line < bottom:
        index, offset = divmod(line, layout.rows)
        take = min(bottom - line, layout.rows - offset) if width == layout.w else 1
        f.seek(layout.offsets[index] + offset * layout.stride + left * 2 * layout.channels)
        target = raw[line - top:line - top + take].view(np.uint8)
        if f.readinto(target) != target.nbytes:
            raise ValueError('Lettura del TIFF incompleta.')
        line += take
    return raw


def _tiff_rgb16(path, max_side, info, im):
    """Read an uncompressed, unsigned 16-bit TIFF in bounded row blocks.
    Pillow supplies metadata only. Never call convert('RGB') on RGB16.
    Area averages preserve low signals without negative lobes near stars.
    """
    tags = im.tag_v2
    layout = _tiff_layout(path, im, max_side)
    w, h, dw, dh = layout.w, layout.h, layout.dw, layout.dh
    channels, photo, orient, family = layout.channels, layout.photo, layout.orient, layout.family

    def area(a, edges, fractions, scale):
        # Integrate along axis 1 at fractional pixel boundaries. Never
        # quantize the horizontal pass before applying the vertical one.
        total = np.empty((len(a), a.shape[1] + 1), np.float64)
        total[:, 0] = 0
        np.cumsum(a, axis=1, dtype=np.float64, out=total[:, 1:])
        at = total[:, edges]
        at += a[:, np.minimum(edges, a.shape[1] - 1)] * fractions
        return np.diff(at, axis=1) * scale

    xe, xr = np.divmod(np.arange(dw + 1, dtype=np.int64) * w, dw)
    ye, yr = np.divmod(np.arange(dh + 1, dtype=np.int64) * h, dh)
    dest = np.empty((dh, dw, 3), np.float32)
    # Each block covers complete output rows, including fractional edge
    # pixels shared with the next block. Never allocate a full source plane.
    step = max(1, 196608 * dh // (h * w))
    with open(path, 'rb') as f:
        for j in range(0, dh, step):
            k = min(j + step, dh)
            top, bottom = int(ye[j]), int(ye[k]) + int(yr[k] != 0)
            raw = _tiff_region(f, layout, top, bottom)
            for c in range(channels):
                band = raw[..., c]
                if dw != w:
                    band = area(band, xe, xr / dw, dw / w)
                if dh != h:
                    band = area(band.T, ye[j:k+1] - top, yr[j:k+1] / dh, dh / h).T
                dest[j:k, :, c] = band

    if channels == 1:
        if photo == 0:
            dest[..., 0] = 65535 - dest[..., 0]
        dest[..., 1:] = dest[..., :1]
    dest /= 65535.0
    if family == 'Display P3':
        dest = _p3_to_srgb(dest)
        family = 'Display P3 → sRGB'
    rgb = np.ascontiguousarray(_orient(dest, orient), dtype=np.float32)
    info.update(format='TIFF', bits=16, input_profile=family,
                camera_make=str(tags.get(271, '')), camera_model=str(tags.get(272, '')),
                original_size=(h, w) if orient >= 5 else (w, h),
                working_size=(rgb.shape[1], rgb.shape[0]))
    return rgb, info


def _load_tiff_mode(path,max_side,info,im,tiff_mode):
    rgb,info=_tiff_rgb16(path,max_side,info,im)
    # TIFF has no universal flag for a linear astronomical stack.
    # Combine provenance and low code values, and allow explicit override.
    med=float(np.median(rgb[::5,::5]))
    info['tiff_channels']=int(im.tag_v2.get(277,1))
    camera=info.get('camera_make','').strip().upper()
    automatic=(camera=='VAONIS' and med<.04 and info['input_profile']=='nessuno')
    linear=automatic if tiff_mode=='auto' else tiff_mode=='linear'
    info.update(linear=linear, tiff_mode='linear' if linear else 'developed',
                tiff_auto_selected=tiff_mode=='auto', tiff_median_adu=med*65535)
    return rgb,info


class NativeTiffError(ValueError):
    """The input is outside the native TIFF workflow."""


def load_native_tiff(path):
    """Decode without the interactive size limit. Accept up to 32 MP."""
    with Image.open(path) as im:
        if im.format!='TIFF' or im.width*im.height>32000000:
            raise NativeTiffError('Richiesto uno stack TIFF lineare entro 32 megapixel.')
        return _load_tiff_mode(path,max(im.size),{'warnings':[]},im,'linear')


def save_tiff16(rgb, path):
    """TIFF RGB a 16 bit senza perdita, righe dall'alto verso il basso."""
    try:
        from PIL import ImageCms
        profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes()
    except (ImportError, OSError):
        profile=b''
    h,w=rgb.shape[:2]
    n=11+bool(profile)
    ext=8+2+12*n+4
    first=ext+6+len(profile)
    entries=[(256,4,1,w),(257,4,1,h),(258,3,3,ext),(259,3,1,1),
             (262,3,1,2),(273,4,1,first),(274,3,1,1),(277,3,1,3),
             (278,4,1,h),(279,4,1,6*w*h),(284,3,1,1)]
    if profile: entries.append((34675,7,len(profile),ext+6))
    with open(path,'xb') as f:
        f.write(struct.pack('<2sHIH',b'II',42,8,len(entries)))
        for row in entries:f.write(struct.pack('<HHII',*row))
        f.write(struct.pack('<I3H',0,16,16,16)+profile)
        for k in range(0,h,192):
            values=np.clip(rgb[k:k+192],0.,1.)
            f.write(np.rint(values*65535.).astype('<u2').tobytes())
