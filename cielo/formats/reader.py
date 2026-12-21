"""Riconoscimento del formato e lettura delle fotografie."""

import io
import struct

from PIL import Image
import numpy as np

from cielo.arrays import _LANCZOS, _dimensions, _resize_float
from cielo.formats.color import _orient, _p3_to_srgb, _profile_family
from cielo.formats.fits import _fits_rgb
from cielo.formats.png import _read_png16
from cielo.formats.tiff import _load_tiff_mode


def load_frame(path, max_side=2048, tiff_mode='auto'):
    """Read an image into oriented float32 samples. FITS uses one shared linear scale."""
    if tiff_mode not in ('auto', 'linear', 'developed'):
        raise ValueError('tiff_mode deve essere auto, linear o developed.')
    max_side = int(max_side)
    if not 128 <= max_side <= 2560:
        raise ValueError('Il lato di lavoro deve essere fra 128 e 2560 pixel.')
    info = {'linear': False, 'warnings': []}
    with open(path, 'rb') as f:
        magic = f.read(33)
    if magic[:8] == b'SIMPLE  ':
        return _fits_rgb(path, max_side, info)
    with Image.open(path) as im:
        fmt = im.format
        if fmt not in ('PNG', 'JPEG', 'WEBP', 'TIFF', 'HEIF', 'HEIC'):
            raise ValueError('Usa JPEG, PNG o uno stack FITS. TIFF e WebP dipendono dai codec disponibili.')
        if max(im.size) > 24000 or im.width * im.height > 70000000:
            raise ValueError('Immagine troppo grande per questo flusso su iPhone.')
        if fmt == 'TIFF' and max(np.atleast_1d(im.tag_v2.get(258, 8))) > 8:
            return _load_tiff_mode(path,max_side,info,im,tiff_mode)
        orientation = im.getexif().get(274, 1) if hasattr(im, 'getexif') else 1
        w, h = im.size
        size = _dimensions(w, h, max_side)
        profile = im.info.get('icc_profile')
        family = _profile_family(profile)
        png16 = magic[:8] == b'\x89PNG\r\n\x1a\n' and magic[24] == 16
        if png16:
            spec = struct.unpack('>IIBBBBB', magic[16:29])
            data = _read_png16(path, spec)
            chan = data.shape[-1]
            if chan in (2, 4):
                alpha = data[..., -1].astype(np.float32) / 65535
                rgb = np.stack([_resize_float(data[..., k] * alpha, size) / 65535
                                for k in range(1 if chan == 2 else 3)], axis=-1)
            else:
                rgb = _resize_float(data, size) / 65535
            if rgb.shape[-1] == 1:
                rgb = np.repeat(rgb, 3, axis=-1)
            if family == 'Display P3':
                rgb = _p3_to_srgb(np.clip(rgb, 0, 1))
            elif family == 'altro ICC':
                raise ValueError('PNG 16 bit con profilo ICC sconosciuto. Esporta in sRGB o Display P3.')
            if family == 'nessuno' and 'gamma' in im.info and 'srgb' not in im.info:
                info['warnings'].append('PNG senza ICC: i valori sono trattati come già sviluppati.')
        else:
            if fmt == 'JPEG':
                im.draft('RGB', size)
            layer = im.convert('RGBA') if 'A' in im.getbands() or 'transparency' in im.info else im.convert('RGB')
            if layer.mode == 'RGBA':
                matte = Image.new('RGB', layer.size)
                matte.paste(layer, mask=layer.getchannel('A'))
                layer = matte
            if layer.size != size:
                layer = layer.resize(size, _LANCZOS)
            if profile:
                try:
                    from PIL import ImageCms
                    layer = ImageCms.profileToProfile(layer, ImageCms.ImageCmsProfile(io.BytesIO(profile)),
                                                      ImageCms.createProfile('sRGB'), outputMode='RGB')
                    family = family + ' → sRGB'
                except Exception as color_error:
                    # LittleCMS is optional in Pillow builds. Known sRGB and P3
                    # have a deterministic fallback using their public primaries.
                    if family == 'altro ICC':
                        raise ValueError('Profilo ICC non convertibile su questo dispositivo. Esporta in sRGB.') from color_error
            rgb = np.asarray(layer, dtype=np.float32) / 255
            if family == 'Display P3':
                rgb = _p3_to_srgb(rgb)
        rgb = np.ascontiguousarray(np.clip(_orient(rgb, orientation), 0, 1), dtype=np.float32)
    info.update(format=fmt, original_size=(h, w) if orientation in (5, 6, 7, 8) else (w, h),
                working_size=(rgb.shape[1], rgb.shape[0]), bits=16 if png16 else 8, input_profile=family)
    return rgb, info
