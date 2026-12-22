"""End-to-end compilation of a synthetic blind choice. No local index required."""
from copy import deepcopy
import unittest

from cielo.version import VERSION
from training.vespera.apply_paired import apply
from training.vespera.paired import _batch


class PairedInstall(unittest.TestCase):
    def setUp(self):
        self.source = 'a' * 64
        self.recipe = dict(profile='example', linear=True, options=dict(saturation=.5))
        self.base = dict(schema='skycrome-local-choices-v1', engine=VERSION,
                         files={'27': {self.source: dict(choice='B', recipe=self.recipe)}})
        self.spec = dict(kind='settings', area='colour', recipe=self.recipe, size=[2048, 1536])
        self.recipes = {'d'*64: dict(source_sha256=self.source, spec=self.spec)}

    def install(self, index, version='02C', choice='2', stars=None):
        items = [dict(key='frame', dims=[2048, 1536], group='g', sha256=self.source)]
        labels = {'frame': {'1': 'base', '2': 'trial'}}
        images = [['frame', '1', 'c'*64], ['frame', '2', 'd'*64]]
        batch = _batch(version, items, labels, images)
        key = dict(batch=batch, files=items, labels=labels, images=images)
        answer = dict(file='frame.TIF', choice=choice, stars=stars, sha256=self.source,
                      target='g', note='private')
        votes = dict(schema='skycrome-blind-v1', answers=[answer], batch=batch)
        return apply(index, key, votes, self.recipes)

    def test_followup_chains_and_is_idempotent(self):
        first = self.install(self.base)
        self.assertNotEqual(first, self.base)
        self.assertEqual(self.install(first), first)
        self.spec.update(kind='wings', area='transition', amount=.4, sky=self.recipe,
                         precondition=dict(edge=.2, core=.1, reg=.3))
        second = self.install(first, '02D')
        row = second['files']['27'][self.source]
        self.assertEqual(set(row), {'choice', 'recipe', 'refinement', 'refinement_02d'})
        self.assertEqual(row['choice'], 'B')
        self.assertNotIn('private', repr(row))
        self.assertEqual(row['refinement']['kind'], 'settings')
        self.assertEqual(second, self.install(second, '02D'))
        with self.assertRaises(ValueError):
            self.install(self.base, '02D')

    def test_only_unmixed_trial_wins(self):
        for slot in ('tie', 'none', '1', None):
            self.assertEqual(self.install(self.base, choice=slot), self.base)
        self.assertEqual(self.install(self.base, stars='1'), self.base)
        self.assertNotEqual(self.install(self.base, stars='2'), self.base)

    def test_reject_wrong_input_without_mutation(self):
        snapshot = deepcopy(self.base)
        first = self.install(self.base)
        self.spec['recipe'] = dict(self.recipe, options=dict(saturation=.9))
        with self.assertRaises(ValueError):
            self.install(first)
        self.spec['size'] = [2048, 1024]
        with self.assertRaises(ValueError):
            self.install(self.base)
        self.recipes['d'*64]['source_sha256'] = 'b'*64
        with self.assertRaises(ValueError):
            self.install(self.base)
        self.recipes.clear()
        with self.assertRaises(ValueError):
            self.install(self.base)
        self.assertEqual(snapshot, self.base)
