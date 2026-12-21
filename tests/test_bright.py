"""Haloes and stars are tested independently of any target and file name."""

import json
import unittest

import numpy as np

from cielo.algorithms.bright import _refine_bright_stars, _split_bright_halos, _bright_width
from cielo.algorithms.galaxies import _compose_continuum
from cielo.algorithms.stars import _compact_photographic_stars, separate_layers
from cielo.arrays import _luma


def _bloom(shape, x, y, width, tint=(1., .9, .8)):
    yy, xx = np.ogrid[:shape[0], :shape[1]]
    dist = np.hypot(xx-x, yy-y)
    # Clipping makes the core white but leaves colour in the shoulders.
    return np.float32(np.minimum(.88, 1.24*np.exp(-.5*(dist/width)**2)[..., None]*tint))


def _contract(glow, centers, strength=.80, more=(), points=None):
    core = glow.copy()
    diffuse = np.full_like(core, .102)
    sources = list(centers) + list(more)
    report = dict(halo_count=len(centers))
    patches = _split_bright_halos(core, sources, strength, report)
    if points is None:
        points = np.zeros_like(core)
    compact = _compact_photographic_stars(points, core, sources, strength, diffuse, True)
    _refine_bright_stars(compact, patches, strength, report)
    json.dumps(report, allow_nan=False)
    return _compose_continuum(diffuse, compact, strength), report, compact


class BrightHalo(unittest.TestCase):
    def test_isolated_star_and_repeated_detections_on_shoulder(self):
        shape, center = (175, 249), (110., 78.)
        halo = _bloom(shape, *center, 11)
        neighbors = [(center[0]+22*np.cos(t), center[1]+22*np.sin(t))
                     for t in np.linspace(0, 2*np.pi, 16, endpoint=False)]
        isolated, report, _ = _contract(halo, [center])
        self.assertEqual(report['bright_star_count'], 1)
        full, _, compact = _contract(halo, [center], more=neighbors)
        # Additional centroids carry no actual flux. They must not acquire
        # a copy of the large star's light or draw a ring around it.
        np.testing.assert_array_equal(isolated, full)
        self.assertTrue(np.all(compact[halo.max(axis=2) == 0] == 0))
        profile = _luma(full)[78, 110:160]
        self.assertGreater(profile[0], .96)
        self.assertLess(float(np.max(np.diff(profile))), 1.e-5)
        self.assertGreater(profile[12], .11)
        self.assertLess(profile[24], .14)
        self.assertGreater(full[78, 122, 0], full[78, 122, 2])
        self.assertTrue(np.isfinite(full).all())

    def test_point_source_in_wings_survives(self):
        shape, center, neighbor = (145, 210), (74., 83.), (99., 82.)
        halo = _bloom(shape, *center, 13)
        y, x = np.ogrid[:shape[0], :shape[1]]
        points = np.float32(.65*np.exp(-((x-99)**2+(y-82)**2)/3.2)[...,None]*[.9,1.,1.1])
        before, _, _ = _contract(halo, [center])
        after, _, _ = _contract(halo, [center], more=[neighbor], points=points)
        self.assertGreater(after[82,99,1]-before[82,99,1], .1)
        np.testing.assert_array_equal(after[83,74], before[83,74])
        self.assertGreater(after[82,99,2], after[82,99,0])

    def test_disable_and_no_halo(self):
        center = (94., 55.)
        halo = _bloom((150, 200), *center, 10)
        before = halo.copy()
        for source, strength in ((halo,0.), (None,.8), (halo*.1,.9)):
            report = dict(halo_count=1)
            patches = _split_bright_halos(source,[center],strength,report)
            self.assertEqual(patches, [])
            self.assertEqual(report['bright_star_count'],0)
        np.testing.assert_array_equal(halo, before)
        self.assertIsNone(_bright_width(_bloom((160,210), *center, 1.2), *center))

    def test_edge_mirror_and_rotation(self):
        shape, center = (77, 125), (119.25, 2.5)
        halo = _bloom(shape, *center, 10, (.65,.86,1.))
        a, report, _ = _contract(halo, [center])
        self.assertEqual(report['bright_star_count'], 1)
        b, _, _ = _contract(halo[:, ::-1], [(shape[1]-1-center[0], center[1])])
        c, _, _ = _contract(halo.transpose(1,0,2), [center[::-1]])
        np.testing.assert_allclose(a, b[:, ::-1], atol=2.e-6)
        np.testing.assert_allclose(a, c.transpose(1,0,2), atol=2.e-6)
        self.assertGreater(a[3,119,1], .95)
        self.assertGreater(a[3,108,2], a[3,108,0])

    def test_width_tracks_star_and_slider(self):
        widths = []
        for spread in (8, 15):
            halo = _bloom((142, 194), 91., 69., spread)
            sizes = []
            for strength in (.38, .7, .96):
                full, _, _ = _contract(halo, [(91., 69.)], strength)
                sizes.append(int(np.count_nonzero(_luma(full)>.55)))
            self.assertGreater(sizes[0],sizes[1])
            self.assertGreater(sizes[1],sizes[2])
            widths.append(sizes[1])
        self.assertGreater(widths[1],widths[0])

    def test_raw_separation_to_recomposition(self):
        halo = _bloom((200,301), 114., 123., 12)
        rgb = np.minimum(1., halo + .12)
        original = rgb.copy()
        diffuse, stars, sources, fit, halo, peak = separate_layers(rgb, dense=True)
        self.assertEqual(fit['halo_count'],1)
        np.testing.assert_allclose(diffuse+stars+halo,rgb,atol=2.e-6)
        report = dict(halo_count=1)
        patches = _split_bright_halos(halo, sources, .8, report)
        reduced = _compact_photographic_stars(stars,halo,sources,.8,diffuse,True)
        _refine_bright_stars(reduced,patches,.8,report)
        final = _compose_continuum(diffuse,reduced,.8)
        self.assertEqual(report['bright_star_count'],1)
        self.assertGreater(_luma(final[123,114]), .97)
        self.assertLess(np.count_nonzero(_luma(final)>.6),
                        .16*np.count_nonzero(_luma(rgb)>.6))
        np.testing.assert_array_equal(rgb, original)
