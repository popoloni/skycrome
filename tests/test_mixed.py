"""Coexistence of diffuse cool and red light, independent of catalogue names."""
import unittest
import numpy as np

from cielo import api
from cielo.algorithms.mixed import _mixed_tone
from cielo.algorithms.stellar_recovery import _recover_stellar_peaks
from tests.reference import Cielo_DWARF_v2_4_4 as stable
from tests.test_stellar_recovery import _patch


def exposure(cool=True):
    y,x = np.ogrid[:288,:480]
    field = np.random.default_rng(744).normal(35.,1.4,(288,480,3)).astype('f')
    emission = np.exp(-((x-193)/122.)**2-((y-124)/78.)**2)
    field += emission[...,None]*np.array([60.,17.,14.])
    if cool:
        region = np.exp(-((x-204)/37.)**2-((y-121)/24.)**2)
        field += region[...,None]*np.array([10.,115.,125.])
    for u,v in [(89,75),(157,112),(312,205),(225,179),(374,60),(350,250)]:
        field += 250.*np.exp(-((x-u)**2+(y-v)**2)/20.)[...,None]
    return np.clip(field/255.,0.,1.)


def analyze(data, target=None):
    info, _ = api.analyze_frame(data,dict(format='JPEG',bits=8,warnings=[]),
                                plate=dict(status='solved' if target else 'unsolved',target=target))
    return info


class MixedTests(unittest.TestCase):
    def test_automatic_mixed_keeps_244_even_before_quantization(self):
        def render(app):
            src = exposure()
            info, plate = app.analyze_frame(src,dict(format='JPEG',bits=8,warnings=[]),
                                            plate=dict(status='solved',target='NGC2264'))
            opts = app.profiles_for(info)[info['suggested_profile']]
            self.assertTrue(opts['mixed_emission'])
            display = []
            layers = app.render_arrays(src,info,opts,progress=lambda _:None,
                                       display_sink=lambda a:display.append(a.copy()),plate=plate)
            self.assertEqual(len(display),1)
            return opts, (*layers[:3],display[0])

        before, expected = render(stable)
        after, actual = render(api)
        self.assertEqual(before,after)
        for a,b in zip(actual,expected):
            self.assertEqual(a.shape,b.shape)
            self.assertEqual(a.dtype,b.dtype)
            self.assertEqual(a.tobytes(),b.tobytes())

    def test_decision_is_data_driven(self):
        src = exposure()
        before = src.copy()
        for data in (src,np.rot90(src),src[:,::-1]):
            for name in ('NGC2264',None):
                info = analyze(data,name)
                self.assertEqual(info['suggested_profile'],'Emissione adattiva')
                self.assertTrue(api.profiles_for(info)['Emissione adattiva']['mixed_emission'])
        np.testing.assert_array_equal(before,src)

    def test_name_or_one_blue_star_is_insufficient(self):
        data = exposure(False)
        data[125:134,208:217] = (.23,.82,1.)
        info = analyze(data,'NGC2264')
        self.assertFalse(info['analysis']['emission']['mixed_emission'])
        self.assertNotIn('mixed_emission',api.profiles_for(info)['Emissione adattiva'])

    def test_explicit_mosaic_linear_and_nonemission(self):
        src = exposure()
        info = analyze(src)
        for manual in (dict(linear=True),dict(mosaic=True)):
            self.assertNotIn('Emissione adattiva',api.profiles_for(api.select_frame_type(info,**manual)))
        self.assertNotIn('Emissione adattiva',api.profiles_for(analyze(src,'M33')))
        self.assertNotIn('mixed_emission', api.profiles_for(info)['Nebulosa intensa'])

    def test_crowded_companion_must_be_present_in_both_layers(self):
        primary = _patch(61,40,1.30,.50)
        weak = _patch(55,40,1.25,.14)
        sky = np.full_like(primary,.13)
        raw = primary+weak+sky
        before = raw.copy()
        known = [(61.,40.)]
        for measured in (0.,.53):
            stars = primary + measured*weak
            centers = _recover_stellar_peaks(raw,sky,stars,known,.80,dict(mixed_emission=True))
            self.assertEqual(len(centers),1+int(measured>0.))
            if measured:
                np.testing.assert_allclose(centers[1],(55.,40.),atol=.2)
                self.assertLessEqual(stars[40,55,0],raw[40,55,0]-sky[40,55,0]+1.e-6)
            np.testing.assert_array_equal(before,raw)
        # A nearby isolated spike lacks a resolved stellar shoulder.
        isolated = primary.copy()
        isolated[40,55] = .45
        self.assertEqual(_recover_stellar_peaks(sky+isolated,sky,isolated,known,.80,
                                               dict(mixed_emission=True)),known)

    def test_mix_controls_and_range(self):
        src = exposure()
        before = src.copy()
        self.assertIs(_mixed_tone(src,0.,0.,0.,0.,0.,0.,{},None,0.),src)
        for support in (None,np.zeros_like(src[...,0])):
            out = _mixed_tone(src,1.,1.,1.,1.,1.,1.,dict(color_applied=True),support,1.)
            self.assertTrue(np.all(np.isfinite(out) & (out>=0.) & (out<=1.)))
            self.assertEqual(out.dtype,np.float32)
            self.assertGreater(float(out[121,204,2]),float(out[121,204,0]))
            np.testing.assert_array_equal(before,src)

    def test_spikes_require_manual_choice_and_do_not_touch_diffuse(self):
        src = exposure()
        info = analyze(src)
        profiles = api.profiles_for(info)
        opts = profiles['Emissione adattiva']
        fields = api.control_fields(opts,False)
        self.assertIn('artificial_spikes',[f['key'] for f in fields])
        self.assertNotIn('artificial_spikes',[f['key'] for f in
                                              api.control_fields(profiles['Nebulosa intensa'],False)])
        self.assertEqual(opts,api.apply_controls(opts,fields,{f['key']:f['value'] for f in fields}))
        diffuse = []
        for spikes in (0.,.85):
            mode = dict(opts,artificial_spikes=spikes)
            whole,base,stars,_,report = api.process_frame(src,info,mode,progress=lambda _:None)
            self.assertTrue(report['mixed_emission'])
            self.assertEqual(report['artificial_spike_count']>0,spikes>0.)
            np.testing.assert_array_equal(np.asarray(whole),np.asarray(base,dtype='i2')+np.asarray(stars))
            diffuse.append(np.asarray(base))
        np.testing.assert_array_equal(*diffuse)

    def test_detail_follows_a_dark_lane_without_boosting_blank_sky(self):
        y,x = np.ogrid[:240,:384]
        rgb = np.random.default_rng(433).normal(.15,.003,(240,384,3)).astype('f')
        gas = np.exp(-((x-130)/75.)**4-((y-112)/88.)**4)
        lane = 1.-.6*np.exp(-((x-118)/4.)**2)
        rgb += (gas*lane)[...,None]*np.array([.22,.11,.08])
        values = []
        for sharp in (0.,.48):
            out = _mixed_tone(rgb,.44,.33,sharp,.59,.38,.43,
                              dict(color_applied=True,denoise_chroma=.99),None,.84)
            stripe = out[90:138,:,0].mean(axis=0)
            values.append((stripe[128]-stripe[118],out[:,300:,0].std()))
        self.assertGreater(values[1][0],values[0][0]*1.05)
        self.assertLessEqual(values[1][1],values[0][1]*1.01)
