"""Exercise the offline workflow without real TIFFs, votes or prediction files."""
import tempfile
import unittest
from pathlib import Path

from cielo.learning.features import FEATURE_NAMES
from training.vespera import fit_votes, score_01B, signal_model


def sample(key, group, choice):
    return dict(id=key, group=group, choice=choice, split='train' if choice else 'validation',
                coverage='unknown', family='emission', linear=True,
                signal=[{'A': .1, 'B': .5, 'classic': .9}.get(choice, .1)] * len(FEATURE_NAMES))


class VesperaTraining(unittest.TestCase):
    def test_isolation(self):
        row = sample('first', 'field', 'none')
        for other in (sample('second', 'field', None), sample('first', 'other', None),
                      dict(sample('second', 'other', None), choice='A'),
                      dict(sample('second', 'other', None), split='test')):
            with self.assertRaises(ValueError):
                fit_votes.split_data([row, other])
        for method in (fit_votes.fit, signal_model.estimate):
            with self.assertRaises(ValueError):
                method([sample('first', 'field', 'A'), sample('second', 'other', None)])

    def test_balancing_and_abstention(self):
        rows = [sample('x', 'one', 'A'), sample('y', 'one', 'A'), sample('z', 'two', 'B')]
        model = fit_votes.fit(rows)
        self.assertEqual(model['global_votes']['A'], 1)
        self.assertEqual(fit_votes.predict(model, rows[0]), 'abstain')
        metrics = fit_votes.assess([dict(r, top='abstain') for r in rows], 'top')
        self.assertEqual(metrics['abstained'], 3)
        self.assertIsNone(metrics['macro'])

    def test_fitting_and_blind_scoring(self):
        rows = [sample(str(i), str(i), choice)
                for i, choice in enumerate(['A', 'B', 'classic'] * 2 + ['A', 'none', None, None])]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            fit_votes.save(root / 'observations.json', rows)
            scores = fit_votes.run(root)
            self.assertEqual(scores['top']['evaluated'], 7)
            self.assertEqual(signal_model.run(root)['correct'], 7)
            files = [dict(key=r['id'], group=r['group'], sha256=r['id'] * 64) for r in rows[-3:]]
            labels = {r['key']: {'1': 'B', '2': 'A', '3': 'classic'} for r in files}
            fit_votes.save(root / 'key_01B.json', dict(batch='mock', files=files, labels=labels))
            answers = [dict(file=f['key'] + '.TIF', target=f['group'], sha256=f['sha256'], choice=v)
                       for f, v in zip(files, ['1', '2', 'none'])]
            doc = dict(schema='skycrome-blind-v1', batch='mock', answers=answers)
            result = score_01B.evaluate(root, doc)
            self.assertFalse(result['results'][0]['validation'])
            self.assertEqual(result['validation_rejections'], 1)
            for metric in result['metrics'].values():
                self.assertEqual((metric['correct'], metric['evaluated']), (1, 1))
            for bad in (dict(doc, batch='wrong'), dict(doc, answers=answers * 2),
                        dict(doc, answers=[dict(answers[0], sha256='0' * 64)])):
                with self.assertRaises(ValueError):
                    score_01B.evaluate(root, bad)
            fit_votes.save(root / 'validation_predictions.json', [dict(id='0', top='A')])
            with self.assertRaises(ValueError):
                score_01B.evaluate(root, doc)


if __name__ == '__main__':
    unittest.main()
