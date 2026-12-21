"""Contract tests for the shared offline/on-device descriptor."""
import json
import unittest

import numpy as np

from cielo.learning.features import FEATURE_NAMES, extract_features


class WorkingStackFeatures(unittest.TestCase):
    def metrics(self, rgb, **info):
        row = extract_features(rgb, info)
        self.assertEqual(len(row['values']), len(FEATURE_NAMES))
        self.assertEqual(len(set(FEATURE_NAMES)), len(FEATURE_NAMES))
        self.assertTrue(all(type(x) is float and 0 <= x <= 1 for x in row['values']))
        self.assertEqual(json.loads(json.dumps(row, allow_nan=False)), row)
        return dict(zip(FEATURE_NAMES, row['values']))

    def test_tiny_flat_and_non_contiguous_frames(self):
        for size in ((1, 1), (2, 45), (24, 24), (32, 5000)):
            rgb = np.full((*size, 3), .08, dtype=np.float32)
            rgb.setflags(write=False)
            values = self.metrics(rgb[:, ::-1])
            for key in ('noise', 'chroma_noise', 'span', 'gradient', 'peak_density', 'sharpness'):
                self.assertEqual(values[key], 0.)
            self.assertAlmostEqual(values['aspect'], min(size) / max(size), places=5)
            self.assertGreater(self.metrics(rgb, linear=True)['sky'], values['sky'])
            self.assertEqual(extract_features(rgb, {}), extract_features(rgb[:, ::-1], {}))

    def test_metadata_is_allowlisted_and_catalogue_solution_required(self):
        rgb = np.zeros((24, 24, 3), np.float32)
        info = dict(instrument='DWARF Mini', camera_make='sensitive', filter='dual band',
                    linear=True, mosaic_estimate=True, suggested_profile='Delicato',
                    analysis={'status': 'solved', 'target': 'M 33'}, arcsec_per_pixel=5,
                    filename='sensitive.jpg', observer='sensitive')
        row = extract_features(rgb, info)
        self.assertEqual(row['family'], 'galaxy')
        self.assertEqual(row['target'], 'M33')
        self.assertEqual(row['instrument'], 'dwarf-mini')
        self.assertEqual(row['filter'], 'dual-band')
        self.assertTrue(row['linear'] and row['mosaic'])
        self.assertEqual(row['profile'], 'Delicato')
        self.assertEqual(self.metrics(rgb, **info)['scale'], .5)
        self.assertNotIn('sensitive', json.dumps(row))
        info.update(instrument='personal', filter='unclear', camera_model='unknown')
        info['analysis']['status'] = 'unsolved'
        row = extract_features(rgb, info)
        self.assertEqual(row['family'], 'unknown')
        self.assertEqual(row['target'], '')
        self.assertEqual(row['instrument'], 'unknown')
        self.assertEqual(row['filter'], 'unknown')
        self.assertEqual(self.metrics(rgb, **info)['scale'], 0.)
        info['camera_model'] = 'Vespera Passenger'
        self.assertEqual(extract_features(rgb, info)['instrument'], 'vespera-passenger')

    def test_measured_features_respond_to_different_signals(self):
        flat = np.full((120, 120, 3), .10, np.float32)
        noise = flat + np.random.default_rng(42).normal(0, .01, flat.shape).astype(np.float32)
        ramp = flat + np.linspace(0, .03, 120, dtype=np.float32)[None, :, None]
        red = flat.copy()
        red[30:90, 30:90, 0] += .4
        points = flat.copy()
        points[5::12, 5::12] = 1.
        self.assertGreater(self.metrics(noise)['noise'], self.metrics(ramp)['noise'])
        self.assertGreater(self.metrics(ramp)['gradient'], self.metrics(noise)['gradient'])
        self.assertGreater(self.metrics(red)['red_excess'], self.metrics(red)['blue_excess'])
        self.assertGreater(self.metrics(red)['red_coverage'], self.metrics(flat)['red_coverage'])
        for key in ('peak_density', 'sharpness', 'clipping'):
            self.assertGreater(self.metrics(points)[key], self.metrics(flat)[key])
        before = noise.copy()
        self.assertEqual(self.metrics(noise), self.metrics(noise))
        np.testing.assert_array_equal(noise, before)

    def test_reject_invalid_rasters(self):
        for x in (np.empty((0, 10, 3)), np.empty((10, 10)), np.full((12, 12, 3), np.nan)):
            with self.assertRaises(ValueError):
                extract_features(x, {})
