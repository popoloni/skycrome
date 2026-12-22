# Vespera 01 preference study

The experiment compares personal rankings of developments of the same stack. All fitting and blind scoring run on the desktop. The bundled Auto Adaptive model and the default Auto Classic development stay unchanged. Neither predictor is enabled on unseen stacks.

## Reproduce the offline experiment

Use the repository root and a private working copy of the analysis directory. Keep the original frozen predictions for blind scoring. The fit commands overwrite the working copy's models and predictions.

```sh
python -m training.vespera.fit_votes private-training/study
python -m training.vespera.signal_model private-training/study
python -m training.vespera.build_blind private-training/study/key_01B.json private-training/renders private-training/review.html
python -m training.vespera.score_01B private-training/study private-training/answers.json
```

- Both fits read `observations.json`, an array with one row per stack. Each row has an `id`, a field `group`, `split`, `choice`, `coverage`, `linear`, `family` and a numeric `signal` vector in Skycrome's FEATURE_NAMES order. Set the same group for related fields and overlapping panels.
- Use `train` with `classic`, `A`, `B` or `none`, and `validation` with a null choice. Keep test frames outside the input. Rejections are excluded from fitting and accuracy. The three-class logistic fit requires all classes in each training fold.
- Each cross-validation fold excludes one whole training group. The scripts save predictions for the separate validation fields before review. The blind builder takes a private key and three files per stack under `renders/<stem>/<variant>.png`. See its module docstring for the key format. Open the private HTML offline and export the answers as JSON. The scorer loads the predictions without refitting and excludes retries on training fields.

## Optional local replay

Use the vote export from review 01, its matching winning recipes keyed by TIFF stem, and a directory of original TIFFs. The review 01B export is for blind scoring only.

```sh
python -m training.vespera.make_choices private-training/votes.json private-training/scelte.json private-training/originals private-training/vespera01.json
```

Copy the resulting file to `mobile-app/skymobile/vespera01.json` in the local app after unpacking. Use the same 2048 px working size as the review to reproduce the rendering. Under Profile, Vespera · 01 applies the stored recipe as one undoable edit. A rejected stack has no applicable recipe. Matching requires the exact bytes of a 16-bit TIFF and the same engine version. The iOS package includes the reader only. Keep the index, manifests, keys, exports, HTML and image files private.
