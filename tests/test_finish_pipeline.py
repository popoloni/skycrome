"""Prove integrate di rifinitura sui due percorsi di sviluppo, senza iOS."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import Skycrome_v2_5_0 as standalone
from cielo import api
from cielo.algorithms.finish import finish_layers, finish_settings
from tests.test_mixed import analyze, exposure
from tests.test_processing import _scene, _solution
from tests.reference import Cielo_DWARF_v2_4_5 as previous


_TONES = dict(black=2, white=248, gamma=1.06, contrast=12,
              rgb=[34, 67, 128, 192], red=[32, 64, 129, 192])


class FinishPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.photo = _scene()
        cls.stack = np.rint(cls.photo * 1638.) / np.float32(65535.)
        cls.png = dict(format='PNG', linear=False, bits=8)
        cls.fits = dict(format='FITS', linear=True, bits=16)
        cls.tiff = dict(format='TIFF', linear=True, bits=16, tiff_channels=3)
        cls.plate = _solution('IC2177', cls.stack.shape[1::-1])

    def render(self, rgb, info, options, plate=None, processor=api.render_arrays, progress=None):
        original = rgb.copy()
        request = deepcopy((info, options, plate))
        displays, masters = [], []
        final, diffuse, stars, sources, report = processor(
            rgb, info, options, plate=plate, progress=progress or (lambda _: None),
            display_sink=lambda a: displays.append(a.copy()),
            linear_sink=lambda a: masters.append(a.copy()))
        np.testing.assert_array_equal(original, rgb)
        self.assertEqual((info, options, plate), request)
        self.assertEqual(len(displays), 1)
        self.assertEqual(len(masters), int(info['format'] == 'FITS'))
        display = displays[0]
        self.assertTrue(np.all((display >= 0.) & (display <= 1.)))
        self.assertGreater(np.unique(np.rint(display * 65535.)).size, 512)
        layers = tuple(np.asarray(pic) for pic in (final, diffuse, stars))
        np.testing.assert_array_equal(layers[0], np.rint(display * 255.))
        np.testing.assert_array_equal(layers[0], layers[1].astype(np.int16) + layers[2])
        self.assertEqual(report['source_count'], len(sources))
        return layers, display, masters, sources, report

    def same_samples(self, first, second):
        self.assertEqual(first[3], second[3])
        for a, b in zip((*first[0], first[1], *first[2]), (*second[0], second[1], *second[2])):
            self.assertEqual(a.dtype, b.dtype)
            self.assertEqual(a.shape, b.shape)
            self.assertEqual(a.tobytes(), b.tobytes())

    def test_existing_245_recipes_keep_their_samples(self):
        # Include the 2.4.5 global curves and noise factor as well as the
        # defaults. Compare full precision before the final 8-bit rounding.
        mixed = exposure()
        for rgb, info, plate in ((mixed, analyze(mixed, 'NGC2264'), None),
                                 (self.stack, self.fits, None),
                                 (self.stack, self.tiff, self.plate)):
            profiles = api.profiles_for(info)
            name = info.get('suggested_profile', next(iter(profiles)))
            preset = profiles[name]
            self.assertEqual(preset, previous.profiles_for(info)[name])
            for overrides in ({}, dict(noise_amount=.90, finish=deepcopy(_TONES))):
                with self.subTest(format=info['format'], tone=bool(overrides)):
                    recipe = dict(preset, **overrides)
                    expected = self.render(rgb, info, recipe, plate, processor=previous.render_arrays)
                    self.same_samples(expected, self.render(rgb, info, recipe, plate))
                    self.same_samples(expected, self.render(
                        rgb, info, recipe, plate, processor=standalone.render_arrays))

    def test_identity_combination_and_display_before_rounding(self):
        for rgb, info, plate in ((self.photo, self.png, None),
                                 (self.stack, self.fits, None),
                                 (self.stack, self.tiff, self.plate)):
            with self.subTest(format=info['format']):
                # Sul TIFF il profilo generico riceve i valori di IC2177 solo dopo
                # il riconoscimento. La scala rumore deve agire sui valori finali.
                preset = next(iter(api.profiles_for(info).values()))
                def run(progress=None, **changes):
                    return self.render(rgb, info, dict(preset, **changes), plate, progress=progress)
                base = run()
                neutral = run(noise_amount=1., finish=finish_settings())
                self.same_samples(base, neutral)
                reduced = run(noise_amount=.85)
                previews = []
                def progress(message):
                    pass
                progress.before_finish = lambda a: previews.append(a.copy())
                mixed = run(noise_amount=.85, finish=deepcopy(_TONES), progress=progress)
                # L'anteprima riaperta deve partire dal segnale prima della curva.
                self.assertEqual(len(previews), 1)
                np.testing.assert_array_equal(np.clip(previews[0], 0., 1.), reduced[1])
                self.assertFalse(np.array_equal(base[0][0], reduced[0][0]))
                self.assertFalse(np.array_equal(mixed[0][0], reduced[0][0]))
                self.assertEqual(base[3], mixed[3])
                self.assertEqual(mixed[4]['finish'], finish_settings(_TONES))
                self.assertEqual(mixed[4]['noise_amount'], .85)
                for key in ('denoise_luma', 'denoise_chroma'):
                    self.assertAlmostEqual(mixed[4][key], .85 * base[4][key])
                # La curva si applica una sola volta al segnale a piena precisione.
                expected = reduced[1].copy()
                finish_layers(expected, np.zeros_like(expected), _TONES)
                np.testing.assert_array_equal(expected, mixed[1])
                if plate:
                    self.assertEqual(mixed[4]['astrometry'], plate)
                    self.assertEqual(mixed[4]['field_style'], 'emissione')
                    self.assertAlmostEqual(mixed[4]['denoise_luma'], .85 * .94)
                if info['format'] == 'FITS':
                    self.assertEqual(mixed[2][0].tobytes(), reduced[2][0].tobytes())

    def test_invalid_adjustments_rejected_before_output(self):
        for info in (self.fits, self.tiff):
            preset = next(iter(api.profiles_for(info).values()))
            for change in (dict(finish=dict(black=50, white=50)), dict(noise_amount=1.1)):
                with self.subTest(format=info['format'], change=change):
                    with self.assertRaises(ValueError):
                        api.render_arrays(self.stack, info, dict(preset, **change), plate=self.plate,
                                          progress=lambda _: None, linear_sink=self.fail,
                                          display_sink=self.fail)

    def test_mixed_emission_matches_manual_controls_and_single_file(self):
        rgb = exposure()
        info = analyze(rgb, 'NGC2264')
        preset = api.profiles_for(info)[info['suggested_profile']]
        self.assertTrue(preset['mixed_emission'])
        manual = dict(preset, finish=deepcopy(_TONES))
        for key in ('denoise_luma', 'denoise_chroma', 'sky_cleanup'):
            manual[key] *= .85
        opts = dict(preset, finish=deepcopy(_TONES), noise_amount=.85)
        result = self.render(rgb, info, opts)
        self.assertAlmostEqual(result[4]['sky_cleanup'], manual['sky_cleanup'])
        self.same_samples(result, self.render(rgb, info, manual))
        self.same_samples(result, self.render(rgb, info, opts, processor=standalone.process_frame))

    def test_replay_session_without_cumulative_scaling_and_png16(self):
        info = dict(self.tiff, field_target=self.plate['target'])
        name, preset = next(iter(api.profiles_for(info).items()))
        options = dict(preset, finish=deepcopy(_TONES), noise_amount=.85)
        outputs = dict(master=False, png16=True, compare=False, layers=True, solve=False)
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp)
            final, diffuse, stars, _, report = api.render_revision(
                self.stack, info, options, outputs, staging, lambda _: None, plate=self.plate)
            directory, _, prefix = api.publish_session(
                staging / 'jobs', staging, 'Stack', name, 'Automatico', None, info,
                options, outputs, self.plate, final, diffuse, stars, report)
            saved = json.loads((directory / 'elaborazione.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['opzioni'], options)
            self.assertEqual(saved['risultati']['finish'], finish_settings(_TONES))
            replay = self.render(self.stack, saved['input'], saved['opzioni'], self.plate)
            for before, after in zip((final, diffuse, stars), replay[0]):
                np.testing.assert_array_equal(np.asarray(before), after)
            png, meta = api.load_frame(directory / (prefix + '_sviluppo_16bit.png'))
            self.assertEqual(meta['bits'], 16)
            np.testing.assert_array_equal(np.rint(png * 65535.), np.rint(replay[1] * 65535.))
