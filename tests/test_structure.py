"""Verifica dei confini tra moduli, API e file per Pythonista."""
import ast
import hashlib
import inspect
from pathlib import Path
import subprocess
import sys
import unittest

import Skycrome_v2_5_0 as standalone
from cielo import api
from cielo.ui import pythonista
from tests.reference import Cielo_DWARF_v2_2_0 as reference
from tools import build


def dependencies(path):
    for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                raise AssertionError('Use absolute project imports')
            yield node.module
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)


class Boundaries(unittest.TestCase):
    def test_isolation(self):
        path = build.ROOT/'cielo'
        low = {'arrays','version','profiles','catalog'}
        for file in sorted(path.rglob('*.py')):
            part = file.relative_to(path).with_suffix('').parts[0]
            with self.subTest(file=file.name):
                for dep in dependencies(file):
                    top = dep.split('.')[0]
                    if part != 'ui':
                        self.assertNotIn(top, {'ui','console','photos','dialogs','objc_util','argparse'})
                        self.assertFalse(dep.startswith('cielo.ui'))
                    if part in low | {'algorithms','pipeline','advice','formats','controls'}:
                        if top=='cielo':
                            allowed = low | {part}
                            if part in ('pipeline','advice'):
                                allowed.add('algorithms')
                            self.assertIn(dep.split('.')[1],allowed)
                        self.assertNotIn(top,{'urllib','requests','socket','http'})
                    if part in low | {'algorithms','pipeline','advice'}:
                        self.assertNotIn(top,{'os','pathlib','io','shutil','tempfile'})
                    if part=='ui' and top=='cielo':
                        allowed = {'cielo','cielo.api','cielo.controls','cielo.journal'}
                        panels = {'finish_panel', 'presets_ui', 'advanced_panel'}
                        if file.name == 'pythonista.py':
                            allowed.update('cielo.ui.' + name for name in panels)
                        if file.stem in panels:
                            allowed = {'cielo.api'}
                        allowed.add('cielo.i18n')
                        self.assertIn(dep, allowed)
                if part in low | {'algorithms','pipeline','advice','ui'}:
                    for call in ast.walk(ast.parse(file.read_text(encoding='utf-8'))):
                        if isinstance(call,ast.Call):
                            # PIL is used for interpolation in memory, never to decode in the engine.
                            self.assertNotIn(ast.unparse(call.func),('open','Image.open','Image.save'))
                            if isinstance(call.func,ast.Attribute):
                                self.assertNotEqual(call.func.attr,'save')

    def test_headless_imports(self):
        for module, forbidden in [('cielo.pipeline', ['cielo.formats','cielo.ui','cielo.presentation','cielo.online']),
                                  ('cielo.formats.reader', ['cielo.algorithms','cielo.pipeline','cielo.ui']),
                                  ('cielo.api', ['cielo.ui','dialogs','photos','console','objc_util','ui'])]:
            with self.subTest(module=module):
                script = f'import sys; import {module}; assert not set({forbidden!r}).intersection(sys.modules)'
                subprocess.run([sys.executable,'-B','-c',script],cwd=build.ROOT,check=True)

    def test_public_signatures(self):
        for name,obj in inspect.getmembers(reference,inspect.isfunction):
            with self.subTest(single_file=name):
                self.assertEqual(inspect.signature(getattr(standalone, name)),inspect.signature(obj))
            if name.startswith('_'):
                continue
            with self.subTest(function=name):
                current=getattr(pythonista if name=='run_ios' else api,name)
                self.assertIn(name,standalone.__all__)
                self.assertEqual(inspect.signature(current),inspect.signature(obj))
        for name,obj in inspect.getmembers(reference, inspect.isclass):
            self.assertTrue(inspect.isclass(getattr(standalone,name)))

    def test_pinned_oracle(self):
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_5.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         '5b0ecf979b3cb1256edc712d082319a1e1bdb4aab1d488acb4e6d025b86acc18')
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_4.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         '9ec47ff83bd6ccc2375130d30b481ce2aa17a9a4da807b02966778e7a084c943')
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_3.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         '72bc09a6341ab35f7392be93a2d0348efecb4033a8af0a2d1388f1a6e84ac500')
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_2.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         '9fcf9781fa7f38724c18912d4e8c814f7709bffb01e046fea4b9e4955819e7f3')
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_1.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         '0738bef468f6541242450a8393396b8880992099e61c5d333cfb4ecdff05b7cb')
        stable = Path(reference.__file__).with_name('Cielo_DWARF_v2_4_0.py')
        self.assertEqual(hashlib.sha256(stable.read_bytes()).hexdigest(),
                         'c7839171c39a8c99ea69e81d65f4de23407cb1676d9ea0b25732f3b6a2a114b7')
        self.assertEqual(hashlib.sha256(Path(reference.__file__).read_bytes()).hexdigest(),
                         '0901ffe597bde76ba0491c5e77594f88eab6683ec5a66c1899145b1a69509b4f')

    def test_bundle_matches_modules(self):
        self.assertEqual(api.VERSION, '2.5.0')
        self.assertEqual(standalone.VERSION, api.VERSION)
        self.assertEqual(pythonista.VERSION, api.VERSION)
        self.assertEqual(build.artifact().read_bytes(), build.assemble())
        ast.parse(build.artifact().read_text(encoding='utf-8'),feature_version=(3,10))
        self.assertFalse(any(mod.split('.')[0] in ('cielo','tests') for mod in dependencies(build.artifact())))
        self.assertNotIn('Cielo_DWARF_v2_2_0',build.artifact().read_text(encoding='utf-8'))
