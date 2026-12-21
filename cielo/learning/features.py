"""Small, deterministic signatures of a working RGB stack for local recipe search.

No coordinates, EXIF strings, filenames, pixels or thumbnail are kept. Measurements
are relative descriptors for comparing similar stacks, not photometric estimates.
The ordered names and the normalization form part of the trained model's schema.
"""

import re
import numpy as np
from cielo.catalog import _AT_TARGETS


FEATURE_NAMES = (
    'sky', 'span', 'gradient', 'noise', 'chroma_noise',
    'red_excess', 'blue_excess', 'red_coverage', 'bright_fraction',
    'peak_density', 'sharpness', 'clipping', 'wide_core', 'mixed_emission',
    'scale', 'width', 'height', 'aspect',
)

_FEATURE_FAMILIES = {
    'G': 'galaxy', 'HII': 'emission', 'Neb': 'emission', 'Cl+N': 'emission',
    'RfN': 'reflection', 'SNR': 'remnant', 'PN': 'planetary', 'DrkN': 'dark',
    'OCl': 'cluster', 'GCl': 'cluster', '*Ass': 'cluster', '*': 'stellar', '**': 'stellar',
}

# Only return known acquisition tags. Do not copy arbitrary header values into a model.
_FEATURE_SCOPES = (
    'vespera-passenger', 'vespera-pro', 'vespera-ii', 'vespera-2', 'vespera',
    'dwarf-mini', 'dwarf-iii', 'dwarf-ii', 'dwarf-3', 'dwarf-2', 'dwarf',
    'seestar-s30-pro', 'seestar-s30', 'seestar-s50', 'seestar',
)
_FEATURE_FILTERS = (
    'dual-band', 'tri-band', 'quad-band', 'broadband', 'narrowband', 'astro',
    'uv-ir-cut', 'h-alpha', 'oiii', 'sii', 'l-extreme', 'l-enhance', 'clear',
)


def _feature_tag(raw, allowed):
    # Allow spelling variants such as "DualBand" or "DWARF Mini", but
    # never assign "clear" to "unclear" or "astro" to "astrophotography".
    value = str(raw or '')[:128].lower()
    for tag in allowed:
        pattern = r'\b' + r'[\W_]*'.join(tag.split('-')) + r'\b'
        if re.search(pattern, value):
            return tag
    return 'unknown'


