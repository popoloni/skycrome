"""Operazioni condivise sulle matrici in memoria."""

from PIL import Image
import numpy as np


_LANCZOS = getattr(Image, 'Resampling', Image).LANCZOS


_WEIGHTS = (0.2126, 0.7152, 0.0722)


def _luma(rgb):
    return rgb[..., 0] * _WEIGHTS[0] + rgb[..., 1] * _WEIGHTS[1] + rgb[..., 2] * _WEIGHTS[2]


def _dimensions(w, h, max_side):
    if min(w, h) < 24:
        raise ValueError('Immagine troppo piccola: occorrono almeno 24 pixel su ogni lato.')
    factor = min(1.0, max_side / float(max(w, h)))
    size = (round(w * factor), round(h * factor))
    if min(size) < 24:
        raise ValueError('Campo troppo stretto alla risoluzione di lavoro. Seleziona un altro ritaglio.')
    return size


def _resize_float(data, size):
    if size == (data.shape[1], data.shape[0]):
        return np.ascontiguousarray(data, dtype=np.float32)
    if data.ndim == 2:
        return np.array(Image.fromarray(np.asarray(data, dtype=np.float32)).resize(size, _LANCZOS))
    return np.stack([_resize_float(data[..., k], size) for k in range(data.shape[2])], axis=-1)


def _star_resize_float(values, shape, filt):
    image = Image.fromarray(np.ascontiguousarray(values, dtype=np.float32))
    return np.asarray(image.resize((shape[1], shape[0]), filt), dtype=np.float32)
