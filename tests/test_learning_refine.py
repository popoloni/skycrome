"""Private batches must stay optional, conservative and independent of filenames."""
from copy import deepcopy
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from cielo.algorithms.stars import separate_tuned
from cielo.learning.features import FEATURE_NAMES
from cielo.learning.predictor import predict, checked_settings
from cielo.learning.recovery import recover
from training.refine import fit_curves
from training.workflow import build_model


class RefinementTests(unittest.TestCase):
    def test_curves_mask_stars_and_remain_monotone(self):
        x = np.arange(256, dtype='uint8')[None, :].repeat(100, axis=0)
        rgb = Image.fromarray(x).convert('RGB')
        blank = Image.new('RGB', rgb.size)
        ref = Image.merge('RGB', (Image.fromarray(255-x), rgb.getchannel(0), rgb.getchannel(0)))
        self.assertEqual(fit_curves(rgb, rgb, ref), {})
        self.assertEqual(fit_curves(rgb, blank, rgb), {c: [32,64,128,192] for c in ('red','green','blue')})
        edits = fit_curves(rgb, blank, ref)
        checked_settings(dict(diffuse_finish=edits))
        for curve in edits.values():
            self.assertTrue(all(np.diff([0]+curve+[255]) > 0))

    def test_target_specific_controls_do_not_transfer(self):
        f = dict(target='M31', family='galaxy', profile='Delicato', linear=False, mosaic=False,
                 instrument='unknown', filter='unknown', values=[.4]*len(FEATURE_NAMES))
        settings = dict(star_reduction=.5, advanced=dict(star_threshold=120, star_size=80),
                        diffuse_finish={k:[25,62,129,191] for k in ('red','green','blue')})
        rows = [dict(features=dict(f, target=t), settings=settings) for t in ('M31','M81','M33')]
        model = build_model(rows, ['family/galaxy/0/0'])
        base = dict(star_reduction=.8)
        query = deepcopy(f)
        query['values'][0] = .44
        near = predict(query, base, model)['options']
        self.assertTrue(.5 < near['star_reduction'] < .8)
        self.assertTrue(100 < near['advanced']['star_threshold'] < 120)
        self.assertEqual(set(near['diffuse_finish']), {'red','green','blue'})
        other = predict(dict(query, target='M101'), base, model)
        self.assertEqual(other['level'], 'family')
        self.assertEqual(other['options']['star_reduction'], .8)
        self.assertNotIn('diffuse_finish', other['options'])
        self.assertEqual(set(other['options']['advanced']), {'star_size'})

    def test_reject_unsafe_controls(self):
        for values in (dict(star_reduction=True), dict(contrast=float('nan')), dict(saturation=2),
                       dict(advanced=dict(star_threshold=151)), dict(diffuse_finish=dict(red=[1,2,3,4]))):
            with self.subTest(values=values), self.assertRaises(ValueError):
                checked_settings(values)

    def test_optional_retry_is_bounded_and_fails_closed(self):
        pixels = np.zeros((288, 1100, 3), dtype=np.float32)
        pixels.setflags(write=False)
        with patch('cielo.learning.recovery.retry_field', side_effect=np.linalg.LinAlgError) as retry:
            self.assertEqual(recover(pixels, dict(analysis=dict(status='solved'))), {})
            self.assertEqual(recover(pixels, dict(analysis=dict(status='unsolved'), linear=True)), {})
            retry.assert_not_called()
            self.assertEqual(recover(pixels, dict(analysis=dict(status='unsolved'))), {})
            self.assertEqual(retry.call_args.args[0].shape, (268, 1024, 3))
        self.assertEqual(recover(pixels, dict(analysis=dict(status='unsolved'))), {})

    def test_stricter_halo_preserves_broad_nucleus_and_finds_star(self):
        y, x = np.mgrid[:300,:560]
        body = .04+.96*np.exp(-((y-150)**2+(x-155)**2)/11000.)
        point = np.minimum(1., 1.6*np.exp(-((y-150)**2+(x-420)**2)/66.))
        rgb = np.float32(np.minimum(1., body+point))[..., None].repeat(3, axis=2)
        diffuse, stars, _, diag, halo, _ = separate_tuned(
            rgb.copy(), False, False, None, False, dict(star_threshold=120))
        self.assertGreater(diag.get('protected_cores', 0), 0)
        self.assertGreater(diffuse[150,155,0], .92)
        self.assertGreater(halo[150,420,0], .5)
        np.testing.assert_allclose(rgb, diffuse + stars + halo, atol=2.e-7)
