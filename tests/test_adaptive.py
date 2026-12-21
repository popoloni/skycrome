"""Automatic colour and stellar protection, independent of the test photos."""
import unittest

import numpy as np

from cielo import api
from cielo.algorithms.filaments import _filament_tone
from cielo.algorithms.kind import _emission_measurements
from tests.reference import Cielo_DWARF_v2_4_2 as previous
from tests.reference import Cielo_DWARF_v2_4_3 as stable


class AdaptiveTest(unittest.TestCase):
    name = 'Emissione adattiva'

    @staticmethod
    def field(red=55., bright=True):
        rng = np.random.default_rng(515)
        rgb = rng.normal(36, 2, (288, 480, 3)).astype(np.float32)
        yy, xx = np.ogrid[:288, :480]
        band = np.exp(-((np.hypot(xx-185, yy-206)-121)/24)**2)
        rgb += band[...,None] * np.array([red+15,15,12])
        if bright:
            rgb[(xx-399)**2 + (yy-158)**2 < 11**2] = 255
        return np.clip(rgb/255.,0.,1.)

    @staticmethod
    def analyze(rgb, target=None, **extra):
        plate = dict(status='solved' if target else 'unsolved', target=target)
        info = dict(format='JPEG', bits=8, warnings=[])
        info.update(extra)
        return api.analyze_frame(rgb, info, plate=plate)[0]

    def test_auto_without_catalogue_and_unchanged_input(self):
        a = self.field()
        original = a.copy()
        for photo in (a, np.rot90(a), a[:,::-1]):
            info = self.analyze(photo)
            self.assertTrue(info['analysis']['emission']['wide_core'])
            self.assertEqual(info['suggested_profile'], self.name)
        np.testing.assert_array_equal(a, original)

    def test_brightness_alone_not_enough(self):
        a = self.field(red=0.)
        a[130:170, 375:421] = [1., .42, .41]
        self.assertIsNone(_emission_measurements(a))
        self.assertNotEqual(self.analyze(a, 'IC443')['suggested_profile'], self.name)
        for img in (np.zeros_like(a), np.ones_like(a), a[:100], self.field(red=0.)):
            self.assertIsNone(_emission_measurements(img))

    def test_family_and_context(self):
        small = self.field(bright=False)
        self.assertEqual(self.analyze(small,'IC443')['suggested_profile'], self.name)
        self.assertNotEqual(self.analyze(small)['suggested_profile'], self.name)
        for target in ('M33','M45'):
            info = self.analyze(self.field(),target)
            self.assertNotIn(self.name, api.profiles_for(info))
        info = self.analyze(self.field(), 'IC443',format='FITS',bits=16)
        self.assertNotIn(self.name, api.profiles_for(info))

    def test_reversible_override(self):
        info = self.analyze(self.field(), 'IC443')
        for change in (dict(mosaic=True), dict(linear=True)):
            manual = api.select_frame_type(info, **change)
            self.assertNotEqual(manual['suggested_profile'],self.name)
            self.assertNotIn(self.name, api.profiles_for(manual))
            self.assertEqual(api.select_frame_type(manual),info)

    def test_sliders_respond_to_levels_without_changing_old_presets(self):
        profiles = [api.profiles_for(self.analyze(self.field(r),'IC443')) for r in (30,90)]
        weak, strong = (p[self.name] for p in profiles)
        self.assertLess(strong['saturation'],weak['saturation'])
        self.assertLess(strong['boost_signal'],weak['boost_signal'])
        for p in profiles:
            self.assertEqual({k:v for k,v in p.items() if k != self.name},
                             previous.standard_profiles(False))
        fields = api.control_fields(weak,False)
        self.assertEqual(weak, api.apply_controls(weak,fields,{x['key']:x['value'] for x in fields}))
        module = api.single_module_options(weak,False,'Colore')
        self.assertEqual(module['star_reduction'],0.)
        self.assertGreater(weak['star_reduction'],0.)

    def test_neutral_and_extreme_controls(self):
        a = self.field(224)
        old = a.copy()
        self.assertIs(_filament_tone(a,0.,0.,0.,0.,0.,0.,{},None,0.),a)
        report = dict(color_applied=True)
        b = _filament_tone(a,1.,1.,1.,1.,1.,1.,report,None,1.)
        self.assertTrue(np.all(np.isfinite(b) & (b>=0.) & (b<=1.)))
        self.assertIn('sky_target_dn',report)
        np.testing.assert_array_equal(a,old)

    def test_no_halo_and_additive_layers(self):
        rgb = self.field(bright=False)
        info = self.analyze(rgb,'IC443')
        opts = api.profiles_for(info)[self.name]
        final, diffuse, stars, _, report = api.process_frame(rgb,info,opts,progress=lambda _:None)
        self.assertTrue(report['adaptive_emission'])
        self.assertEqual(report['bright_star_count'],0)
        np.testing.assert_array_equal(np.asarray(final),np.asarray(diffuse,dtype='i2')+np.asarray(stars))

    def test_pure_red_emission_preserves_243(self):
        rgb = self.field()
        plate = dict(status='solved', target='IC443')
        def render(app):
            info, _ = app.analyze_frame(rgb, dict(format='JPEG', bits=8), plate=plate)
            self.assertEqual(info['suggested_profile'], self.name)
            options = app.profiles_for(info)[self.name]
            self.assertFalse(options.get('mixed_emission'))
            return app.process_frame(rgb, info, options, plate=plate, progress=lambda _:None)[:3]
        for actual, expected in zip(render(api), render(stable)):
            np.testing.assert_array_equal(np.asarray(actual), np.asarray(expected))


if __name__ == '__main__':
    unittest.main()
