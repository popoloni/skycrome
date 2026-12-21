"""Confronto diretto con il motore 2.2.0, senza file esterni o servizi web.

Eseguire dalla radice del progetto con python -m unittest -v tests.test_processing.
Le due implementazioni ricevono copie indipendenti dello stesso campo. Il confronto
dei dati prima della quantizzazione usa i byte, senza tolleranza numerica.
"""

import base64
import copy
import unittest
import zlib

import numpy as np

from cielo import api as new
from tests.reference import Cielo_DWARF_v2_2_0 as old


def _scene():
    """Campo ripetibile con gradiente, due nubi e 54 stelle su due tessere PSF."""
    rng = np.random.RandomState(230)
    y, x = np.mgrid[:149, :209]
    rgb = (.045 + .017*x/209 + .003*y/149)[..., None] * [.92, 1., 1.16]
    rgb += .28*np.exp(-((x-99)**2/1650 + (y-78)**2/420))[..., None] * [1., .51, .44]
    rgb += .09*np.exp(-((x-70)**2/440 + (y-68)**2/270))[..., None] * [.28, .54, .97]
    rgb += rng.normal(0., .0032, rgb.shape)
    for cy in range(17, 140, 21):
        for cx in range(14, 202, 22):
            dx, dy = rng.uniform(-3., 3., 2)
            psf = np.exp(-.5*((x-cx-dx)**2/1.26 + (y-cy-dy)**2/.94))
            rgb += psf[..., None] * rng.uniform(.24, .81) * rng.uniform(.78, 1.08, 3)
    return np.clip(rgb, 0., 1.).astype(np.float32)


def _solution(target, size):
    """Metadati simulati per isolare la selezione del profilo dal risolutore."""
    w, h = size
    objects = [dict(name=target, x=w/2, y=h/2)]
    if target == 'M45':
        for name, dx, dy in [('Alcyone', 0, 0), ('Electra', 9, -5), ('Maia', -6, -8)]:
            objects.append(dict(name=name, x=w/2+dx, y=h/2+dy))
    if target == 'IC2177':
        objects.append(dict(name='NGC2335', x=w/2-13, y=h/2+7))
    return dict(status='solved', target=target, working_size=[w, h], objects=objects,
                arcsec_per_pixel=48., wcs=dict(CD1_1=-48./3600, CD2_2=48./3600,
                                             CD1_2=0., CD2_1=0.))


def _catalogue_scene(target, size=480, scale=34.):
    """Proiezione TAN indipendente delle stelle AT-HYG incluse nella 2.2.0."""
    data = zlib.decompress(base64.b64decode(old._AT_PAYLOAD))
    stars = np.frombuffer(data, dtype='<i4').reshape(-1, 3)
    ra, dec = np.deg2rad(stars[:, :2]/1e6).T
    ra0, dec0 = np.deg2rad(old._AT_TARGETS[target][:2])
    s0, c0 = np.sin(dec0), np.cos(dec0)
    s, c = np.sin(dec), np.cos(dec)
    u = c * np.cos(ra-ra0)
    z = s0*s + c0*u
    front = z > .98
    factor = 3600*180 / (np.pi*scale*z[front])
    x = (size-1)/2 + factor * (c*np.sin(ra-ra0))[front]
    y = (size-1)/2 + factor * (c0*s - s0*u)[front]
    keep = (x > 5) & (x < size-6) & (y > 5) & (y < size-6)
    field = np.zeros((size, size), dtype=np.float32)
    py, px = np.mgrid[-4:5, -4:5]
    for i, (cx, cy) in enumerate(zip(x[keep][:100], y[keep][:100])):
        ix, iy = round(cx), round(cy)
        r2 = (px+ix-cx)**2 + (py+iy-cy)**2
        field[iy-4:iy+5, ix-4:ix+5] += (.85/(1+i/10))*np.exp(-.5*r2)
    return np.repeat(field[..., None], 3, axis=2)


