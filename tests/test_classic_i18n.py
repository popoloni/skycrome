"""Simulate Pythonista dialogs with the actual translation catalogues and controls."""
from contextlib import contextmanager
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from cielo import api, i18n
from cielo.ui import finish_panel, pythonista as ui, presets_ui
from tests.test_finish_ui import fake_ui, press, tab


class ClassicLanguages(unittest.TestCase):
    @contextmanager
    def language(self, code, steps):
        steps = list(steps)
        self.menus = []
        self.alerts = []

        def choose(title, items):
            self.assertTrue(steps, (title, items))
            self.menus.append((title, list(items)))
            answer = steps.pop(0)
            if answer is not None:
                self.assertIn(answer, items, title)
            return answer

        def alert(title, body, *buttons, **kwargs):
            self.alerts.append((title, body, buttons))
            return 1

        ios = dict(dialogs=SimpleNamespace(list_dialog=choose),
                   console=SimpleNamespace(alert=alert, input_alert=lambda *a: 'Stelle'))
        with patch.dict(sys.modules, ios), patch.object(ui, '_IOS_SETTLE', 0), \
                patch.object(i18n, 'get_language', return_value=code), \
                patch.object(ui, 'get_language', return_value=code), \
                patch.object(finish_panel, 'get_language', return_value=code):
            yield
        self.assertFalse(steps)

    def test_language_command_is_reachable_and_cancellable(self):
        for selected in (None, 'English'):
            with self.language('it', ['Lingua / Language', selected, None]), \
                    patch.object(ui, 'set_language') as save, patch.object(ui, 'app_folder'):
                with self.assertRaises(ui._IOSCancelled):
                    ui._ios_work()
                if selected:
                    save.assert_called_once_with('en')
                else:
                    save.assert_not_called()
                self.assertIn('✓ Italiano', self.menus[1][1])

    def test_interruption_summary_translated_without_rewriting_log(self):
        record = '2026-12-20 21:15:50 | DIALOGO | Regolazioni | memoria max 803 MB'
        journal = SimpleNamespace(interrupted=lambda: record, write=lambda *a: None)
        with self.language('en', []), patch('builtins.print'):
            ui._ios_check_previous(journal)
            title, message, buttons = self.alerts[0]
            self.assertEqual(title, 'Unexpected shutdown')
            self.assertIn('DIALOGUE Adjustments', message)
            self.assertIn('peak memory 803 MB', message)
            self.assertEqual(buttons, ('Continue', 'Diagnostics'))

    def test_manual_recipe_is_identical_in_english_and_italian(self):
        info = dict(format='JPEG', linear=False)
        with self.language('it', ['Nebulosa intensa', 'Personalizza',
                                  'No · Bilancia i colori sulle stelle', 'Applica']):
            italian = ui._ios_initial_settings(info)
        with self.language('en', ['Vivid nebula', 'Customise', 'Help',
                                  'No · Balance colours using stars', 'Apply']):
            english = ui._ios_initial_settings(info)
            self.assertEqual(self.menus[0][0], 'Starting profile')
            self.assertIn('Yes · Balance colours using stars', self.menus[-1][1])
            self.assertIn('Deconvolution', self.alerts[0][1])
            self.assertIn('8-bit PNG', self.alerts[1][1])
        self.assertEqual(italian, english)
        self.assertTrue(english[3]['stellar_balance'])

    def test_linear_module_keeps_original_profile_and_module_ids(self):
        info = dict(format='TIFF', bits=16, linear=True, field_target='M31')
        with self.language('en', ['Auto · linear stack', 'Auto field · M31',
                                  'Single module', 'Mosaic background', 'Apply']):
            profile, mode, module, options, outputs = ui._ios_initial_settings(info)
        self.assertEqual((profile, mode, module), ('Campo automatico · M31', 'Modulo singolo', 'Fondo mosaico'))
        self.assertTrue(options['gradient'] and outputs['png16'])

    def test_user_preset_name_is_not_translated(self):
        opts = api.standard_profiles(False)['Delicato']
        info = dict(format='JPEG', linear=False)
        with self.language('en', ['Save current adjustments','Any','Galaxy']), \
                patch.object(presets_ui, 'list_presets', return_value=[]), \
                patch.object(presets_ui, 'save_preset', return_value=dict(
                    name='Stelle', telescope='Qualsiasi', subject='Galassia', linear=False)) as save, \
                patch.object(presets_ui, 'app_folder', return_value=SimpleNamespace(name='Skycrome')):
            presets_ui.presets_menu(opts, info, ui._ios_choice, ui._ios_present, ui._IOSCancelled)
            self.assertEqual(save.call_args.args[2:], ('Stelle', 'Qualsiasi', 'Galassia'))
            self.assertEqual(self.alerts[-1][1], 'Stelle\nAny · Galaxy · Processed\n\nSkycrome/Preset')

    def test_native_slider_labels_and_channels(self):
        def interact(panel):
            self.assertEqual(panel.tabs.segments, ['Levels', 'Curves', 'Noise'])
            self.assertIn('Black point', panel.tools[0][0].text)
            self.assertIn('1.00', panel.tools[1][0].text)
            tab(panel.tabs, 1)
            self.assertEqual(panel.channel.segments, ['RGB', 'Red', 'Green', 'Blue'])
            self.assertIn('Input ', panel.tools[0][0].text)
            tab(panel.tabs, 2)
            self.assertIn('Luminance', panel.message.text)
            self.assertEqual(panel.apply.title, 'Apply')
            press(panel.cancel)
        picture = Image.new('RGB', (128, 128))
        with self.language('en', []), patch.dict(sys.modules, ui=fake_ui(interact)):
            draft = ui._FinishDraft(api.standard_profiles(False)['Delicato'])
            self.assertIsNone(ui._finish_show(api.finish_views(picture), draft))
