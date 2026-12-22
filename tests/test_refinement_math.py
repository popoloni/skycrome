"""Small synthetic checks for paired developments, independent of any camera data."""
import unittest

import numpy as np

from cielo.algorithms.refinement import merge, precond


class RefinementMath(unittest.TestCase):
    shape = (128, 192, 3)

    def test_linear_sky_gradient_and_bright_source(self):
        rgb = np.broadcast_to(np.linspace(.05, .12, self.shape[1], dtype=np.float32)[None, :, None],
                              self.shape).copy()
        rgb[60:68, 92:100] += .5
        rgb.flags.writeable = False
        adjusted = precond(rgb, edge=0., core=-.1)
        self.assertLess(float(np.ptp(adjusted[10, :, 0])), .01)
        self.assertGreater(float(adjusted[64, 96, 0] - adjusted[64, 72, 0]), .45)
        with self.assertRaises(ValueError):
            precond(rgb, edge=0., core=0.)
        with self.assertRaises(ValueError):
            precond(rgb[:-1], edge=0., core=-.1)

    def test_flat_field_keeps_fractional_levels_and_sources(self):
        rgb = np.zeros(self.shape, dtype=np.float32)
        diffuse = np.full(self.shape, 19.25, dtype=np.float32)
        stars = np.zeros_like(diffuse)
        stars[10, 10] = 60.75
        for array in (rgb, diffuse, stars):
            array.flags.writeable = False
        with np.errstate(divide='raise', invalid='raise'):
            np.testing.assert_array_equal(precond(rgb, edge=.6, core=.2), rgb)
            for kind in ('classic-core', 'chroma', 'edge', 'wings'):
                with self.subTest(kind=kind):
                    total, base = merge(diffuse, diffuse, stars, kind, rgb)
                    self.assertEqual(total.dtype, np.float32)
                    self.assertEqual(base.dtype, np.float32)
                    gain = .86 if kind == 'classic-core' else 1.
                    np.testing.assert_allclose(base, diffuse, atol=.001)
                    np.testing.assert_allclose(total, diffuse + stars * gain, atol=.001)

    def test_noise_support_protects_real_peaks_in_margin(self):
        rgb = np.full(self.shape, .05, dtype=np.float32)
        rgb[:, 1::2] += .0001
        rgb[:, 1:48:2] += .002
        rgb[63:66, 6:9] += .2
        stars = np.zeros(self.shape, dtype=np.uint8)
        stars[64, 7] = stars[32, 7] = 120
        layer = np.full_like(stars, 19)
        total, base = merge(layer, layer, stars, 'wings', rgb)
        self.assertGreater(float(total[64, 7, 0] - base[64, 7, 0]), 119.)
        self.assertLess(float(total[32, 7, 0] - base[32, 7, 0]), 1.)

    def test_wings_taper_leaves_bright_core_unchanged(self):
        rgb = np.zeros(self.shape, dtype=np.float32)
        layer = np.full(self.shape, 19, dtype=np.uint8)
        layer[24:104, 55:137] = 40
        layer[42:86, 74:118] = 131
        sky = np.full_like(layer, 20)
        stars = np.zeros_like(layer)
        for array in (layer, sky, stars):
            array.flags.writeable = False
        _, base = merge(layer, sky, stars, 'wings', rgb)
        _, no_taper = merge(layer, sky, stars, 'wings', rgb, amount=0.)
        np.testing.assert_array_equal(base[60:68, 92:100], layer[60:68, 92:100])
        self.assertLess(base[64, 55, 0] - base[64, 54, 0],
                        no_taper[64, 55, 0] - no_taper[64, 54, 0])
        with self.assertRaises(ValueError):
            merge(layer, sky, stars, 'unknown', rgb)
        with self.assertRaises(ValueError):
            merge(layer, sky[:-1], stars, 'wings', rgb)


if __name__ == '__main__':
    unittest.main()
