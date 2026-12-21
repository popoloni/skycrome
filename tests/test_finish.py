"""Numerical contract of the final display controls."""
import json
import unittest

import numpy as np

from cielo.algorithms.finish import finish_layers, finish_lut, finish_settings


class FinalControls(unittest.TestCase):
    def test_isolated_json_drafts(self):
        red = [27, 60, 137, 200]
        opts = finish_settings(dict(red=red, gamma=np.float32(1.25), contrast=np.int32(-10)))
        self.assertEqual(opts, json.loads(json.dumps(opts)))
        opts['red'][0] = 12
        opts['blue'][1] = 50
        self.assertEqual(red[0], 27)
        self.assertEqual(opts['green'], [32, 64, 128, 192])
        self.assertEqual(finish_settings()['blue'], opts['green'])

    def test_rejects_invalid_values_before_writing(self):
        samples = np.full((2, 2, 3), .25, dtype=np.float32)
        cases = [
            [], {'offset': 1}, {'black': -1}, {'white': 256}, {'black': 100, 'white': 99},
            {'black': 5, 'white': 5}, {'gamma': float('nan')}, {'gamma': float('inf')},
            {'gamma': 2.01}, {'gamma': .49}, {'gamma': True}, {'contrast': -101},
            {'contrast': 101}, {'contrast': 10.1}, {'contrast': '44'}, {'black': False},
            {'rgb': [0, 64, 128, 192]}, {'red': [1, 2, 3, 255]}, {'blue': [1, 2, 2, 3]},
            {'green': [70, 50, 80, 200]}, {'green': [10, 70, 90]}, {'red': '1234'},
            {'red': [1, 2, 3, np.nan]},
        ]
        for data in cases:
            with self.subTest(settings=data), self.assertRaises(ValueError):
                finish_layers(samples, samples, data)
        self.assertTrue(np.all(samples == .25))
        for size in (1, -3, 4.2, True):
            with self.assertRaises(ValueError):
                finish_lut(size=size)

    def test_identity_is_an_exact_bypass(self):
        ramp = np.linspace(-.2, 1.15, 207, dtype=np.float32).reshape(23, 3, 3)
        for settings in (None, {}, finish_settings(), {'contrast': 0}):
            full = ramp.copy()
            base = ramp * .5
            finish_layers(full, base, settings)
            np.testing.assert_array_equal(full, ramp)
            np.testing.assert_array_equal(base, ramp * .5)
        lut = finish_lut()
        self.assertEqual(lut.shape, (4097, 3))
        self.assertEqual(lut.dtype, np.float32)
        np.testing.assert_array_equal(lut[:, 0], np.linspace(0., 1., 4097, dtype=np.float32))

    def test_levels_gamma_and_extremes(self):
        opts = dict(black=7, white=207, gamma=2.)
        lut = finish_lut(opts, 256)
        self.assertTrue(np.all(lut[:8] == 0.))
        self.assertTrue(np.all(lut[207:] == 1.))
        self.assertTrue(np.all(lut[57] == .5))
        pixels = np.arange(256, dtype=np.float32) / 255.
        layer = np.repeat(pixels[None, :, None], 3, axis=2)
        finish_layers(layer, layer, opts)
        np.testing.assert_allclose(layer[0], lut, atol=1e-7)
        narrow = finish_lut(dict(black=2, white=3), 256)
        self.assertTrue(np.all(narrow[:3] == 0.))
        self.assertTrue(np.all(narrow[3:] == 1.))

    def test_contrast_preserves_endpoints_and_pivot(self):
        ramp = finish_lut()
        positive = finish_lut({'contrast': 100})
        negative = finish_lut({'contrast': -100})
        for table in (positive, negative):
            np.testing.assert_array_equal(table[::2048], ramp[::2048])
            self.assertGreater(float(np.diff(table[:, 0]).min()), 0.)
            self.assertAlmostEqual(float(table[1, 0]/ramp[1, 0]), 1., places=2)
        self.assertLess(positive[1024, 0], ramp[1024, 0])
        self.assertGreater(negative[1024, 0], ramp[1024, 0])
        self.assertGreater(positive[3072, 0], ramp[3072, 0])
        self.assertLess(negative[3072, 0], ramp[3072, 0])

    def test_anchors_and_curve_order(self):
        points = [32, 64, 128, 192]
        red = [26, 59, 158, 199]
        table = finish_lut({'red': red}, size=256)
        np.testing.assert_allclose(table[points, 0]*255., red)
        np.testing.assert_array_equal(table[:, 1:], finish_lut(size=256)[:, 1:])
        # A master output of 64 at input 32 must hit the red channel's second knot.
        mixed = finish_lut(dict(rgb=[64, 98, 134, 200], red=red), size=256)
        np.testing.assert_allclose(mixed[32]*255., [59, 64, 64])

    def test_monotonic_even_at_near_vertical_knot_intervals(self):
        for gamma, contrast in ((.5, 100), (2., -100)):
            for master in ([1, 2, 3, 254], [251, 252, 253, 254], [1, 2, 253, 254]):
                opts = dict(gamma=gamma, contrast=contrast, rgb=master,
                            red=[1, 252, 253, 254], blue=[1, 3, 4, 5])
                lut = finish_lut(opts, size=65536)
                self.assertTrue(np.all(np.diff(lut, axis=0) >= 0.))
                self.assertTrue(np.all(lut[0] == 0.))
                self.assertTrue(np.all(lut[-1] == 1.))

    def test_sub_code_precision_and_nonnegative_stellar_contribution(self):
        pixels = np.linspace(0., 1., 131072, dtype=np.float32).reshape(512, 256, 1)
        total = np.repeat(pixels, 3, axis=2)
        base = total * .98
        opts = dict(gamma=1.5, contrast=40, green=[31, 65, 160, 194])
        finish_layers(total, base, opts)
        self.assertTrue(np.all((total >= base) & (total <= 1.) & (base >= 0.)))
        self.assertGreater(np.unique(total[..., 1]).size, 65536)
        np.testing.assert_allclose(total.reshape(-1, 3), finish_lut(opts, pixels.size),
                                   rtol=0., atol=3.e-7)
        full8, base8 = (np.rint(layer*255.).astype('uint8') for layer in (total, base))
        stars = full8.astype('int16') - base8
        self.assertTrue(np.all(stars >= 0))
        np.testing.assert_array_equal(stars + base8, full8)
