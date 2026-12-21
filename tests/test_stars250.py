"""Verifiche dei controlli stellari su un campo sintetico ripetibile."""
import unittest

import numpy as np

from cielo.algorithms.linear_stars import _lin_points_tuned
from cielo.algorithms.stars import separate_tuned
from cielo.algorithms.stellar_edit import edit_stars
from cielo.arrays import _luma
from tests.reference import Cielo_DWARF_v2_4_5 as old


def _points():
    yy,xx = np.mgrid[:256,:250]
    stars = np.zeros(yy.shape,dtype='f')
    sources = [(40,55),(119,128),(220,229)]
    for (x,y),level in zip(sources,(.9,.45,.05)):
        stars += level*np.exp(-.5*((xx-x)**2+(yy-y)**2)/3.2**2)
    return stars[...,None]*np.array([.88,1.,1.05],dtype='f'),sources


def _faint_field():
    rng = np.random.RandomState(481)
    y,x = np.mgrid[:256,:250]
    luminance = np.maximum(0., rng.normal(.01,.005,y.shape))
    for cx in range(16,246,16):
        for cy in range(16,241,16):
            luminance += rng.uniform(.009,.028)*np.exp(-.5*((x-cx)**2+(y-cy)**2)/1.1**2)
    return np.repeat(luminance[...,None],3,axis=-1).astype('f')


class StellarDetection(unittest.TestCase):
    def assertExact(self, a, b):
        if isinstance(a,np.ndarray):
            self.assertEqual((a.dtype,a.shape),(b.dtype,b.shape))
            self.assertTrue(a.tobytes()==b.tobytes())
        elif isinstance(a,(tuple,list)):
            self.assertEqual(len(a),len(b))
            for x,y in zip(a,b):
                self.assertExact(x,y)
        else:
            self.assertEqual(a,b)

    def test_neutral_matches_245(self):
        image = _faint_field()
        for linear,dense,mosaic in [(False,False,False),(False,True,True),(True,False,False)]:
            args = (linear,dense,None,mosaic)
            reference = old.separate_layers(image.copy(),*args)
            self.assertExact(reference,separate_tuned(image.copy(),*args,{}))
            self.assertExact(reference,separate_tuned(image.copy(),*args,dict(star_threshold=100)))
        reference = old._lin_points(image.copy(),1.,.005)
        self.assertExact(reference,_lin_points_tuned(image.copy(),1.,.005,{}))
        self.assertExact(reference,_lin_points_tuned(image.copy(),1.,.005,dict(star_threshold=100)))

    def test_threshold_works_on_both_paths(self):
        field = _faint_field()
        count,linear_count = [],[]
        for value in (60,100,150):
            knobs = dict(star_threshold=value)
            diffuse,points,sources,_,halo,_ = separate_tuned(field.copy(),False,False,None,False,knobs)
            count.append(len(sources))
            linear_count.append(len(_lin_points_tuned(field,1.,.005,knobs)[2]))
            np.testing.assert_allclose(diffuse+points+(0 if halo is None else halo),field,atol=1.e-7)
        for low,mid,high in (count,linear_count):
            self.assertGreater(low,mid)
            self.assertGreater(mid,high)


class StellarDisplay(unittest.TestCase):
    def setUp(self):
        self.stars,self.sources = _points()

    def apply(self,**knobs):
        self.report = {}
        out = edit_stars(self.stars.copy(),self.sources,knobs,self.report)
        self.assertEqual(out.dtype,np.float32)
        self.assertTrue(np.all((out>=0.)&(out<=1.)))
        return out

    def test_unchanged_bytes_including_inactive_rays(self):
        for knobs in ({},dict(star_size=100,star_light=100,star_color=100,halo_reduction=0,
                              protect_stars=0,spike_strength=0,spike_length=160,spike_angle=18)):
            self.assertTrue(self.apply(**knobs).tobytes()==self.stars.tobytes())
            self.assertEqual(self.report,{})

    def test_gaussian_width_and_halos(self):
        reduced = self.apply(star_size=50)
        expanded = self.apply(star_size=150)
        cleaned = self.apply(halo_reduction=100)
        width = lambda im: np.sum(im[55,:,1]>.45)
        self.assertLess(width(reduced),width(self.stars))
        self.assertGreater(width(expanded),width(self.stars))
        self.assertLess(cleaned[55,48,1],.2*self.stars[55,48,1])
        for im in (reduced,expanded,cleaned):
            for x,y in self.sources:
                np.testing.assert_allclose(im[y,x],self.stars[y,x],atol=1.e-7)
            self.assertFalse(im[self.stars==0.].any())

    def test_faint_companion_protection_and_global_mute(self):
        # A resolved faint neighbour two pixels from a dominant source.
        self.stars[54:57,41:44] = .01
        self.stars[55,42] = .05
        knobs = dict(star_size=50,star_light=60,halo_reduction=100)
        a = self.apply(**knobs)
        b = self.apply(protect_stars=80,**knobs)
        self.assertAlmostEqual(a[55,42,1],.03,places=6)
        self.assertGreater(b[55,42,1],a[55,42,1])
        self.assertGreater(b[229,220,1],a[229,220,1])
        self.assertAlmostEqual(b[55,40,1],a[55,40,1],places=6)
        self.assertFalse(b[self.stars==0.].any())
        self.assertFalse(self.apply(star_light=0,protect_stars=100,spike_strength=100).any())

    def test_color_preserves_luminance(self):
        gray = self.apply(star_color=0)
        np.testing.assert_array_equal(gray[...,0],gray[...,2])
        boosted = self.apply(star_color=200)
        np.testing.assert_allclose(_luma(boosted),_luma(self.stars),atol=2.e-7)
        self.assertGreater(np.ptp(boosted[128,119]),np.ptp(self.stars[128,119]))
        self.assertGreater(self.apply(star_light=200)[229,220,1],self.stars[229,220,1])

    def test_strip_boundary_is_invisible(self):
        # The second source sits exactly at the strip boundary.
        knobs = dict(star_size=150,halo_reduction=75,protect_stars=80)
        full = self.apply(**knobs)
        part = edit_stars(self.stars[80:175].copy(),[],knobs,{})
        np.testing.assert_allclose(full[100:155],part[20:75],atol=2.e-7)

    def test_spike_direction_length_strength_and_selection(self):
        axis = self.apply(spike_strength=90)
        self.assertEqual(self.report['advanced_spike_count'],1)
        self.assertGreater(axis[55,50,1],axis[62,47,1])
        diagonal = self.apply(spike_strength=90,spike_angle=45)
        self.assertGreater(diagonal[62,47,1],diagonal[55,50,1])
        longer = self.apply(spike_strength=90,spike_length=200,spike_threshold=40)
        self.assertEqual(self.report['advanced_spike_count'],2)
        self.assertGreater(longer[55,62,1],axis[55,62,1])
        self.assertGreater(axis[55,50,1],self.apply(spike_strength=25)[55,50,1])

    def test_spikes_require_measured_centres_and_accept_saturated_peaks(self):
        self.sources = []
        np.testing.assert_array_equal(self.apply(spike_strength=100),self.stars)
        self.assertEqual(self.report['advanced_spike_count'],0)
        self.sources = [(40.,55.),(40.2,54.8),(-12,10),(250.,256.)]
        self.stars[53:58,38:43] = 1.
        self.apply(spike_strength=100,spike_angle=89,spike_threshold=100)
        self.assertEqual(self.report['advanced_spike_count'],1)


if __name__ == '__main__':
    unittest.main()
