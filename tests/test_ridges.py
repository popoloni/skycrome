"""Known-target checks on curved filaments, a dark lane and blank sky."""

import unittest

import numpy as np

from cielo.algorithms.filters import _gauss
from cielo.algorithms.ridges import _ridge_observation, _restore_ridges
from tests.reference import Cielo_DWARF_v2_4_2 as previous


def field(sigma=1.4):
    y,x = np.mgrid[:256,:448].astype('f')
    d = y-136-32*np.cos(x/44.)
    def normal(distance, width):
        return np.exp(-.5*(distance/width)**2)
    envelope = normal(x-235,112)*normal(d,29.)
    ridge = envelope*(.15+.12*normal(d-6,1.5)+.07*normal(d+4,2)-.08*normal(d-13,1.6))
    original = .105+ridge[...,None]*np.ones(3,dtype='f')
    measured = _gauss(original,sigma)
    clean = _gauss(measured,1.1)
    grid = [(i,j,(sigma**2,0.,sigma**2),1.)
            for j in range(0,len(clean),192) for i in range(0,clean.shape[1],192)]
    mask = (np.abs(d)<=22)&(x>135)&(x<310)
    return original, _ridge_observation(measured), clean, grid, mask


class FilamentInverse(unittest.TestCase):
    def test_curves_and_dark_lane_vs_known_target(self):
        for sigma in (1.,1.4,1.9):
            original, evidence, clean, grid, mask = field(sigma)
            old = previous._inverse_rgb(clean,grid,.56,False,dict(emission=True),None)
            report = {}
            new = _restore_ridges(clean,evidence,grid,.78,.9,report,None)
            def rms(a):
                return np.sqrt(np.mean((a-original)[mask]**2))
            self.assertLess(rms(new),.87*rms(old))
            self.assertLess(rms(new),.76*rms(clean))
            self.assertGreater(report['ridge_support_fraction'],.03)
            self.assertLess(float(new.max()),float(original.max()))
            self.assertGreater(float(new.min()),float(original.min())-.001)

    def test_no_psf_or_zero_amount_identity(self):
        _, observation, clean, grid, _ = field()
        for data,psf,amount in [(None,grid,.8),(observation,None,.8),(observation,grid,0.)]:
            self.assertIs(clean,_restore_ridges(clean,data,psf,amount,.9,{},None))

    def test_noisy_flat_sky_does_not_acquire_texture(self):
        _, observation, clean, grid, _ = field()
        clean.fill(.14)
        observation[:] = .14+np.random.default_rng(42).normal(0,.01,observation.shape)
        fixed = _restore_ridges(clean,observation,grid,1.,1.,{},None)
        np.testing.assert_array_equal(clean,fixed)

    def test_protection_and_no_mutation(self):
        _, observation, clean, grid, _ = field()
        old_clean,old_observed = clean.copy(),observation.copy()
        reliability = np.ones_like(observation)
        reliability[:,:192] = 0.
        fixed = _restore_ridges(clean,observation,grid,.8,.9,{},reliability)
        np.testing.assert_array_equal(clean,old_clean)
        np.testing.assert_array_equal(observation,old_observed)
        np.testing.assert_array_equal(fixed[:,:192],clean[:,:192])
        self.assertGreater(np.max(abs(fixed[:,192:]-clean[:,192:])),.002)

    def test_strength_slider_and_constant_color(self):
        _, observation, clean, grid, _ = field()
        small,large = [_restore_ridges(clean,observation,grid,k,.9,{},None) for k in (.3,1.)]
        np.testing.assert_allclose(small-clean,.30*(large-clean),atol=2.e-6)
        np.testing.assert_array_equal(large[...,0],large[...,1])
        np.testing.assert_array_equal(large[...,1],large[...,2])

    def test_forward_response_depends_on_actual_psf(self):
        _, observation, clean, grid, _ = field()
        small = [(x,y,(.33,0.,.33),q) for x,y,c,q in grid]
        a,b = [_restore_ridges(clean,observation,g,1.,0.,{},None) for g in (grid,small)]
        self.assertGreater(np.max(abs(a-b)),.003)
        self.assertGreater(np.max(abs(a-clean)),np.max(abs(b-clean)))


if __name__ == '__main__':
    unittest.main()
