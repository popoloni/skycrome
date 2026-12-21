"""Bilanciamento manuale a strisce confrontato con la versione 2.4.0."""

import unittest
from unittest.mock import patch

import numpy as np

from cielo import pipeline
from tests.reference import Cielo_DWARF_v2_4_0 as reference
from tests.test_processing import _scene


class StellarBalance(unittest.TestCase):
    def _compare(self, linear, crowded, enabled=True):
        frame = _scene()
        if not crowded:
            frame.fill(.05)
        if linear:
            frame *= .025
        else:
            # Un alone e un nucleo saturo attraversano il confine fra due strisce.
            y, x = np.ogrid[:frame.shape[0], :frame.shape[1]]
            frame += 2 * np.exp(-((y-64)**2 + (x-84)**2) / 35.)[..., None]
            np.clip(frame, 0, 1, out=frame)
        info = dict(format='FITS' if linear else 'JPEG', linear=linear)
        options = dict(reference.standard_profiles(linear)['Nebulosa intensa'],
                       stellar_balance=enabled)

        def capture(module):
            events, sinks = [], []
            pixels = frame.copy()
            def listener(message):
                events.append(message)
            listener.detail = events.append
            result = module.render_arrays(
                pixels, info.copy(), options.copy(), progress=listener,
                linear_sink=lambda a: sinks.append(a.copy()),
                display_sink=lambda a: sinks.append(a.copy()))
            np.testing.assert_array_equal(pixels, frame)
            report = result[-1]
            report.pop('version')
            return result[:3] + tuple(sinks), result[3], report, events

        before, catalogue, expected_report, original_events = capture(reference)
        after, sources, report, events = capture(pipeline)
        self.assertEqual(len(after), 5 if linear else 4)
        self.assertEqual(len(after), len(before))
        for expected, actual in zip(before, after):
            self.assertEqual((expected.shape, expected.dtype), (actual.shape, actual.dtype))
            self.assertTrue(expected.tobytes() == actual.tobytes())
        self.assertEqual(sources, catalogue)
        self.assertEqual(report, expected_report)
        self.assertEqual(report['stellar_balance_applied'], enabled and crowded)
        if not linear:
            self.assertGreater(report['halo_count'], 0)
        extra = [event for event in events if event.startswith('Bilanciamento stellare · ')]
        self.assertEqual([event for event in events if event not in extra], original_events)
        if enabled:
            status = 'applicato' if crowded else 'campione insufficiente'
            self.assertEqual(extra, [
                'Bilanciamento stellare · misura dei colori…',
                'Bilanciamento stellare · {} · campioni {}'.format(
                    status, report['stellar_balance_samples'])])
        else:
            self.assertEqual(extra, [])
            self.assertNotIn('stellar_balance_samples', report)

    def test_balance_with_and_without_halo(self):
        for linear in (False, True):
            with self.subTest(linear=linear):
                self._compare(linear, crowded=True)

    def test_insufficient_sample(self):
        for linear in (False, True):
            with self.subTest(linear=linear):
                self._compare(linear, crowded=False)

    def test_manual_switch_off(self):
        self._compare(False, crowded=True, enabled=False)

    def test_mask_is_bounded_even_on_last_strip(self):
        # Record dimensions only. A mocking spy would retain every NumPy array.
        shapes = []
        smoothstep = pipeline._smoothstep

        def measure(array):
            shapes.append(array.shape)
            return smoothstep(array)

        frame = _scene()
        with patch.object(pipeline, '_smoothstep', measure):
            pipeline.render_arrays(frame, dict(linear=True, format='FITS'),
                                   dict(stellar_balance=True), progress=lambda _: None)
        self.assertEqual(shapes, [(64, 209), (64, 209), (21, 209)])
