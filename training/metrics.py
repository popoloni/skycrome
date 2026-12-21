"""Desktop objective for comparing an edit with an aligned, preferred RGB render.

Compare the same field, crop, orientation and colour space. Resizing can match
resolution but cannot register a different crop, translation or rotation. The
caller must align those first. Optional source is a display RGB version of the
input, used only to mask stellar cores in the diffuse measurements.

All distances are in [0, 1], lower is closer to the reference. These are
heuristics in display space, not photometry, probabilities or measures of
astronomical truth. A zero score means agreement at the measured scales. For
exact reproduction use the separate pixel regression tests.
"""
import numpy as np
from PIL import Image

from cielo.algorithms.filters import _mad, _max_filter, _wave_blur


_MAX_SIDE = 768
_WEIGHTS = {
    'sky': 12, 'noise': 8, 'diffuse': 15, 'structure': 12,
    'colour': 15, 'transition': 10, 'highlights': 6, 'clipping': 4,
    'stars': 6, 'diameter': 6, 'halo': 6,
}


def _validate(image, size=None):
    if not isinstance(image, Image.Image) or image.mode != 'RGB':
        raise ValueError('Expected an aligned 8-bit RGB image')
    width, height = image.size
    if min(width, height) < 16:
        raise ValueError('The short edge must be at least 16 pixels')
    if size:
        # At most one pixel of rounding on the shorter edge at the smaller scale.
        w, h = size
        if abs(width*h - height*w) > max(w, h, width, height):
            raise ValueError('Different aspect ratios. Register the images and use a common crop first.')


def _planes(image, size):
    if image.size != size:
        image = image.resize(size, getattr(Image, 'Resampling', Image).LANCZOS)
    r, g, b = np.asarray(image, dtype=np.float32).transpose(2, 0, 1)
    return r * .2126 + g * .7152 + b * .0722, r-g, b-g


def _clipping(image):
    # Count clipped channel samples *before* resizing, so tiny cores count too.
    hist = image.histogram()
    total = 3 * image.width * image.height
    return sum(hist[255::256])/total, sum(hist[0::256])/total


def _peaks(y, detail, threshold):
    """Isolated local maxima, with a consistent tie break for clipped cores."""
    mask = (detail > threshold) & (y == _max_filter(y, 2))
    mask[:6] = mask[-6:] = mask[:, :6] = mask[:, -6:] = False
    rows, cols = np.nonzero(mask)
    for dy, dx in ((-1, -1), (-1, 0), (-1, 1), (0, -1)):
        mask[rows, cols] &= y[rows, cols] > y[rows+dy, cols+dx]
    rows, cols = np.nonzero(mask)
    # Bound aperture memory on very crowded fields.
    order = np.argsort(-detail[rows, cols], kind='stable')[:2048]
    return rows[order], cols[order]


def _apertures(y, centres):
    """Peak, equivalent half-maximum diameter and halo above the local sky.

    Aperture radii and diameters use working-grid pixels. Only compare widths
    within the same pair. Neighbours and unresolved cores can bias estimates.
    """
    rows, cols = centres
    dy, dx = np.mgrid[-6:7, -6:7]
    r2 = dx.ravel()**2 + dy.ravel()**2
    patches = y[rows[:, None] + dy.ravel(), cols[:, None] + dx.ravel()]
    background = np.median(patches[:, (r2 >= 25) & (r2 <= 36)], axis=1)
    patches -= background[:, None]
    peak = np.maximum(0, patches[:, r2 <= 2].max(axis=1))
    core = patches[:, r2 <= 9]
    # Soft area around half height reduces jumps for subpixel changes.
    area = np.clip((core / np.maximum(peak[:, None], 1) - .4) * 5, 0, 1).sum(axis=1)
    diameter = 2*np.sqrt(area / np.pi)
    halo = np.median(patches[:, (r2 > 4) & (r2 <= 16)], axis=1)
    return peak, diameter, halo


def _distance(error, scale):
    """Smooth bounded penalty, with half the maximum at the stated scale."""
    value = float(np.mean(np.abs(error)))
    return value / (value + scale)


