"""Controlli numerici di Cielo DWARF 1.1 sul motore pubblico.

Esecuzione su computer: python regressione_moduli.py percorso/Skycrome_v2_5_0.py
Il confronto facoltativo con la versione precedente usa --legacy percorso/v1.py.
Il programma genera il campo sintetico in memoria e usa solo NumPy e Pillow.
"""
import argparse
import importlib.util
import json
from pathlib import Path
import tempfile

import numpy as np

WEIGHTS = np.array((0.2126, 0.7152, 0.0722))
OFF = dict(star_reduction=0, denoise=0, contrast=0, sharpen=0, stretch=.5,
           gradient=False, neutralize=False, stellar_balance=False, deconvolution=False)


def load_code(filename, name):
    spec = importlib.util.spec_from_file_location(name, filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frame():
    """Diffuse envelope with resolved ridges, stars, luma and independent colour noise."""
    rng = np.random.RandomState(18371)
    y, x = np.mgrid[:222, :288]
    xx, yy = x - 143, y - 113
    envelope = np.exp(-.5 * ((xx / 38) ** 2 + (yy / 27) ** 2))
    ridge = np.cos((xx + .31 * yy) * (2 * np.pi / 9))
    sky = .153 + .001 * (x / x.max())
    field = sky + .26 * envelope + .055 * envelope * ridge
    true = np.repeat(field[..., None], 3, axis=-1)
    # Keep known measurement regions clear of synthetic stars.
    for sx, sy in [(23, 119), (31, 158), (65, 49), (96, 25), (143, 33), (203, 28),
                   (224, 55), (233, 85), (247, 114), (226, 172), (182, 193), (115, 193),
                   (77, 179), (43, 201)]:
        profile = .52 * np.exp(-((x - sx) ** 2 + (y - sy) ** 2) / (2 * 1.7 ** 2))
        true += profile[..., None] * np.array([1.03, .94, .85])
    yn = rng.normal(0, .008, size=field.shape)
    cn = rng.normal(0, .011, size=field.shape)
    # This colour vector has exactly zero input luminance.
    cv = np.array([1., -(WEIGHTS[0] - WEIGHTS[2]) / WEIGHTS[1], -1.])
    rgb = true + yn[..., None] + cn[..., None] * cv
    quiet = (x > 7) & (x < 49) & (y > 9) & (y < 74)
    signal = (np.abs(xx) <= 34) & (np.abs(yy) <= 26)
    return rgb.astype(np.float32), true, quiet, signal, (envelope * ridge)


def run(mod, im, linear, opts, sink=None, display_sink=None):
    old = im.copy()
    args = dict(progress=lambda _: None)
    if sink is not None:
        args['linear_sink'] = sink
    if display_sink is not None:
        args['display_sink'] = display_sink
    fin, base, stars, _, report = mod.process_frame(im, {'format': 'FITS' if linear else 'JPEG',
                                                         'linear': linear, 'warnings': []},
                                                    opts, **args)
    assert np.array_equal(im, old), 'Una prova ha modificato l’immagine sorgente.'
    f, b, s = (np.asarray(v).astype(np.int16) for v in (fin, base, stars))
    assert np.array_equal(b + s, f), 'Livelli a 8 bit non additivi.'
    assert np.max(f) <= 255 and np.min(f) >= 0, 'Livelli RGB fuori intervallo.'
    return f, report


def dn_noise(rgb, truth, sky):
    a = rgb.astype(float)
    resid = a - truth * 255.
    y = resid @ WEIGHTS
    c = resid[..., 0] - resid[..., 2]
    return np.std(y[sky]), np.std(c[sky])


def measure_detail(before, after, roi, shape):
    template = shape[roi]
    template -= template.mean()
    delta = ((after - before) @ WEIGHTS)[roi]
    return float(np.dot(template, delta) / template.dot(template))


def run_tests(module, legacy=None):
    rgb, truth, sky, signal, pattern = frame()
    out = {}
    before, _ = run(module, rgb, False, OFF)
    assert np.array_equal(before, np.rint(rgb * 255)), 'Il bypass JPEG non è esatto.'
    for name, params in [('luma', {'denoise_luma': .78, 'denoise_chroma': 0}),
                         ('chroma', {'denoise_chroma': .78, 'denoise_luma': 0}),
                         ('entrambi', {'denoise_luma': .78, 'denoise_chroma': .78})]:
        a, _ = run(module, rgb, False, dict(OFF, **params))
        out['rumore_' + name] = np.round(dn_noise(a, truth, sky), 4).tolist()
    baseline = np.array(dn_noise(before, truth, sky))
    out['rumore_ingresso'] = baseline.round(4).tolist()
    l, c = [np.array(out['rumore_' + k]) for k in ('luma', 'chroma')]
    assert l[0] < .72 * baseline[0] and abs(l[1] / baseline[1] - 1) < .02, out
    assert c[1] < .72 * baseline[1] and abs(c[0] / baseline[0] - 1) < .02, out
    sharp, _ = run(module, rgb, False, {**OFF, 'sharpen': 1.0})
    delta = measure_detail(before, sharp, signal, pattern)
    baseline_detail = measure_detail(np.zeros_like(before), before, signal, pattern)
    out['incremento_contrasto_dettaglio_percento'] = round(100 * delta / baseline_detail, 3)
    out['rumore_cielo_dopo_nitidezza'] = round(dn_noise(sharp, truth, sky)[0], 4)
    assert delta > .06, 'Il contrasto della trama nota non aumenta.'
    assert dn_noise(sharp, truth, sky)[0] < 1.12 * baseline[0], 'La nitidezza amplifica il cielo.'
    for linear in (False, True):
        observations = []
        sink_values = []
        for stretch in (0, .5, 1):
            buf = []
            result, _ = run(module, rgb, linear, {**OFF, 'stretch': stretch},
                            lambda v: buf.append(v.copy()))
            assert len(buf) == int(linear), 'Il master lineare deve essere emesso una sola volta e solo per dati lineari.'
            if linear:
                a = buf[0]
                assert np.isfinite(a).all() and a.min() >= 0 and a.shape == rgb.shape
                assert np.allclose(a, rgb, atol=1e-7), 'Lo stretch di visualizzazione ha modificato il master lineare.'
                sink_values.append(a)
            observations.append(result)
        if linear:
            assert np.array_equal(sink_values[0], sink_values[1]) and np.array_equal(sink_values[0], sink_values[2])
            # Probe a fixed signal at mid-low brightness from the diffuse envelope.
            probe = (truth[..., 0] > .180) & (truth[..., 0] < .200)
            mid = [float(np.median((z @ WEIGHTS)[probe])) for z in observations]
            out['livello_segnale_stretch_0_50_100'] = np.round(mid, 3).tolist()
            assert mid[0] < mid[1] < mid[2], 'I tre stretch devono separare ordinatamente i mezzitoni.'
            with tempfile.TemporaryDirectory() as t:
                path = Path(t) / 'master.fits'
                module.write_linear_fits(sink_values[1], str(path), {'linear': True, 'format': 'FITS'})
                blob = path.read_bytes()
                assert len(blob) % 2880 == 0, 'Allineamento FITS mancante.'
                assert blob.startswith(b'SIMPLE  ') and b'BITPIX' in blob[:2880]
                again, info = module.load_frame(str(path))
                assert info['format'] == 'FITS' and info['bits'] == -32 and info['linear']
                err = float(np.abs(again - rgb / np.max(rgb)).max())
                out['errore_roundtrip_fits_normalizzato'] = err
                assert err < 2e-6, 'Il master FITS ha cambiato livelli, colore o orientamento.'
        else:
            assert np.array_equal(observations[0], observations[1]) and np.array_equal(observations[0], observations[2])
    for linear in (False, True):
        buf = []
        disp, report = run(module, rgb, linear, {**OFF, 'denoise_luma': .6, 'sharpen': .47},
                           display_sink=lambda v: buf.append(v.copy()))
        assert len(buf) == 1 and np.isfinite(buf[0]).all()
        assert buf[0].min() >= 0 and buf[0].max() <= 1
        assert np.array_equal(np.rint(buf[0] * 255), disp)
        with tempfile.TemporaryDirectory() as t:
            path = Path(t) / 'finale16.png'
            module.save_png16(buf[0], str(path))
            again, info = module.load_frame(str(path))
            assert info['format'] == 'PNG' and info['bits'] == 16
            # The decoded float32 adds at most half a float32 ulp to the half-code bound.
            assert not info.get('linear', False)
            expected = np.rint(buf[0] * 65535).astype(np.uint16)
            assert np.array_equal(np.rint(again * 65535).astype(np.uint16), expected)
            assert np.max(np.abs(again - buf[0])) <= .5 / 65535 + np.finfo(np.float32).eps
        from PIL import Image
        image = Image.fromarray(disp.astype(np.uint8))
        cmp = module.comparison_image(rgb, {'format': 'FITS' if linear else 'JPEG', 'linear': linear},
                                      image, report)
        assert isinstance(cmp, Image.Image) and cmp.mode == 'RGB'
        assert cmp.width >= rgb.shape[1] and cmp.height >= rgb.shape[0]
        identity, id_report = run(module, rgb, linear, OFF)
        neutral = module.comparison_image(rgb, {'format': 'FITS' if linear else 'JPEG', 'linear': linear},
                                          Image.fromarray(identity.astype(np.uint8)), id_report)
        sample = np.asarray(neutral, dtype=np.int16)
        # The first row of thumbnails has a 44-pixel title strip and a 4-pixel gutter.
        cell = (neutral.width - 4) // 2
        margin = (cell - rgb.shape[1]) // 2
        l = sample[44:44+rgb.shape[0], margin:margin+rgb.shape[1]]
        r = sample[44:44+rgb.shape[0], cell+4+margin:cell+4+margin+rgb.shape[1]]
        assert np.array_equal(r, identity), 'Regione di verifica del confronto errata.'
        assert np.array_equal(l, r), 'Le due viste differiscono con tutte le modifiche disattivate.'
    gray = np.linspace(.03, .8, 384, dtype=np.float32)
    mono = np.broadcast_to(gray[None,:,None], (75, len(gray), 3)).copy()
    for stretch in (0, .5, 1):
        res, _ = run(module, mono, True, {**OFF, 'stretch': stretch})
        assert np.array_equal(res[...,0], res[...,1]) and np.array_equal(res[...,0],res[...,2])
        assert np.diff(res[35,:,0]).min() >= 0, 'La curva deve essere monotona.'
    for k in ('denoise_luma', 'denoise_chroma', 'sharpen', 'stretch'):
        try:
            run(module, rgb, True, {**OFF, k: float('nan')})
        except ValueError:
            continue
        raise AssertionError('Valore non finito accettato per ' + k)
    if legacy is not None:
        opts = {**OFF, 'denoise': .65, 'star_reduction': .4, 'contrast': .45, 'neutralize': True}
        for linear in (False, True):
            old, _ = run(legacy, rgb, linear, opts)
            new, _ = run(module, rgb, linear, opts)
            gap = int(np.abs(new - old).max())
            out['delta_legacy_DN_' + ('lineare' if linear else 'sviluppata')] = gap
            assert gap <= 1, 'Lo stesso flusso v1.0 cambia di più di un livello.'
    return out


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('script', type=Path)
    ap.add_argument('--legacy', type=Path)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    result = run_tests(load_code(args.script, 'cielo_test'),
                       load_code(args.legacy, 'cielo_legacy') if args.legacy else None)
    payload = json.dumps(result, ensure_ascii=False, indent=2)
    print(payload)
    if args.output:
        args.output.write_text(payload + '\n', encoding='utf-8')
