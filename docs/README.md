# Skycrome field guide

**[Open the illustrated manual](Skycrome_Guide_3_0_1.pdf)** · [Download the PDF](https://raw.githubusercontent.com/popoloni/skycrome/main/docs/Skycrome_Guide_3_0_1.pdf) · [Build from source](../manual/README.md) · [Example files](../examples/README.md)

Use the linked contents on page 2 and the **Contents** link at the bottom of each lesson. The 3.0.1 manual shows the Italian controls. In Skycrome 3.1.0, use **… → Language** to follow those screenshots in Italian or [switch to English](../LANGUAGES.md).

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

## Keep the right outputs

The standard PNG is the finished 8-bit view. Add **Diffuse and stars-only layers** to save a starless layer and the stellar contribution. Adding their RGB values once at 100% in the same encoding reconstructs the final image. A second Screen operation changes the blend.

**16-bit PNG** retains more tonal precision in a supported high-bit-depth rendering. **FITS master** is offered for linear FITS inputs. It holds processed linear RGB before display edits. Retain the original for future processing. A preset preserves the settings separately from the rendered archive.

## Recover a photo selection

When the library closes without sending a file, dismiss **Open** with the upper-right × or choose **Photos** again. If a loading message remains after a native picker disappears, tap **× Cancel**. The editor stops waiting. Use the system’s cancel control if the picker is still visible. Try **Files from the browser** while a native selection is pending.

Tap the status strip or open **••• → Diagnostics**. Choose **Copy log** or **Save log to Files**. The panel displays the actual location. An existing installation can still use the earlier DwarfMini archive. Check the log for private filenames and paths before sharing it.
