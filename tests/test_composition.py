"""Contract for standalone composition and display-layer editing in the pipeline."""

from copy import deepcopy
import unittest

import numpy as np

import Skycrome_v2_5_0 as standalone
from cielo import api
from cielo.algorithms.advanced import advanced_settings
from cielo.algorithms.composition import (
    _mix_working, _needs_composition, compose_layers, layer_settings,
)
from cielo.algorithms.finish import finish_lut, finish_settings
from tests.reference import Cielo_DWARF_v2_4_5 as previous
from tests.test_processing import _scene


class LayerComposition(unittest.TestCase):
    def setUp(self):
        random = np.random.default_rng(540)
        self.diffuse = random.random((131,33,3)).astype('f')
        self.stars = random.random((131,33,3)).astype('f')

    def check_sum(self, layers):
        total,base,points = layers
        for image in layers:
            self.assertEqual(image.dtype,np.float32)
            self.assertTrue(np.all((image>=0.) & (image<=1.)))
        np.testing.assert_array_equal(points,total-base)
        np.testing.assert_allclose(total,base+points,atol=1.e-7)

    def test_default_add_is_clipped_and_does_not_mutate_inputs(self):
        sky,stars = self.diffuse.copy(),self.stars.copy()
        expected = np.minimum(sky+stars,1.)
        clipped = sky+stars>1.
        self.assertTrue(clipped.any())
        for options in (None,dict(advanced=advanced_settings(),
                                   diffuse_finish=finish_settings(),stars_finish=finish_settings())):
            outputs = compose_layers(self.diffuse,self.stars,options=options)
            self.check_sum(outputs)
            total,base,contribution = outputs
            np.testing.assert_array_equal(total,expected)
            np.testing.assert_array_equal(base,sky)
            np.testing.assert_array_equal(contribution[clipped],1.-sky[clipped])
            for output in outputs:
                self.assertFalse(np.shares_memory(output,self.diffuse))
                self.assertFalse(np.shares_memory(output,self.stars))
            np.testing.assert_array_equal(self.diffuse,sky)
            np.testing.assert_array_equal(self.stars,stars)

    def test_screen_effective_increment_and_zero_opacity(self):
        for a,b in ((1.,1.),(.45,.82),(0.,1.),(1.,0.),(0.,0.)):
            knobs = dict(blend='screen',diffuse_opacity=round(100*a),stars_opacity=round(100*b))
            result = compose_layers(self.diffuse,self.stars,options=dict(advanced=knobs))
            self.check_sum(result)
            np.testing.assert_allclose(result[0],1.-(1.-a*self.diffuse)*(1.-b*self.stars),atol=2.e-7)
            np.testing.assert_allclose(result[1],a*self.diffuse,atol=1.e-7)
            np.testing.assert_allclose(result[2],b*self.stars*(1.-a*self.diffuse),atol=1.e-7)

    def test_light_protection_retains_weak_stars_and_separates_bright_cores(self):
        base = np.full((5,101,3),.40,dtype='f')
        stars = np.broadcast_to(np.linspace(0.,1.,101,dtype='f')[None,:,None],base.shape)
        full = compose_layers(base,stars)
        partial = compose_layers(base,stars,options={'advanced':{'protect_lights':50}})
        protected = compose_layers(base,stars,options={'advanced':{'protect_lights':100}})
        self.check_sum(protected)
        np.testing.assert_array_equal(full[0][:,:38],protected[0][:,:38])
        self.assertTrue((np.diff(protected[0],axis=1)>0.).all())
        self.assertLess(float(protected[0].max()),1.)
        np.testing.assert_allclose(partial[0],.5*(full[0]+protected[0]),atol=2.e-7)

    def test_curves_apply_to_layers_first_then_once_to_whole_display(self):
        # Gamma 0.5 squares the diffuse data. Gamma 2 takes the square root
        # of stellar increments. Opaque additions clip before the global curve.
        request = dict(diffuse_finish={'gamma':.5},stars_finish={'gamma':2.},
                       advanced={'diffuse_opacity':80,'stars_opacity':60},
                       finish={'gamma':.5})
        saved = deepcopy(request)
        result = compose_layers(self.diffuse,self.stars,options=request)
        self.check_sum(result)
        base = .8*self.diffuse**2
        total = np.minimum(base+.6*np.sqrt(self.stars),1.)
        np.testing.assert_allclose(result[0],total**2,atol=3.e-7)
        np.testing.assert_allclose(result[1],base**2,atol=2.e-7)
        self.assertEqual(request,saved)

    def test_single_file_composes_the_same_samples(self):
        opts = dict(advanced=dict(blend='screen',star_temperature=-17,star_color=68,
                                  color_gain=118,local_large=30,red_hue=-8,highlights=60),
                    diffuse_finish=dict(red=[27,60,130,195]),stars_finish=dict(gamma=.83),
                    finish=dict(black=8,contrast=13))
        outputs = compose_layers(self.diffuse,self.stars,options=opts)
        packaged = standalone.compose_layers(self.diffuse,self.stars,options=opts)
        self.check_sum(packaged)
        for expected,result in zip(outputs,packaged):
            self.assertEqual(result.tobytes(),expected.tobytes())

    def test_temperature_and_tint_are_independent_across_layers(self):
        grey = np.full_like(self.diffuse,.24)
        options = dict(advanced=dict(temperature=100,star_temperature=-100,star_tint=60))
        result = compose_layers(grey,grey,options=options)
        self.check_sum(result)
        _,base,points = result
        self.assertTrue(np.all(base[...,0]>base[...,2]))
        self.assertTrue(np.all(points[...,2]>points[...,0]))
        self.assertTrue(np.all(points[...,2]>points[...,1]))
        star_only = compose_layers(grey,grey,options={'advanced':{'star_tint':100}})
        np.testing.assert_array_equal(star_only[1],grey)
        self.assertTrue(np.all(star_only[2][...,2]>star_only[2][...,1]))

    def test_preview_uses_per_channel_lookup_on_each_layer(self):
        settings = layer_settings(dict(diffuse_finish=dict(red=[28,61,143,190]),
                                       stars_finish=dict(blue=[29,59,105,182])))
        outputs = _mix_working(self.diffuse.copy(),self.stars.copy(),(),settings,{},preview=True)
        def lut(image,key):
            table = finish_lut(settings[key],size=256)
            return table[np.rint(image*255).astype('uint8'),np.arange(3)]
        base = lut(self.diffuse,'diffuse_finish')
        stars = lut(self.stars,'stars_finish')
        np.testing.assert_array_equal(outputs[1],base)
        np.testing.assert_array_equal(outputs[0],np.minimum(1.,base+stars))

    def test_development_only_settings_do_not_touch_separated_layers(self):
        stage = dict(advanced=dict(regularization=91,grid_scale=150,sky_denoise=40))
        self.assertFalse(_needs_composition(layer_settings(stage)))
        self.assertTrue(_needs_composition(layer_settings(dict(stage,stars_finish={'black':20}))))
        self.assertTrue(_needs_composition(layer_settings({'advanced':{'star_size':96}})))
        for actual,plain in zip(compose_layers(self.diffuse,self.stars,options=stage),
                                compose_layers(self.diffuse,self.stars)):
            np.testing.assert_array_equal(actual,plain)

    def test_invalid_inputs_and_edits_rejected(self):
        malformed = [self.stars[1:],self.stars[...,1],self.stars[...,:2]]
        for x in (np.nan,np.inf,-.01,1.01):
            bad = self.stars.copy()
            bad[0,0,0] = x
            malformed.append(bad)
        for bad in malformed:
            with self.assertRaises(ValueError):
                compose_layers(self.diffuse,bad)
        for key,bad in (('advanced',{'blend':'unknown'}),('advanced',{'stars_opacity':101}),
                        ('diffuse_finish',{'rgb':[32,64,55,192]}),('stars_finish',{'gamma':0.}),
                        ('finish',{'white':10,'black':10})):
            with self.assertRaises(ValueError):
                compose_layers(self.diffuse,self.stars,options={key:bad})


