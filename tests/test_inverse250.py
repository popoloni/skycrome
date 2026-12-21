"""Numerical checks for the optional PSF, multiscale and halo controls."""
import unittest

import numpy as np

from cielo.algorithms.deconvolution import (
    _INVERSE_NEUTRAL, _adaptive_setup, _guard_inverse, _inverse_bands,
    _inverse_detail, _inverse_stars, _tune_inverse,
)
from cielo.algorithms.ridges import _restore_ridges
from tests.reference import Cielo_DWARF_v2_4_5 as previous
from tests.test_processing import _scene
from tests.test_ridges import field


class InverseControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.truth, cls.observed, cls.clean, cls.field, cls.mask = field()
        cls.luma = cls.clean[...,0]

    def tuned(self, **controls):
        return _tune_inverse(self.field, controls, {})

    def test_neutral_matches_245_before_quantization(self):
        for opts in ({}, _INVERSE_NEUTRAL, {'unrelated':67}):
            grid = self.tuned(**opts)
            self.assertIs(grid, self.field)
            for linear in (False,True):
                for dark in ((None,.0002) if linear else (None,)):
                    args = self.luma,grid,.84,linear,{},dark
                    self.assertEqual(_inverse_detail(*args).tobytes(),
                                     previous._inverse_detail(*args).tobytes())
                args = grid,.81,linear
                self.assertEqual(_inverse_stars(self.clean.copy(),*args).tobytes(),
                                 previous._inverse_stars(self.clean.copy(),*args).tobytes())
            args = self.clean,self.observed,grid,.77,.9,{},None
            self.assertEqual(_restore_ridges(*args).tobytes(),
                             previous._restore_ridges(*args).tobytes())

    def test_radius_keeps_measurement_and_orientation(self):
        rgb = _scene()
        centers = [(x,y) for y in range(17,140,21) for x in range(14,202,22)]
        # Find actual maxima in these small, non-overlapping star apertures.
        for i,(x,y) in enumerate(centers):
            win = rgb[y-4:y+5,x-4:x+5,1]
            dy,dx = np.unravel_index(win.argmax(),win.shape)
            centers[i] = x+dx-4,y+dy-4
        def setup(factor, active=True, stars=centers):
            report = dict(warnings=[])
            grid = _adaptive_setup(rgb,stars,dict(deconvolution=active,
                                   advanced=dict(psf_scale=factor)),False,report,lambda s:None)
            return grid,report
        before,a = setup(100)
        after,b = setup(130)
        self.assertIsNotNone(before)
        self.assertNotIn('deconv_settings',a)
        fwhm = a['psf_fwhm_px_p10_med_p90']
        self.assertEqual(fwhm,b['psf_fwhm_px_p10_med_p90'])
        np.testing.assert_allclose(np.asarray(fwhm)*1.3,
                                   b['psf_model_fwhm_px_p10_med_p90'],atol=.0013)
        for old,new in zip(before,after):
            np.testing.assert_allclose(new[2], old[2]*1.3**2)
            self.assertEqual(old[:2]+old[3:],new[:2]+new[3:])
        self.assertIsNone(setup(130,active=False)[0])
        self.assertIsNone(setup(130,stars=[])[0])

    def test_complementary_band_gains_in_frequency_space(self):
        fy = np.zeros((1,1))
        fx = np.array([[.018, .095, .385]])
        gains = np.array([_inverse_bands(self.tuned(**{key:100}),self.field[0][2],fy,fx)[0]-1.
                          for key in ('large_detail','medium_detail','fine_detail')])
        np.testing.assert_allclose(gains.sum(axis=0),1.,atol=1.e-12)
        self.assertTrue(np.all(gains.diagonal() > .60))
        self.assertTrue(np.all(gains>=0.))

    def test_standard_and_adaptive_recovery(self):
        def resolve(**values):
            grid = self.tuned(**values)
            return (_inverse_detail(self.luma,grid,.85,True,{}),
                    _inverse_detail(self.luma,grid,.85,False,{}),
                    _inverse_detail(1000*self.luma,grid,.85,True,{},dark=.75),
                    _restore_ridges(self.clean,self.observed,grid,.85,.85,{},None))
        off = resolve(fine_detail=-100,medium_detail=-100,large_detail=-100)
        for clean,base in zip((self.luma,self.luma,1000*self.luma,self.clean),off):
            np.testing.assert_array_equal(clean,base)
        normal = resolve()
        for key in ('fine_detail','medium_detail','large_detail'):
            for tuned,base in zip(resolve(**{key:60}),normal):
                self.assertGreater(float(np.max(abs(tuned-base))),1.e-6)
        for opt in (dict(regularization=180),dict(deconv_threshold=100),dict(ring_guard=65)):
            for base,trial,prior in zip(normal,resolve(**opt),off):
                self.assertLess(float(np.std(trial-prior)),float(np.std(base-prior)))
        # Against known pre-blur structure, moderate mid-band recovery
        # improves the estimate on this curved filament and adjacent lane.
        def rms(result):
            return float(np.mean((result-self.truth)[self.mask]**2)**.5)
        self.assertLess(rms(resolve(medium_detail=35)[-1]),.96*rms(normal[-1]))

    def test_ringing_guard_on_abrupt_edge(self):
        edge = np.full_like(self.luma,.04)
        edge[:,124:324] = .20
        edge[:,200:240] = .58
        unprotected = _inverse_detail(edge,self.field,1.,True,{})
        protected = _inverse_detail(edge,self.tuned(ring_guard=100),1.,True,{})
        self.assertLess(float(unprotected[:,155:293].min()),.18)
        self.assertGreaterEqual(float(protected[:,155:293].min()),.19999)
        self.assertLess(float(protected.max()),float(unprotected.max()))

    def test_damped_star_recovery_without_support_expansion(self):
        y,x = np.mgrid[:256,:448]
        source = .5*np.exp(-((x-191)**2+(y-193)**2)/(2*1.35**2))
        source[source<.0001] = 0.
        stars = np.repeat(source[...,None].astype('f'),3,axis=2)
        def trial(**opts):
            out = _inverse_stars(stars.copy(),self.tuned(**opts),.90,True)
            self.assertTrue(np.isfinite(out).all())
            self.assertTrue((out>=0.).all())
            self.assertTrue((out[stars==0.] ==0.).all())
            return out
        base = trial()
        self.assertLess(trial(regularization=200).max(),base.max())
        self.assertLess(trial(psf_scale=60).max(),base.max())
        guarded = trial(ring_guard=100)
        self.assertEqual(base.max(),guarded.max())
        self.assertLess(np.maximum(0.,stars-guarded).sum(),np.maximum(0.,stars-base).sum())
        np.testing.assert_array_equal(base,trial(fine_detail=80))

    def test_threshold_attenuates_weak_structure_and_preserves_strip_continuity(self):
        # A constant correction applied to weak and strong periodic features.
        x = np.arange(245,dtype='f')
        axis = np.cos(x*.92)*np.where(x<120,.002,.2).astype('f')
        signal = np.tile(.36+axis,(301,1))
        delta = np.ones_like(signal)
        _guard_inverse(signal,delta,self.tuned(deconv_threshold=85),.008)
        np.testing.assert_allclose(delta,np.broadcast_to(delta[0],delta.shape))
        self.assertLess(delta[:,:90].mean(),.035)
        self.assertGreater(delta[:,150:].mean(),.90)


if __name__ == '__main__':
    unittest.main()
