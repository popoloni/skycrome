"""Registration contracts for same-scale integer crops and two-panel mosaics."""
import json
import unittest

import numpy as np
from PIL import Image, ImageChops, ImageStat

from training.dwarf import align_dwarf

_FILTER = getattr(Image, 'Resampling', Image)
_AFFINE = getattr(Image, 'Transform', Image).AFFINE


def _mock_stack(seed):
    """Sparse patches around subpixel centres. Keep the synthetic seam clear."""
    rng = np.random.RandomState(seed)
    sky = np.full((720, 740), 21., dtype=float)
    y, x = np.mgrid[-5:6, -5:6]
    for u, v, flux in rng.uniform([22, 24, 55], [715, 694, 225], (460, 3)):
        if abs(v-327) < 5:
            continue
        i, j = round(u), round(v)
        core = np.exp(-((x+i-u)**2 + (y+j-v)**2) / 3.)
        sky[j-5:j+6, i-5:i+6] += flux*core
    return Image.fromarray(np.uint8(np.clip(sky, 0, 255))).convert('RGB')


def _mosaic(stack, bottom_shift):
    image = Image.new('RGB', (721, 696), (21, 21, 21))
    image.paste(stack.crop((0, 0, stack.width, 327)), (-12, -15))
    image.paste(stack.crop((0, 327, stack.width, stack.height)), (-6, 327+bottom_shift))
    return image


class DwarfRegistration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stack = _mock_stack(19)

    def test_integer_crop_is_measured_and_never_resampled(self):
        for box in ((0, 0, 740, 720), (14, 3, 695, 681), (1, 53, 679, 715)):
            with self.subTest(box=box):
                reference = self.stack.crop(box).point(lambda p: round(.81*p))
                aligned, crop, diag = align_dwarf(self.stack, reference, 'dwarf')
                self.assertEqual(box, crop)
                self.assertEqual(aligned.tobytes(), reference.tobytes())
                self.assertEqual(diag['shift_xy'], [-box[0], -box[1]])
                self.assertGreater(diag['check_stars'], 30)
                self.assertLess(diag['rms_reference_px'], .4)
                json.dumps(diag, allow_nan=False)

    def test_fractional_offset_small_rotation_and_wrong_field_rejected(self):
        subpixel = self.stack.transform((714, 674), _AFFINE, (1, 0, 12.49, 0, 1, 3.47),
                                        _FILTER.BICUBIC)
        for ref in (subpixel, self.stack.rotate(.08, resample=_FILTER.BICUBIC),
                    self.stack.resize((739, 719), _FILTER.LANCZOS), _mock_stack(77)):
            with self.assertRaises(ValueError):
                align_dwarf(self.stack, ref, 'dwarf')

    def test_two_independent_panels_recover_both_halves(self):
        reference = _mosaic(self.stack, -9)
        aligned, crop, info = align_dwarf(self.stack, reference, 'two_panels')
        self.assertAlmostEqual(info['seam_y'], 327, delta=8)
        self.assertEqual(len(info['panels']), 2)
        for panel in info['panels']:
            self.assertGreaterEqual(panel['check_stars'], 10)
            self.assertLess(panel['rms_reference_px'], .4)
        self.assertEqual(info['matches'], sum(p['matches'] for p in info['panels']))
        diff = ImageChops.difference(aligned, self.stack.crop(crop))
        self.assertLess(max(ImageStat.Stat(diff).mean), .1)
        json.dumps(info, allow_nan=False)
        with self.assertRaises(ValueError):
            align_dwarf(self.stack, reference, 'dwarf')

    def test_reject_duplicate_footprints_and_non_mosaic(self):
        for ref in (_mosaic(self.stack, -21), self.stack):
            with self.assertRaises(ValueError):
                align_dwarf(self.stack, ref, 'two_panels')

    def test_invalid_images_and_unsupported_mode(self):
        for ref, mode in ((self.stack, 'guess'), (self.stack.convert('L'), 'dwarf'),
                          (Image.new('RGB', (92, 56)), 'two_panels')):
            with self.assertRaises(ValueError):
                align_dwarf(self.stack, ref, mode)
