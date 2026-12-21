"""Scrittura atomica e validazione delle matrici."""

import os

import numpy as np


def _atomic_stream(path, writer):
    """Build a complete product before making it visible in the chosen directory."""
    import tempfile
    target = os.path.abspath(os.fspath(path))
    with tempfile.NamedTemporaryFile(dir=os.path.dirname(target), delete=False) as tmp:
        staging = tmp.name
    try:
        with open(staging, 'wb') as stream:
            writer(stream)
        os.replace(staging, target)
    finally:
        if os.path.exists(staging):
            os.remove(staging)


def _check_product_rgb(rgb):
    values = np.asarray(rgb)
    if values.ndim != 3 or values.shape[-1] != 3 or min(values.shape[:2]) < 1:
        raise ValueError('Il prodotto deve essere un’immagine RGB.')
    if not np.isfinite(values).all():
        raise ValueError('Campioni non finiti: impossibile esportare il prodotto.')
    return values
