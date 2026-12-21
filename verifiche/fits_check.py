"""Numerical checks for the linear display and 16-bit output (NumPy + Pillow).

Usage: python fits_check.py path/to/Skycrome_v2_5_0.py
Use --measure to print the same metrics for the old script without enforcing
the new display, comparison and integer-precision criteria.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import tempfile

import numpy as np


def load(path):
    spec = importlib.util.spec_from_file_location('cielo_display_check', str(path))
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    return app


def write_test_integer(path, raw, bits, extra):
    """Build a primary HDU independently of the application's FITS writer."""
    h, w = raw.shape
    cards = [('SIMPLE', 'T'), ('BITPIX', str(bits)), ('NAXIS', '2'),
             ('NAXIS1', str(w)), ('NAXIS2', str(h))] + extra
    header = ''.join((key.ljust(8) + '= ' + value.rjust(20)).ljust(80)
                     for key, value in cards)
    data = raw.astype('>i' + str(bits // 8)).tobytes()
    path.write_bytes((header + 'END').ljust(2880).encode('ascii') + data
                     + b'\0' * (-len(data) % 2880))


def run_check(c, enforce=True):
    metrics = {}
    off = dict(denoise_luma=0, denoise_chroma=0, contrast=0, sharpen=0, gradient=False,
               neutralize=False, stellar_balance=False, deconvolution=False, star_reduction=0,
               shape_correction=0, saturation=0, halpha_color=0, sky_warmth=0,
               dense_stars=False, boost_signal=0)
    info = dict(format='FITS', linear=True, warnings=[])
    with tempfile.TemporaryDirectory() as temp:
        file = Path(temp) / 'raw.fits'
        codes = np.arange(32 * 128, dtype=np.int64).reshape(32, 128)
        write_test_integer(file, codes - 2**31, 32, [('BZERO', str(2**31)),
                                                       ('ROWORDER', "'TOP-DOWN'")])
        decoded, details = c.load_frame(str(file))
        metrics['u32_unique_of_4096'] = int(np.unique(decoded[..., 0]).size)
        if enforce:
            assert np.allclose(decoded[..., 0], codes / 4095, atol=1e-7, rtol=0)
        # Uniform scene with three known sensor levels, all four Bayer parities,
        # odd/even heights and both row orders. Offsets refer to sensor coordinates.
        checked = 0
        for h in (47, 48):
            y, x = np.indices((h, 65))
            for ox, oy in [(0, 0), (0, 1), (1, 0), (1, 1)]:
                raw = np.array([30000, 20000, 20000, 10000])[2*((y+oy) % 2) + (x+ox) % 2]
                for order in ('TOP-DOWN', 'BOTTOM-UP'):
                    source = raw if order == 'TOP-DOWN' else raw[::-1]
                    write_test_integer(file, source, 16, [('ROWORDER', repr(order)), ('BAYERPAT', "'RGGB'"),
                                                         ('XBAYROFF', str(ox)), ('YBAYROFF', str(oy))])
                    decoded, _ = c.load_frame(str(file))
                    assert np.allclose(decoded, np.array([1., 2/3., 1/3.]), atol=1e-6)
                    checked += 1
        metrics['bayer_cases'] = checked

        def process(rgb, stretch=.5):
            before = rgb.copy()
            master, disp = [], []
            f, d, s, _, report = c.process_frame(rgb, info, dict(off, stretch=stretch),
                                                 progress=lambda msg: None, linear_sink=master.append,
                                                 display_sink=disp.append)
            assert np.array_equal(before, rgb)
            assert np.array_equal(np.asarray(f, np.uint16),
                                  np.asarray(d, np.uint16) + np.asarray(s, np.uint16))
            assert np.array_equal(np.rint(disp[0]*255), np.asarray(f))
            assert np.isfinite(disp[0]).all() and disp[0].min() >= 0 and disp[0].max() <= 1
            assert np.max(np.abs(master[0] - rgb)) < 3e-7
            return f, report, disp[0], master[0]

        y, x = np.indices((380, 520))
        rng = np.random.RandomState(0)
        sky = np.zeros((380, 520, 3), np.float32) + .09
        noise = sky.copy()
        noise += rng.normal(0, .001, sky.shape)
        final, report, disp, master = process(noise)
        metrics['empty_sky_median_255'] = round(float(np.median(c._luma(disp))) * 255, 2)
        if enforce:
            assert 0 < metrics['empty_sky_median_255'] < 50
        field = sky.copy()
        field += np.exp(-.5*((x-280)**2+(y-200)**2)/20**2)[...,None] * np.array([1.7,1.3,1.2])
        field += np.exp(-.5*((x-50)**2+(y-50)**2)/1.5**2)[...,None] * np.array([.13,.14,.22])
        np.minimum(field, 1, out=field)
        final, report, disp, master = process(field)
        assert np.array_equal(process(field, 0)[3], master)
        assert np.array_equal(process(field, 1)[3], master)
        assert report['halo_count'] > 0
        cmp = np.asarray(c.comparison_image(field, info, final, report), np.int16)
        h, w = field.shape[:2]
        cell = (cmp.shape[1]-4)//2
        margin = (cell-w)//2
        left = cmp[44:44+h, margin:margin+w]
        right = cmp[44:44+h, cell+4+margin:cell+4+margin+w]
        assert np.array_equal(right, np.asarray(final))
        metrics['neutral_halo_comparison_max_DN'] = int(np.max(np.abs(left-right)))
        metrics['neutral_halo_comparison_changed_channels'] = int(np.count_nonzero(left-right))
        if enforce:
            assert np.array_equal(left, right)
        # Verify true 16-bit display values and float32 linear master separately.
        png = Path(temp) / 'out.png'
        c.save_png16(disp, str(png))
        back, meta = c.load_frame(str(png))
        assert meta['bits'] == 16
        assert np.array_equal(np.rint(disp*65535), np.rint(back*65535))
        c.write_linear_fits(master, str(file), info)
        back, meta = c.load_frame(str(file))
        assert meta['bits'] == -32 and np.allclose(back, master / master.max(), atol=1e-7)
        metrics['master_max_error'] = float(np.max(np.abs(field-master)))
        # A red diffuse peak must keep increasing even as its dominant channel clips.
        red = sky.copy()
        red += np.exp(-.5*((x-280)**2+(y-200)**2)/90**2)[...,None] * np.array([.9,.45,.6])
        f, report, disp, _ = process(red)
        desired = np.clip(c._display_luminance(c._luma(red), report['display_parameters']), 0, 1)
        metrics['red_peak_max_luminance_error_255'] = round(float(np.max(np.abs(
            c._luma(disp) - desired))) * 255, 5)
        if enforce:
            assert metrics['red_peak_max_luminance_error_255'] < .005
            assert np.all(np.diff(c._luma(disp)[200, :281]) >= -2e-6)
        for dims in ((25, 27, 3), (24, 24, 3)):
            for value in (0., .2, 1.):
                flat = np.full(dims, value, np.float32)
                _, _, disp, _ = process(flat)
                assert np.max(np.abs(disp[..., 0] - disp[..., 2])) < 1e-6
    return metrics


if __name__ == '__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('script', type=Path)
    args.add_argument('--measure', action='store_true')
    ns = args.parse_args()
    print(json.dumps(run_check(load(ns.script), not ns.measure), indent=2))
