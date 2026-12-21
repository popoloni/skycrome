"""Filtri e statistiche robuste condivisi."""

import math

from PIL import Image
import numpy as np

from cielo.arrays import _resize_float, _star_resize_float


def _smoothstep(x):
    x = np.clip(x, 0.0, 1.0)
    return x * x * (3.0 - 2.0 * x)


def _median3(plane, rows=192):
    """3x3 median by strips: bounded memory on iPhone, no SciPy required."""
    h, w = plane.shape
    padded = np.pad(np.asarray(plane, dtype=np.float32), 1, mode='edge')
    out = np.empty((h, w), np.float32)
    for y0 in range(0, h, rows):
        y1 = min(h, y0 + rows)
        block = np.stack([padded[y0+dy:y1+dy, dx:dx+w] for dy in range(3) for dx in range(3)])
        block.partition(4, axis=0)
        out[y0:y1] = block[4]
    return out


def _max_filter(plane, radius):
    """Separable square maximum filter (grey dilation) with edge replication."""
    h, w = plane.shape
    out = plane
    for axis in (0, 1):
        pad = [(0, 0), (0, 0)]
        pad[axis] = (radius, radius)
        padded = np.pad(out, pad, mode='edge')
        acc = out.copy()
        for k in range(2 * radius + 1):
            sl = [slice(None), slice(None)]
            sl[axis] = slice(k, k + (h if axis == 0 else w))
            np.maximum(acc, padded[tuple(sl)], out=acc)
        out = acc
    return out


def _gauss(data, sigma):
    """Small, normalized symmetric Gaussian, with reflected boundaries."""
    radius = max(1, int(math.ceil(3 * sigma)))
    x = np.arange(-radius, radius + 1, dtype=np.float32)
    weights = np.exp(-0.5 * (x / sigma) ** 2)
    weights /= weights.sum()
    result = data
    for axis in (0, 1):
        pad = [(0, 0)] * result.ndim
        pad[axis] = (radius, radius)
        edge = np.pad(result, pad, mode='reflect')
        out = np.zeros_like(result)
        for i, weight in enumerate(weights):
            segment = [slice(None)] * result.ndim
            segment[axis] = slice(i, i + result.shape[axis])
            out += edge[tuple(segment)] * weight
        result = out
    return result


def _wave_blur(a, stride):
    # Cubic B-spline à trous; the holes set the scale in original image pixels.
    r = 2 * stride
    result = a
    for axis in (0, 1):
        pad = [(0, 0)] * 2
        pad[axis] = (r, r)
        padded = np.pad(result, pad, mode='reflect')
        acc = result * 0.375
        for j, wt in ((0, .0625), (stride, .25), (3 * stride, .25), (4 * stride, .0625)):
            sl = [slice(None)] * 2
            sl[axis] = slice(j, j + result.shape[axis])
            acc += wt * padded[tuple(sl)]
        result = acc
    return result


def _mad(a):
    center = np.median(a)
    return float(1.4826 * np.median(np.abs(a - center)))


def _wave_clean(plane, sky_sample, strength, chroma=False, noise_scale=None):
    """Soft wavelet shrinkage. `noise_scale` (optional map) raises the
    threshold where the local noise is known to exceed the sky noise."""
    if strength <= 0:
        return plane
    smooth = plane
    output = np.zeros_like(plane)
    # The finest luminance scale carries almost only noise once stars are
    # separated: a higher threshold there avoids isolated surviving grains.
    factors = {1: 1.30, 2: 1.0, 4: 0.9, 8: 0.9}
    for stride in ((1, 2, 4, 8) if chroma else (1, 2, 4)):
        coarse = _wave_blur(smooth, stride)
        detail = smooth - coarse
        sample = detail[::3, ::3][sky_sample]
        scatter = _mad(sample) if sample.size else 0.
        threshold = max(1e-9, scatter * strength * (4.8 if chroma else 3.2 * factors[stride]))
        if noise_scale is not None:
            threshold = threshold * noise_scale
        # Smooth shrinkage keeps large coherent differences close to their original value.
        output += detail * (1 - np.exp(-0.5 * (np.minimum(np.abs(detail) / threshold, 12.0) ** 2)))
        smooth = coarse
    output += smooth
    return output


def _noise_ratio_map(y, block=48):
    """Local pixel noise relative to the frame median, per pixel, >= 1.

    DWARF stacks have borders built from fewer frames (field rotation,
    dithering): there noise can be 2-5 times higher than in the centre and
    any colour or contrast boost turns it into coloured blotches.
    """
    h, w = y.shape
    block = max(8, min(block, h // 2, w // 2))   # frames narrower than two blocks
    hp = y - _median3(y)
    nh, nw = max(1, h // block), max(1, w // block)
    cut = hp[:nh * block, :nw * block].reshape(nh, block, nw, block).transpose(0, 2, 1, 3)
    cut = np.abs(cut.reshape(nh, nw, block * block))
    local = np.median(cut, axis=2)
    ratio = (local / max(float(np.median(local)), 1e-9)).astype(np.float32)
    bilinear = getattr(Image, 'Resampling', Image).BILINEAR
    return np.maximum(_star_resize_float(ratio, (h, w), bilinear), 0.0)


def _border_noise_weight(y, band=160, depth=4, length=96):
    """Weight (0..1) of stack-border strips whose noise is far above the median.

    Noise is measured in thin windows parallel to each edge (4 px deep and
    96 px long), so strips only 20-30 px wide, as left by field rotation and
    dithering in DWARF stacks, are resolved.
    """
    h, w = y.shape
    hp = np.abs(y - _median3(y))
    reference = max(float(np.median(hp[::3, ::3])), 1e-9)
    weight = np.zeros((h, w), np.float32)
    band = min(band, h // 4, w // 4)
    nb = band // depth
    for side in range(4):
        view = hp if side < 2 else hp.T
        out = weight if side < 2 else weight.T
        n = view.shape[1] // length
        if nb < 1 or n < 1:
            continue
        strip = view[:nb * depth] if side % 2 == 0 else view[::-1][:nb * depth]
        cells = strip[:, :n * length].reshape(nb, depth, n, length).transpose(0, 2, 1, 3)
        ratio = np.median(cells.reshape(nb, n, depth * length), axis=2) / reference
        # The strip must touch the edge: weights cannot rise again inwards.
        mark = _smoothstep((ratio - 2.2) / 1.0)
        mark = np.minimum.accumulate(mark, axis=0)
        full = np.repeat(np.repeat(mark, depth, axis=0), length, axis=1)
        target = out[:nb * depth, :n * length] if side % 2 == 0 else out[::-1][:nb * depth, :n * length]
        np.maximum(target, full, out=target)
    return weight


def _broad(plane, sigma):
    """Approximate broad Gaussian using an antialiased miniature."""
    h, w = plane.shape
    factor = max(1., sigma / 2.5)
    size = (max(4, round(w/factor)), max(4, round(h/factor)))
    return _resize_float(_gauss(_resize_float(plane, size), sigma/factor), (w, h))
