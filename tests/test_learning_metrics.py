"""Known perturbations of a controlled field, independent of registration."""
import json
import unittest

import numpy as np
from PIL import Image

from training.metrics import ReferenceMetrics


def field(*, stars=4, width=1., amplitude=170., noise=0.):
    y, x = np.mgrid[:96, :136]
    cloud = np.exp(-((x-65)**2/440 + (y-48)**2/130))
    rgb = 24. + cloud[..., None] * [91., 25., 39.]
    for cx, cy in [(16, 20), (106, 22), (25, 78), (104, 71)][:stars]:
        psf = np.exp(-.5*((x-cx)**2+(y-cy)**2)/width**2)
        rgb += amplitude*psf[..., None]
    if noise:
        rgb += np.random.default_rng(42).normal(0., noise, rgb.shape)
    return Image.fromarray(np.uint8(np.clip(rgb, 0, 255)))


class LearningMetrics(unittest.TestCase):
    def setUp(self):
        self.ref = field()
        self.metric = ReferenceMetrics(self.ref, source=field(width=1.6))

    def test_exact_and_reusable(self):
        expected = self.metric.score(self.ref)
        self.assertEqual(expected['loss'], 0.)
        self.assertEqual(expected['guards']['reference_stars'], 4)
        self.assertEqual(expected['guards']['star_retention'], 1.)
        self.assertTrue(all(v == 0 for v in expected['components'].values()))
        self.metric.score(field(stars=2))
        self.assertEqual(self.metric.score(self.ref.copy()), expected)
        self.assertEqual(json.loads(json.dumps(expected, allow_nan=False)), expected)

    def test_removing_stars_does_not_remove_reference_apertures(self):
        partial = self.metric.score(field(stars=2))
        absent = self.metric.score(field(stars=0))
        self.assertEqual(partial['guards']['star_retention'], .5)
        self.assertEqual(absent['guards']['star_retention'], 0.)
        self.assertGreater(absent['loss'], partial['loss'])
        self.assertGreater(absent['components']['stars'], 0.)
        self.assertGreater(absent['hints']['star_light'], 0.)

    def test_wide_stars_and_saturation(self):
        wide = self.metric.score(field(width=2.1))
        self.assertGreater(wide['components']['diameter'], .2)
        self.assertGreater(wide['components']['halo'], .2)
        self.assertLess(wide['hints']['star_size'], 0.)
        blown = self.metric.score(field(amplitude=320.))
        self.assertGreater(blown['guards']['added_clip'], 0.)
        self.assertGreater(blown['components']['clipping'], 0.)

    def test_sky_and_colour(self):
        noisy = self.metric.score(field(noise=9))
        self.assertGreater(noisy['components']['noise'], .15)
        self.assertGreater(noisy['hints']['noise'], 0.)
        cast = np.asarray(self.ref).copy()
        cast[..., 0] += 14
        warm = self.metric.score(Image.fromarray(cast))
        self.assertGreater(warm['components']['colour'], .15)
        self.assertLess(warm['hints']['temperature'], 0.)
        self.assertLess(warm['hints']['vibrance'], 0.)
        self.assertAlmostEqual(warm['hints']['sky_target'], 24., delta=1.)
        self.assertGreater(warm['components']['transition'], 0.)

    def test_starless_and_grey(self):
        flat = Image.new('RGB', (32, 32), (24, 24, 24))
        metric = ReferenceMetrics(flat)
        result = metric.score(flat)
        self.assertEqual(result['loss'], 0.)
        self.assertEqual(result['guards']['reference_stars'], 0)
        self.assertEqual(result['guards']['star_retention'], 1.)
        self.assertNotIn('diameter', result['components'])
        black = metric.score(Image.new('RGB', (32, 32)))
        self.assertEqual(black['guards']['added_black'], 1.)
        self.assertTrue(0 < black['loss'] <= 1)
        json.dumps(black, allow_nan=False)

    def test_same_field_resizing_and_invalid_inputs(self):
        result = self.metric.score(self.ref.resize((272, 192)))
        self.assertLess(result['loss'], self.metric.score(field(stars=0))['loss'])
        with self.assertRaisesRegex(ValueError, 'aspect'):
            self.metric.score(self.ref.crop((0, 0, 80, 90)))
        with self.assertRaisesRegex(ValueError, 'aspect'):
            ReferenceMetrics(self.ref, source=self.ref.rotate(90, expand=True))
        with self.assertRaisesRegex(ValueError, 'RGB'):
            ReferenceMetrics(self.ref.convert('L'))
        with self.assertRaisesRegex(ValueError, '16 pixels'):
            self.metric.score(Image.new('RGB', (7, 7)))