def _feature_tiles(rgb):
    # Uniformly distributed native-resolution patches preserve adjacent-pixel
    # differences and local peaks. At most 20 x 20 x 12 x 12 samples per channel.
    def axis(size):
        length = min(size, 12)
        count = min(20, size // length)
        starts = np.linspace(0, size-length, count, dtype=np.intp)
        return starts[:, None] + np.arange(length)
    rows, cols = axis(rgb.shape[0]), axis(rgb.shape[1])
    tiles = rgb[rows[:, None, :, None], cols[None, :, None, :]].astype(np.float32, copy=False)
    if not np.isfinite(tiles).all():
        raise ValueError('Non-finite RGB samples')
    return np.clip(tiles, 0, 1, out=tiles)


def _feature_noise(plane):
    # Median absolute adjacent differences. For white Gaussian noise, division
    # by 0.67449 * sqrt(2) approximates a single-pixel standard deviation.
    differences = [float(np.median(np.abs(np.diff(plane, axis=k))))
                   for k in (-1, -2) if plane.shape[k] > 1]
    return sum(differences) / (.95387 * max(1, len(differences)))


def _feature_peaks(y, local, threshold):
    """Density of compact high-contrast peaks and relative drop at radius 2 px."""
    if min(y.shape[-2:]) < 5:
        return 0., 0.
    centre = y[..., 2:-2, 2:-2]
    selected = ((centre > local[..., None, None] + threshold)
                & (centre > y[..., 1:-3, 2:-2]) & (centre >= y[..., 3:-1, 2:-2])
                & (centre > y[..., 2:-2, 1:-3]) & (centre >= y[..., 2:-2, 3:-1]))
    if not selected.any():
        return 0., 0.
    ring = .25 * (y[..., :-4, 2:-2] + y[..., 4:, 2:-2]
                  + y[..., 2:-2, :-4] + y[..., 2:-2, 4:])
    selected &= centre - ring > .25 * threshold
    if not selected.any():
        return 0., 0.
    drop = (centre - ring)[selected] / (centre - local[..., None, None])[selected]
    return float(selected.mean()), float(np.median(drop))


def extract_features(rgb, info):
    """Return a JSON-safe descriptor from api.analyze_frame or select_frame_type.

    Optionally pass the solution's arcsec_per_pixel in info. Unknown scale is 0.
    Linear and developed stacks have distinct absolute signal/noise scales and
    should never be compared across transfer types. The same code runs at fit
    time and on device. Input pixels and metadata are never modified.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3 or not min(rgb.shape[:2]):
        raise ValueError('Expected non-empty H x W x 3 RGB')
    height, width = rgb.shape[:2]
    scan = info.get('analysis') or {}
    solved = scan.get('status') == 'solved'
    target = str(scan.get('target') or info.get('field_target') or '') if solved else ''
    target = ''.join(target.upper().split())
    if not re.fullmatch(r'(?:M|IC|NGC|B)[0-9]{1,6}[A-Z]?', target):
        target = ''
    kind = scan.get('catalogue_type') if target else None
    if not kind and target in _AT_TARGETS:
        kind = _AT_TARGETS[target][2]
    family = _FEATURE_FAMILIES.get(kind, 'unknown')
    # Match the exceptions in the existing profile selector.
    if target == 'M45':
        family = 'reflection'
    elif target == 'IC2177':
        family = 'emission'
    linear = bool(info.get('linear'))
    scope_keys = ('instrument', 'telescope', 'camera_model', 'camera_make')
    instrument = _feature_tag(' '.join(str(info.get(k) or '') for k in scope_keys), _FEATURE_SCOPES)
    if instrument == 'unknown' and info.get('vespera_hint'):
        instrument = 'vespera'
    optical_filter = _feature_tag(info.get('filter') or info.get('filter_name'), _FEATURE_FILTERS)
    try:
        scale = float(info.get('arcsec_per_pixel') or scan.get('arcsec_per_pixel') or 0.) if solved else 0.
    except (ValueError, TypeError, OverflowError):
        scale = 0.

    tiles = _feature_tiles(rgb)
    y = .2126 * tiles[..., 0] + .7152 * tiles[..., 1] + .0722 * tiles[..., 2]
    noise = _feature_noise(y)
    chroma = _feature_noise(tiles[..., 0] - tiles[..., 2])
    local = np.median(y, axis=(-2, -1))
    sky, mid, high = map(float, np.percentile(local, [25, 50, 98]))
    span = high - sky
    floor = 1. / (65535 if linear else 255)
    contrast = max(6 * noise, span, 2 * floor)
    # Differences between low and high row/column sky estimates capture broad
    # gradients without depending on which side of the image is brighter.
    gradient = max(float(np.ptp(np.percentile(np.median(local, axis=k), [10, 90])))
                   for k in (0, 1))
    # Robust tile colours relative to the darker half of the sky.
    colour = np.median(tiles, axis=(-3, -2))
    red = colour[..., 0] - .5 * (colour[..., 1] + colour[..., 2])
    blue = colour[..., 2] - .5 * (colour[..., 1] + colour[..., 0])
    red -= np.median(red[local <= mid])
    blue -= np.median(blue[local <= mid])
    red_excess = float(np.percentile(red, 98))
    blue_excess = float(np.percentile(blue, 98))
    red_coverage = float(np.mean((red > max(floor, .20 * contrast)) & (local > sky)))
    bright = float(np.mean(y > sky + contrast))
    density, sharpness = _feature_peaks(y, local, max(5 * noise, .35 * contrast, floor))
    clipped = float(np.mean(y >= .99))
    emission = scan.get('emission') or {}

    # x/(x + knee) keeps outliers bounded and maps each characteristic scale to .5.
    # Peak density and clipping use fractions of sampled pixels. Geometry refers
    # to the working raster rather than pre-crop or pre-resampling dimensions.
    def soft(x, knee):
        return x / (x + knee) if x > 0 and np.isfinite(x) else 0.

    values = (
        soft(sky, .001 if linear else .12),
        soft(span, .001 if linear else .15),
        soft(gradient, .20 * contrast),
        soft(noise, .00003 if linear else .02),
        soft(chroma, .00006 if linear else .04),
        soft(red_excess, .35 * contrast), soft(blue_excess, .35 * contrast),
        soft(red_coverage, .08), soft(bright, .06),
        soft(density, .003), sharpness, soft(clipped, .001),
        bool(emission.get('wide_core')), bool(emission.get('mixed_emission')),
        soft(scale, 5.), soft(width, 1536.), soft(height, 1536.),
        min(width, height) / max(width, height),
    )
    return dict(target=target, family=family, linear=linear,
                mosaic=bool(info.get('mosaic_estimate', scan.get('mosaic'))),
                instrument=instrument, filter=optical_filter,
                profile=str(info.get('suggested_profile') or ''),
                values=[round(min(1., max(0., float(v))), 6) for v in values])
