"""Contract for offline locales, shared by classic, browser and command-line views."""
import ast
from contextvars import Context
from html.parser import HTMLParser
import os
from pathlib import Path
import re
from string import Formatter
import tempfile
import unittest
from unittest.mock import patch

from cielo import i18n

ROOT = Path(__file__).resolve().parents[1]


class ShellLabels(HTMLParser):
    def __init__(self):
        super().__init__()
        self.labels = set()
        self.pending = False

    def handle_starttag(self, tag, attrs):
        self.pending = 'data-tr' in dict(attrs)
        for key, value in attrs:
            if key in ('aria-label', 'alt') and value:
                self.labels.add(value)

    def handle_data(self, data):
        if self.pending:
            self.labels.add(data)
            self.pending = False


class Languages(unittest.TestCase):
    def test_exact_strings_placeholders_and_no_conflicts(self):
        def fields(text):
            return sorted((key, fmt, spec) for _, key, fmt, spec in Formatter().parse(text)
                          if key is not None)
        merged = {}
        for part in (i18n.ENGINE_EN, i18n.CLASSIC_EN, i18n.CLI_EN,
                     i18n.MOBILE_EN, i18n.CONTROLS_EN, i18n.WEB_EN):
            for source, value in part.items():
                self.assertEqual(value, merged.setdefault(source, value), source)
        self.assertEqual(merged, i18n.translations('en'))
        for code, _ in i18n.language_options():
            for source, value in i18n.translations(code).items():
                with self.subTest(code=code, message=source):
                    self.assertTrue(value.strip())
                    self.assertEqual(fields(source), fields(value))
                    self.assertEqual(source, i18n.tr(source, 'it'))
                    self.assertEqual(value, i18n.tr(source, code))

    def test_authored_labels_are_in_english_catalogue(self):
        web = ROOT / 'mobile-app' / 'web'
        parser = ShellLabels()
        parser.feed((web / 'index.html').read_text(encoding='utf-8'))
        for path in web.glob('*.js'):
            parser.labels.update(re.findall(r"\btr\('([^']+)'", path.read_text(encoding='utf-8')))
        for directory in (ROOT / 'cielo' / 'ui', ROOT / 'mobile-app' / 'skymobile'):
            for path in directory.glob('*.py'):
                for call in ast.walk(ast.parse(path.read_bytes())):
                    if (isinstance(call, ast.Call) and getattr(call.func, 'id', '') == 'tr'
                            and call.args and isinstance(call.args[0], ast.Constant)):
                        parser.labels.add(call.args[0].value)
        self.assertFalse(parser.labels.difference(i18n.translations('en')),
                         sorted(parser.labels.difference(i18n.translations('en'))))

    def test_device_fallback_selection_and_isolation(self):
        self.assertEqual('it', i18n.language_code('IT_ch.UTF-8'))
        self.assertEqual('en', i18n.language_code('unsupported'))
        self.assertEqual('it', i18n.browser_language('fr, en;q=0.3, it-IT;q=0.9'))
        self.assertEqual('en', i18n.browser_language('it;q=0, en-GB'))
        self.assertIsNone(i18n.browser_language(''))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SKYCROME_LANG=''):
            root = Path(tmp)
            self.assertEqual('en', i18n.preferred_language(root, 'de-AT'))
            self.assertEqual('it', i18n.preferred_language(root, 'it-IT'))
            os.environ['SKYCROME_LANG'] = 'en'
            self.assertEqual('en', i18n.preferred_language(root, 'it-IT'))
            other = Context()
            other.run(i18n.set_language, 'it', root)
            self.assertEqual('it', i18n.preferred_language(root, 'en-US'))
            local = Context()
            local.run(i18n.use_language, 'en')
            self.assertEqual('Apri', other.run(i18n.tr, 'Apri'))
            self.assertEqual('Open', local.run(i18n.tr, 'Apri'))
            for invalid in ('unknown', '../it', None, ['it']):
                with self.assertRaises(ValueError):
                    other.run(i18n.set_language, invalid, root)
            self.assertEqual('it\n', (root / 'language.txt').read_text())
            self.assertEqual(['language.txt'], os.listdir(root))

    def test_invalid_or_unwritable_file(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, SKYCROME_LANG='en'):
            root = Path(tmp)
            pref = root / 'language.txt'
            for data in (b'it ' * 100, b'\xff', b'bad'):
                pref.write_bytes(data)
                self.assertEqual('en', i18n.preferred_language(root))
            pref.write_bytes(b'it\n')
            with patch.object(Path, 'replace', side_effect=OSError), self.assertRaises(OSError):
                i18n.set_language('en', root)
            self.assertEqual('it', i18n.preferred_language(root))
            self.assertEqual(['language.txt'], os.listdir(root))

    def test_interpolated_messages_and_opaque_values(self):
        cases = {
            'Campo risolto · M33 · 18 stelle · 3.349″/px': 'Field solved · M33 · 18 stars · 3.349″/px',
            'Scegli l’immagine in Foto…': 'Choose an image in Photos…',
            'Consigliato · Nebulosa intensa': 'Recommended · Vivid nebula',
            'RSS attuale n.d., memoria max 423 MiB': 'Current RSS n/a, peak memory 423 MiB',
            'Salvato in Stelle': 'Saved in Stelle',
            'Revisione 2 · elaborazione 1.230 s · selezione 5.230 s':
                'Revision 2 · processing 1.230 s · selection 5.230 s',
        }
        for source, result in cases.items():
            self.assertEqual(result, i18n.tr(source, 'en'))
            self.assertEqual(source, i18n.tr(source, 'it'))

    def test_partial_third_locale(self):
        with patch.dict(i18n._LANGUAGES, {'xx': ('Test', {'Apri': 'Ouvrir'})}), \
                patch.object(i18n, '_I18N_PATTERNS', {}):
            self.assertIn(('xx', 'Test'), i18n.language_options())
            self.assertEqual('xx', i18n.browser_language('xx-XX'))
            self.assertEqual('Ouvrir', i18n.tr('Apri', 'xx'))
            self.assertEqual('Stars', i18n.tr('Stelle', 'xx'))
            self.assertEqual('4 stars', i18n.tr('4 stelle', 'xx'))
            self.assertEqual('Ouvrir', i18n.translations('xx')['Apri'])
