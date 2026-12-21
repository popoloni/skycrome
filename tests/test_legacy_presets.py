"""Compatibilità degli archivi locali di Cielo DWARF con Skycrome."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cielo.api import apply_preset, delete_preset, list_presets, save_preset


class LegacyPresets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = patch.object(Path, 'home', return_value=Path(tmp.name))
        home.start()
        self.addCleanup(home.stop)
        folder = Path.home() / 'Documents' / 'DwarfMini' / 'Preset'
        folder.mkdir(parents=True)
        self.info = {'linear': False}
        self.tags = ('Veli', 'DWARF', 'Resto di supernova')
        self.legacy = dict(format='Cielo DWARF 1', id='ab' * 16, linear=False,
                           name=self.tags[0], telescope=self.tags[1], subject=self.tags[2],
                           options=dict(star_reduction=.48, noise_amount=.75,
                                        advanced={'blend':'screen', 'star_size':80},
                                        diffuse_finish={'red':[33,70,134,196]}))
        self.path = folder / ('preset-' + self.legacy['id'] + '.json')
        self.path.write_text(json.dumps(self.legacy), encoding='utf-8')

    def test_read_apply_replace_and_reload(self):
        before = self.path.read_bytes()
        legacy, = list_presets(self.info)
        self.assertEqual(legacy, self.legacy)
        draft = apply_preset({'star_reduction':.33}, self.info, legacy)
        self.assertEqual(draft, self.legacy['options'])
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaises(FileExistsError):
            save_preset(draft, self.info, *self.tags)
        updated = save_preset(draft, self.info, *self.tags, replace=legacy)
        self.assertEqual(updated, dict(self.legacy, format='Skycrome 1'))
        self.assertEqual(json.loads(self.path.read_text(encoding='utf-8')), updated)
        self.assertEqual(list_presets(self.info), [updated])
        self.assertEqual(apply_preset({'star_reduction':.1}, self.info, updated), draft)
        with self.assertRaises(ValueError):
            delete_preset(legacy)
        delete_preset(updated)
        self.assertFalse(self.path.exists())

    def test_mixed_archive_and_direct_legacy_delete(self):
        new = save_preset({'noise_amount':.6}, self.info, 'Prova', *self.tags[1:])
        self.assertEqual(new['format'], 'Skycrome 1')
        self.assertCountEqual(list_presets(self.info), [self.legacy, new])
        delete_preset(self.legacy)
        self.assertFalse(self.path.exists())
        self.assertEqual(list_presets(self.info), [new])

    def test_other_formats_and_invalid_options_still_rejected(self):
        for change in (dict(format='Skycrome 2'), dict(format='Cielo DWARF 0'),
                       dict(format=None), dict(options={'noise_amount':2})):
            with self.subTest(change=change):
                bad = dict(self.legacy, **change)
                self.path.write_text(json.dumps(bad), encoding='utf-8')
                warnings = []
                self.assertEqual(list_presets(self.info, warnings=warnings), [])
                self.assertEqual(len(warnings), 1)
                with self.assertRaises(ValueError):
                    apply_preset({}, self.info, bad)
                with self.assertRaises(ValueError):
                    delete_preset(bad)
                self.assertTrue(self.path.exists())
