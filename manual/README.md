# Build the English guide

Read [Skycrome 3.1.3 — The deep-sky processing guide](../docs/Skycrome_Guide_3_1_3.pdf) or build it locally from the text, fonts and PNGs in this directory. The illustrations are captured views from the editor and matched crops from five astronomical images. You can rebuild the book offline once the Python packages are installed.

## Run from the repository root

Use a separate virtual environment for the guide. The pinned versions were tested on Python 3.12 and require Python 3.11 or newer. These dependencies are only needed for the documentation.

```sh
python3 -m venv .venv-guide
source .venv-guide/bin/activate
python -m pip install -r manual/requirements.txt
python manual/build.py
```

On Windows use `py -3.12 -m venv .venv-guide` and activate with `.venv-guide\Scripts\Activate.ps1` in PowerShell.

The output is `build/Skycrome_Guide_3_1_3.pdf`. Use `--output path/to/guide.pdf` to choose another path. The builder writes a temporary copy, checks the text, page bounds, image pixels and navigation, then replaces the output on success.

By default each embedded picture is lossless. For the compact edition used in the repository, add `--compact`. It keeps all image dimensions and allows JPEG compression with full chroma resolution (4:4:4), quality 95 for photo comparisons and 93 for screenshots. Images whose lossless data is smaller stay lossless. The original PNG assets stay intact. The builder checks the decoded dimensions and rejects any JPEG whose root mean square error reaches 5 levels in any 8-bit colour channel.

To keep both outputs, name the second file explicitly.

```sh
python manual/build.py --compact --output build/Skycrome_Guide_3_1_3_compact.pdf
```

## Reproduce the published layout

```sh
python manual/build.py --compact --compare docs/Skycrome_Guide_3_1_3.pdf
```

For this edition the comparison checks all 56 pages at 72 dpi, the extracted text, 65 bookmarks and 300 internal links, including their rectangles and destinations. Use a reference of the same edition. The full build can be checked against a lossless reference by omitting `--compact`. PDF metadata and internal object names can differ from the original release. Skip `--compare` when intentionally changing the layout or text.

## Update an illustration or lesson

- Edit the chapter titles and 53 three-step lessons in [content.py](content.py). Each lesson carries a page number, heading, image key, introduction, steps and a closing note.
- Replace a PNG in [assets/screens](assets/screens) using the existing name and dimensions. Phone images measure 860 × 1668 pixels. The wide view measures 2048 × 1710 pixels.
- Keep the input and result crops in [assets/panels](assets/panels) aligned. The upper Orion panel shows the globally stretched input for visibility. Use 8-bit RGB PNGs without alpha or interlacing.
- Edit the cover, contents, page templates and closing checklist in [layout.py](layout.py). Run the builder, inspect the changed pages and then copy your reviewed output into `docs/` if you are publishing a new edition.

The included Inter Regular and Bold files are version 4.001. Copyright 2016 The Inter Project Authors. See the accompanying [SIL Open Font License 1.1](fonts/OFL.txt).