class ReferenceMetrics:
    """Prepare fixed masks and reference statistics once per training case.

    The sky, signal and transition masks are relative luminance bands after
    suppressing stars. Red-minus-green and blue-minus-green track colour.
    Each region has its own weight so a large black sky cannot dominate.
    'guards' exposes star retention and saturation separately from the loss.
    Zero detected reference stars gives neutral retention and a count of zero.
    """

    def __init__(self, reference, source=None):
        _validate(reference)
        self.original_size = reference.size
        scale = min(1., _MAX_SIDE/max(reference.size))
        self.size = tuple(round(d*scale) for d in reference.size)
        if min(self.size) < 16:
            raise ValueError('Image too narrow to measure at the working resolution')
        self.clip, self.black = _clipping(reference)
        self.y, self.rg, self.bg = _planes(reference, self.size)
        self.fine = _wave_blur(self.y, 1)
        detail = self.y - self.fine
        threshold = max(6., 5*_mad(detail))
        centres = _peaks(self.y, detail, threshold)
        peaks = _apertures(self.y, centres)
        valid = peaks[0] > max(10., threshold)
        self.centres = tuple(v[valid] for v in centres)
        self.peaks = tuple(v[valid] for v in peaks)
        stars = detail > threshold
        if source is not None:
            _validate(source, self.original_size)
            original = _planes(source, self.size)[0]
            high = original - _wave_blur(original, 1)
            stars |= high > max(8., 6*_mad(high))

        clean = ~_max_filter(stars, 2)
        if clean.sum() < .1*clean.size:
            clean = ~stars
        if not clean.any():
            clean = np.ones_like(stars)
        self.coarse = _wave_blur(self.fine, 3)
        low, high, top = np.percentile(self.coarse[clean], (35, 80, 98))
        self.sky = clean & (self.coarse <= low)
        self.body = clean & (self.coarse >= high)
        self.edge = clean & (self.coarse >= low) & (self.coarse <= high)
        self.bright = clean & (self.coarse >= top)
        self.noise = _mad(detail[self.sky])
        self.sky_target = float(np.median(self.coarse[self.sky]))
        self.warmth, self.chroma = self._colour_stats(self.rg, self.bg)

    def _colour_stats(self, rg, bg):
        red, blue = rg[self.body], bg[self.body]
        return (float(np.mean(red - blue)), float(np.mean(np.hypot(red, blue))))

    def score(self, candidate):
        """Return JSON-native metrics for a candidate on this reference grid.

        Positive hints suggest increasing that control. Star size uses work-grid
        pixels and other hints use display DN. sky_target is an absolute level.
        Hints propose search directions only. Verify each step with a new render.
        """
        _validate(candidate, self.original_size)
        y, rg, bg = _planes(candidate, self.size)
        clip, black = _clipping(candidate)
        fine = _wave_blur(y, 1)
        coarse = _wave_blur(fine, 3)
        broad = coarse - self.coarse
        band = (fine - self.fine) - broad
        chroma = np.abs(rg - self.rg) + np.abs(bg - self.bg)
        warmth, strength = self._colour_stats(rg, bg)
        noise = _mad((y - fine)[self.sky]) - self.noise
        hints = dict(sky_target=self.sky_target, temperature=self.warmth-warmth,
                     vibrance=self.chroma-strength, star_size=0., star_light=0.,
                     noise=noise)
        # Scales in display DN (except the dimensionless clipping fractions).
        components = {
            'sky': _distance(broad[self.sky], 6),
            'noise': _distance(noise, 2),
            'diffuse': _distance(broad[self.body], 12),
            'structure': _distance(band[self.body], 3),
            'colour': (.7*_distance(chroma[self.body], 16)
                       + .3*_distance(chroma[self.sky], 8)),
            'transition': (.5*_distance(broad[self.edge], 6)
                           + .5*_distance(band[self.edge], 2)),
            'highlights': _distance((y - self.y)[self.bright], 15),
            'clipping': _distance(abs(clip-self.clip) + abs(black-self.black), .002),
        }
        count = len(self.peaks[0])
        retention = 1.
        if count:
            peak, diameter, halo = _apertures(y, self.centres)
            ref_peak, ref_diameter, ref_halo = self.peaks
            retention = float(np.mean(peak >= np.maximum(5., .25*ref_peak)))
            hints.update(star_size=float(np.mean(ref_diameter-diameter)),
                         star_light=float(np.mean(ref_peak-peak)))
            components.update(
                stars=.5*(1-retention) + .5*_distance(peak-ref_peak, 30),
                diameter=_distance(diameter-ref_diameter, .75),
                halo=_distance(halo-ref_halo, 4))
        weight = sum(_WEIGHTS[k] for k in components)
        loss = sum(_WEIGHTS[k]*v for k, v in components.items()) / weight
        guards = dict(reference_stars=count, star_retention=retention,
                      reference_clip=self.clip, candidate_clip=clip,
                      added_clip=max(0., clip-self.clip),
                      added_black=max(0., black-self.black))
        return dict(loss=loss, components=components, guards=guards, hints=hints)
