"""Restoration of measured wing colours in developed mixed fields."""
import unittest

import numpy as np

from cielo.algorithms.galaxies import _compose_continuum
from cielo.algorithms.stellar_color import _mixed_star_color, _mixed_star_levels
from cielo.arrays import _luma


class MixedStellarColor(unittest.TestCase):
    def setUp(self):
        yy, xx = np.ogrid[:96, :128]
        self.r2 = (xx-60)**2+(yy-42)**2
        self.sky = np.full((96,128,3), [.25,.11,.08], dtype=np.float32)
        self.layer = np.zeros_like(self.sky)
        self.layer[:] = (1.42*np.exp(-self.r2/4.))[...,None]
        self.layer[self.r2>24] = 0.
        self.raw = self.sky + np.exp(-self.r2/14.).astype('f')[...,None]*np.array(
            [.52,.82,.97], dtype='f')
        self.raw[self.r2<=3] = 1.
        self.xy = [(60.,42.)]

    def test_clipped_core_uses_measured_cool_and_warm_shoulders(self):
        for raw, lo, hi in ((self.raw,0,2),(self.raw[...,::-1],2,0)):
            stars = self.layer.copy()
            original = raw.copy()
            sky = self.sky.copy()
            report = {}
            _mixed_star_color(raw,sky,stars,self.xy,report,.8,.67)
            self.assertEqual(report['stellar_color_count'],1)
            self.assertGreater(stars[42,60,hi],stars[42,60,lo]+.3)
            neutral = self.layer.copy()
            _mixed_star_levels(neutral,.8,.67)
            self.assertAlmostEqual(float(_luma(stars[42,60])),float(neutral[42,60,0]),places=5)
            self.assertTrue(np.all(stars>=0.))
            np.testing.assert_array_equal(raw,original)
            np.testing.assert_array_equal(sky,self.sky)
            np.testing.assert_array_equal(stars[self.r2>24],0.)
            full = _compose_continuum(sky,stars,.8)
            self.assertGreater(full[42,60,hi],full[42,60,lo]+.04)

    def test_neutral_star_in_coloured_sky(self):
        stars = self.layer.copy()
        raw = self.sky + (.7*np.exp(-self.r2/14.)).astype('f')[...,None]
        _mixed_star_color(raw,self.sky,stars,self.xy,{},.8,.65)
        np.testing.assert_allclose(stars[...,0],stars[...,2],atol=2.e-6)

    def test_declines_no_colour_measurement(self):
        for raw, level, sat, scale, sources in (
                (self.sky,.8,.65,1.,self.xy),(self.raw,0.,.65,1.,self.xy),
                (self.raw,.8,0.,1.,self.xy),(self.raw,.8,.65,.3,self.xy),
                (self.raw,.8,.65,1.,[]),(self.raw,.8,.65,1.,[(-2.,43.)])):
            report = {}
            stars = self.layer*scale
            _mixed_star_color(raw,self.sky,stars,sources,report,level,sat)
            self.assertEqual(report['stellar_color_count'],0)
            baseline = self.layer*scale
            if sources and sat:
                _mixed_star_levels(baseline,level,sat)
            np.testing.assert_array_equal(stars,baseline)

    def test_declared_faint_companion_within_broad_halo(self):
        stars = self.layer.copy()
        stars[42,64] = [.025,.03,.037]
        before = stars[42,64].copy()
        report = dict(bright_star_stats=[dict(x=60.,y=42.,radius_px=5.)])
        _mixed_star_color(self.raw,self.sky,stars,self.xy+[(64.,42.)],report,.85,.58)
        self.assertEqual(report['stellar_color_count'],1)
        np.testing.assert_array_equal(stars[42,64],before)

    def test_no_spill_across_sensor_edge(self):
        patch = self.layer[42:,60:].copy()
        _mixed_star_color(self.raw[42:,60:],self.sky[42:,60:],patch,[(0.,0.)],{},.81,.68)
        self.assertTrue(np.isfinite(patch).all())
        np.testing.assert_array_equal(patch[-1],0.)
        np.testing.assert_array_equal(patch[:,-1],0.)

    def test_tone_monotonic_and_keeps_faintest_peaks(self):
        levels = np.linspace(0.,2.8,28000,dtype='f').reshape(140,200)
        stars = np.repeat(levels[...,None],3,axis=2)
        original = stars.copy()
        _mixed_star_levels(stars,0.,.78)
        np.testing.assert_array_equal(stars,original)
        _mixed_star_levels(stars,1.,.78)
        self.assertTrue(np.all(np.diff(stars[...,0].ravel())>0.))
        np.testing.assert_array_equal(original[levels<=.042],stars[levels<=.042])
        self.assertLess(float(stars[25,0,0]),float(levels[25,0])*.65)
