# Skycrome 3.2.0 beta 6 illustrated manuals

[English guide](../docs/Skycrome_Guide_3_2_0_beta6.pdf) · [Manuale italiano](../docs/Skycrome_Manuale_3_2_0_beta6.pdf) · [Find a lesson](../docs/README.md)

Each edition has 74 pages. Both languages follow the same page numbering and use screenshots from the corresponding interface. The browser captures show the Skycrome editor with simulated iOS file selection. The experiments use measured values and renders from the [five project examples](../examples/README.md).

The six additional lessons on pages 68–73 cover Auto Classic, Auto Adaptive, unavailable suggestions, the optional private Vespera workflow, two-pass edits and green reduction. The example screens demonstrate the optional controls. The personal review index and original private stacks are excluded.

## Build both languages offline

Run these commands in the repository root with Python 3.12. The documentation packages are separate from the dependencies of the editor. After installation, the build needs no network or access to a telescope, the editor or a photo library.

```sh
python3 -m venv .venv-guide
. .venv-guide/bin/activate
python -m pip install -r manual/requirements.txt
python manual/build.py
python manual/verify.py
```

On Windows use `py -3.12 -m venv .venv-guide` and activate the environment with `.venv-guide\Scripts\Activate.ps1`.

The default build creates `build/Skycrome_Guide_3_2_0_beta6.pdf` and `build/Skycrome_Manuale_3_2_0_beta6.pdf`. The two `.assets` files list the images used by each guide. Verification opens both PDFs, renders every page, checks bookmarks and internal destinations, checks the local example files and validates the field list, histograms and curves.

## Choose a reading or full edition

The PDFs in `docs/` are the compact reading editions. They retain the page size, selectable text, diagrams, bookmarks, links and page numbers. They compress the full views and keep the detail crops for the image exercises lossless. The full edition keeps complete experiment frames in the PDF and uses higher JPEG quality for screenshots. Build it under `build/full/` with the following commands.

```sh
python manual/build.py --full
python manual/verify.py --full
```

For a single language use `--language en` or `--language it`. For one named output, pass `--output path/to/guide.pdf`. The compatibility option `--compact` selects the default. To check for byte equality with a reference, use the same Python environment and compression libraries.

```sh
python manual/build.py --language en --compare docs/Skycrome_Guide_3_2_0_beta6.pdf
python manual/build.py --language it --compare docs/Skycrome_Manuale_3_2_0_beta6.pdf
```

## Edit and test a lesson

- [lessons.txt](lessons.txt), [adjust.txt](adjust.txt) and [worked.txt](worked.txt) contain pages 3–55. Each block starts with a page number and image key. The next ten rows are the title, introduction, three pairs of headings and instructions, then a tip heading and its text. The English text precedes the vertical bar and the Italian follows it.
- [beta.json](beta.json) contains the six additional lessons, keyed by language. Each record holds the title, screenshot key, introduction, three instruction pairs, tip text and tip heading.
- [build.py](build.py) contains the page layouts, diagrams, exercises and navigation. Replace paired [English](assets/screens/en) and [Italian](assets/screens/it) screenshots together. Keep the same zoom and framing for comparisons.
- [assets/panels](assets/panels) contains matched input and output crops. The linear Orion input uses a global display stretch. The [labs](labs) directory holds the measurements, reference field centres and images used in the exercises.

To refresh those measurements after a processing change, also install the project's numerical dependency. Run the next commands in a working copy and inspect the resulting changes. The test renders all five examples, checks the output pixels against the project references and checks that adding the diffuse and star layers reconstructs the final image. The test environment used NumPy 2.3.5. Codec or library differences can change exact pixel values.

```sh
python -m pip install numpy==2.3.5
python manual/experiment.py
python manual/measure.py
python manual/build.py
python manual/verify.py
```

Review the changed pages in both languages before copying the compact PDFs into `docs/`.

## Credits

The images, UI and processing examples come from Skycrome. Inter is distributed under the [SIL Open Font License](fonts/OFL.txt).

The field list, overlays and derived catalogue data incorporate [AT-HYG 3.2 by David Nash / Astronexus](https://github.com/astronexus/ATHYG-Database) and [OpenNGC by Mattia Verga](https://github.com/mattiaverga/OpenNGC). These extracts and adaptations are distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Skycrome selects reference stars, adjusts positions for proper motion and groups the fields. The printed index lists 199 fields and rounds centre coordinates to one decimal degree. See the [catalogue credits](../cataloghi/CREDITI.md) and [mission acknowledgements](../cataloghi/AT-HYG_ACKNOWLEDGMENTS.md).
