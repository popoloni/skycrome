"""Private paired comparisons with synthetic images only."""
import base64
from copy import deepcopy
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from training.vespera.paired import build, decode, freeze, validate


class PairedReviewTest(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.output = self.root / 'review.html'
        self.frames = []
        for i, stem in enumerate(('one', 'two', 'three')):
            (self.root / stem).mkdir()
            self.frames.append(dict(key=stem, sha256=str(i)*64, group='Field A',
                                    secret='private recipe', tip='</script><img src=x>'))
            for variant, color in [('base', 'blue'), ('trial', 'red')]:
                Image.new('RGB', (12, 8), color).save(self.root / stem / (variant + '.png'))
        self.key = freeze('demo-A', self.frames, self.root)
        self.title = 'Skycrome Vespera demo-A · ' + self.key['batch'].split('.')[-1]
        answer = dict(file='one.TIF', target='Field A', sha256='0'*64, choice='1', stars='2', note='a · b')
        self.doc = dict(batch=self.key['batch'], schema='skycrome-blind-v1', answers=[answer])

    def test_lossless_round_trip_and_blind_order(self):
        key = json.loads(json.dumps(self.key))
        build(key, self.root, self.output)
        page = self.output.read_text(encoding='utf-8')
        self.assertNotIn('private recipe', page)
        self.assertNotIn('</script><img', page)
        self.assertNotIn('"labels":', page)
        self.assertIn(self.key['batch'], page)
        payloads = re.findall(r'id="(\w+)-(\d)">data:image/png;base64,([^<]+)', page)
        self.assertEqual(len(payloads), 6)
        for stem, slot, encoded in payloads:
            name = self.key['labels'][stem][slot] + '.png'
            self.assertEqual(base64.b64decode(encoded), (self.root / stem / name).read_bytes())
        with self.assertRaises(FileExistsError):
            build(key, self.root, self.output)

    def test_summary_json_and_arbitrary_display_order_agree(self):
        summary = self.title + '\none.TIF Field A — 1 con le stelle di 2 · a · b'
        actual = decode(self.key, summary)
        self.assertEqual(actual, decode(self.key, self.doc))
        self.assertEqual(actual, decode(self.key, json.dumps(self.doc)))
        self.assertEqual(actual['counts'], {'mixed': 1})
        self.assertEqual(actual['pending'], ['two.TIF', 'three.TIF'])
        slots = self.key['labels']['one']
        self.assertEqual(actual['results']['one.TIF'],
                         dict(diffuse=slots['1'], stars=slots['2'], note='a · b', mixed=True))
        whole = decode(self.key, self.title + '\none.TIF Field A — 2')
        self.assertEqual(whole['counts'], {slots['2']: 1})
        self.assertEqual(whole['results']['one.TIF']['stars'], slots['2'])

    def test_tie_rejection_and_note_only(self):
        votes = decode(self.key, self.title + '\none.TIF Field A — Pari\ntwo.TIF Field A — Nessuna'
                       '\nthree.TIF Field A — senza voto · defer')
        self.assertEqual(votes['counts'], dict(tie=1, none=1))
        self.assertEqual(votes['pending'], ['three.TIF'])
        self.assertIsNone(votes['results']['one.TIF']['stars'])
        self.assertEqual(votes['results']['three.TIF']['note'], 'defer')

    def test_wrong_key_answer_or_star_vote_rejected(self):
        for change in (dict(sha256='f'*64), dict(target='wrong'), dict(file='unknown'),
                       dict(choice='tie'), dict(choice='none'), dict(choice='3'), dict(stars='3')):
            doc = deepcopy(self.doc)
            doc['answers'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                decode(self.key, doc)
        for bad in (dict(self.doc, batch='other'), dict(self.doc, answers=self.doc['answers']*2),
                    self.title + 'x\none.TIF Field A — 1', self.title + '\none.TIF Field A — 3'):
            with self.assertRaises(ValueError):
                decode(self.key, bad)

    def test_changed_key_or_image_fails_before_output(self):
        for field in ('labels', 'images', 'files'):
            key = deepcopy(self.key)
            if field == 'labels':
                key[field]['one']['2'] = 'another'
            if field == 'images':
                key[field][0][2] = 'a'*64
            if field == 'files':
                key[field][0]['group'] = 'changed'
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate(key)
        Image.new('RGB', (12, 8), 'yellow').save(self.root / 'one/base.png')
        with self.assertRaises(ValueError):
            build(self.key, self.root, self.output)
        self.assertFalse(self.output.exists())

    def test_freeze_validates_identifiers_and_alignment(self):
        for code, frames in [('../invalid', self.frames), ('test', self.frames * 2),
                             ('test', [dict(self.frames[0], key='../invalid')]),
                             ('test', [self.frames[0], dict(self.frames[1], sha256='0'*64)])]:
            with self.assertRaises(ValueError):
                freeze(code, frames, self.root)
        Image.new('RGB', (11, 8), 'yellow').save(self.root / 'one/base.png')
        with self.assertRaises(ValueError):
            freeze('test', self.frames, self.root)
