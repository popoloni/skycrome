"""Misura isolata delle maschere del bilanciamento, su computer.
Esegui python verifiche/memoria_bilanciamento.py dalla radice estratta.
"""
from hashlib import sha256
from pathlib import Path
import sys
import tracemalloc
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import Skycrome_v2_5_0 as current
from tests.reference import Cielo_DWARF_v2_4_0 as reference


class Done(Exception):
    pass


def measure(module, side=2048):
    rgb = np.empty((side, side, 3), dtype=np.float32)
    rgb[:] = np.linspace(.05, 1, side, dtype=np.float32)[None, :, None]
    diffuse, stars = rgb * .8, rgb * .2
    gains = np.array([.92, 1., 1.10], dtype=np.float32)

    def separate(*args, **kwargs):
        return diffuse, stars, [], {}, None, None

    def calibrate(*args):
        tracemalloc.start()
        return gains, 80

    def progress(text):
        if text.startswith('Stima del cielo'):
            raise Done()

    with patch.object(module, 'separate_layers', separate), \
            patch.object(module, '_broadband_gains', calibrate), \
            patch.object(module, 'correct_star_shapes', lambda *a, **k: (stars, {})):
        try:
            module.render_arrays(rgb, dict(linear=False), dict(denoise=0, stellar_balance=True),
                                 progress=progress)
        except Done:
            assert tracemalloc.is_tracing()
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
    print(module.VERSION, 'picco temporanei {:.3f} MiB'.format(peak / 2**20))
    return peak, (sha256(diffuse).hexdigest(), sha256(stars).hexdigest())


if __name__ == '__main__':
    print('Prova sintetica 2048 × 2048 float32. Solo applicazione dei guadagni RGB.')
    old_peak, old_layers = measure(reference)
    new_peak, new_layers = measure(current)
    assert old_layers == new_layers
    print('Livelli coincidenti. Sono esclusi i buffer preesistenti e la memoria di iOS.')