class ProcessingParity(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.photo = _scene()
        cls.stack = np.rint(cls.photo * 1638.) / np.float32(65535.)
        cls.png = dict(format='PNG', linear=False, bits=8, warnings=['Input di prova'])
        cls.fits = dict(format='FITS', linear=True, bits=16)
        cls.tiff = dict(format='TIFF', linear=True, bits=16, tiff_channels=3)

    def _same_bits(self, a, b, label):
        self.assertEqual(a.dtype, b.dtype, label)
        self.assertEqual(a.shape, b.shape, label)
        self.assertTrue(np.isfinite(b).all(), label)
        # Anche differenze tra +0 e -0 devono essere rilevate.
        if a.tobytes() != b.tobytes():
            count = np.count_nonzero(a != b)
            self.fail(f'{label} ha byte diversi ({count} valori diversi su {a.size})')

    def _capture(self, module, image, info, options, plate):
        pixels, metadata, controls, field = copy.deepcopy((image, info, options, plate))
        events, outputs = [], {}

        def snapshot(name):
            def record(array):
                events.append(('array', name))
                self.assertNotIn(name, outputs)
                outputs[name] = array.copy()
            return record

        result = module.process_frame(
            pixels, metadata, options=controls, plate=field,
            progress=lambda m: events.append(('progress', m)),
            linear_sink=snapshot('linear'), display_sink=snapshot('display'))
        self._same_bits(image, pixels, 'Immagine di ingresso')
        self.assertEqual((metadata, controls, field), (info, options, plate))
        final, diffuse, stars, sources, report = result
        self.assertEqual(final.mode, 'RGB')
        self.assertEqual(final.size, image.shape[1::-1])
        np.testing.assert_array_equal(np.asarray(final),
                                      np.asarray(diffuse, dtype=np.int16) + np.asarray(stars))
        self.assertEqual(report['source_count'], len(sources))
        self.assertEqual(report.pop('version'), module.VERSION)
        self.assertGreaterEqual(report.pop('elapsed_s'), 0)
        expected = ['display']
        if info.get('linear') and info['format'] == 'FITS':
            expected.insert(0, 'linear')
        self.assertEqual(list(outputs), expected)
        np.testing.assert_array_equal(np.asarray(final), np.rint(outputs['display'] * 255.))
        return (final, diffuse, stars), outputs, sources, events, report

    def _compare(self, image, info, options=None, plate=None):
        before, after = [self._capture(m, image, info, options, plate) for m in (old, new)]
        for label, a, b in zip(('Finale', 'Diffuso', 'Stelle'), before[0], after[0]):
            self.assertEqual((a.mode, a.size), (b.mode, b.size), label)
            self._same_bits(np.asarray(a), np.asarray(b), label)
        for label, data in before[1].items():
            self._same_bits(data, after[1][label], label)
        self.assertEqual(before[2], after[2])
        self._same_bits(np.asarray(before[2]), np.asarray(after[2]), 'Sorgenti')
        self.assertEqual(before[3], after[3])
        self.assertEqual(before[4], after[4])
        return after[4]

    def test_profile_order_and_parameters(self):
        for linear in (False, True):
            self.assertEqual(list(old._ios_profile_options(linear).items()),
                             list(new._ios_profile_options(linear).items()))
        cases = [self.png, self.fits, self.tiff, dict(self.tiff, linear=False)]
        cases.extend(dict(self.tiff, field_target=t) for t in (None, 'M31', 'M45', 'IC2177', 'M42'))
        for info in cases:
            with self.subTest(info=info):
                self.assertEqual(list(old._profiles_for(info).items()),
                                 list(new._profiles_for(info).items()))

    def _profiles(self, image, info, count):
        profiles = old._profiles_for(info)
        self.assertEqual(len(profiles), count)
        for name, options in profiles.items():
            with self.subTest(profile=name):
                report = self._compare(image, info, options)
                self.assertGreaterEqual(report['source_count'], 30)
                if options.get('deconvolution'):
                    self.assertGreaterEqual(report['psf_samples'], 8)
                    self.assertGreater(report['psf_tiles'], 1)
                if options.get('field_auto'):
                    self.assertEqual(report['astrometry']['status'], 'unsolved')
                    self.assertEqual(report['field_style'], 'mosaico')

    def test_six_photo_profiles(self):
        self._profiles(self.photo, self.png, 6)

    def test_five_fits_profiles(self):
        self._profiles(self.stack, self.fits, 5)

    def test_seven_tiff_profiles(self):
        self._profiles(self.stack, self.tiff, 7)

    def test_blind_solver_from_synthetic_stars(self):
        # Ai due risolutori passiamo solo i pixel. Non richiede TIFF personali.
        cases = [('M31', 'diretto', np.asarray), ('M45', 'ruotato', np.rot90),
                 ('IC2177', 'specchiato', np.fliplr)]
        for target, label, orient in cases:
            with self.subTest(target=target, orientation=label):
                image = orient(_catalogue_scene(target))
                events, expected_events = [], []
                expected = old.solve_field(image.copy(), progress=expected_events.append)
                result = new.solve_field(image.copy(), progress=events.append)
                self.assertEqual(events, expected_events)
                self.assertEqual(result, expected)
                self.assertEqual(result['status'], 'solved')
                self.assertEqual(result['target'], target)
                self.assertGreater(result['check_count'], 10)
                self.assertLess(result['check_rms_px'], .3)
                self.assertAlmostEqual(result['arcsec_per_pixel'], 34., delta=.01)
                center = old._AT_TARGETS[target][:2]
                self.assertAlmostEqual(result['ra_deg'], center[0], delta=.0003)
                self.assertAlmostEqual(result['dec_deg'], center[1], delta=.0003)

    def test_field_profiles_and_transition_control(self):
        # La prima serie usa un campo già identificato. Nella seconda il
        # motore riceve la soluzione insieme alle opzioni ancora generiche.
        for target, style in [('M31', 'galassia'), ('M45', 'riflessione'), ('IC2177', 'emissione')]:
            plate = _solution(target, self.stack.shape[1::-1])
            with self.subTest(target=target, transition='auto'):
                report = self._compare(self.stack, dict(self.tiff, field_target=target), plate=plate)
                self.assertEqual(report['field_style'], style)
                self.assertEqual(report['transition_model'], 'diffuso multiscala')
            with self.subTest(target=target, transition=0):
                opts = dict(next(iter(old._profiles_for(self.tiff).values())), sky_transition=0.)
                report = self._compare(self.stack, self.tiff, opts, plate)
                self.assertEqual(report['field_style'], style)
                self.assertNotIn('transition_model', report)

    def test_default_and_legacy_options(self):
        self._compare(self.photo, self.png)
        self._compare(self.stack, self.fits)
        self._compare(self.photo, self.png, dict(denoise=.42, star_reduction=0., gradient=False))
        opts = dict(old._profiles_for(self.png)['Galassia / equilibrato'],
                    deconvolution=False, artificial_spikes=.77, galaxy_tint=.6, star_reduction=.05)
        report = self._compare(self.photo, self.png, opts)
        self.assertGreater(report['artificial_spike_count'], 0)

    def test_mono_and_insufficient_stars(self):
        mono = np.repeat(self.stack[..., :1], 3, axis=2)
        opts = old._profiles_for(self.tiff)['Mosaico lineare / cielo urbano']
        self._compare(mono, dict(self.tiff, tiff_channels=1), opts)
        empty = np.full((79, 137, 3), .05, np.float32)
        report = self._compare(empty, self.png)
        self.assertEqual(report['psf_samples'], 0)
        self.assertEqual(report['restoration'], 'saltata per PSF incerta')

    def test_invalid_controls_and_input(self):
        for opts in (dict(star_reduction=-.1), dict(sky_transition=np.nan),
                     dict(denoise_chroma=1.5), dict(linear_mosaic=True)):
            with self.subTest(options=opts):
                for module in (old, new):
                    with self.assertRaises(ValueError) as caught:
                        module.process_frame(self.photo.copy(), self.png.copy(), opts.copy(),
                                             progress=lambda _: None)
                    if module is old:
                        expected = caught.exception.args
                    else:
                        self.assertEqual(caught.exception.args, expected)


if __name__ == '__main__':
    unittest.main()
