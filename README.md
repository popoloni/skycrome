# Skycrome 3.2.0 beta 6

Develop a stacked deep-sky photograph on an iPhone, iPad or computer. Skycrome can identify a field from star positions, suggest a starting profile and separate stars from diffuse light. You can then recover faint clouds, control the size of the stars and inspect each layer before saving the result.

**[English manual · 74 pages](docs/Skycrome_Guide_3_2_0_beta6.pdf)** · **[Manuale italiano · 74 pagine](docs/Skycrome_Manuale_3_2_0_beta6.pdf)** · [Find a lesson](docs/README.md)

[**Install Skycrome Beta with Shortcuts**](https://www.icloud.com/shortcuts/16a7f651fb814653950dba7fbbbcf2df) · [**Stable website**](https://popoloni.github.io/skycrome/) · **[Download the Pythonista beta](https://raw.githubusercontent.com/popoloni/skycrome/feature/adaptive-learning/experimental/Skycrome_3_2_0-beta6_iOS.zip)** · [Five sample images and recipes](examples/README.md) · [Build and test](BUILDING.md)

Keep this beta in a separate folder. Open the demo and use the wand to compare **Auto Classic** with **Auto Adaptive**. Pages 68–73 explain when suggestions are available. The private Vespera index described on pages 71–72 is absent from the public beta.

| NGC 2264 · stacked image | Skycrome · Cone Nebula recipe |
|:---:|:---:|
| [![Cone Nebula input with a dense field of stars](examples/NGC2264/input.webp)](examples/NGC2264/input.webp) | [![The dark cone against red emission with smaller stars](examples/NGC2264/final.png)](examples/NGC2264/final.png) |

[Try this edit](examples/README.md) or go to pages 42–43 of the manual. The photographs in the examples come from the project. Each pair uses the same field of view.

## Start on iPhone or iPad

### Install with Shortcuts

1. Install [Pythonista 3](https://apps.apple.com/app/pythonista-3/id1085978097) and open the [Skycrome Beta shortcut](https://www.icloud.com/shortcuts/16a7f651fb814653950dba7fbbbcf2df). Tap **Get Shortcut** and confirm **Add Shortcut**.
2. Close the stable editor. Run **Skycrome BETA** once while online to install beta 6. You can then launch it offline.
3. For a separate Home Screen icon, tap **…** on the shortcut, open **Details**, choose **Add to Home Screen** and tap **Add**.

The shortcut keeps the beta archive, presets, language and logs in `SkycromeBeta` inside Pythonista’s local documents. Existing stable data stays in place. Opening `mobile-app/main.py` directly uses the default shared archive instead.

### Manual installation

1. Download the [iOS ZIP](https://raw.githubusercontent.com/popoloni/skycrome/feature/adaptive-learning/experimental/Skycrome_3_2_0-beta6_iOS.zip) and extract **Skycrome_3_2_0-beta6** into Pythonista 3. Keep the entire folder together. If using iCloud, wait for the files to download.
2. Run [mobile-app/main.py](mobile-app/main.py) and leave the script running. The editor opens the Monkey Head Nebula. Choose **… → Language** to switch between English and Italian. The [language guide](LANGUAGES.md) explains how to add a translation. Each PDF shows the controls in its own language.

### First edit

1. Try **Light → Tones → Gamma** at **1.12**. The first preview responds while you drag. Wait for **Processing complete** to inspect the full calculation. Tap the split rectangle beside the object name and drag the divider across a faint edge.
2. Switch between **Final**, **Diffuse** and **Stars**. Tap **Fit** to inspect the stars at 100%. To make them a little smaller, try **Stars → Profile → Diameter** at **95%**.
3. Tap **Export** and choose **Save to Files**, **Save PNG to Photos** or **Share**. Enable **Keep a copy in the archive** if you also want a local copy. Use **Choose individual files** for a single layer or the report. Keep the original file and save a preset with the bookmark if you want to change the edit later. Open a different stack with **Open → Files** or **Open → Photos**.

Use **Files** for TIFF or FITS so the photo library does not convert your input. The preview uses up to 2048 pixels on the long side. For lower memory use, choose 1280 before opening the file.

For a supported 16-bit TIFF larger than the preview, **Export → Original TIFF resolution** starts enabled. Check the dimensions before saving. Skycrome reads the original pixels in strips and limits extra halos around bright stars. This applies to the final PNG, the optional 16-bit PNG and the two separate layers. Maps, comparisons and exports from other formats use the working size. The [format and troubleshooting guide](docs/README.md) covers supported inputs, output files and recovery after a cancelled photo selection.

For the classic Pythonista interface, stop the mobile editor and run [Skycrome_v2_5_0.py](Skycrome_v2_5_0.py). Choose **Language / Lingua** on the first screen. Both use the same 2.5.0 processing engine and can share presets and saved work.

## Pythonista on a Mac

Use the same beta download and run [mobile-app/main.py](mobile-app/main.py). The beta shortcut uses this entry point too. On a Mac, Skycrome asks Safari to open the editor. Keep Pythonista running while you edit. If Safari stays closed, copy the complete URL printed in the Pythonista console into Safari on the same Mac. Each launch creates a new local address.

If the editor opens inside Pythonista and ignores clicks, stop the script and run [mobile-app/Mac.py](mobile-app/Mac.py) to force browser mode. Like a direct launch of main.py, this uses the default archive. The shortcut keeps its separate beta archive.

In Safari, choose **Open → Files** to select a stack. Use **Export → Prepare downloads**, then click the files you want to keep before stopping the script. On iPhone and iPad the editor stays inside Pythonista with the usual Files, Photos and Share options.

## Start on a computer

Clone the project or extract the [source ZIP](https://github.com/popoloni/skycrome/archive/refs/heads/feature/adaptive-learning.zip). Use Python 3.10 or later. Run the following in a terminal on macOS or Linux.

```sh
git clone --branch feature/adaptive-learning https://github.com/popoloni/skycrome.git
cd skycrome
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python mobile-app/main.py
```

If you extracted a ZIP, open a terminal in its root and start with the virtual environment step. On Windows, use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell.

Use `--lang en` or `--lang it` on either `mobile-app/main.py` or `Sviluppa.py` to select the language for one run. Keep the process running while you use the local browser tab. Use `python mobile-app/main.py --no-browser --root ./work` to print the session address and keep exports and logs in an isolated folder. Stop the process with Ctrl+C.

## Try a complete edit

See the [gallery](examples/README.md) for the original inputs, exact recipes and resulting PNGs. From the project root, run `python examples/run.py M33` to write the galaxy, its layers, a comparison and a local star map under `build/examples/`.

| Field | What to inspect | Manual |
|---|---|---|
| [Monkey Head · NGC 2174](examples/NGC2174) | Faint gas at the edge and noise in the surrounding sky | 38–39 |
| [Triangulum Galaxy · M33](examples/M33) | The colour of the core and structure in the arms | 40–41 |
| [Cone Nebula · NGC 2264](examples/NGC2264) | Warm and cool clouds beside a bright cluster | 42–43 |
| [Jellyfish · IC 443](examples/IC443) | A bright foreground star and the fine arc beside it | 44–45 |
| [Orion and Horsehead · M42](examples/M42) | Urban gradients, bright highlights and a faint silhouette in a linear TIFF | 46–47 |

The checked-in Orion TIFF contains the 976 × 2048 working image from a 3443 × 7226 mosaic. The [gallery notes](examples/README.md) explain which image to use for the exercises.

## Local processing and credits

The editor communicates with a server on the same device. The default field solver uses 199 local fields. A match can fail for a tight crop or a field outside the catalogue. You can still select a profile manually. The optional Astrometry.net export requires a key and explicit consent. It sends dimensions and up to 350 stellar positions. The image file stays local.

The catalogue extracts use [AT-HYG and OpenNGC](cataloghi/CREDITI.md) under CC BY-SA 4.0. See the [mission acknowledgements](cataloghi/AT-HYG_ACKNOWLEDGMENTS.md) and [Inter font licence](manual/fonts/OFL.txt). These notices cover their respective assets.

## Project resources

- [Compare the five edits interactively](https://popoloni.github.io/skycrome/#examples) or browse the [website source](https://github.com/popoloni/skycrome/tree/gh-pages).
- [Read the manual by task](docs/README.md) or [rebuild both PDFs](manual/README.md).
- [Build the iOS distribution and run the test suites](BUILDING.md).
- Explore the [processing engine](cielo), [mobile editor](mobile-app), [architecture](ARCHITETTURA.md) and [control ranges](REGOLAZIONI.md).
- Read the [3.0.1 verification notes](Skycrome_3_0_1_Verifica.md) and [classic guide](Guida_Skycrome_2_5_0.md) in Italian.
- Plan an imaging session with [AstroScope Balcony Edition](https://github.com/popoloni/astropy).
