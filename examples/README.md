# Five deep-sky photographs

Follow pages 38–47 of the [English manual](../docs/Skycrome_Guide_3_2_0_beta6.pdf) or [Italian manual](../docs/Skycrome_Manuale_3_2_0_beta6.pdf) with these inputs and Skycrome renders. Open a picture at full size to inspect the small stars. The Orion preview links to the linear TIFF.

| Target and settings | Input | Skycrome result |
|---|:---:|:---:|
| **Monkey Head Nebula**<br>NGC 2174 · pp. 38–39<br>[Six manual adjustments](NGC2174/recipe.json) | [<img src="../mobile-app/demo/NGC2174.png" width="300" alt="Monkey Head in a dense star field">](../mobile-app/demo/NGC2174.png) | [<img src="NGC2174/final.png" width="300" alt="Red cloud with reduced stars">](NGC2174/final.png) |
| **Triangulum Galaxy**<br>M33 · pp. 40–41<br>[Galaxy recipe](M33/recipe.json) | [<img src="M33/input.jpg" width="300" alt="Triangulum in a noisy sky">](M33/input.jpg) | [<img src="M33/final.png" width="300" alt="M33 nucleus and spiral arms">](M33/final.png) |
| **Cone Nebula**<br>NGC 2264 · pp. 42–43<br>[Mixed light recipe](NGC2264/recipe.json) | [<img src="NGC2264/input.webp" width="300" alt="Cone Nebula and cluster">](NGC2264/input.webp) | [<img src="NGC2264/final.png" width="300" alt="Dark cone against red emission">](NGC2264/final.png) |
| **Jellyfish Nebula**<br>IC 443 · pp. 44–45<br>[Filament recipe](IC443/recipe.json) | [<img src="IC443/input.webp" width="300" alt="Jellyfish arc beside a bright star">](IC443/input.webp) | [<img src="IC443/final.png" width="300" alt="Filaments after reducing the bright halo">](IC443/final.png) |
| **Orion and Horsehead**<br>M42 · pp. 46–47<br>[Mosaic recipe](M42/recipe.json)<br>[16-bit TIFF](M42/input.tif) | [<img src="M42/preview.jpg" width="200" alt="Linear mosaic with one global display stretch">](M42/input.tif) | [<img src="M42/final.png" width="200" alt="Orion above the Horsehead and Flame">](M42/final.png) |

## Try it in the editor

1. In **Open**, set the preview long edge to **2048 px**. Choose **Included demo** for the Monkey Head. For the other four fields, choose **Files** and open the corresponding input.
2. Start in **Auto Classic**. Keep the recommended profile and **Full processing**. For M33, NGC 2264, IC 443 and M42, tap the bookmark and choose the matching entry under **Example adjustments**. The app applies these extra settings when you select them.
3. For the Monkey Head, start with **Vivid nebula**. In **Details → Noise** set **Amount** to 90%, **Faint nebulosity** to 30% and **Sky only** to 25%. In **Light → Sky** set **Softness** to 25% and **Faint nebulosity** to 15%. In **Stars → Profile** set **Faint stars** to 35%.
4. Wait for **Processing complete** and compare **Final**, **Diffuse** and **Stars** at 100%. The split view places the input on the left.

The original Orion mosaic from a Vaonis Vespera Passenger was 3443 × 7226. The example TIFF stores Skycrome’s 976 × 2048 working image rounded to unsigned 16-bit samples. Its preview uses the editor’s global stretch for visibility. Use the TIFF for processing. The reference PNG here was rendered from this compact file. The full-resolution export screen on page 50 uses the original mosaic. This practice file can only export up to 976 × 2048.

## Replay from the repository root

Use the application’s Python environment with JPEG, WebP and TIFF support in Pillow. Each `recipe.json` contains the mobile engine settings for the adjacent photograph. The script reads it directly.

```sh
python examples/run.py M33
python examples/run.py all --check
```

The first command creates a dated export under `build/examples/` with the image, separate layers, comparison, star map and processing reports. Select any target ID from the table without spaces or use `all`. To change the destination, add `--output PATH`.

The second command processes all five images offline without retaining exports. It checks each field identification, adds the diffuse and star layers channel by channel, and compares the resulting RGB pixels with the saved PNG. The reference run used Python 3.12.16, NumPy 2.3.5 and Pillow 13.0.0. Different decoders or numerical libraries can affect exact pixel comparisons.
