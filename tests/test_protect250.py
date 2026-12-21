"""Non-regression, signal recovery and background coverage tests."""
import unittest
import numpy as np

from cielo.algorithms.background import _cloud_sky_weight, _sky_model_tuned, _mosaic_sky_tuned
from cielo.algorithms.denoise import _developed_denoise, _denoise
from cielo.algorithms.galaxies import _continuum_denoise
from cielo.algorithms.gradient import _lin_grid
from cielo.algorithms.linear import _lin_render
from cielo.algorithms.noise_structure import _cloud_noise_masks
from cielo.arrays import _luma
from tests.reference import Cielo_DWARF_v2_4_5 as old


NEUTRAL = dict(preserve_faint=0, preserve_texture=0, noise_scale=100,
               sky_denoise=0, grid_scale=100, gradient_protect=0)


class DiffuseControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        x = np.arange(288)
        ridge = np.exp(-((x-112)/2.75)**2)
        cls.rgb = np.random.default_rng(411).normal(.13,.03,(240,288,3)).astype(np.float32)
        cls.rgb += ridge[:,None]*np.array([.045,.022,.021])
        cls.valid = np.ones(cls.rgb.shape[:2],dtype=bool)

    def smooth(self, advanced, strength=1., previous=False):
        a,b,c = _developed_denoise, _denoise, _continuum_denoise
        if previous:
            a,b,c = old._developed_denoise, old._denoise, old._continuum_denoise
        def settings():
            return dict(advanced=advanced)
        luma,chroma = .76*strength,.96*strength
        return (a(self.rgb,luma,chroma,self.valid,settings(),None,True),
                b(self.rgb,luma,chroma,self.valid,settings(),None),
                c(self.rgb,luma,chroma,settings(),None))

    def test_identity_before_quantization(self):
        for settings in ({},NEUTRAL,{'unrelated':37}):
            self.assertIsNone(_cloud_noise_masks(_luma(self.rgb),dict(advanced=settings)))
            for a,b in zip(self.smooth(settings),self.smooth({},previous=True)):
                self.assertEqual(a.tobytes(),b.tobytes())

    def test_noise_off_has_priority(self):
        controls = dict(preserve_faint=100,preserve_texture=100,noise_scale=200,sky_denoise=100)
        for out in self.smooth(controls,0.):
            self.assertIs(out,self.rgb)

    def test_filament_and_sky_are_independent(self):
        def measure(**controls):
            for plane in self.smooth(controls):
                y = _luma(plane)
                sky = y[:,170:]
                yield (y[:,111:114].mean()-sky.mean(),sky.std())
        for base,faint,texture,sky,small,large in zip(
                measure(),measure(preserve_faint=100),measure(preserve_texture=100),
                measure(sky_denoise=100),measure(noise_scale=50),measure(noise_scale=180)):
            self.assertGreater(faint[0],1.09*base[0])
            self.assertGreater(texture[0],1.005*base[0])
            self.assertLess(faint[1],1.05*base[1])
            self.assertLess(texture[1],1.05*base[1])
            self.assertLess(sky[1],.75*base[1])
            self.assertGreater(sky[0],.95*base[0])
            self.assertGreater(small[0],base[0])
            self.assertLess(large[1],base[1])

    def test_linear_render_luma_chroma_and_unchanged_star_layer(self):
        black = np.zeros_like(self.rgb)
        zeros = black[...,0]
        def render(advanced, nr=.81, nc=.94, previous=False):
            opt = dict(denoise_luma=nr,denoise_chroma=nc,star_reduction=.5,
                       stretch=.6,saturation=.75,halpha_color=.5,contrast=.3,
                       sharpen=.4,advanced=advanced)
            fn = old._lin_render if previous else _lin_render
            return fn((self.rgb-.13)*100.,(zeros,zeros),black,opt,1.,1.)[1]
        self.assertEqual(render(NEUTRAL).tobytes(),render({},previous=True).tobytes())
        active = dict(preserve_faint=100,preserve_texture=100,sky_denoise=100)
        self.assertEqual(render(active,0.,0.).tobytes(),render({},0.,0.).tobytes())
        for nr,nc in ((0.,.94),(.8,0.),(.8,.94)):
            trial = render(active,nr,nc)
            self.assertTrue(np.isfinite(trial).all())
            self.assertGreater(np.max(np.abs(trial-render({},nr,nc))),1.e-5)


class SkyControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        h,w = 400,600
        y,x = np.ogrid[:h,:w]
        cls.field = np.random.default_rng(414).normal(.15,.012,(h,w,3)).astype('f')
        cls.field += (.06*(x/w)+.03*(y/h))[...,None]
        cls.cloud = np.exp(-((x-450)/66)**2-((y-h*.40)/68)**2)
        cls.field += cls.cloud[...,None]*np.array([.032,.015,.013])

    def test_grid_identity_before_quantization(self):
        opts = dict(advanced=NEUTRAL)
        for (result,report),(old_rgb,old_report) in (
                (_sky_model_tuned(self.field,True,True,opts),old._sky_model(self.field,True,True)),
                (_mosaic_sky_tuned(self.field,True,True,.85,opts),
                 old._mosaic_sky(self.field,True,True,.85))):
            self.assertEqual(result.tobytes(),old_rgb.tobytes())
            self.assertEqual(report,old_report)
        for a,b in zip(_lin_grid(self.field,report=opts),old._lin_grid(self.field)):
            self.assertEqual(a.tobytes(),b.tobytes())

    def test_red_cloud_not_fitted_as_sky(self):
        def measure(protect):
            opts = dict(advanced=dict(gradient_protect=protect))
            rgb,info = _mosaic_sky_tuned(self.field,True,True,1.,opts)
            self.assertTrue(info['mosaic_surface'])
            red = rgb[...,0]
            outside = red[self.cloud<.01]
            self.assertLess(outside.std(),.014)
            mids,surface,weights,*_ = _lin_grid(self.field*10000.,report=opts)
            self.assertGreater((weights>.25).mean(),.30)
            return (red[self.cloud>.8].mean()-outside.mean(),
                    (mids[...,0]-surface[...,0]).max()/10000.)
        normal,guarded = measure(0),measure(100)
        for a,b in zip(normal,guarded):
            self.assertGreater(b,a+.012)
            self.assertLess(b,.042)

    def test_grid_step_changes_sampling_and_honours_disabled_gradient(self):
        grids = []
        for step in (75,150):
            opts = dict(advanced=dict(grid_scale=step,gradient_protect=55))
            flat,info = _sky_model_tuned(self.field,True,True,opts)
            self.assertTrue(info['gradient_applied'])
            self.assertLess(flat[...,0][self.cloud<.01].std(),.014)
            _,curved = _mosaic_sky_tuned(self.field,True,True,.9,opts)
            tiles = _lin_grid(self.field,report=opts)[0]
            grids.append(info['background_grid']+curved['mosaic_grid']+list(tiles.shape[:2]))
            self.assertIs(_mosaic_sky_tuned(self.field,False,False,1.,opts)[0],self.field)
        self.assertTrue(np.all(np.array(grids[0])>np.array(grids[1])))

    def test_degenerate_sky_coverage(self):
        tiles = np.ones((12,14,3))
        for coverage in (np.zeros((12,14),bool),np.arange(168).reshape(12,14)<14):
            np.testing.assert_array_equal(_cloud_sky_weight(tiles,coverage,1.),np.ones((12,14)))


if __name__ == '__main__':
    unittest.main()
