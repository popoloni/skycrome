"""Measure stellar profiles on the native grid, independently of TIFF I/O."""
import unittest

import numpy as np

from cielo.algorithms.native_detail import NativeDetail


Y, X = np.mgrid[:96, :96]


def develop(*sources, noisy=True):
    """Sources are (x, y, linear ADU above sky, display peak above sky)."""
    signal = np.full(X.shape, 65.)
    if noisy:
        signal += np.random.default_rng(16).normal(0, 2.2, X.shape)
    guide_stars = np.zeros((24, 24))
    # Pixel centres of the 4x4 averages in detector coordinates.
    gx, gy = X[::4, ::4] + 1.5, Y[::4, ::4] + 1.5
    for x, y, adu, light in sources:
        signal += adu * np.exp(-((X-x)**2 + (Y-y)**2) / (2 * 1.25**2))
        guide_stars += light * np.exp(-((gx-x)**2 + (gy-y)**2) / (2 * 2.35**2))
    raw = np.repeat(signal.astype('f')[..., None], 3, axis=2) / 65535.
    guide = raw.reshape(24, 4, 24, 4, 3).mean(axis=(1, 3))
    stars = np.repeat(np.rint(guide_stars).astype('uint8')[..., None], 3, axis=2)
    engine = NativeDetail(guide, stars + 18, stars, (96, 96), True, {}, 2.2)
    total, _ = engine.strip(raw, 0, 0, len(raw))
    return total[..., 0] * 255. - 18.  # Display levels above the flat sky.


class NativeHaloTests(unittest.TestCase):
    def test_small_star_has_a_compact_profile_at_both_pixel_phases(self):
        for x, y in ((45.3, 45.7), (47.45, 47.6)):
            with self.subTest(x=x):
                image = develop((x, y, 65, 125))
                r = np.hypot(X-x, Y-y)
                self.assertGreater(image[r < 2].mean(), 85)
                self.assertLess(image.max(), 230)
                self.assertLess(np.abs(image[(r >= 5) & (r < 10)]).mean(), 4.5)

    def test_real_companion_inside_the_wing_is_retained(self):
        image = develop((45.3, 45.7, 430, 180), (53.3, 45.7, 65, 120))
        # The secondary lies 8 detector pixels from the primary. Its core
        # must still rise above the saddle separating the two peaks.
        primary = image[np.hypot(X-45.3, Y-45.7) < 1].max()
        companion = image[np.hypot(X-53.3, Y-45.7) < 1].max()
        self.assertGreater(primary, 175)
        self.assertGreater(companion, 100)
        self.assertGreater(companion - image[46, 50], 70)

    def test_bright_star_returns_to_flat_sky_without_a_dark_moat(self):
        image = develop((45.3, 45.7, 1600, 200), noisy=False)
        r = np.hypot(X-45.3, Y-45.7)
        wing = image[(r >= 5) & (r < 10)]
        self.assertGreater(image[r < 2].mean(), 140)
        self.assertGreater(wing.min(), -1.)
        self.assertLess(np.abs(wing).mean(), 1.8)


class EmbeddedStarTests(unittest.TestCase):
    def setUp(self):
        y, self.x = np.mgrid[-24:25, -24:25]
        self.r = np.hypot(self.x, y)
        self.ring = .14 * np.exp(-.5*((self.r-3.4)/.75)**2)
        point = np.rint(100*np.exp(-.5*(self.r/1.12)**2)).astype('uint8')
        self.stars = np.repeat(point[...,None], 3, axis=2)

    def simulate(self, background, dtype=np.uint16, options=None):
        factor = np.iinfo(dtype).max
        display = np.rint((background[...,None]+self.stars/255.)*factor).astype(dtype)
        before = display.copy()
        stars = self.stars.copy()
        guide = stars.astype('f')/65535.
        engine = NativeDetail(guide,display,stars,(196,196),True,options or {},2.)
        np.testing.assert_array_equal(display,before)
        np.testing.assert_array_equal(stars,self.stars)
        np.testing.assert_array_equal(engine.display[self.r>=6],before[self.r>=6])
        return (engine.display.astype('f')-before)/factor

    def test_closed_ring_in_diffuse_layer_is_softened_in_both_depths(self):
        for dtype in (np.uint8, np.uint16):
            with self.subTest(depth=dtype):
                delta = self.simulate(.38+self.ring, dtype)
                self.assertGreater(delta[24,24,0],.025)
                self.assertLess(delta[(self.r>=3)&(self.r<=4)].mean(),-.04)

    def test_smooth_nebulosity_and_one_sided_structure_are_preserved(self):
        for field in (.38+.1*np.exp(-self.r**2/50.),
                      .38+self.ring*(self.x>0), .38+.002*self.x):
            self.assertFalse(self.simulate(field).any())

    def test_disabled_layers_do_not_trigger_ring_correction(self):
        for key in ('diffuse_opacity', 'star_light', 'stars_opacity'):
            self.assertFalse(self.simulate(.38+self.ring, options={'advanced':{key:0}}).any())

    def test_strong_native_wings_have_no_artificial_bright_disk(self):
        r = np.hypot(X-45.5,Y-45.5)
        signal = 275 + 37500*np.exp(-.5*(r/1.26)**2) + 580*np.exp(-.5*(r/4.55)**2)
        point = 130*np.exp(-.5*(np.hypot(X[::4,::4]-44,Y[::4,::4]-44)/3.7)**2)
        stars = np.repeat(point.round().astype('uint8')[...,None],3,axis=2)
        raw = np.repeat(signal.astype('f')[...,None],3,axis=2)/65535.
        guide = raw.reshape(24,4,24,4,3).mean(axis=(1,3))
        engine = NativeDetail(guide, stars+105, stars, (96,96), True, {}, 1.9)
        total, _ = engine.strip(raw,0,0,len(raw))
        excess = total[...,0]*255.-105.
        self.assertGreater(excess[r<2].mean(),130)
        self.assertLess(excess[(r>=5)&(r<8)].mean(),10.)
        self.assertGreater(excess[(r>=5)&(r<8)].mean(),2.)
