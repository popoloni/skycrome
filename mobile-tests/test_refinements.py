"""Private replay contract using synthetic RGB data, no images or personal index needed."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]
from cielo.formats.png import _read_png16
from skymobile import refinement
from skymobile.model import Frame


class RefinementTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.stage = Path(work.name)
        self.pixels = np.random.RandomState(3).uniform(.02, .04, (128, 160, 3)).astype('f')
        self.frame = Frame.from_rgb(self.pixels, dict(format='TIFF', bits=16), 'test', lambda _: None)
        self.standard = self.frame.describe(True)
        self.recipe = dict(profile=self.standard['suggested'], linear=True, mosaic=None, module=None,
                           options=dict(saturation=.5, advanced=dict(sky_target=20)))
        self.parent = dict(kind='settings', area='colour', size=[2048, 1536], recipe=deepcopy(self.recipe))
        self.wings = dict(kind='wings', area='transition', size=[2048, 1536], recipe=deepcopy(self.recipe),
                          sky=deepcopy(self.recipe), amount=.5, precondition=dict(edge=.5, core=.2, reg=.6))
        self.frame._personal = dict(choice='A', recipe=self.recipe, refinement=self.parent,
                                    refinement_02d=self.wings)
        # No full-size image allocation for checking the approved working dimensions.
        self.frame.rgb = np.broadcast_to(self.pixels[0, 0], (1536, 2048, 3))

    def test_explicit_revision_only(self):
        d = self.frame.describe(True)
        for key in ('profiles', 'suggested', 'adaptive'):
            self.assertEqual(d[key], self.standard[key])
        self.assertNotIn('refine', d['vespera']['recipe'])
        self.assertFalse(d['vespera02']['paired'])
        self.assertTrue(d['vespera02d']['paired'])
        self.assertEqual(d['vespera02d']['recipe']['refine'], '02D')
        self.assertNotIn('sky', d['vespera02d']['recipe'])
        with patch.object(refinement, 'develop', return_value=({},)) as paired, \
                patch.object(refinement.api, 'render_revision', side_effect=lambda *a, **k: ({},)):
            ordinary = self.frame.render(self.recipe, {}, self.stage)
            self.assertEqual(ordinary[-1], {})
            settings = self.frame.render(d['vespera02']['recipe'], {}, self.stage)
            self.assertEqual(settings[-1]['vespera_02C']['method'], 'settings')
            paired.assert_not_called()
            result = self.frame.render(d['vespera02d']['recipe'], {}, self.stage)
            paired.assert_called_once()
            self.assertEqual(result[-1]['vespera_02D']['method'], 'wings')
            self.assertEqual(result[-1]['vespera_02D']['amount'], .5)

    def test_stale_choice_requires_its_original_parent_and_resolution(self):
        request = dict(self.recipe, refine='02D')
        self.frame.resolve(request)
        self.parent['recipe']['options']['saturation'] = .7
        self.assertIsNone(self.frame.describe(True)['vespera02d'])
        with self.assertRaises(ValueError):
            self.frame.resolve(request)
        self.parent['recipe'] = deepcopy(self.recipe)
        self.frame.rgb = self.pixels
        self.assertIsNone(self.frame.describe(True)['vespera02d'])
        with self.assertRaises(ValueError):
            self.frame.resolve(request)
        self.frame._personal = None
        with self.assertRaises(ValueError):
            self.frame.resolve(request)

    def test_untrusted_request_cannot_supply_a_mask_or_override_identity(self):
        request = dict(self.recipe, refine='02D')
        for change in (dict(refine='other'), dict(linear=None), dict(mosaic=True), dict(profile='other'),
                       dict(module='Stelle'), dict(amount=.3), dict(sky=self.recipe), dict(precondition={}),
                       dict(options={'saturation': 1.1})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.frame.resolve(dict(request, **change))

    def test_corrupt_local_recipe_never_interrupts_import(self):
        for change in (dict(amount=True), dict(amount=float('nan')), dict(amount=1.01),
                       dict(kind='edge'), dict(precondition=dict(edge=.1, core=.3, reg=.5)),
                       dict(precondition=dict(edge=.4, core=.1, reg=0)), dict(sky=dict(self.recipe, refine='02D'))):
            with self.subTest(change=change), patch.dict(self.wings, change):
                self.assertIsNone(self.frame.describe(True)['vespera02d'])
                self.frame.resolve(self.recipe)
                with self.assertRaises(ValueError):
                    self.frame.resolve(dict(self.recipe, refine='02D'))

    def test_manual_changes_respect_sky_offsets_and_do_not_mutate_either_pass(self):
        edited = dict(self.recipe, options=dict(saturation=.6, noise_amount=.45, gradient=False,
                                                advanced=dict(sky_target=20, sky_softness=35)))
        _, user = self.frame.resolve(edited)
        shared = refinement.sky_recipe(self.frame, self.wings, user)
        self.assertEqual(shared['options'], user)
        self.assertIsNot(shared['options']['advanced'], user['advanced'])
        sky = dict(self.recipe, options=dict(saturation=.2, advanced=dict(sky_target=28)))
        spec = dict(self.parent, kind='edge', area='gradient', sky=sky, precondition=self.wings['precondition'])
        snapshot = deepcopy(spec)
        aux = refinement.sky_recipe(self.frame, spec, user)
        _, opts = self.frame.resolve(aux)
        self.assertAlmostEqual(opts['saturation'], .3)
        self.assertEqual(opts['advanced'], dict(sky_target=28, sky_softness=35))
        self.assertEqual(opts['noise_amount'], .45)
        self.assertIs(opts['gradient'], False)
        self.assertEqual(spec, snapshot)

    def develop(self, progress):
        # Exercise the real two-pass renderer and layer sinks on a small image.
        self.frame.rgb = self.pixels
        info, opts = self.frame.resolve(self.recipe)
        return refinement.develop(self.frame, self.wings, info, opts, dict(png16=True), self.stage, progress)

    def test_high_depth_export_and_layers(self):
        original = self.pixels.copy()
        final, diffuse, stars, _, report = self.develop(lambda _: None)
        self.assertEqual(report['display_sink_bits'], 16)
        np.testing.assert_array_equal(self.pixels, original)
        np.testing.assert_array_equal(np.asarray(final), np.asarray(diffuse, dtype='i2') + np.asarray(stars))
        path = self.stage / 'sviluppo_16bit.png'
        self.assertEqual(list(self.stage.iterdir()), [path])
        data = _read_png16(path, (*final.size, 16, 2, 0, 0, 0))
        self.assertTrue(np.any(data % 257))
        self.assertLess(np.abs(data / 257 - np.asarray(final)).mean(), .75)

    def test_cancel_after_first_pass_cleans_float_layers(self):
        def cancel(_):
            if list(self.stage.rglob('subject.bin')):
                self.assertTrue(list(self.stage.rglob('stars.bin')))
                raise InterruptedError

        with self.assertRaises(InterruptedError):
            self.develop(cancel)
        self.assertEqual(list(self.stage.iterdir()), [])


if __name__ == '__main__':
    unittest.main()
