"""Replay a Skycrome guide recipe with the same Frame API as the mobile editor."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path[:0] = [str(ROOT / "mobile-app"), str(ROOT)]
from skymobile.model import Frame


INPUTS = {
    "NGC2174": ROOT / "mobile-app" / "demo" / "NGC2174.png",
    "M33": HERE / "M33" / "input.jpg",
    "NGC2264": HERE / "NGC2264" / "input.webp",
    "IC443": HERE / "IC443" / "input.webp",
    "M42": HERE / "M42" / "input.tif",
}


def replay(target, output, check):
    folder = HERE / target
    recipe = json.loads((folder / "recipe.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as work:
        frame = Frame.load(INPUTS[target], work, max_side=2048)
        info = frame.describe()
        if info["target"] != target:
            raise RuntimeError(f"Expected {target}, solver returned {info['target']!r}")
        print(f"{target} • {info['matches']} matches • {recipe['profile']}")
        products = dict(info["outputs"], layers=True, compare=True, solve=True)
        result = frame.render(recipe, products, work)
        if check:
            final, diffuse, stars = result[:3]
            rgb = np.asarray(final)
            # Use a wider accumulator so a channel overflow cannot wrap around.
            combined = np.asarray(diffuse, dtype=np.uint16) + np.asarray(stars)
            if not np.array_equal(combined, rgb):
                raise RuntimeError(f"{target} failed RGB layer reconstruction")
            with Image.open(folder / "final.png") as reference:
                if not np.array_equal(np.asarray(reference), rgb):
                    raise RuntimeError(f"{target} differs from its reference PNG")
            print(f"{target} passed both pixel checks")
        else:
            # Most samples are named input.*, so label their exports by object.
            frame.stem = target
            path, _, _ = frame.publish(recipe, products, work, result, output)
            print(f"Saved {path}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", nargs="?", choices=[*INPUTS, "all"], default="NGC2174")
    parser.add_argument("--check", action="store_true",
                        help="Check layer sums and reference pixels without saving an archive")
    parser.add_argument("--output", type=Path, default=ROOT / "build" / "examples",
                        help="Directory for dated archives (default build/examples)")
    args = parser.parse_args()
    targets = INPUTS if args.target == "all" else [args.target]
    for target in targets:
        replay(target, args.output, args.check)


if __name__ == "__main__":
    main()
