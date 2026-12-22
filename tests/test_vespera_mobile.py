"""Test personal replay using temporary, synthetic TIFFs and the real mobile frame."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from cielo.formats.tiff import save_tiff16
from cielo.ui import pythonista
from training.vespera.make_choices import compile_choices

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'mobile-app'))
try:
    from skymobile import native, preferences
    from skymobile.model import Frame
finally:
    sys.path.pop(0)


def quiet(message):
    pass


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root / 'index.json'
        patcher = patch.object(preferences, 'DB', self.db)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.original = self.root / 'sample.TIF'
        rgb = np.random.RandomState(134).uniform(.02, .04, (128, 160, 3)).astype('float32')
        save_tiff16(rgb, self.original)
        self.frame = Frame.load(self.original, self.root, progress=quiet)
        self.answer = dict(file=self.original.name, choice='A',
                           sha256=hashlib.sha256(self.original.read_bytes()).hexdigest())
        self.votes = dict(schema='skycrome-preferences-v1', answers=[self.answer])
        self.recipe = dict(profile=self.frame.describe(True)['suggested'], linear=True, options={})
        self.winners = {self.original.stem: self.recipe}

    def write_choices(self):
        data = compile_choices(self.votes, self.winners, self.root)
        self.db.write_text(json.dumps(data), encoding='utf-8')
        return data

    def test_explicit_replay_only_and_no_changes_to_auto(self):
        standard = self.frame.describe()
        self.assertIsNone(standard.pop('vespera'))
        self.write_choices()
        current = Frame.load(self.original, self.root, progress=quiet)
        with patch.object(preferences, 'match', side_effect=AssertionError('re-read TIFF')):
            described = current.describe()
            proposal = described.pop('vespera')
            self.assertEqual(described, standard)
            self.assertEqual(proposal['choice'], 'A')
            self.assertTrue(current.resolve(proposal['recipe'])[0]['linear'])
            self.assertIsNone(current.describe(False)['vespera'])
            self.assertIsNone(current.describe(None, True)['vespera'])
            self.assertIsNone(current.describe(None, False)['vespera'])

    def test_native_renamed_original_and_modified_bytes(self):
        self.write_choices()
        renamed = self.original.rename(self.root / 'other.tiff')
        with patch.object(native, '_pick', return_value=str(renamed)):
            rgb, info, stem = native._read_selection(pythonista, 'file', self.root, 2048, quiet)
        current = Frame.from_rgb(rgb, info, stem, quiet)
        self.assertNotIn('_private_vote', current.info)
        self.assertEqual(current.describe()['vespera']['choice'], 'A')
        with renamed.open('r+b') as out:
            out.seek(-1, 2)
            last = out.read(1)[0]
            out.seek(-1, 2)
            out.write(bytes([last ^ 1]))
        self.assertIsNone(preferences.match(renamed, info))

    def test_rejection_and_classic(self):
        self.answer['choice'] = 'none'
        self.write_choices()
        row = preferences.match(self.original, self.frame.info)
        self.assertEqual(row, {'choice': 'none'})
        self.assertEqual(preferences.proposal(self.frame, row, None, None),
                         dict(kind='rejected', choice='none', recipe=None))
        self.answer['choice'] = 'classic'
        self.winners[self.original.stem] = dict(profile=self.frame.describe()['suggested'], options={})
        self.write_choices()
        row = preferences.match(self.original, self.frame.info)
        self.assertIsNone(preferences.proposal(self.frame, row, True, None))
        self.assertEqual(preferences.proposal(self.frame, row, None, None)['choice'], 'classic')

    def test_unrelated_or_corrupt_data_never_blocks_import(self):
        doc = self.write_choices()
        for fmt, bits in [('JPEG', 8), ('TIFF', 8), ('PNG', 16)]:
            self.assertIsNone(preferences.match(self.original, dict(format=fmt, bits=bits)))
        for text in ['{', 'null', '[]', '{}', 'x'*270000, json.dumps(dict(doc, engine='1.0')),
                     json.dumps(dict(doc, schema='unknown'))]:
            self.db.write_text(text, encoding='utf-8')
            self.assertIsNone(preferences.match(self.original, self.frame.info))
        for bad in [{}, dict(self.recipe, mosaic=None, module=None, profile='bad'),
                    dict(self.recipe, mosaic=None, module=None, options={'bad': 0})]:
            self.assertIsNone(preferences.proposal(self.frame, dict(choice='A', recipe=bad), None, None))

    def test_compiler_rejects_duplicate_wrong_or_unsafe_files(self):
        for answers in [[self.answer, self.answer], [dict(self.answer, file='../sample.TIF')],
                        [dict(self.answer, sha256='0'*64)], [dict(self.answer, choice='D')]]:
            with self.assertRaises(ValueError):
                compile_choices(dict(self.votes, answers=answers), self.winners, self.root)
