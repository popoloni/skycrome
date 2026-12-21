"""Numerical controls for the diffuse layer and the shared colour tools."""

import unittest

import numpy as np

from cielo.algorithms.diffuse_edit import _diffuse_floor, color_tune, edit_diffuse
from cielo.arrays import _luma


class DiffuseEdits(unittest.TestCase):
    def setUp(self):
        self.swatches = np.array([[
            [.4,.2,.2], [.4,.4,.2], [.2,.4,.2], [.2,.4,.4],
            [.2,.2,.4], [.4,.2,.4], [.3,.3,.3], [0.,0.,0.],
        ]],dtype=np.float32)
        self.sky = np.full((96,360,3),.08,dtype=np.float32)

    def test_exact_bypass_and_in_place_ownership(self):
        patch = np.random.default_rng(42).random((133,123,3)).astype('f')
        for options in ({}, dict(color_gain=100, local_small=0, sky_target=0,
                                  red_hue=0, highlights=0, unrelated=20)):
            report = {}
            working = patch.copy()
            self.assertIs(edit_diffuse(working,options,report), working)
            self.assertEqual(working.tobytes(),patch.tobytes())
            self.assertEqual(report,{})
        self.assertIs(edit_diffuse(patch,{'temperature':20},{}),patch)
        patch.setflags(write=False)
        out = edit_diffuse(patch,{'temperature':20},None)
        self.assertFalse(np.shares_memory(out,patch))

    def test_absolute_sky_uses_nonempty_samples_and_skips_bright_frame(self):
        self.sky[:,:210] = 0.
        self.sky[:,320:] = .80
        for request in (1,18,70):
            report = {}
            out = edit_diffuse(self.sky.copy(),dict(sky_target=request),report)
            self.assertTrue(report['diffuse_adjustments']['sky_target_applied'])
            np.testing.assert_array_equal(out[:,:210],0.)
            np.testing.assert_allclose(out[:,250:280],request/255.,atol=1.e-6)
            np.testing.assert_allclose(out[:,320:],.8,atol=1.e-6)
        bright = np.full_like(self.sky,.7)
        report = {}
        np.testing.assert_array_equal(edit_diffuse(bright.copy(),{'sky_target':7},report),bright)
        self.assertFalse(report['diffuse_adjustments']['sky_target_applied'])

    def test_sky_curve_monotone_with_fixed_black_and_whites(self):
        x = np.linspace(0.,1.,10001,dtype='f')
        for sky in (.00011,.06,.24,.4199):
            for target in (1/255.,.05,70/255.):
                out = _diffuse_floor(x,sky,target)
                self.assertEqual(float(out[0]),0.)
                self.assertTrue((np.diff(out)>=0.).all())
                np.testing.assert_array_equal(out[x>=.72],x[x>=.72])

    def test_softness_limits_faint_step_without_spreading_core(self):
        self.sky[:,225:] += .08
        y = edit_diffuse(self.sky.copy(),{'sky_softness':100},{})[45,:,0]
        self.assertLess(float(np.max(np.diff(y))),.06)
        self.assertGreater(float(np.min(np.diff(y))),-1.e-5)
        np.testing.assert_allclose(y[[100,300]],(.08,.16),atol=1.e-6)
        self.sky[:,225:] = .7
        out = edit_diffuse(self.sky.copy(),{'sky_softness':100},{})
        np.testing.assert_allclose(out,self.sky,atol=1.e-6)

    def test_weak_signal_lift_excludes_sky_and_bright_core(self):
        self.sky[:,210:270] = .14
        self.sky[:,270:] = .9
        out = edit_diffuse(self.sky.copy(),{'faint_lift':100},{})
        self.assertGreater(float(out[45,240,0]),.155)
        np.testing.assert_allclose(out[:,:180],.08,atol=1.e-6)
        np.testing.assert_allclose(out[:,300:],.9,atol=1.e-6)

    def test_independent_scales_raise_and_lower_local_contrast(self):
        for size,wavelength in (('small',8),('medium',28),('large',72)):
            rgb = self.sky.copy()
            rgb[:,180:] += (.13+.015*np.sin(2*np.pi*np.arange(180)/wavelength))[:,None]
            def contrast(v):
                out = edit_diffuse(rgb.copy(),{'local_'+size:v},{})
                np.testing.assert_allclose(out[:,:80],.08,atol=1.e-6)
                return float(np.std(out[45,210:340,0]))
            base = contrast(0)
            self.assertGreater(contrast(100),1.2*base)
            self.assertLess(contrast(-100),.8*base)

    def test_highlight_rolloff_preserves_colour_ratios_and_order(self):
        peaks = np.linspace(0.,1.,501,dtype='f')
        rgb = peaks[None,:,None]*np.array([1.,.32,.22],dtype='f')
        out = edit_diffuse(rgb.copy(),{'highlights':100},{})
        np.testing.assert_array_equal(out[:,peaks<=.48],rgb[:,peaks<=.48])
        self.assertTrue((np.diff(out[0,:,0])>0.).all())
        self.assertLess(float(out[0,-1,0]),.90)
        np.testing.assert_allclose(out[0,1:,1]/out[0,1:,0],.32,atol=1.e-6)
        np.testing.assert_allclose(out[0,1:,2]/out[0,1:,0],.22,atol=1.e-6)

    def test_each_sector_is_selective_and_keeps_luminance(self):
        for i,k in enumerate(('red','yellow','green','cyan','blue','magenta')):
            out = color_tune(self.swatches.copy(),{'sat_'+k:-100})
            self.assertLess(np.ptp(out[0,i]),1.e-6)
            np.testing.assert_allclose(_luma(out),_luma(self.swatches),atol=1.e-6)
            others = np.arange(out.shape[1]) != i
            np.testing.assert_allclose(out[:,others],self.swatches[:,others],atol=1.e-6)
        neutral = color_tune(self.swatches.copy(),dict(color_gain=0))
        np.testing.assert_array_equal(np.ptp(neutral,axis=-1),0.)

    def test_hue_rotation_green_suppression_and_vibrance(self):
        red = color_tune(self.swatches.copy(),dict(red_hue=30))
        cyan = color_tune(self.swatches.copy(),dict(cyan_hue=30))
        self.assertGreater(red[0,0,1],red[0,0,2])
        self.assertGreater(cyan[0,3,2],cyan[0,3,1])
        np.testing.assert_allclose(red[0,3],self.swatches[0,3],atol=1.e-6)
        np.testing.assert_allclose(cyan[0,0],self.swatches[0,0],atol=1.e-6)
        clean = color_tune(self.swatches.copy(),dict(suppress_green=100))
        self.assertLess(np.ptp(clean[0,2]),1.e-6)
        np.testing.assert_allclose(clean[0,3],self.swatches[0,3],atol=1.e-6)
        bright = color_tune(self.swatches.copy(),dict(vibrance=100))
        self.assertGreater(np.ptp(bright[0,0]),np.ptp(self.swatches[0,0]))
        for output in (red,cyan,clean,bright):
            np.testing.assert_array_equal(output[:,-2:],self.swatches[:,-2:])

    def test_extreme_colours_bounded_across_strips(self):
        temp = color_tune(self.swatches.copy(),dict(temperature=100))[0,6]
        tint = color_tune(self.swatches.copy(),dict(tint=100))[0,6]
        self.assertGreater(temp[0],temp[2])
        self.assertGreater(min(tint[0],tint[2]),tint[1])
        rgb = np.random.default_rng(230).random((137,250,3)).astype('f')
        rgb[64] = rgb[63]
        rgb[0] = 0.
        rgb[-1] = 1.
        settings = dict(temperature=-100,tint=100,suppress_green=90,vibrance=100,
                        sat_red=100,sat_green=100,color_gain=200,red_hue=-30,cyan_hue=30)
        with np.errstate(divide='raise',invalid='raise',over='raise'):
            out = color_tune(rgb.copy(),settings)
        self.assertEqual(out.dtype,np.float32)
        self.assertTrue((out>=0.).all() and (out<=1.).all())
        np.testing.assert_array_equal(out[64],out[63])
        np.testing.assert_allclose(_luma(out),_luma(rgb),atol=1.e-6)
        settings.update(sky_target=70, sky_softness=100, faint_lift=100,
                        local_small=100, local_medium=100, local_large=100, highlights=100)
        blank = np.zeros_like(rgb)
        np.testing.assert_array_equal(edit_diffuse(blank.copy(),settings,{}),blank)


if __name__ == '__main__':
    unittest.main()