class FrameComposition(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rgb = _scene()
        cls.photo = dict(format='PNG',linear=False,bits=8)
        cls.fits = dict(format='FITS',linear=True,bits=16)
        cls.tiff = dict(format='TIFF',linear=True,bits=16,tiff_channels=3)

    def render(self, info, recipe, module=api):
        frame = self.rgb / 40. if info['linear'] else self.rgb.copy()
        displays,masters,split = [],[],[]
        def progress(message):
            pass
        progress.before_layers = lambda a,b: split.append((a.copy(),b.copy()))
        whole,sky,points,sources,report = module.process_frame(
            frame,info,recipe,progress=progress,
            display_sink=lambda a: displays.append(a.copy()),
            linear_sink=lambda a: masters.append(a.copy()))
        self.assertEqual(len(displays),1)
        self.assertEqual(len(masters),int(info['format']=='FITS'))
        rgb,base,stars = map(np.asarray,(whole,sky,points))
        np.testing.assert_array_equal(rgb,base.astype('int16')+stars)
        np.testing.assert_array_equal(rgb,np.rint(displays[0]*255.))
        return (rgb,base,stars,displays[0],*masters),sources,split,report

    def test_explicit_neutral_layer_settings_equal_245_before_rounding(self):
        for info in (self.photo,self.fits,self.tiff):
            with self.subTest(format=info['format']):
                preset = (api.profiles_for(info)['Mosaico lineare / cielo urbano']
                          if info is self.tiff else next(iter(api.profiles_for(info).values())))
                preset = dict(preset,finish=dict(gamma=1.07,contrast=13))
                old,centers,_,_ = self.render(info,preset,module=previous)
                neutral = dict(preset,advanced=advanced_settings(),diffuse_finish=finish_settings(),
                               stars_finish=finish_settings())
                current,sources,split,report = self.render(info,neutral)
                self.assertEqual(centers,sources)
                self.assertFalse(split)
                self.assertNotIn('advanced',report)
                self.assertEqual(len(current),len(old))
                for now,before in zip(current,old):
                    self.assertEqual(now.tobytes(),before.tobytes())

    def test_process_frame_with_layer_edits_and_global_preserves_additive_exports(self):
        edits = dict(advanced=dict(sky_softness=20,faint_lift=10,local_medium=5,
                                   star_temperature=15,stars_opacity=73,blend='screen'),
                     stars_finish=dict(gamma=.90,contrast=5),diffuse_finish=dict(gamma=1.07),
                     finish=dict(black=2,white=250,green=[30,66,135,190]))
        for info in (self.photo,self.fits,self.tiff):
            with self.subTest(format=info['format']):
                preset = (api.profiles_for(info)['Mosaico lineare / cielo urbano']
                          if info is self.tiff else next(iter(api.profiles_for(info).values())))
                request = dict(preset,**deepcopy(edits))
                before,_,_,_ = self.render(info,preset)
                outputs,sources,split,report = self.render(info,request)
                self.assertEqual(request,dict(preset,**edits))
                self.assertEqual(len(split),1)
                self.assertEqual(report['advanced'],edits['advanced'])
                for key in ('diffuse_finish','stars_finish','finish'):
                    self.assertEqual(report[key],finish_settings(edits[key]))
                predicted = compose_layers(*split[0],sources=sources,options=edits)
                self.assertFalse(np.array_equal(before[0],outputs[0]))
                np.testing.assert_array_equal(predicted[0],outputs[3])
                np.testing.assert_array_equal(np.rint(predicted[1]*255.),outputs[1])
                # The FITS master must leave the pipeline before display edits.
                if info is self.fits:
                    self.assertEqual(outputs[4].tobytes(),before[4].tobytes())


if __name__ == '__main__':
    unittest.main()
