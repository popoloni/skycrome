"""Contratto dei preset personali e menu classico senza dipendenze iOS."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cielo.api import (apply_preset, delete_preset, list_presets, preset_hints,
                       profiles_for, save_preset, standard_profiles)
from cielo.ui.presets_ui import presets_menu


class Cancelled(Exception):
    pass


class Presets(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        home = patch.object(Path, 'home', return_value=Path(temporary.name))
        home.start()
        self.addCleanup(home.stop)
        self.folder = Path.home() / 'Documents' / 'Skycrome' / 'Preset'
        self.info = dict(linear=False, camera_model='DWARF Mini', field_target='IC443',
                         analysis={'catalogue_type':'SNR'})
        self.original = standard_profiles(False)['Nebulosa intensa']
        self.edited = dict(self.original, noise_amount=.88, star_reduction=.5,
                           finish={'gamma':1.08}, diffuse_finish={'red':[31,62,132,195]},
                           stars_finish={'contrast':-10},
                           advanced=dict(star_size=78,blend='screen',preserve_faint=50,stars_opacity=70))
        self.tags = ('Veli', 'DWARF', 'Resto di supernova')

    def test_roundtrip_and_reset(self):
        row = save_preset(self.edited, self.info, *self.tags)
        self.assertEqual(list_presets(self.info), [row])
        restored = apply_preset(self.original, self.info, row)
        self.assertEqual(restored, self.edited)
        restored['diffuse_finish']['red'][0] = 45
        self.assertEqual(row['options']['diffuse_finish']['red'][0], 31)
        self.assertNotEqual(self.original['star_reduction'], .5)
        plain = save_preset(self.original, self.info, 'Base', *self.tags[1:])
        self.assertEqual(apply_preset(restored, self.info, plain), self.original)

    def test_compatible_fields_only(self):
        row = save_preset(dict(self.edited, shape_correction=.87, stellar_balance=True,
                               field_auto=True, adaptive_emission=True, secret='nascosto'),
                          self.info, *self.tags)
        payload = next(self.folder.glob('*.json')).read_text(encoding='utf-8')
        for s in ('nascosto','IC443','field_auto','adaptive_emission','"emission"','"continuum"'):
            self.assertNotIn(s, payload)
        info = dict(format='TIFF',bits=16,linear=True,field_target='M45',vespera_hint=True)
        target = next(iter(profiles_for(info).values()))
        changed = apply_preset(target, info, row)
        self.assertEqual(changed['star_reduction'], .5)
        for key in ('field_auto','field_ready','linear_mosaic','stretch','shape_correction',
                    'stellar_balance','dense_stars','boost_signal','sky_transition','mosaic_strength'):
            self.assertEqual(changed[key],target[key],key)
        self.assertNotIn('sky_cleanup',changed)

    def test_extras_and_single_module(self):
        row = save_preset(dict(self.edited,contrast=.06), self.info, *self.tags)
        manual = apply_preset(self.original, self.info, row, extras_only=True)
        self.assertEqual(manual['star_reduction'], self.original['star_reduction'])
        self.assertEqual(manual['advanced']['blend'], 'screen')
        stars = apply_preset(self.original, self.info, row, module='Stelle')
        self.assertEqual(stars, self.edited)
        subset = save_preset(self.original, self.info, 'Stelle', *self.tags[1:], module='Stelle')
        self.assertEqual(set(subset['options']),{'star_reduction','dense_stars','shape_correction'})

    def test_recommendations_sort_without_hiding_other_tags(self):
        self.assertEqual(preset_hints(self.info), self.tags[1:])
        self.assertEqual(preset_hints(dict(field_target='M45',vespera_hint=True)),
                         ('Vespera','Nebulosa a riflessione'))
        self.assertEqual(preset_hints(dict(field_target='M33')), ('Qualsiasi','Galassia'))
        self.assertEqual(preset_hints(dict(suggested_profile='Galassia / equilibrato')),
                         ('Qualsiasi','Galassia'))
        for tags in [('A','Vespera','Galassia'),self.tags,('B','Qualsiasi','Qualsiasi')]:
            save_preset(self.original, self.info, *tags)
        self.assertEqual([r['name'] for r in list_presets(self.info)], ['Veli','B','A'])

    def test_faulty_data_is_rejected(self):
        row = save_preset(self.original, self.info, *self.tags)
        for bad in (dict(gradient='false'), dict(star_reduction=None), dict(contrast=float('nan')),
                    dict(advanced={'blend':'sum'}),dict(advanced={'star_size':42}),dict(noise_amount=2),
                    dict(diffuse_finish={'red':[130,1,1,0]}), dict(stars_finish={'invisible':0}),
                    dict(finish={'gamma':float('inf')}), dict(field_auto=True)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                apply_preset(self.original, self.info, dict(row,options=bad))
        with self.assertRaises(ValueError):
            save_preset(dict(self.edited, contrast=None), self.info, 'X', *self.tags[1:])
        with self.assertRaises(ValueError):
            delete_preset(dict(row,id='../autre'))
        for label in ('', ' ', 'X'*65, 'A\nB'):
            with self.assertRaises(ValueError):
                save_preset(self.original, self.info, label, *self.tags[1:])
        self.assertEqual(list_presets(self.info), [row])

    def test_corrupt_files_and_symlinks(self):
        row = save_preset(self.original, self.info, '../Fuori.json', *self.tags[1:])
        self.assertFalse((self.folder.parent / 'Fuori.json').exists())
        link = self.folder / 'preset-link.json'
        link.symlink_to(next(self.folder.glob('*.json')))
        for i,bad in enumerate((b'{',b' '*70000,json.dumps(row).encode())):
            (self.folder / ('preset-%d.json' % i)).write_bytes(bad)
        warnings = []
        self.assertEqual(list_presets(self.info,warnings=warnings), [row])
        self.assertEqual(len(warnings),4)

    def test_atomic_save_and_stale_record_protection(self):
        row = save_preset(self.original, self.info, *self.tags)
        with self.assertRaises(FileExistsError):
            save_preset(self.edited, self.info, 'vELi ', *self.tags[1:])
        with patch.object(Path,'replace',side_effect=OSError('Disco pieno')), self.assertRaises(OSError):
            save_preset(self.edited, self.info, *self.tags, replace=row)
        self.assertEqual(list_presets(self.info), [row])
        self.assertEqual(len(list(self.folder.iterdir())),1)
        latest = save_preset(self.edited, self.info, *self.tags, replace=row)
        self.assertEqual(row['id'],latest['id'])
        with self.assertRaises(ValueError):
            delete_preset(row)
        self.assertEqual(list_presets(self.info), [latest])
        delete_preset(latest)
        self.assertEqual(list_presets(self.info), [])

    def menu(self, options, *answers):
        replies = iter(answers)
        def reply():
            answer = next(replies)
            if isinstance(answer, BaseException):
                raise answer
            return answer
        def choose(title, items):
            selected = reply()
            if isinstance(selected,int):
                return items[selected]
            self.assertIn(selected,items)
            return selected
        def present(title, func, *args, **kwargs):
            return func(*args,**kwargs)
        def alert(title, body, *buttons, **kwargs):
            return 1 if buttons == ('OK',) else reply()
        console = SimpleNamespace(input_alert=lambda *a:reply(), alert=alert)
        with patch.dict(sys.modules, {'console':console}):
            result = presets_menu(options,self.info,choose,present,Cancelled)
        self.assertEqual(list(replies),[])
        return result

    def test_menu_save_overwrite_and_delete(self):
        store = ('Salva regolazioni attuali', *self.tags)
        self.assertIsNone(self.menu(self.original,*store))
        row, = list_presets(self.info)
        self.assertIsNone(self.menu(self.edited,*store,1))
        self.assertEqual(list_presets(self.info), [row])
        self.assertIsNone(self.menu(self.edited,*store,2))
        self.assertNotEqual(list_presets(self.info), [row])
        self.assertIsNone(self.menu(self.original,'Elimina preset',0,1))
        self.assertEqual(len(list_presets(self.info)),1)
        self.assertIsNone(self.menu(self.original,'Elimina preset',0,2))
        self.assertEqual(list_presets(self.info),[])

    def test_menu_apply_with_custom_tags_and_cancel(self):
        custom = 'Inserisci etichetta…'
        self.menu(self.edited,'Salva regolazioni attuali','Campo A',custom,'Newton',custom,'Nubi')
        row, = list_presets(self.info)
        self.assertEqual((row['telescope'],row['subject']),('Newton','Nubi'))
        load = ('Applica preset',0)
        self.assertEqual(self.menu(self.original,*load,1),self.edited)
        self.assertEqual(self.menu(self.original,*load,2),
                         dict(self.edited,star_reduction=self.original['star_reduction']))
        self.assertIsNone(self.menu(self.original,*load,3))
        self.assertIsNone(self.menu(self.original,'Applica preset',Cancelled()))
        self.assertIsNone(self.menu(self.original,'Salva regolazioni attuali',KeyboardInterrupt()))
        self.assertEqual(list_presets(self.info), [row])
