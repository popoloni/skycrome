"""Verifica della seconda ricerca locale su campi stretti e falsi bersagli."""

import unittest
from unittest.mock import patch

import numpy as np

from cielo import advice
from cielo.algorithms.retry_field import retry_field
from tests.test_processing import _catalogue_scene


class NarrowFields(unittest.TestCase):
    def test_recover_cropped_field_with_independent_stars(self):
        for target in ('M33', 'NGC2174'):
            rgb = _catalogue_scene(target, size=480, scale=11.)
            if target == 'NGC2174':
                rgb = rgb[:, ::-1]
            original = rgb.copy()
            with self.subTest(target=target), patch.object(advice, 'retry_field', wraps=retry_field) as retry:
                plate = advice.try_solve_field(rgb, lambda _: None)
                retry.assert_called_once()
                self.assertEqual(plate['status'], 'solved')
                self.assertEqual(plate['method'], 'narrow_field')
                self.assertEqual(plate['target'], target)
                self.assertAlmostEqual(plate['arcsec_per_pixel'], 11., delta=.02)
                self.assertGreaterEqual(plate['check_count'], 3)
                self.assertLess(plate['check_rms_px'], .5)
                for pair in plate['pairs']:
                    self.assertEqual(pair['check'], pair['id'] % 4 == 0)
                np.testing.assert_array_equal(rgb, original)

    def test_preserve_first_success(self):
        rgb = _catalogue_scene('M31')
        with patch.object(advice, 'retry_field') as retry:
            plate = advice.try_solve_field(rgb, lambda _: None)
            self.assertEqual(plate['target'], 'M31')
            retry.assert_not_called()

    def test_no_solution_on_negative_controls(self):
        rng = np.random.RandomState(21)
        blank = np.zeros((480, 720, 3), dtype=np.float32)
        noise = rng.normal(.20, .01, blank.shape).astype(np.float32)
        random_stars = noise.copy()
        dy, dx = np.mgrid[-3:4, -3:4]
        psf = np.exp(-(dx**2 + dy**2) / 3.)[..., None]
        for _ in range(250):
            y, x = rng.randint(0, 473), rng.randint(0, 713)
            random_stars[y:y+7, x:x+7] += rng.uniform(.06, .48) * psf
        for label, rgb in [('blank', blank), ('noise', noise), ('random', random_stars)]:
            with self.subTest(label=label):
                plate = retry_field(rgb, lambda _: None)
                if label == 'random':
                    self.assertGreater(plate['detected'], 100)
                self.assertEqual(plate['status'], 'unsolved')
                self.assertIsNone(plate.get('target'))
