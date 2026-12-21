"""Livelli, contrasto globale e curve monotone sui valori di visualizzazione."""

import numpy as np


_FINISH_INPUTS = (32, 64, 128, 192)
_FINISH_CHANNELS = ('red', 'green', 'blue')


def _finish_integer(value, key):
    if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
        raise ValueError('Valore intero richiesto per ' + key)
    return int(value)


def finish_settings(settings=None):
    """Return a validated, independent JSON-ready draft, including neutral values."""
    data = {} if settings is None else settings
    names = ('black', 'white', 'gamma', 'contrast', 'rgb') + _FINISH_CHANNELS
    if not isinstance(data, dict) or set(data).difference(names):
        raise ValueError('Regolazioni finali non riconosciute.')
    black = _finish_integer(data.get('black', 0), 'black')
    white = _finish_integer(data.get('white', 255), 'white')
    if not 0 <= black < white <= 255:
        raise ValueError('Il nero deve precedere il bianco nella scala da 0 a 255.')
    gamma = data.get('gamma', 1.)
    if (isinstance(gamma, bool) or not isinstance(gamma, (float, int, np.floating, np.integer))
            or not .5 <= gamma <= 2.):
        raise ValueError('Gamma deve essere tra 0,5 e 2.')
    contrast = _finish_integer(data.get('contrast', 0), 'contrast')
    if not -100 <= contrast <= 100:
        raise ValueError('Il contrasto deve essere tra −100 e +100.')
    result = dict(black=black, white=white, gamma=float(gamma), contrast=contrast)
    for key in ('rgb',) + _FINISH_CHANNELS:
        values = data.get(key, _FINISH_INPUTS)
        if not isinstance(values, (tuple, list)) or len(values) != 4:
            raise ValueError('Servono quattro punti per la curva ' + key)
        points = [_finish_integer(v, key) for v in values]
        if not 0 < points[0] < points[1] < points[2] < points[3] < 255:
            raise ValueError('I punti della curva devono essere crescenti fra 1 e 254.')
        result[key] = points
    return result


def _finish_curve(x, points):
    """Monotone cubic Hermite interpolation with fixed black and white."""
    if tuple(points) == _FINISH_INPUTS:
        return x
    knots = np.array((0,) + _FINISH_INPUTS + (255,)) / 255.
    y = np.array([0] + points + [255]) / 255.
    h = np.diff(knots)
    slope = np.diff(y) / h
    # A harmonic mean bounds the shared tangent by twice the smaller
    # neighbouring slope, even for an almost vertical adjacent segment.
    m = np.empty_like(y)
    m[0], m[-1] = slope[0], slope[-1]
    m[1:-1] = 2. / (1. / slope[:-1] + 1. / slope[1:])
    i = np.searchsorted(knots[1:-1], x)
    t = (x - knots[i]) / h[i]
    out = y[i] + (y[i+1] - y[i]) * t*t*(3.-2.*t)
    out += h[i]*t*(1.-t) * ((1.-t)*m[i] - t*m[i+1])
    return np.clip(out, 0., 1.)


def _finish_samples(x, opts):
    """Map level-normalised coordinates through gamma, contrast and RGB curves."""
    if opts['gamma'] != 1.:
        x = x ** (1. / opts['gamma'])
    if opts['contrast']:
        # A symmetric S-curve with unit slope at both endpoints. Even at
        # full strength the slope stays between 0.65 and 1.35.
        x = x + .028 * opts['contrast'] * (x*(1.-x))**2 * (2.*x - 1.)
    master = _finish_curve(x, opts['rgb'])
    table = np.empty((len(x), 3), dtype=np.float32)
    for k, key in enumerate(_FINISH_CHANNELS):
        table[:, k] = _finish_curve(master, opts[key])
    return table


def finish_lut(settings=None, size=4097):
    """Uniform RGB table in [0, 1]. Use size=256 for a display preview."""
    opts = finish_settings(settings)
    size = _finish_integer(size, 'size')
    if size < 2:
        raise ValueError('La tabella richiede almeno due campioni.')
    x = np.linspace(0., 255., size)
    x -= opts['black']
    x /= opts['white'] - opts['black']
    return _finish_samples(np.clip(x, 0., 1., out=x), opts)


def finish_layers(total, base, settings):
    """Transform RGB float layers in place, before display quantisation.

    Apply the same non-decreasing mapping to the composite and diffuse
    images. The stellar increment is their difference after quantisation.
    """
    opts = finish_settings(settings)
    if opts == finish_settings():
        return
    # Span the selected input interval with 16-bit sampling even for
    # tight level windows. For raised shadows use finer knots near black.
    x = np.linspace(0., 1., 65536)
    if opts['gamma'] > 1.:
        x *= x
    lut = _finish_samples(x, opts)
    xp = (opts['black'] + x * (opts['white'] - opts['black'])) / 255.
    for layer in ((total,) if total is base else (total, base)):
        for row in range(0, len(layer), 64):
            for k in range(3):
                band = layer[row:row+64, :, k]
                # The exact slider level may round up in float32. Force
                # equality at either boundary before the shadow lift.
                if opts['black']:
                    band[band <= opts['black'] / 255.] = 0.
                if opts['white'] < 255:
                    band[band >= opts['white'] / 255.] = 1.
                band[:] = np.interp(band, xp, lut[:, k])
