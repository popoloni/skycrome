"""Integration with the mobile Frame contract, without UI, network or mocked models."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / 'mobile-app' / 'demo'
sys.path[:0] = [str(ROOT / 'mobile-app'), str(ROOT)]
from skymobile.model import Frame


class AdaptiveFrameTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def check_proposal(self, frame, description, accepted):
        """Use exactly the options and interpretation the browser would send back."""
        proposal = description['adaptive']
        self.assertIs(proposal['accepted'], accepted)
        self.assertIn(type(proposal['confidence']), (int, float))
        self.assertTrue(0 <= proposal['confidence'] <= 1)
        profile = description['suggested']
        classic = description['profiles'][profile]
        if accepted:
            self.assertEqual(proposal['level'], 'target')
            self.assertEqual(proposal['reason'], 'matched')
            self.assertNotEqual(proposal['options'], classic)
        else:
            self.assertEqual(proposal['level'], 'classic')
            self.assertIn(proposal['reason'], ('no_model', 'no_match', 'low_confidence',
                                               'unsupported', 'invalid_model', 'unvalidated'))
            self.assertEqual(proposal['options'], classic)
        request = dict(profile=profile, module=None, linear=description['linear_override'],
                       mosaic=description['mosaic_override'], options=proposal['options'])
        info, resolved = frame.resolve(json.loads(json.dumps(request, allow_nan=False)))
        self.assertEqual(info['linear'], description['linear'])
        self.assertEqual(resolved, proposal['options'])

    def test_demo_matching_is_opt_in_and_does_not_change_classic(self):
        frame = Frame.load(DEMO / 'NGC2174.png', self.work, progress=lambda _: None)
        classic = json.loads((DEMO / 'sample.json').read_text(encoding='utf-8'))
        initial = frame.describe()
        self.assertEqual(initial['target'], 'NGC2174')
        self.assertEqual(initial['suggested'], classic['profile'])
        self.assertEqual(initial['profiles'][initial['suggested']], classic['options'])
        self.assertEqual(frame.resolve({})[1], classic['options'])
        self.check_proposal(frame, initial, True)

        # A manual transfer change must not reuse a learned photographic recipe.
        linear = frame.describe(linear=True)
        self.assertTrue(linear['linear'])
        self.check_proposal(frame, linear, False)
        self.assertEqual(linear['adaptive']['options'], frame.resolve({'linear': True})[1])

        # Reusing the loaded frame must restore its original recommendation.
        restored = frame.describe()
        self.assertEqual(restored['adaptive'], initial['adaptive'])
        self.assertEqual(frame.resolve({})[1], classic['options'])

    def test_unrelated_image_with_demo_filename_falls_back_to_classic(self):
        # A smooth grey glow has no usable star solution. Its name must not
        # cause the mobile model to apply the bundled Monkey Head example.
        y, x = np.mgrid[:96, :128]
        glow = 20 + np.uint8(45 * np.exp(-((y - 53)**2 + (x - 36)**2) / 400.))
        source = self.work / 'NGC2174.png'
        Image.fromarray(glow).convert('RGB').save(source)
        frame = Frame.load(source, self.work / 'staging', progress=lambda _: None)
        description = frame.describe()
        self.assertFalse(description['solved'])
        self.check_proposal(frame, description, False)
        self.assertEqual(frame.resolve({})[1], description['adaptive']['options'])
