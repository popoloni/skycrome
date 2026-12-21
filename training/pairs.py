"""Private training pairs. The model never stores paths, rasters or exposure notes."""
from contextlib import contextmanager
import json
from pathlib import Path
import re
import sys
import tempfile

import numpy as np
from PIL import Image

from cielo.formats.reader import load_frame
from cielo.learning.predictor import checked_settings
from training.metrics import ReferenceMetrics
from training.optimize import optimize, safe_score
from training.registration import align_reference
from training.dwarf import align_dwarf
from training.refine import refine

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'mobile-app'))
from skymobile.model import Frame

NO_PRODUCTS = dict(compare=False, layers=False, png16=False, master=False, solve=False)


def read_pairs(path):
    """Paths are relative to the manifest. Each ID must be unique and path safe."""
    path = Path(path)
    cases = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(cases, list) or not cases:
        raise ValueError('Provide a non-empty array of image pairs')
    names, sources, references = set(), set(), set()
    for entry in cases:
        required = {'id', 'input', 'reference'}
        if (not isinstance(entry, dict) or not required.issubset(entry) or
                set(entry) - required - {'target', 'recipe', 'split', 'alignment', 'instrument', 'filter'}):
            raise ValueError('Invalid pair. Provide id, input, reference and optional metadata')
        name = entry['id']
        if not isinstance(name, str) or not re.fullmatch('[A-Za-z0-9_-]{1,60}', name) or name in names:
            raise ValueError('Invalid or duplicate case ID')
        names.add(name)
        role = entry.setdefault('split', 'train')
        if role not in ('train', 'test') or (role == 'test' and 'recipe' in entry):
            raise ValueError('Use train or test. No recipes are allowed on a test field')
        for key in ('input', 'reference', 'recipe'):
            if key in entry:
                p = (path.parent / entry[key]).resolve(strict=True)
                if not p.is_file():
                    raise ValueError('Expected a local file')
                entry[key] = p
        if (entry['input'] in sources or entry['reference'] in references or
                entry['input'] == entry['reference']):
            raise ValueError('Duplicate training input or reference')
        sources.add(entry['input'])
        references.add(entry['reference'])
    if sources.intersection(references):
        raise ValueError('An input also appears as a reference')
    return cases


def display_reference(path):
    # Apply the engine's orientation, alpha and ICC conversion, including P3.
    # A display reference is not another unstretched stack.
    with Image.open(path) as ref:
        if min(ref.size) < 24 or ref.width * ref.height > 48000000:
            raise ValueError('Supply a reference between 24 px per side and 48 megapixels')
    rgb, info = load_frame(path, max_side=2560, tiff_mode='developed')
    if info.get('linear'):
        raise ValueError('The reference should be a developed colour image')
    return Image.fromarray(np.rint(rgb * 255).astype(np.uint8))


class Pair:
    """One stack at a time. Every evaluation starts from the original pixels."""
    def __init__(self, entry, folder):
        self.entry, self.folder = entry, folder
        self.frame = Frame.load(entry['input'], folder, 2048, progress=lambda _: None)
        info, self.base = self.frame.resolve({})
        for tag in ('instrument', 'filter'):
            if tag in entry:
                info[tag] = entry[tag]
        self.features = self.frame.features(info)
        self.target = self.features['target']
        if not self.target:
            raise ValueError('Unsolved training field. Verify the input and catalogue coverage first')
        if self.target != entry.get('target', self.target):
            raise ValueError('Unexpected field solution for ' + entry['id'])
        baseline = self.render(self.base)
        image = display_reference(entry['reference'])
        alignment = entry.get('alignment', 'auto')
        if alignment in ('dwarf', 'two_panels'):
            if info['linear']:
                raise ValueError('DWARF crop alignment requires a developed stack')
            raw = Image.fromarray(np.rint(self.frame.rgb * 255).astype('uint8'))
            reference, self.crop, self.registration = align_dwarf(raw, image, alignment)
            self.reference, self.stack = reference, raw
        else:
            reference, self.crop, self.registration = align_reference(baseline, image, mode=alignment)
        self.metrics = ReferenceMetrics(reference)
        self.base_score = self.metrics.score(baseline.crop(self.crop))

    def render_layers(self, options):
        result = self.frame.render({'options': options}, NO_PRODUCTS, self.folder, lambda _: None)
        final, diffuse, stars = result[:3]
        for y in range(0, final.height, 128):
            box = (0, y, final.width, min(y+128, final.height))
            layers = np.asarray(diffuse.crop(box), dtype=np.uint16) + np.asarray(stars.crop(box))
            if not np.array_equal(layers, np.asarray(final.crop(box))):
                raise ValueError('Exported layers do not reconstruct the final image')
        return final, diffuse, stars

    def render(self, options):
        return self.render_layers(options)[0]

    def score(self, options):
        if options == self.base:
            return self.base_score
        return self.metrics.score(self.render(options).crop(self.crop))

    def fit(self, budget):
        def evaluate(settings):
            return self.score({**self.base, **checked_settings(settings)})

        if 'recipe' not in self.entry:
            fit = optimize(evaluate, budget=budget)
            fit['method'] = 'search'
            if self.entry.get('alignment') in ('dwarf', 'two_panels'):
                def layers(settings):
                    return self.render_layers({**self.base, **checked_settings(settings)})
                return refine(fit, self.base, layers, self.crop, self.reference, self.metrics, self.stack)
            return fit

        # A labelled Skycrome edit is verified by rendering it. Never optimize
        # on held-out fields and never silently accept changes to engine flags.
        recipe = json.loads(self.entry['recipe'].read_text(encoding='utf-8'))
        _, options = self.frame.resolve(recipe)
        if recipe.get('profile') != self.features['profile'] or recipe.get('module') is not None:
            raise ValueError('Expected full suggested profile for a labelled pair')
        settings = checked_settings({k: v for k, v in options.items() if self.base.get(k) != v})
        best = evaluate(settings)
        if options != {**self.base, **settings} or not safe_score(self.base_score, best) or best['loss'] > self.base_score['loss']:
            raise ValueError('Unsafe or incompatible labelled recipe for ' + self.entry['id'])
        return dict(method='label', settings=settings, baseline=self.base_score,
                    best=best, trials=2, history=[])


@contextmanager
def open_pair(entry):
    with tempfile.TemporaryDirectory() as folder:
        yield Pair(entry, folder)
