"""The offline optimizer uses the final renderer as its only objective."""
from copy import deepcopy
import json
import unittest

import numpy as np
from PIL import Image

from cielo.algorithms.advanced import advanced_settings
from cielo.algorithms.composition import compose_layers
from training.metrics import ReferenceMetrics
from training.optimize import optimize, safe_score


def score(loss, **guards):
    return dict(loss=loss, components={'detail': .1},
                guards={'star_retention': 1., 'added_clip': 0., 'added_black': 0., **guards})


class OptimizerTests(unittest.TestCase):
    def test_known_edit_on_real_layers(self):
        y, x = np.indices((120, 160))
        base = .073 + .27*np.exp(-((y-52)**2 + (x-86)**2)/860)
        base = (base[..., None] * np.array([1.5, .9, .65])).astype('f')
        stars = np.zeros_like(base)
        for i in range(12, 150, 22):
            for j in range(12, 110, 23):
                stars += np.float32(.65*np.exp(-((x-i)**2 + (y-j)**2)/4))[..., None]
        before = base.copy(), stars.copy()

        def render(settings):
            pixels = compose_layers(base, stars, options=settings)[0]
            return Image.fromarray(np.uint8(np.rint(pixels*255)))

        reference = render({'advanced': dict(star_size=85, star_light=92, faint_lift=36,
                                              local_medium=40, sat_red=18)})
        metrics = ReferenceMetrics(reference)

        def evaluate(settings):
            return metrics.score(render(settings))

        result = optimize(evaluate)
        self.assertEqual(result['best'], evaluate(result['settings']))
        self.assertLess(result['best']['loss'], .5*result['baseline']['loss'])
        self.assertTrue(safe_score(result['baseline'], result['best']))
        self.assertGreater(result['best']['guards']['reference_stars'], 20)
        self.assertEqual(result['best']['guards']['star_retention'], 1.)
        np.testing.assert_array_equal(before[0], base)
        np.testing.assert_array_equal(before[1], stars)

    def test_bounded_repeatable_search(self):
        def run():
            calls = set()

            def evaluate(settings):
                advanced_settings(settings.get('advanced'))
                self.assertTrue(0 <= settings.get('noise_amount', 1.) <= 1)
                key = json.dumps(settings, sort_keys=True)
                self.assertNotIn(key, calls)
                calls.add(key)
                stars = settings.get('advanced', {}).get('star_size', 100)
                return score(abs(85 - stars)/100)

            result = optimize(evaluate, budget=24)
            self.assertEqual(result['trials'], len(calls))
            self.assertEqual(result['trials'], len(result['history']))
            self.assertLessEqual(result['trials'], 24)
            self.assertEqual(result['history'][0]['settings'], {})
            self.assertLess(result['best']['loss'], .03)
            return result

        self.assertEqual(run(), run())

    def test_unsafe_winners_cannot_replace_baseline(self):
        for dangerous in (dict(star_retention=.98), dict(added_clip=.001), dict(added_black=.002)):
            with self.subTest(dangerous=dangerous):
                result = optimize(lambda d: score(.001, **dangerous) if d else score(.05))
                self.assertEqual(result['settings'], {})
                self.assertEqual(result['baseline'], result['best'])
                self.assertFalse(any(row['safe'] for row in result['history'][1:]))
        self.assertFalse(safe_score(score(.5), score(.2, added_clip=float('nan'))))
        self.assertFalse(safe_score(score(.5), {'guards': {}}))
        self.assertTrue(safe_score(score(.5), score(.2, star_retention=.99, added_clip=.0001)))

    def test_seed_and_callback_are_isolated_and_logs_contain_only_numeric_scores(self):
        seed = dict(advanced=dict(star_size=87, star_light=100), noise_amount=.9)
        original = deepcopy(seed)
        calls = []

        def evaluate(settings):
            calls.append(deepcopy(settings))
            settings.clear()
            return dict(score(np.float32(1/len(calls))), path='/private/image.jpg')

        result = optimize(evaluate, budget=2, seed=seed)
        self.assertEqual(seed, original)
        self.assertEqual(calls, [{}, dict(advanced={'star_size': 87}, noise_amount=.9)])
        self.assertEqual(result['settings'], calls[1])
        self.assertNotIn('/private', json.dumps(result, allow_nan=False))

    def test_identity_wins_ties_perfect_baseline_and_single_trial(self):
        for budget, loss in [(20, 0), (1, .2), (8, .2)]:
            result = optimize(lambda _: score(loss), budget=budget, seed={'noise_amount': .96})
            self.assertEqual(result['settings'], {})
            self.assertEqual(result['trials'], 1 if loss == 0 else budget)

    def test_validate_before_render_and_reject_invalid_scores(self):
        for kwargs in (dict(budget=0), dict(budget=True), dict(budget=2.5),
                       dict(seed={'unknown': 1}), dict(seed={'noise_amount': float('nan')}),
                       dict(seed={'advanced': {'spike_strength': 10}}),
                       dict(seed={'advanced': {'star_size': True}}),
                       dict(seed={'advanced': {'star_light': 0}})):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                optimize(lambda _: self.fail('unexpected render'), **kwargs)
        for invalid in [float('nan'), float('inf'), -1., 1.1, True]:
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                optimize(lambda _: score(invalid))
