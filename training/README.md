# Adaptive tuning experiment

Developer notes for the separate 3.2 beta. Run commands from the repository root with the desktop Skycrome dependencies. No remote service or additional machine learning package is required. The iOS ZIP contains only the predictor, feature extraction and small JSON model, alongside the normal editor. Opening, editing or exporting a photo never trains the model.

## Reproduce the two experiments

```sh
python -m training fit training/examples.json --out build/labelled
python -m training evaluate training/examples.json --model build/labelled/adaptive.json --out build/replay
python -m training fit training/search-example.json --budget 12 --out build/search
```

* The five **labelled** pairs are existing Skycrome examples. Their reference images come from known recipes. A label must render successfully against the reference and pass the safeguards. Replaying a known label checks integration and does not establish performance on unseen objects.
* The **search** experiment omits the M33 recipe and fits from the original and the preferred result. The four remaining fields are tests only. A fallback to Classic is reported as unchanged, not as a successful prediction. This single-object model is separate from the bundled five-example model.
* The two reports under `training/benchmarks/` record those runs. Loss is a weighted difference in display space. Lower means closer to the supplied reference. An improvement does not imply higher scientific fidelity or improvement in every component.

## Add a private batch

Use a local directory such as `private-training/batch01/`, ignored by Git. Keep image files, manifests and intermediate results private. Use an arbitrary unique case ID. Paths in the JSON file are relative to that file. For example, a local `pairs.json` could contain the following.

```json
[
  {
    "id": "sample01",
    "target": "M16",
    "input": "stack.tif",
    "reference": "preferred.jpg",
    "instrument": "DWARF Mini",
    "filter": "dual-band",
    "split": "train"
  },
  {
    "id": "sample02",
    "target": "M8",
    "input": "other.tif",
    "reference": "other-final.png",
    "split": "test"
  }
]
```

The example names above are placeholders. Use a developed colour image with the stars in place, preferably a full-resolution sRGB PNG. Embedded profiles and orientation are handled by the engine reader. The input uses the mobile working resolution of up to 2048 pixels on the long side. The reference is capped at 2560 pixels before alignment. Use the same stack for both versions. Avoid screenshots, annotations, watermarks and added spikes.

* The local field solver must identify the input. The optional target checks the identification. A name cannot force a match. Instrument and filter are optional and only recognized tags are retained. The usual upload and preset names are never features.
* The default alignment uses independent star correspondences to check translation, rotation, scaling and cropping. A failed alignment stops the run. Only use `"alignment": "aligned"` for a verified identical sky rectangle with matching aspect ratio.
* A pair without a recipe triggers a bounded search. An optional `recipe` path is for an existing compatible Skycrome label on the training split only. The default split is train. All exposures of the same solved target must stay together. Reserve additional objects for a final test that is never used to adjust the algorithm.

```sh
python -m training fit training/examples.json private-training/batch01/pairs.json \
  --previous cielo/learning/models/adaptive.json --budget 24 --out training/runs/batch01
```

Each fit rebuilds a model. Include all retained training manifests. The previous model is a regression baseline and does not provide missing training examples. The previous targets must be represented when fitting with that baseline. For a test with an already frozen model use `evaluate` and mark independent objects as test in a separate manifest.

## Review and promotion

Each output directory must be new. A completed run writes `report.json` and per-case measurements under `cases/<id>/`. These include registration, 18 features, Classic score, trial history for fitted inputs and the validation result. The candidate `adaptive.json` is written only on a successful fit, never on a failed check or an evaluation. No command replaces the installed model. Review the rendered result with the original and preferred image before accepting a candidate. Only the numerical model is needed for an experimental build.

1. The search uses up to 25 editor controls, including noise strength. Each trial starts from the original pixels. The two exported layers must reconstruct the final image. The objective includes sky, noise, diffuse structure, colour, transitions, highlights, clipping, stars, diameter and halo.
2. A lower total error cannot override the star and clipping checks. The extra tolerance is one percentage point of star loss and one additional clipped channel sample per 10,000 at either end. Every submitted case must also match or improve the loss against Classic and the optional previous model.
3. The predictor uses nearest examples with one vote per distinct target. It rejects different linear or mosaic states, conflicting known acquisition tags, and incompatible bright-core or mixed-emission flags. A target suggestion also requires the same suggested profile. The displayed similarity is a distance score, not a probability.
4. Family and broader transfer are disabled unless the trainer can withhold each whole object and measure improvement using other objects. Each prediction needs at least three other sufficiently similar objects for a family or five for broader transfer. Each scope also needs at least three or five evaluable targets respectively, a mean relative improvement of at least 1% and no regression on any prediction. Broader transfer excludes colour, curves and star size. Check the actual coverage as well as the pass flag.
5. The beta opens every image in Auto Classic. Auto Adaptive explicitly applies an editable suggestion. Missing, invalid and incompatible data fall back to Classic. The model contains trained target identifiers, profile names, normalized acquisition tags, feature vectors, learned adjustments and approved transfer scopes. Inspect these before distribution.

## Branch checks

```sh
python verifica.py
python -m unittest discover -s mobile-tests -v
python examples/run.py all --check
python mobile-tests/browser_adaptive.py
python tools/build_ios.py --check
```

The browser check uses Playwright and Chromium. Set `CHROME` to an existing executable if needed. Build a local iOS trial with `python tools/build_ios.py`. The distributable on this branch is under `experimental/`. Use a separate extracted directory in Pythonista and launch `mobile-app/main.py`. The app uses the existing archive and preferences. There is no automatic release or deployment.
