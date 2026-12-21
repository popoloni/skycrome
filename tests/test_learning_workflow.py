"""Instrumented groups exercise the trainer without any private photo fixtures."""
from contextlib import contextmanager
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cielo.learning.predictor import FEATURE_NAMES, read_model
from PIL import Image
from training.pairs import read_pairs, display_reference
from training.workflow import run


def score(loss, retained=1.):
    return dict(loss=loss, guards=dict(star_retention=retained, added_clip=0., added_black=0.))


class Field:
    def __init__(self, entry, seen, bad):
        self.target, self.split = entry['target'], entry['split']
        self.seen, self.bad = seen, bad
        self.registration = dict(matches=65)
        self.base, self.base_score = dict(stretch=.47), score(.5)
        self.features = dict(target=self.target, family='galaxy', mosaic=False, linear=False,
                             profile='Galassia / equilibrato', instrument='unknown',
                             filter='unknown', values=[.4]*len(FEATURE_NAMES))

    def fit(self, budget):
        assert self.split == 'train'
        self.seen.append(self.target)
        return dict(method='search', trials=budget, settings={'advanced': {'protect_stars': 40}},
                    best=score(.2), history=[])

    def score(self, options):
        if options == self.base:
            return self.base_score
        if self.target == self.bad:
            return score(.1, .6)  # False improvement with lost stars
        return score(.2)


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.seen, self.bad = [], None

        @contextmanager
        def fake(entry):
            yield Field(entry, self.seen, self.bad)

        hook = patch('training.workflow.open_pair', fake)
        hook.start()
        self.addCleanup(hook.stop)

    def manifest(self, train, test=(), name='fields.json'):
        path = self.folder / name
        entries = []
        for split, targets in [('train', train), ('test', test)]:
            for target in targets:
                key = target + '_' + str(len(entries))
                for ext in ('.tif', '.png'):
                    (self.folder / (key+ext)).touch()
                entries.append(dict(id=key, target=target, input=key+'.tif',
                                    reference=key+'.png', split=split))
        path.write_text(json.dumps(entries))
        return path

    def fit(self, train, test=(), name='run', **kwargs):
        return run([self.manifest(train, test)], self.folder/name, log=lambda _: None, **kwargs)

    def test_bootstrap_model_and_non_destructive_re_evaluation(self):
        result = self.fit(['M33'], ['M81'])
        self.assertTrue(result['passed'])
        self.assertEqual(self.seen, ['M33'])
        self.assertEqual(result['fallback_count'], 1)
        self.assertEqual(result['test_targets'], 1)
        candidate = self.folder / 'run' / 'adaptive.json'
        self.assertEqual(read_model(candidate)['transfer'], [])
        self.assertNotIn('.tif', candidate.read_text())
        self.assertNotIn(str(self.folder), candidate.read_text())
        original = candidate.read_bytes()
        with self.assertRaises(FileExistsError):
            self.fit(['M81'])
        self.assertEqual(original, candidate.read_bytes())
        again = self.fit(['M33'], ['M82'], name='verification', model=candidate)
        self.assertTrue(again['passed'])
        self.assertEqual(self.seen, ['M33'])
        self.assertFalse((self.folder / 'verification' / 'adaptive.json').exists())

    def test_grouped_transfer_counts_distinct_targets_only(self):
        r = self.fit(['M33','M33','M81','M82'])
        self.assertEqual(r['transfer'], [])
        self.assertEqual(r['cross_validation']['family/galaxy/0/0']['evaluated_targets'], 0)
        r = self.fit(['M33','M81','M82','M101'], ['M31'], name='family')
        self.assertEqual(r['transfer'], ['family/galaxy/0/0'])
        self.assertEqual(r['cases'][-1]['level'], 'family')
        self.assertNotIn('M31', self.seen)
        r = self.fit(['M33','M81','M82','M101','M51','M104'], name='global')
        self.assertIn('global/0/0', r['transfer'])

    def test_regression_in_leave_out_disables_a_scope(self):
        self.bad = 'M33'
        r = self.fit(['M33','M81','M82','M101'], ['M31'])
        self.assertTrue(r['passed'])
        self.assertEqual(r['transfer'], [])
        self.assertEqual(r['cases'][-1]['level'], 'classic')

    def test_held_out_guard_failure_blocks_output_even_if_loss_improves(self):
        self.bad = 'M31'
        r = self.fit(['M33','M81','M82','M101'], ['M31'])
        self.assertFalse(r['passed'])
        self.assertFalse((self.folder / 'run' / 'adaptive.json').exists())
        self.assertTrue((self.folder / 'run' / 'report.json').is_file())

    def test_no_test_target_leakage_or_reused_test_recipes(self):
        with self.assertRaisesRegex(ValueError, 'overlaps'):
            self.fit(['M33'], ['M33'])
        self.assertFalse((self.folder / 'run').exists())
        manifest = self.manifest([], ['M33'])
        payload = json.loads(manifest.read_text())
        payload[0]['recipe'] = 'fields.json'
        manifest.write_text(json.dumps(payload))
        with self.assertRaisesRegex(ValueError, 'No recipes'):
            read_pairs(manifest)

    def test_previous_model_can_block_a_lost_improvement(self):
        self.fit(['M33'])
        prior = self.folder / 'run' / 'adaptive.json'
        with self.assertRaisesRegex(ValueError, 'previous training fields'):
            self.fit(['M81'], name='new', previous=prior)
        self.fit(['M81'], name='model2')
        result = self.fit(['M33'], name='comparison', previous=prior,
                          model=self.folder / 'model2' / 'adaptive.json')
        self.assertFalse(result['passed'])
        self.assertEqual(result['cases'][0]['previous'], .2)

    def test_reference_orientation_alpha_and_precision(self):
        image = Image.new('RGBA', (42, 72), (22, 98, 215, 255))
        image.putpixel((0, 0), (200, 200, 200, 0))
        meta = image.getexif()
        meta[274] = 6
        path = self.folder / 'sample.png'
        image.save(path, exif=meta)
        ref = display_reference(path)
        self.assertEqual(ref.size, (72, 42))
        self.assertEqual(ref.getpixel((71, 0)), (0, 0, 0))
        self.assertEqual(ref.getpixel((0, 0)), (22, 98, 215))

    def test_reject_duplicate_paths_and_unsafe_ids(self):
        path = self.manifest(['M81', 'M82'])
        rows = json.loads(path.read_text())
        rows[1]['reference'] = rows[0]['input']
        path.write_text(json.dumps(rows))
        with self.assertRaises(ValueError):
            read_pairs(path)
        rows[0]['id'] = '../outside'
        path.write_text(json.dumps(rows[:1]))
        with self.assertRaises(ValueError):
            read_pairs(path)
