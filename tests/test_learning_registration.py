"""Offline registration. All examples except the explicit opt-in test use verified stars."""
from pathlib import Path
import json
import unittest

import numpy as np
from PIL import Image, ImageChops, ImageStat

from training.registration import align_reference

_FILTER = getattr(Image, 'Resampling', Image)


def _field(seed):
    rng = np.random.RandomState(seed)
    y, x = np.mgrid[:360, :540]
    sky = np.full(x.shape, 24., dtype=float)
    for u, v, flux in rng.uniform([5, 5, 50], [535, 355, 220], (110, 3)):
        sky += flux * np.exp(-((x - u)**2 + (y - v)**2) / 3.)
    return Image.fromarray(np.uint8(np.clip(sky, 0, 255))).convert('RGB')


class Registration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = _field(22)

    def test_identical_keeps_pixels_and_size(self):
        image, crop, report = align_reference(self.base, self.base)
        self.assertEqual(image.tobytes(), self.base.tobytes())
        self.assertEqual(crop, (0, 0, *self.base.size))
        self.assertGreater(report['matches'], 70)
        self.assertGreaterEqual(report['check_stars'], 3)
        json.dumps(report, allow_nan=False)

    def test_rotation_scale_shift_and_footprint(self):
        reference = self.base.rotate(9, resample=_FILTER.BICUBIC)
        reference = reference.crop((68, 58, 468, 308)).resize((560, 350), _FILTER.LANCZOS)
        image, crop, report = align_reference(self.base, reference)
        self.assertAlmostEqual(report['scale'], 1.4, delta=.01)
        self.assertAlmostEqual(report['rotation_deg'], -9, delta=.05)
        x, y, right, bottom = crop
        self.assertEqual(image.size, (right - x, bottom - y))
        self.assertLess(max(ImageStat.Stat(ImageChops.difference(
            image, self.base.crop(crop))).mean), .9)
        self.assertGreater(image.getextrema()[0][0], 0)
        json.dumps(report, allow_nan=False)

    def test_unrelated_or_blank_image_rejected(self):
        for other in (_field(11), Image.new('RGB', self.base.size)):
            with self.assertRaises(ValueError):
                align_reference(self.base, other)

    def test_manual_alignment_is_explicit_and_checks_aspect(self):
        blank = Image.new('RGB', (270, 180))
        image, crop, report = align_reference(self.base, blank, mode='aligned')
        self.assertEqual(image.size, self.base.size)
        self.assertEqual(crop, (0, 0, *self.base.size))
        self.assertIsNone(report['rms_reference_px'])
        self.assertEqual(report['matches'], 0)
        with self.assertRaises(ValueError):
            align_reference(self.base, Image.new('RGB', (128, 128)), 'aligned')
        with self.assertRaises(ValueError):
            align_reference(self.base, blank, 'foo')
        with self.assertRaises(ValueError):
            align_reference(self.base, blank.convert('L'), 'aligned')

    def test_real_processed_stars_with_lost_brightness_order(self):
        folder = Path(__file__).resolve().parents[1] / 'examples' / 'M33'
        with Image.open(folder / 'input.jpg') as source, Image.open(folder / 'final.png') as ref:
            transformed = ref.rotate(15.7, resample=_FILTER.BICUBIC)
            transformed = transformed.crop((161, 215, 1128, 1075)).resize((1290, 1146))
            image, crop, report = align_reference(source.convert('RGB'), transformed)
            self.assertGreater(report['matches'], 100)
            self.assertAlmostEqual(report['rotation_deg'], -15.7, delta=.1)
            diff = ImageChops.difference(image, ref.convert('RGB').crop(crop))
            self.assertLess(max(ImageStat.Stat(diff).mean), 1.8)
