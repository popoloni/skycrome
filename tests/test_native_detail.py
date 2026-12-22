"""Original-grid reconstruction must not depend on strip boundaries."""
import unittest
import numpy as np
from cielo.algorithms.native_detail import NativeDetail


class NativeStripTests(unittest.TestCase):
    def test_unaligned_strips_match_one_pass_including_outer_edges(self):
        rng = np.random.default_rng(16)
        raw = rng.random((233, 117, 3), dtype=np.float32)*.1
        guide = rng.random((62, 31, 3), dtype=np.float32)*.1
        display = rng.integers(8000, 42000, guide.shape, dtype=np.uint16)
        stars = np.zeros(guide.shape, dtype=np.uint8)
        stars[::6,::7] = 92
        for linear in (False, True):
            engine = NativeDetail(guide, display, stars, (117,233), linear, {}, 5.)
            expected = engine.strip(raw, 0, 0, len(raw))
            groups = []
            for top in range(0,len(raw),29):
                end = min(top+29,len(raw))
                start = max(top-engine.halo,0)
                groups.append(engine.strip(raw[start:end+engine.halo], start, top, end))
            for actual, ref in zip(zip(*groups), expected):
                np.testing.assert_allclose(np.concatenate(actual), ref, rtol=0, atol=1e-4)

    def test_hidden_stellar_layer_does_not_restore_saturated_star(self):
        raw = np.full((160,160,3),.007, dtype=np.float32)
        raw[77:83,77:83] = 1.
        guide = raw.reshape(40,4,40,4,3).mean(axis=(1,3))
        base = np.full(guide.shape, 5140, np.uint16)
        stars = np.zeros_like(guide, dtype=np.uint8)
        for key in ('stars_opacity','star_light'):
            with self.subTest(knob=key):
                opts = {'advanced':{key:0}}
                engine = NativeDetail(guide,base,stars,(160,160),True,opts,5.)
                total, diffuse = engine.strip(raw, 0, 0, len(raw))
                np.testing.assert_array_equal(total, diffuse)
                np.testing.assert_allclose(total, 20./255., atol=1./255.)

    def test_native_colour_and_opacity_follow_the_recipe(self):
        raw = np.full((120,120,3),.005, dtype=np.float32)
        raw[:,40:70,0] = .045
        guide = raw.reshape(30,4,30,4,3).mean(axis=(1,3))
        base = np.full(guide.shape, 17000, np.uint16)
        stars = np.zeros_like(guide, dtype=np.uint8)
        opts = {'advanced':{'color_gain':0}}
        engine = NativeDetail(guide,base,stars,(120,120),True,opts,3.)
        _, diffuse = engine.strip(raw,0,0,len(raw))
        np.testing.assert_array_equal(diffuse[...,0],diffuse[...,1])
        np.testing.assert_array_equal(diffuse[...,0],diffuse[...,2])
        opts = {'advanced':{'diffuse_opacity':0}}
        stars.fill(66)
        engine = NativeDetail(guide,base,stars,(120,120),True,opts,3.)
        total, diffuse = engine.strip(raw,0,0,len(raw))
        self.assertTrue(total.any())
        self.assertFalse(diffuse.any())
