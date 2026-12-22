"""Numerical routines for combining two developments of one registered field."""

import numpy as np

from cielo.algorithms.background import _sky_surface
from cielo.algorithms.filters import _broad, _gauss, _smoothstep
from cielo.algorithms.gradient import _lin_map


def _tiles(rgb):
    """16-pixel cells keep sky and noise estimates on the same sampling grid."""
    h, w, channels = rgb.shape
    if channels != 3 or min(h, w) < 16 or h % 16 or w % 16:
        raise ValueError('Expected RGB dimensions divisible by 16')
    return rgb.reshape(h // 16, 16, w // 16, 16, 3)


def precond(rgb, edge, core, reg=.85):
    """Subtract a robust sky estimate before the auxiliary stretch. Input is linear [0, 1]."""
    if not core < edge or not reg > 0:
        raise ValueError('Invalid sky correction bounds')
    h, w = rgb.shape[:2]
    cells = _tiles(rgb)
    rows, cols = cells.shape[0], cells.shape[2]
    # Fit the middle-to-low samples in 16-bit units. Iteratively give small
    # weights to cells brighter than the local surface (stars and nebulosity).
    samples = cells.transpose(0, 2, 1, 3, 4).reshape(rows, cols, 256, 3)
    samples = np.sort(samples, axis=2)
    level = samples[:, :, 40:175, :].mean(2, dtype=float) * 65535.
    noise = np.median(samples[:, :, 202, :] - samples[:, :, 42, :], axis=(0, 1)) * 65535 * .5
    del samples
    weights = np.ones((rows, cols), dtype=float)
    surface = level
    for _ in range(3):
        surface = _sky_surface(level, weights, surface, reg)
        peak = np.max((level - surface) / np.maximum(noise, .001), axis=-1)
        weights = 1 / (1 + (np.maximum(peak, 0) / 1.4) ** 4)

    mid_y, mid_x = rows // 2, cols // 2
    center = level[max(0, mid_y - 8):mid_y + 8, max(0, mid_x - 12):mid_x + 12]
    anchor = np.median(center, axis=(0, 1))
    y, x = np.ogrid[-1:1:complex(h), -1:1:complex(w)]
    fade = _smoothstep((np.hypot(x, y * h / w) - core) / (edge - core)).astype(np.float32)
    result = rgb.copy()
    for k in range(3):
        result[..., k] -= _lin_map((surface[..., k] - anchor[k]) / 65535, (w, h)) * fade
    return np.clip(result, 0, 1, out=result)


def _noise_grid(rgb):
    """Estimate noise from adjacent samples and cap isolated bright-source outliers."""
    noise = np.median(np.abs(np.diff(_tiles(rgb), axis=3)), axis=(1, 3, 4))
    context = np.lib.stride_tricks.sliding_window_view(np.pad(noise, 1, mode='edge'), (3, 3))
    return noise, np.median(context, axis=(-1, -2))


def _noise_and_support(rgb):
    """Measure relative noise and compact stellar support in the observed frame."""
    h, w = rgb.shape[:2]
    noise, neighbors = _noise_grid(rgb)
    normal = max(np.median(noise), 1.e-9)
    noise = np.minimum(noise, 1.15 * neighbors)
    local = np.maximum(_lin_map(noise, (w, h)), normal * .62)
    light = rgb.mean(-1)
    support = (_gauss(light, 1.05) - _gauss(light, 3.8)) / local
    return local / normal, support


def _wings(ref, sky, stars, rgb, radius, border, amount):
    """Taper faint wings at two scales and protect observed peaks in noisy margins."""
    noise, support = _noise_and_support(rgb)
    edge = np.maximum(_smoothstep((border - .68) / .19), _smoothstep((radius - .57) / .25))
    noisy = _smoothstep((noise - 1.42) / .92)
    guard = np.maximum(_smoothstep((border - .90) / .10), noisy)
    trust = _smoothstep((support - 1.32) / 1.50)
    stellar = 1. - edge * noisy * (1. - trust)
    del noise, support, noisy, trust

    # Limit chromatic excursions in the outer field while retaining local variation.
    anchor = np.median(sky[::8, ::8], axis=(0, 1))
    clipped = np.clip(sky.mean(-1), 17, 25)
    residual = 4. * np.tanh((_broad(clipped, 3.7) - np.mean(anchor)) / 4.)
    del clipped

    light = ref.mean(-1)
    near = _broad(light, 8)
    band = _broad(np.clip(light, 18, 76), 29)
    region = (1. - edge) * _smoothstep((band - 20.2) / 5.7)
    weight = region * (1. - _smoothstep((near - 41) / 40)) * amount
    del light, near, band, region
    diffuse = np.empty_like(ref)
    for k in range(3):
        channel = ref[..., k]
        filtered = .45 * _broad(channel, 9) + .55 * _broad(np.minimum(channel, 114), 27)
        soft = channel + weight * np.clip(filtered - channel, -29, 36)
        outer = sky[..., k] * (1. - guard) + guard * (anchor[k] + residual)
        diffuse[..., k] = soft + (outer - soft) * edge
    return diffuse, stars * stellar[..., None]


def _chroma(ref, sky, radius):
    light = ref.mean(-1)
    gain = .25 + .43 * _smoothstep((light - 24) / 40)
    color = np.stack([_broad(ref[..., k] - light, 5.5) for k in range(3)], axis=-1)
    diffuse = light[..., None] + gain[..., None] * ((ref - light[..., None]) * .24 + .76 * color)
    diffuse += _smoothstep((radius - .35) / .31)[..., None] * (sky - diffuse)
    return diffuse


def _guard_edges(diffuse, stars, rgb, radius, border):
    """Limit edge artifacts on a newly allocated diffuse layer."""
    h, w = rgb.shape[:2]
    corner = _smoothstep((radius - 1.11) / .11)
    outer = np.maximum(_smoothstep((border - .91) / .075), corner)
    guard = outer * .93
    light = diffuse.mean(-1)
    mid = np.median(light[::6, ::6])
    limit = mid + 5. * np.tanh((_broad(light, 3) - mid) * .18)
    diffuse += guard[..., None] * (limit[..., None] - diffuse)
    del light, guard, corner

    noise, neighbors = _noise_grid(rgb)
    noise = np.minimum(noise, neighbors)
    ratio = _lin_map(noise / max(np.median(noise), 1.e-9), (w, h))
    weight = outer * _smoothstep((ratio - 1.9) / 2.3)
    diffuse += weight[..., None] * (limit[..., None] - diffuse)
    return diffuse, stars * (1 - .96 * weight[..., None])


def merge(d0, d1, stars, kind, rgb, amount=.42):
    """Return total and diffuse RGB in display units, preserving sublevel precision.

    d0, d1 and stars are co-registered display layers in [0, 255]. The original
    linear frame supplies the noise estimates. No input arrays are modified.
    """
    if not (d0.shape == d1.shape == stars.shape == rgb.shape):
        raise ValueError('Layer dimensions differ')
    h, w = rgb.shape[:2]
    ref = np.asarray(d0, dtype=np.float32)
    sky = np.asarray(d1, dtype=np.float32)
    stars = np.asarray(stars, dtype=np.float32)
    y, x = np.ogrid[-1:1:complex(h), -1:1:complex(w)]
    radius = np.hypot(x, y * h / w).astype(np.float32)
    border = np.maximum(np.abs(x), np.abs(y)).astype(np.float32)

    if kind == 'classic-core':
        # Keep the original blue arms and core while softening the jump in the wings.
        use = (1 - _smoothstep((radius - .165) / .13)) * _smoothstep((_broad(ref.mean(-1), 8) - 19) / 32)
        use = np.maximum(use, .60 * (1. - _smoothstep((radius - .09) / .14)))
        diffuse = sky + (ref - sky) * use[..., None]
        stars = stars * .86
    elif kind == 'wings':
        diffuse, stars = _wings(ref, sky, stars, rgb, radius, border, amount)
    elif kind in ('chroma', 'edge'):
        if kind == 'chroma':
            diffuse = _chroma(ref, sky, radius)
        else:
            use = np.maximum(_smoothstep((radius - .54) / .38), _smoothstep((border - .84) / .12))
            diffuse = ref + use[..., None] * (sky - ref)
        del ref, sky
        diffuse, stars = _guard_edges(diffuse, stars, rgb, radius, border)
    else:
        raise ValueError('Unknown blend')
    total = diffuse + stars
    return np.clip(total, 0., 255., out=total), np.clip(diffuse, 0., 255., out=diffuse)
