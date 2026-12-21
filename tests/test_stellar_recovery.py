"""Safeguards for real photographic peaks inside overlapping stellar masks."""
import unittest

import numpy as np

from cielo.algorithms.stars import _compact_photographic_stars
from cielo.algorithms.stellar_recovery import _recover_stellar_peaks


def _patch(x, y, sigma=1.5, height=.60):
    yy, xx = np.ogrid[:96, :128]
    value = height*np.exp(-((xx-x)**2+(yy-y)**2)/(2.*sigma**2))
    return np.repeat(value[...,None], 3, axis=2).astype('f')


class RetainPointSources(unittest.TestCase):
    def setUp(self):
        self.sky = np.full((96,128,3), .13, dtype=np.float32)
        self.primary = _patch(65,40)
        self.centers = [(65.,40.)]

    def test_two_measured_cores_only_one_centroid(self):
        stars = self.primary + _patch(73.2,40.3)
        raw = self.sky + stars
        old = _compact_photographic_stars(stars, None, self.centers, .81, self.sky, True)
        report = {}
        centers = _recover_stellar_peaks(raw, self.sky, stars, self.centers, .81, report)
        self.assertEqual(self.centers, [(65.,40.)])
        self.assertEqual(report['stellar_recovered'],1)
        self.assertEqual(report['stellar_recentered'],0)
        np.testing.assert_allclose(centers[1],(73.2,40.3),atol=.25)
        new = _compact_photographic_stars(stars,None,centers,.81,self.sky,True)
        self.assertLess(float(old[40,73,0]),.005)
        self.assertGreater(float(new[40,73,0]),.2)
        np.testing.assert_array_equal(raw,self.sky+stars)
        np.testing.assert_array_equal(old[40,65],new[40,65])

    def test_recenter_single_source_without_duplicating_it(self):
        stars = _patch(25.1,50.2)
        raw = self.sky + stars
        report = {}
        centers = _recover_stellar_peaks(raw,self.sky,stars,[(26.8,50.)],.81,report)
        self.assertEqual(report['stellar_recentered'],1)
        self.assertEqual(len(centers),1)
        np.testing.assert_allclose(centers[0],(25.1,50.2),atol=.22)
        self.assertEqual(_recover_stellar_peaks(raw,self.sky,stars,centers,.81,{}),centers)

    def test_close_pair_does_not_drag_an_existing_peak(self):
        stars = _patch(38,40,1.05) + _patch(41.8,40,1.05)
        report = {}
        centers = _recover_stellar_peaks(self.sky+stars,self.sky,stars,[(38.8,40.)],.81,report)
        self.assertEqual(report['stellar_recentered'],0)
        self.assertEqual(len(centers),2)
        self.assertEqual(centers[0],(38.8,40.))

    def test_three_peaks_with_bright_neighbour_beyond_a_valley(self):
        # The long axis is rising again at radius three, but both the raw
        # and the lightly smoothed samples dip on the short axis.
        stars = (_patch(52.,40.,1.02,.24) + _patch(57.4,40.,1.4,.87)
                 + _patch(47.7,40.,1.18,.16))
        known = [(57.4,40.),(47.7,40.)]
        fixed = _recover_stellar_peaks(self.sky+stars,self.sky,stars,known,.81,{})
        self.assertEqual(len(fixed),3)
        self.assertEqual(fixed[:2],known)
        np.testing.assert_allclose(fixed[2],(52.,40.),atol=.2)

    def test_ridge_hot_pixel_noise_and_broad_knot(self):
        stars = _patch(33,65,6.)
        stars[11:14,:,:] = .7
        stars[77,80,:] = .8
        stars[45:60,82:110] = np.random.default_rng(42).uniform(
            0,.055,(15,28,3)).astype('f')
        result = _recover_stellar_peaks(self.sky+stars,self.sky,stars,self.centers,.9,{})
        self.assertEqual(result,self.centers)

    def test_requires_input_and_layer_support(self):
        signal = _patch(88,31)
        for raw,stars in ((self.sky,signal),(self.sky+signal,np.zeros_like(signal))):
            centers = _recover_stellar_peaks(raw,self.sky,stars,self.centers,.8,{})
            self.assertEqual(centers,self.centers)

    def test_peak_inside_measured_halo(self):
        residual = _patch(81,41,1.8,.22)
        raw = self.sky + _patch(65,40,21.,.69) + _patch(81,41,1.8,.35)
        original = raw.copy()
        for present in (False,True):
            stars = np.zeros_like(raw)
            diffuse = self.sky+residual if present else self.sky.copy()
            report = dict(halo_count=1)
            centers = _recover_stellar_peaks(raw,diffuse,stars,self.centers,.8,report)
            self.assertEqual(report['stellar_companions'],int(present))
            self.assertEqual(len(centers),1+int(present))
            np.testing.assert_array_equal(raw,original)
            if present:
                self.assertGreater(stars[41,81,0],.25)
                self.assertLess(abs(float(diffuse[41,81,0])-.13),.04)
            else:
                self.assertFalse(stars.any())

    def test_off_does_not_change_layers(self):
        stars = self.primary + _patch(73.2,40.3)
        sky, before = self.sky.copy(), stars.copy()
        result = _recover_stellar_peaks(sky+stars,self.sky,stars,self.centers,0.,{})
        np.testing.assert_array_equal(self.sky,sky)
        np.testing.assert_array_equal(stars,before)
        self.assertEqual(result,self.centers)
