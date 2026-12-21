"""Percorsi iOS con selettori simulati, decodifica, sviluppo e file reali."""

from contextlib import redirect_stdout
from importlib import import_module
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from cielo import advice, api
from cielo.ui import pythonista
from tests.reference import Cielo_DWARF_v2_3_0 as reference
from tests.test_processing import _catalogue_scene, _scene
from tools.build import artifact

CHANGE = 'Cambia file o foto'
SAVE = 'Conserva solo in Pythonista'
STACK = 'Stack lineare, prima dello stretch'


class Navigation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.jobs = self.root / 'Documents' / 'Skycrome'
        self.file = self.root / 'prova.png'
        Image.fromarray(np.uint8(_scene() * 255)).save(self.file)

    def _flow(self, steps, files=(), photos=(), forms=(), app=pythonista,
              real_solver=False, cancel=False):
        """Esegui tutti i passaggi in una singola apertura di Pythonista."""
        answers, documents, assets, changes = map(list, (steps, files, photos, forms))
        menus, previews, staging, inputs = [], [], [], []

        def choose(title, items, **kwargs):
            menus.append((title, list(items)))
            self.assertTrue(answers, ('Dialogo inatteso', title, items))
            action = answers.pop(0)
            if isinstance(action, int):
                return items[action]
            if action is not None:
                self.assertIn(action, items, title)
            return action

        def form(title, sections):
            fields = {f['key']: f['value'] for _, group, *_ in sections for f in group}
            self.assertTrue(changes, title)
            values = changes.pop(0)
            if values is None:
                return None
            self.assertTrue(values.keys() <= fields.keys(), values.keys() - fields.keys())
            return dict(fields, **values)

        def photo(title):
            file = assets.pop(0)
            if file is None:
                return None
            def data(original):
                self.assertFalse(original)
                payload = io.BytesIO(file.read_bytes())
                payload.uti = 'public.png'
                return payload
            return SimpleNamespace(media_type='image', get_image_data=data)

        def preview(path):
            with Image.open(path) as image:
                image.verify()
            previews.append(Path(path).name)

        load = app._ios_load
        solve = getattr(app, 'try_solve_field', advice.try_solve_field)

        def track(source, folder):
            if staging:
                self.assertFalse(staging[-1].exists(), 'Cartella della bozza ancora presente')
            staging.append(folder)
            return load(source, folder)

        def local(rgb, progress):
            inputs.append(rgb.shape)
            if real_solver:
                return solve(rgb, progress)
            return dict(status='unsolved')

        dialogs = SimpleNamespace(list_dialog=choose,
                                  pick_document=lambda types: documents.pop(0))
        ios = dict(dialogs=dialogs, console=SimpleNamespace(quicklook=preview),
                   photos=SimpleNamespace(pick_asset=photo))
        with patch.dict(sys.modules, ios), patch.object(Path, 'home', return_value=self.root), \
                patch.object(app, '_ios_edit_fields', form), \
                patch.object(app, '_IOS_SETTLE', 0), patch.object(app, '_ios_load', track), \
                patch.object(advice, 'try_solve_field', local), \
                patch.object(app, 'try_solve_field', local, create=True), redirect_stdout(io.StringIO()), \
                patch.object(app, '_ios_export', side_effect=AssertionError('Esportazione')) as export, \
                patch.object(app, 'annotate_online', side_effect=AssertionError('Invio')) as online, \
                patch('urllib.request.urlopen', side_effect=AssertionError('Rete')) as network:
            try:
                app._ios_work()
            except app._IOSCancelled:
                if not cancel:
                    raise
        for mock in (export, online, network):
            mock.assert_not_called()
        self.assertFalse(answers or documents or assets or changes)
        self.assertFalse(any(folder.exists() for folder in staging))
        return menus, previews, inputs

    def _record(self):
        record, = self.jobs.glob('*/elaborazione.json')
        return record.parent, json.loads(record.read_text(encoding='utf-8'))

    def test_cancel_pickers_then_exit(self):
        _, _, inputs = self._flow(['File', 'Foto', None], files=[None], photos=[None], cancel=True)
        self.assertEqual(inputs, [])
        self.assertFalse(list(self.jobs.glob('*/elaborazione.json')))

    def test_return_from_empty_or_cancelled_recovery(self):
        steps = ['Riapri un risultato', 'File', 'Delicato', 'Automatico', SAVE]
        self._flow(steps, files=[self.file])
        first, _ = self._record()
        self._flow(['Riapri un risultato', first.name, None,
                    'Riapri un risultato', None, 'File', CHANGE, None],
                   files=[self.file], cancel=True)
        again, _ = self._record()
        self.assertEqual(again, first)

    def test_new_source_from_each_step(self):
        tiff = self.root / 'stack.tif'
        api.save_tiff16(_scene() * .02, tiff)
        # TIFF, profilo, modalità e modulo. Ogni ritorno porta anche al cambio File/Foto.
        _, _, inputs = self._flow(
            ['File', CHANGE, 'Foto', CHANGE, 'File', 'Delicato', CHANGE,
             'Foto', 'Delicato', 'Modulo singolo', CHANGE, None],
            files=[tiff, self.file], photos=[self.file, self.file], cancel=True)
        self.assertEqual(len(inputs), 4)
        self.assertFalse(list(self.jobs.glob('*/elaborazione.json')))

    def test_back_and_cancel_draft_keep_same_input(self):
        _, _, inputs = self._flow(
            ['File', 'Delicato', 'Indietro', 'Nebulosa intensa', 'Modulo singolo', 'Indietro',
             'Personalizza', 'Automatico', SAVE], files=[self.file], forms=[None])
        self.assertEqual(len(inputs), 1)
        _, record = self._record()
        self.assertEqual(record['profilo'], 'Nebulosa intensa')
        self.assertEqual(record['modalita_iniziale'], 'Automatico')
        self.assertEqual(record['opzioni'], api.standard_profiles(False)['Nebulosa intensa'])

    def test_keep_then_open_another_image(self):
        _, _, inputs = self._flow(
            ['File', 'Delicato', 'Personalizza', 'Conserva e cambia file o foto',
             'Foto', 'Nebulosa intensa', 'Automatico', SAVE],
            files=[self.file], photos=[self.file], forms=[dict(layers=True)])
        self.assertEqual(len(inputs), 2)
        records = list(self.jobs.glob('*/elaborazione.json'))
        self.assertEqual(len(records), 2)
        jobs = {json.loads(f.read_text(encoding='utf-8'))['profilo']: f.parent for f in records}
        self.assertEqual(len(list(jobs['Delicato'].glob('*.png'))), 3)
        self.assertEqual(len(list(jobs['Nebulosa intensa'].glob('*.png'))), 1)

    def test_review_back_and_cancel_rebuild_comparison_without_resolving(self):
        _, previews, inputs = self._flow(
            ['File', 'Delicato', 'Automatico', 'Confronta prima e dopo',
             'Indietro ai profili', 'Galassia / equilibrato', 'Automatico',
             'Confronta prima e dopo', None, 'Nebulosa intensa', 'Personalizza', SAVE],
            files=[self.file], forms=[dict(compare=True)])
        self.assertEqual(len(inputs), 1)
        self.assertEqual(len(previews), 2)
        job, record = self._record()
        self.assertEqual(record['profilo'], 'Nebulosa intensa')
        rgb, info = api.load_frame(str(self.file))
        final, = job.glob('*_finale.png')
        comparison, = job.glob('*_confronto.png')
        with Image.open(final) as saved, Image.open(comparison) as sheet:
            expected = api.comparison_image(rgb, info, saved, record['risultati'])
            np.testing.assert_array_equal(np.asarray(sheet), np.asarray(expected))

    def test_discard_single_module_fits_then_save_photo(self):
        fits = self.root / 'stack.fits'
        api.write_linear_fits(_scene() * .02, str(fits), {'linear': True})
        _, previews, inputs = self._flow(
            ['File', STACK, 'Delicato', 'Modulo singolo', 'Rumore',
             'Confronta prima e dopo', CHANGE, 'Foto', 'Galassia / equilibrato',
             'Automatico', SAVE],
            files=[fits], photos=[self.file],
            forms=[dict(master=True, png16=True, solve=True, compare=True, layers=True)])
        self.assertEqual(len(previews), 1)
        self.assertEqual(len(inputs), 2)
        job, record = self._record()
        self.assertEqual(record['input']['format'], 'PNG')
        self.assertFalse(record['input']['linear'])
        self.assertIsNone(record['modulo'])
        self.assertFalse(any(record['uscite'].values()))
        self.assertFalse(list(job.glob('*.fits')))
        final, = job.glob('*.png')
        self.assertTrue(final.name.endswith('_finale.png'))
        rgb, info = api.load_frame(str(self.file))
        options = api.standard_profiles(False)['Galassia / equilibrato']
        self.assertEqual(options, record['opzioni'])
        expected = api.process_frame(rgb, info, options, progress=lambda _: None)[0]
        with Image.open(final) as saved:
            np.testing.assert_array_equal(np.asarray(saved), np.asarray(expected))

    def test_bundle_photo_solution_not_reused_for_next_file(self):
        app = import_module(artifact().stem)
        photo = self.root / 'anonima.png'
        Image.fromarray(np.uint8(np.rint(_catalogue_scene('M45') * 255))).save(photo)
        menus, previews, inputs = self._flow(
            ['Foto', 0, 'Automatico', 'Esamina la mappa locale', 'Cambia profilo',
             'Delicato', CHANGE, 'File', 'Delicato', 'Automatico', SAVE],
            files=[self.file], photos=[photo], app=app, real_solver=True)
        self.assertEqual(len(previews), 1)
        self.assertEqual(inputs, [(480, 480, 3), _scene().shape])
        reviews = [items for title, items in menus if SAVE in items]
        self.assertEqual(['Esamina la mappa locale' in items for items in reviews],
                         [True, True, True, False])
        job, record = self._record()
        self.assertEqual(record['profilo'], 'Delicato')
        self.assertIsNone(record['input'].get('field_target'))
        self.assertFalse(list(job.glob('*_mappa.png')))
        self.assertNotIn('M45', (job / 'elaborazione.json').read_text(encoding='utf-8'))

    def test_jpeg_recommendation_is_existing_galaxy_profile(self):
        # Nome volutamente neutro. L'identificazione dipende dalle stelle del JPEG.
        path = self.root / 'campo.jpg'
        Image.fromarray(np.uint8(np.rint(_catalogue_scene('M31') * 255))).save(
            path, quality=97, subsampling=0)
        _, _, inputs = self._flow(
            ['File', 0, 'Automatico', 'Scegli prodotti da salvare', SAVE],
            files=[path], forms=[dict(solve=True, layers=True)], real_solver=True)
        self.assertEqual(inputs, [(480, 480, 3)])
        job, record = self._record()
        self.assertEqual(record['profilo'], 'Galassia / equilibrato')
        plate = json.loads((job / 'astrometria_locale.json').read_text(encoding='utf-8'))
        self.assertEqual((plate['status'], plate['target']), ('solved', 'M31'))
        self.assertEqual(len(list(job.glob('*_mappa.png'))), 1)
        rgb, info = reference.load_frame(str(path))
        options = reference._profiles_for(info)['Galassia / equilibrato']
        self.assertEqual(record['opzioni'], options)
        previous = reference.process_frame(rgb, info, options, progress=lambda _: None)
        for suffix, expected in zip(('finale', 'senza_stelle', 'stelle_ridotte'), previous):
            file, = job.glob('*_' + suffix + '.png')
            with Image.open(file) as saved:
                np.testing.assert_array_equal(np.asarray(saved), np.asarray(expected))


if __name__ == '__main__':
    unittest.main()
