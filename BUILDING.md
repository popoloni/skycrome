# Build and verify Skycrome

The [Pythonista ZIP](downloads/Skycrome_3_1_3_iOS.zip) is ready to use. This page is for people working from a checkout. All commands start in the repository root. Skycrome 3.1.3 uses processing engine 2.5.0. Both the mobile editor and the classic script share [the same language catalogues](LANGUAGES.md).

## 1. Run the editor locally

Use Python 3.10 or later. These shell commands work on macOS and Linux. In Windows PowerShell, create the environment with `py -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python mobile-app/main.py --root ./work
```

Open the loopback address printed in the terminal if the browser does not open. Stop with Ctrl+C. The browser loads [the web interface](mobile-app/web) directly from [the local host](mobile-app/skymobile/host.py). The host supplies the processing API. No JavaScript build or external web server is required.

For a command-line smoke test, write to a new or empty directory.

```sh
python Sviluppa.py examples/M33/input.jpg build/galaxy --profilo galassia --mobile
python examples/run.py M33
```

The first command uses the classic galaxy profile. The second runs the extra adjustments from the guide and creates a dated export in `build/examples/`. The two recipes produce different images.

## 2. Rebuild the app

Make engine changes in [cielo](cielo). The generated one-file Pythonista script comes from the same modules. Run the first command after changing them. The second command checks the committed script without writing it.

```sh
python tools/build.py
python tools/build.py --check
python tools/build_ios.py
python tools/build_ios.py --check --output build/Skycrome_3_1_3_iOS.zip
```

The last two commands create and verify **build/Skycrome_3_1_3_iOS.zip**. To refresh the download after testing, run the following commands. The optional package uses the current 3.1.3 English guide with Italian screenshots.

```sh
python tools/build_ios.py --output downloads/Skycrome_3_1_3_iOS.zip
python tools/build_ios.py --check
(cd downloads && sha256sum Skycrome_3_1_3_iOS.zip > SHA256SUMS.txt)
python tools/build_ios.py --with-manual --output build/Skycrome_with_guide.zip
python tools/build_ios.py --with-manual --check --output build/Skycrome_with_guide.zip
```

The [packager](tools/build_ios.py) uses a [fixed file list](tools/ios-files.txt) and maps [the installation notes](tools/ios/README.md) to README.md inside the archive. Add new runtime files to the list. The default download includes the demo, the complete engine, Pythonista entry points, web assets and catalogue acknowledgements. The other example inputs and the PDF are separate downloads. Each ZIP contains SHA256SUMS.txt for its payload. The [download checksum](downloads/SHA256SUMS.txt) covers the entire published ZIP.

## 3. Test the processing and the UI

```sh
python verifica.py
python -m unittest discover -s mobile-tests -v
python examples/run.py all --check
```

- **Classic engine** runs the unit suite, simulated Pythonista interactions, TIFF/FITS round trips and synthetic sky transitions. A HEIF/HEIC test can skip if the decoder is unavailable. The files under [tests/reference](tests/reference) are historical comparison fixtures. Their exact bytes matter.
- **Mobile interface** checks the loopback server, picker cancellation, state transitions, diagnostics, exports and recovery.
- **Photographs** runs the five [recipes](examples/README.md), checks the matched fields and compares each pixel against its reference image. It also checks that the two saved layers add up to the final image. The reference environment used Python 3.12.16, NumPy 2.3.5 and Pillow 13.0.0 with JPEG, WebP and TIFF support. Different codec and library builds can affect exact pixels.

Older verification scripts with explicit original-camera paths require separate inputs. The three commands above use only this checkout and local processing.

With Node.js installed, run `node mobile-tests/test_export.js` to check export controls in both languages and both hosts.

For optional touch-layout tests, install Playwright in the active environment and download Chromium once. If using a local Chromium executable, set the CHROME environment variable to its full path.

```sh
python -m pip install playwright
python -m playwright install chromium
python mobile-tests/browser_languages.py
python mobile-tests/check_controls.py
python mobile-tests/browser.py --image examples/M42/input.tif
python mobile-tests/browser_picker301.py --m33 examples/M33/input.jpg
```

Chromium exercises the actual editor and host. The last test simulates the system photo picker. Check the native panels, Photos permissions and memory on an iPhone or iPad separately. Page 56 of the guide includes the device checklist.

## 4. Build the English manual

Use a separate Python 3.12 environment. The [guide sources](manual/README.md) include all screenshots, comparison panels, fonts and the three-step lesson text. The default build preserves the lossless source images. The smaller PDF under `docs/` uses the same dimensions and navigation with compressed illustrations.

```sh
python3 -m venv .venv-guide
. .venv-guide/bin/activate
python -m pip install -r manual/requirements.txt
python manual/build.py --output build/Skycrome_print.pdf
python manual/build.py --compact --compare docs/Skycrome_Guide_3_1_3.pdf
```

The comparison checks the published reading copy against a fresh compact build. It checks all 56 pages at 72 dpi, text, bookmarks and internal destinations. If editing a lesson, build without `--compare`, review the pages and publish the revised PDF together with its updated sources.
