# Skycrome field guide

**[Open the illustrated manual](Skycrome_Guide_3_1_3.pdf)** · [Download the PDF](https://raw.githubusercontent.com/popoloni/skycrome/main/docs/Skycrome_Guide_3_1_3.pdf) · [Build from source](../manual/README.md) · [Example files](../examples/README.md)

Use the linked contents on page 2 and the **Contents** link at the bottom of each lesson. The English guide to Skycrome 3.1.3 shows Italian controls. Use **… → Language** to follow those screenshots in Italian or [switch to English](../LANGUAGES.md).

| Task | Pages |
|---|---|
| Install the editor, make a first adjustment, choose a working size or undo a change | 3–10 |
| Check a field match, correct a linear or mosaic classification, pick a profile | 11–15 |
| Compare the original with the result, inspect at 100%, view the separate layers | 16–18 |
| Adjust tones, soften cloud boundaries, remove gradients, blend layers and balance colour | 19–26 |
| Separate stars, protect faint companions, set colour and spikes, reduce noise | 27–31 |
| Tune adaptive deconvolution, contrast and RGB curves | 32–37 |
| Reproduce the five [worked examples](../examples/README.md) | 38–47 |
| Save presets, export products and reopen an archive | 48–52 |
| Request an optional online map, cancel a stalled import and find the log | 53–55 |
| Review validation and the iOS device checklist | 56 |

## Choose an input

Use a stacked exposure or an already developed image. The editor processes one image at a time. Select **Open → Files** to preserve high-bit-depth data.

- **JPEG and PNG** work for developed images. WebP and HEIF support depends on the available codecs. The guide uses two WebP stacks.
- **16-bit TIFF** should be uncompressed, stored in strips, with unsigned grey or interleaved RGB samples and no alpha channel. Open the [Orion TIFF](../examples/M42/input.tif), then tap the target name and check **Linear** and **Mosaic**.
- **FITS** needs an uncompressed primary image, one or three planes, up to 12.5 megapixels per plane. Check the detected interpretation of the stack before editing.

## Save at the original TIFF resolution

Before opening a stack, choose a long edge of 2048 or 1280 pixels for the preview. If a supported 16-bit TIFF is larger, **Export → Original TIFF resolution** starts enabled. Check the dimensions beside **Final PNG**. Skycrome reads strips of the original file to recover fine detail and limits extra halos around bright stars. Inspect bright stars at 100% in the saved PNG.

This setting covers the final 8-bit PNG, the optional 16-bit PNG and the separate star and diffuse layers. Turn it off for working-size copies. Maps and comparisons always use the preview size. The [Orion practice TIFF](../examples/M42/input.tif) already measures 976 × 2048. To export the 3443 × 7226 version shown in the guide, you need the original mosaic.

## Choose a destination

In Pythonista, open **Export** and select **Save to Files**, **Save PNG to Photos** or **Share**. Use **Choose individual files** to select just a layer or a JSON report. Photos accepts PNGs. In a desktop browser use **Prepare downloads**, then open each download link.

Turn on **Keep a copy in the archive** to retain the set and report in Skycrome. **Save to archive** saves a local copy only. Without an archive, finish saving temporary downloads before closing the session. Keep the original and a preset if you want to resume editing.

## Keep the right outputs

The standard PNG is the finished 8-bit view. Add **Diffuse and stars-only layers** to save a starless layer and the stellar contribution. Adding their RGB values once at 100% in the same encoding reconstructs the final image. A second Screen operation changes the blend.

**16-bit PNG** retains more tonal precision in a supported high-bit-depth rendering. **FITS master** is offered for linear FITS inputs. It holds processed linear RGB before display edits. Retain the original for future processing. A preset preserves the settings separately from the rendered archive.

## Recover a photo selection

When the library closes without sending a file, dismiss **Open** with the upper-right × or choose **Photos** again. If a loading message remains after a native picker disappears, tap **× Cancel**. The editor stops waiting. Use the system’s cancel control if the picker is still visible. Try **Files from the browser** while a native selection is pending.

Tap the status strip or open **••• → Diagnostics**. Choose **Copy log** or **Save log to Files**. The panel displays the actual location. An existing installation can still use the earlier DwarfMini archive. Check the log for private filenames and paths before sharing it.
