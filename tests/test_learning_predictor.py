"""Conservative transfer boundaries for the offline recipe predictor."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from cielo.learning.features import FEATURE_NAMES
from cielo.learning.predictor import (MODEL_SCHEMA, checked_settings, predict, suggest,
                                      validate_model)
from cielo.version import VERSION


class PredictorTests(unittest.TestCase):
    def setUp(self):
        self.features = dict(target='M33', family='galaxy', linear=False, mosaic=False,
                             instrument='dwarf-mini', filter='astro', profile='Galassia / equilibrato',
                             values=[0.] * len(FEATURE_NAMES))
        self.base = dict(stretch=.47, finish={'gamma': 1.15})
        self.edits = dict(advanced=dict(star_size=80, sat_red=20, sky_denoise=40, protect_stars=25),
                          noise_amount=.8, diffuse_finish=dict(rgb=[31, 72, 131, 199]))

    def model(self, *targets, transfer=()):
        rows = [dict(features=deepcopy(dict(self.features, target=t)), settings=deepcopy(self.edits))
                for t in targets]
        return validate_model(dict(schema=MODEL_SCHEMA, engine=VERSION, features=list(FEATURE_NAMES),
                                   examples=rows, transfer=list(transfer)))

    def check_classic(self, result, reason):
        self.assertFalse(result['accepted'])
        self.assertEqual((result['level'], result['reason']), ('classic', reason))
        self.assertEqual(result['options'], self.base)
        self.assertIsNot(result['options']['finish'], self.base['finish'])

    def test_missing_corrupt_and_incompatible_files(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / 'model.json'
            self.check_classic(suggest(self.features, self.base, path), 'no_model')
            m = self.model('M33')
            path.write_text(json.dumps(m), encoding='utf-8')
            self.assertTrue(suggest(self.features, self.base, path)['accepted'])
            bad = deepcopy(m)
            bad['examples'][0]['features']['values'][0] = 2.
            for payload in ('{', json.dumps(bad), json.dumps(dict(m, engine='old')),
                            json.dumps(dict(m, features=list(reversed(FEATURE_NAMES)))),
                            json.dumps(dict(m, transfer=['global/0/2']))):
                path.write_text(payload, encoding='utf-8')
                self.check_classic(suggest(self.features, self.base, path), 'invalid_model')

    def test_exact_target_and_independent_drafts(self):
        model = self.model('M33')
        original = deepcopy((model, self.base, self.features))
        result = predict(self.features, self.base, model)
        self.assertEqual((result['level'], result['confidence'], result['reason']), ('target', 1., 'matched'))
        self.assertEqual(result['options'], {**self.base, **self.edits})
        result['options']['finish']['gamma'] = 1.
        result['options']['advanced']['star_size'] = 100
        result['options']['diffuse_finish']['rgb'][0] = 1
        self.assertEqual((model, self.base, self.features), original)

    def test_target_compatibility_and_confidence(self):
        model = self.model('M33')
        for change in (dict(profile='Delicato'), dict(linear=True), dict(mosaic=True),
                       dict(instrument='vespera'), dict(filter='dual-band')):
            with self.subTest(change=change):
                self.check_classic(predict(dict(self.features, **change), self.base, model), 'no_match')
        self.assertTrue(predict(dict(self.features, filter='unknown'), self.base, model)['accepted'])
        for key in ('mixed_emission', 'wide_core', 'sky'):
            query = deepcopy(self.features)
            query['values'][FEATURE_NAMES.index(key)] = 1.
            self.check_classic(predict(query, self.base, model),
                               'low_confidence' if key == 'sky' else 'no_match')
        query = deepcopy(self.features)
        query['values'][FEATURE_NAMES.index('sky')] = .1
        result = predict(query, self.base, model)
        self.assertTrue(result['accepted'])
        self.assertTrue(80 < result['options']['advanced']['star_size'] < 100)

    def test_family_requires_validation_and_distinct_objects(self):
        model = self.model('M31', 'M51', 'M31', transfer=['family/galaxy/0/1'])
        self.check_classic(predict(self.features, self.base, model), 'unvalidated')
        model['transfer'] = ['family/galaxy/0/0']
        self.check_classic(predict(self.features, self.base, model), 'low_confidence')
        model['examples'][2]['features']['target'] = 'M101'
        result = predict(self.features, self.base, model)
        self.assertEqual(result['level'], 'family')
        self.assertIn('star_size', result['options']['advanced'])
        self.assertNotIn('diffuse_finish', result['options'])
        model['examples'][2]['features']['family'] = 'emission'
        self.check_classic(predict(self.features, self.base, model), 'low_confidence')

    def test_unknown_object_uses_only_validated_global_safe_controls(self):
        model = self.model('M31', 'M51', 'M101', 'M63', 'M81')
        query = dict(self.features, target='', family='unknown')
        self.check_classic(predict(query, self.base, model), 'unvalidated')
        model['transfer'] = ['global/0/0']
        for field in (query, dict(query, target='M16', family='emission')):
            result = predict(field, self.base, model)
            self.assertEqual(result['level'], 'global')
            self.assertEqual(set(result['options']['advanced']), {'sky_denoise', 'protect_stars'})
            self.assertNotIn('diffuse_finish', result['options'])
        model['examples'].pop()
        self.check_classic(predict(query, self.base, model), 'low_confidence')

    def test_strict_controls(self):
        for bad in (dict(gradient=True), dict(noise_amount=True), dict(noise_amount=float('nan')),
                    dict(advanced={'star_size': 20}), dict(advanced={'fine_detail': 5.2}),
                    dict(advanced={'spike_strength': 1}), dict(diffuse_finish={'gamma': 1}),
                    dict(diffuse_finish={'rgb': [10, 20, 20, 40]})):
            with self.subTest(data=bad), self.assertRaises(ValueError):
                checked_settings(bad)
