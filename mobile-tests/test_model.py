"""Contratto del modello mobile, senza servizio HTTP, display o rete."""

import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'mobile-app'), str(ROOT)]
from cielo import api
from skymobile.model import Frame


def quiet(_):
    pass


def scene():
    y, x = np.mgrid[:144, :208]
    glow = np.exp(-((x-83)**2/1750 + (y-65)**2/580))
    rgb = .048 + glow[..., None] * [.42, .20, .14]
    rng = np.random.RandomState(36)
    for sx, sy in rng.uniform([6, 6], [200, 136], (45, 2)):
        rgb += .57 * np.exp(-((x-sx)**2+(y-sy)**2)/2.3)[..., None]
    return np.clip(rgb, 0, 1).astype('f')


def browser(payload):
    """JSON.stringify su numeri JS interi, compresi gli estremi 0.0 e 1.0."""
    def number(token):
        value = float(token)
        return int(value) if value.is_integer() else value
    return json.loads(json.dumps(payload, allow_nan=False), parse_float=number)


class FrameTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.rgb = scene()

    def frame(self, fmt='JPEG', bits=8, **details):
        info = dict(format=fmt, bits=bits, **details)
        return Frame.from_rgb(self.rgb, info, 'Foto', quiet)

    def test_mobile_reader_metadata_and_lite_mode(self):
        path = self.root / 'campo a colori.png'
        meta = PngImagePlugin.PngInfo()
        meta.add_text('NPANELS', '3')
        meta.add_text('LINEAR', 'false')
        im = Image.fromarray(np.uint8(self.rgb*255))
        im.save(path, pnginfo=meta)
        f = Frame.load(path, self.root/'cache', 1280, quiet)
        self.assertEqual(f.original().tobytes(), im.tobytes())
        data = f.describe()
        self.assertEqual((data['width'], data['height']), im.size)
        self.assertTrue(data['mosaic'])
        self.assertFalse(data['linear'])
        self.assertEqual(data['name'], path.stem)
        self.assertNotIn(str(self.root), json.dumps(data))
        self.assertIn('1280', ' '.join(data['warnings']))
        self.assertEqual(data['suggested'], 'Mosaico / cielo urbano')

    def test_native_fallback_only_for_unsupported_photo(self):
        src = self.root/'asset.heic'
        src.write_bytes(b'0000ftypheic' + bytes(54))
        raw = io.BytesIO()
        Image.fromarray(np.uint8(self.rgb*255)).save(raw, 'PNG')
        def decode(payload, scale):
            self.assertEqual(payload, src.read_bytes())
            self.assertEqual(scale, 1.0)
            return SimpleNamespace(size=(208, 144), to_png=raw.getvalue)
        with patch.dict(sys.modules, {'ui':SimpleNamespace(Image=SimpleNamespace(from_data=decode))}):
            f = Frame.load(src, self.root/'native', 2048, quiet)
            self.assertEqual(f.describe()['format'], 'HEIF')
            src.write_bytes(b'II*\x00' + bytes(24))
            with self.assertRaises((OSError, ValueError, SyntaxError)):
                Frame.load(src, self.root/'native', 2048, quiet)

    def test_json_round_trip_all_profiles_and_modules(self):
        # Comprende anche le opzioni interne che solo il motore può modificare.
        for fmt, depth, linear in (('JPEG',8,False), ('TIFF',16,True), ('FITS',-32,True)):
            f = self.frame(fmt, depth)
            for mosaic in (False,True):
                draft = f.describe(linear, mosaic)
                self.assertIn(draft['suggested'], draft['profiles'])
                for profile, options in draft['profiles'].items():
                    choices = {None:options, **draft['module_options'][profile]}
                    for module, values in choices.items():
                        with self.subTest(fmt=fmt, profile=profile, module=module, mosaic=mosaic):
                            recipe = dict(profile=profile, module=module, linear=linear, mosaic=mosaic)
                            fields = (draft['fields'][profile] if module is None else
                                      draft['module_fields'][profile][module])
                            self.assertEqual(fields, api.control_fields(values, linear, module))
                            for change in (values, {}):
                                meta, actual = f.resolve(browser(dict(recipe, options=change)))
                                self.assertEqual(meta['linear'], linear)
                                self.assertEqual(meta['mosaic_estimate'], mosaic)
                                self.assertEqual(json.dumps(actual,sort_keys=True),
                                                 json.dumps(values,sort_keys=True))

    def test_detached_drafts_examples_and_same_solution(self):
        with patch.object(api, 'analyze_frame', wraps=api.analyze_frame) as scan:
            f = self.frame('TIFF',16,linear_hint=True)
            data = f.describe()
            self.assertTrue(data['outputs']['png16'])
            self.assertFalse(data['available']['master'])
            self.assertFalse(f.describe(False, True)['linear'])
            self.assertTrue(f.describe()['linear'])
            for example in data['examples']:
                options = api.example_settings(data['profiles'][data['suggested']], example)
                info, recipe = f.resolve(dict(options=options))
                self.assertEqual(options, recipe)
                recipe['diffuse_finish']['rgb'][0] = 4
                self.assertNotEqual(recipe, options)
                info['analysis']['linear'] = False
            self.assertEqual(f.describe(),data)
            self.assertEqual(scan.call_count, 1)
        self.assertTrue(np.shares_memory(f.rgb,self.rgb))

    def test_invalid_recipe_and_locked_values(self):
        f = self.frame()
        for bad in (None, [], {'path':'/tmp'}, {'profile':[]}, {'profile':'inesistente'},
                    {'linear':'false'}, {'mosaic':1}, {'module':'sconosciuto'},
                    {'profile':'Delicato','module':'Fondo mosaico'}, {'options':None}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                f.resolve(bad)
        for changes in (dict(star_reduction=True), dict(contrast=float('nan')),
                        dict(stretch=False),dict(dense_stars=1), dict(continuum=1),
                        dict(continuum=False),dict(field_auto=True),dict(stretch=.8),
                        dict(noise_amount=1.1), dict(unknown=0),dict(gradient='false'),
                        dict(advanced=dict(star_size=49)),dict(advanced=dict(fake=True)),
                        dict(advanced=None),dict(finish=dict(gamma=float('inf'))),
                        dict(diffuse_finish=dict(red=[65,32,128,192])),
                        dict(stars_finish=dict(white=3, black=4))):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                f.resolve(dict(profile='Delicato',options=changes))
        with self.assertRaises(ValueError):
            f.resolve(dict(profile='Delicato', module='Stelle', options=dict(saturation=.21)))
        for out in (dict(master=True),dict(png16=True),dict(layers=1),dict(other=False)):
            with self.subTest(out=out), self.assertRaises(ValueError):
                f.render({},out,self.root/'draft',quiet)
        self.assertFalse((self.root/'draft').exists())

    def test_manual_revision_does_not_change_source_or_automatic(self):
        f = self.frame()
        auto = f.describe()
        original = self.rgb.tobytes()
        selected = dict(stellar_balance=True,noise_amount=.81,
                        advanced=dict(star_size=79,protect_stars=32,star_light=82),
                        finish=dict(gamma=1.04), diffuse_finish=dict(contrast=4),
                        stars_finish=dict(red=[30,64,127,202]))
        recipe = dict(profile='Nebulosa intensa',options=selected)
        options = dict(auto['profiles']['Nebulosa intensa'],**selected)
        expected = api.process_frame(self.rgb, f.info, options, quiet)
        events = []
        def check_while_busy(msg):
            events.append(msg)
            self.assertEqual(f.describe(), auto)
            self.assertEqual(f.resolve(recipe)[1],options)
        result = f.render(recipe, {}, self.root/'result', check_while_busy)
        self.assertTrue(events)
        for a,b in zip(result[:3],expected[:3]):
            self.assertEqual(a.tobytes(),b.tobytes())
        self.assertEqual(self.rgb.tobytes(),original)
        self.assertEqual(f.describe(),auto)

    def test_fits_linear_before_preview_and_publication(self):
        path = self.root/'campo.fits'
        api.write_linear_fits(self.rgb**3,str(path),dict(format='FITS',linear=True))
        f = Frame.load(path,self.root,2048,quiet)
        data = f.describe()
        self.assertTrue(data['linear'])
        self.assertTrue(data['available']['master'])
        self.assertFalse(f.describe(linear=False)['available']['master'])
        raw = np.asarray(f.original(linear=False))
        self.assertGreater(float(np.mean(f.original())),float(raw.mean()))
        outputs = data['available']
        rendered = f.render({},outputs,self.root/'r',quiet)
        job, paths, prefix = f.publish({},outputs,self.root/'r',rendered,self.root/'out')
        self.assertTrue(all(p.is_file() for p in paths))
        self.assertTrue((job/(prefix+'_confronto.png')).is_file())
        self.assertEqual((job/(prefix+'_master.fits')).read_bytes(),
                         (self.root/'r'/'master.fits').read_bytes())
        self.assertEqual((job/(prefix+'_sviluppo_16bit.png')).read_bytes()[24],16)
        info = json.loads((job/'elaborazione.json').read_text(encoding='utf8'))
        self.assertEqual(info['modalita_iniziale'],'Automatico')
        self.assertTrue(info['risultati']['png16_requested'])

    def test_map_does_not_mutate_shared_solution(self):
        f = self.frame()
        f.plate = dict(status='unsolved')
        with self.assertRaises(ValueError):
            f.map(None)
        f.plate = dict(status='solved', ra_deg=24., dec_deg=-2., arcsec_per_pixel=2.,
                       catalogue_status='local', matches=19, rms_px=.38, objects=[])
        image = f.original()
        annotated = f.map((image,))
        self.assertGreater(annotated.height,image.height)
        self.assertNotIn('labels_drawn', f.plate)


if __name__ == '__main__':
    unittest.main()
