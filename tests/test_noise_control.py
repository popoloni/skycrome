"""Verifica del dosaggio della pulizia rispetto ai valori del profilo."""
import unittest

import numpy as np

from cielo import api
from cielo.algorithms.denoise import _developed_denoise
from cielo.algorithms.noise_control import noise_options
from cielo.arrays import _luma
from tests.test_mixed import analyze, exposure
from tests.test_processing import _scene, _solution


class NoiseControlTests(unittest.TestCase):
    def test_identity_for_every_preset(self):
        for info in (dict(linear=False), dict(linear=True),
                     dict(linear=True, format='TIFF', bits=16, field_target='M45'),
                     analyze(exposure())):
            for name, profile in api.profiles_for(info).items():
                with self.subTest(profile=name):
                    self.assertIsNot(noise_options(profile), profile)
                    self.assertEqual(noise_options(profile), profile)
                    self.assertEqual(noise_options(dict(profile, noise_amount=1.)), profile)

    def test_partial_legacy_options_and_manual_override(self):
        original = dict(denoise=.7, denoise_chroma=.9, star_reduction=.5,
                        noise_amount=.8, sky_cleanup=.6, deconvolution=True)
        draft = original.copy()
        changed = noise_options(draft)
        self.assertEqual(draft, original)
        self.assertEqual(changed, dict(denoise=.7, denoise_luma=.8*.7, denoise_chroma=.8*.9,
                                       sky_cleanup=.8*.6, star_reduction=.5, deconvolution=True))
        self.assertEqual(noise_options(changed), changed)
        self.assertEqual(noise_options(dict(noise_amount=.5)),
                         dict(denoise_luma=.325, denoise_chroma=.325))
        self.assertEqual(noise_options(dict(linear_mosaic=True, noise_amount=.5)),
                         dict(linear_mosaic=True, denoise_luma=.45, denoise_chroma=.485))

    def test_invalid_factors_fail_before_scaling(self):
        for amount in (float('nan'), float('inf'), -1.e-5, 1.01, 'no', None):
            with self.subTest(amount=amount), self.assertRaisesRegex(ValueError, 'noise_amount'):
                noise_options(dict(noise_amount=amount))
        for key in ('denoise_luma', 'denoise_chroma', 'sky_cleanup'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                noise_options({key: 1.5, 'noise_amount': .2})

    def test_known_faint_ridge_and_independent_quiet_patch(self):
        # The input contains a weak 4.6 pixel FWHM filament at a known position.
        # Average along the ridge so random grain isn't mistaken for its signal.
        x = np.arange(288)
        ridge = np.exp(-((x-112)/2.75)**2)
        rgb = np.random.default_rng(411).normal(.13, .03, (240, 288, 3)).astype(np.float32)
        rgb += ridge[:, None] * np.array([.045, .022, .021])
        valid = np.ones(rgb.shape[:2], dtype=bool)
        profile = api.standard_profiles(False)['Nebulosa intensa']
        signal, scatter = [], []
        for amount in (1., .8, 0.):
            p = noise_options(dict(profile, noise_amount=amount))
            clean = _developed_denoise(rgb, p['denoise_luma'], p['denoise_chroma'],
                                       valid, {}, None, True)
            if not amount:
                self.assertIs(clean, rgb)
                self.assertEqual(p['sky_cleanup'], 0.)
            y = _luma(clean)
            quiet = y[:, 170:]
            signal.append(y[:, 111:114].mean() - quiet.mean())
            scatter.append(quiet.std())
        self.assertGreater(signal[1], signal[0] * 1.05)
        self.assertLess(signal[1], signal[2])
        self.assertLess(scatter[0], scatter[1])
        self.assertLess(scatter[1], .2 * scatter[2])

    def test_adaptive_output_matches_manual_scaling(self):
        rgb = exposure()
        info = analyze(rgb)
        profile = api.profiles_for(info)['Emissione adattiva']
        for scale in (.83, 0.):
            options = dict(profile, noise_amount=scale)
            before = options.copy()
            got = api.render_arrays(rgb, info, options, progress=lambda m: None)
            self.assertEqual(options, before)
            self.assertEqual(got[-1]['noise_amount'], scale)
            expected = profile.copy()
            for key in ('denoise_luma', 'denoise_chroma', 'sky_cleanup'):
                expected[key] *= scale
                self.assertAlmostEqual(got[-1][key], expected[key])
            manual = api.render_arrays(rgb, info, expected, progress=lambda m: None)
            self.assertNotIn('noise_amount', manual[-1])
            for actual, control in zip(got[:3], manual[:3]):
                np.testing.assert_array_equal(actual, control)

    def test_tiff_after_field_selection(self):
        rgb = np.rint(_scene()*1638.) / np.float32(65535.)
        info = dict(format='TIFF', linear=True, bits=16, tiff_channels=3)
        plate = _solution('M45', rgb.shape[1::-1])
        # Deliberately supply an unresolved profile. The solver's field defaults
        # must be incorporated before multiplying the two noise controls.
        unresolved = next(iter(api.profiles_for(info).values()))
        chosen = next(iter(api.profiles_for(dict(info, field_target='M45')).values()))
        self.assertNotEqual(unresolved['denoise_luma'], chosen['denoise_luma'])
        result = api.render_arrays(rgb, info, dict(unresolved, noise_amount=.75),
                                   progress=lambda m: None, plate=plate)
        self.assertEqual(result[-1]['noise_amount'], .75)
        for key in ('denoise_luma', 'denoise_chroma'):
            self.assertAlmostEqual(result[-1][key], chosen[key] * .75)
