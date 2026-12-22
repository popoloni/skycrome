"""Build a self-contained, private Vespera comparison without publishing the key.

python -m training.vespera.build_blind key.json renders review.html

The private key maps each TIFF stem to three variants in display order, e.g.
{"batch":"trial-1","labels":{"demo":{"1":"B","2":"A","3":"classic"}},
 "files":[{"key":"demo","group":"test","sha256":"<64 hex digits>"}]}.
Supply renders/<stem>/<variant>.png. Optional file fields are title, source
and dims (original and rendered [width,height]), xy (normalized focus), n.
Use a fresh batch ID for each new mapping to keep browser votes separate.
The generated HTML contains previews, identifiers and hashes. Keep it private.
"""

import argparse
import base64
import io
import json
from pathlib import Path
import re

from PIL import Image


def _safe_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]*", value):
        raise ValueError(f"Invalid stem or variant {value!r}")
    return value


def _metadata(record, dims):
    source = record.get("source", dims)
    xy = record.get("xy", [.5, .5])
    if not (isinstance(source, list) and len(source) == 2 and
            all(type(d) is int and d > 0 for d in source)):
        raise ValueError("Invalid source dimensions")
    if not (isinstance(xy, list) and len(xy) == 2 and
            all(type(d) in (float, int) and 0 <= d <= 1 for d in xy)):
        raise ValueError("Invalid normalized focus")
    if not re.fullmatch(r"[a-fA-F0-9]{64}", record["sha256"]):
        raise ValueError("Invalid SHA-256")
    # Keep the mapping, recipes and other private fields out of the viewer.
    return dict(key=record["key"], group=str(record["group"]), title=str(record.get("title", "")),
                source=source, dims=dims, xy=xy, sha256=record["sha256"], n=str(record.get("n") or ""))


def _preview(path, dims):
    with Image.open(path, formats=("PNG",)) as image:
        if dims is not None and dims != list(image.size):
            raise ValueError(f"Preview dimensions do not match for {path.name}")
        buf = io.BytesIO()
        image.convert("RGB").save(buf, "JPEG", quality=94, subsampling=0, optimize=True)
        return list(image.size), base64.b64encode(buf.getvalue()).decode("ascii")


def build(key_path, renders, output):
    """Write a new offline HTML file from a private key and three PNGs per item."""
    key = json.loads(Path(key_path).read_text(encoding="utf-8"))
    root = Path(renders).resolve(strict=True)
    batch, files, labels = key["batch"], key["files"], key["labels"]
    if not re.fullmatch(r"[a-zA-Z0-9_-]+(?:[.][a-zA-Z0-9_-]+)*", batch):
        raise ValueError("Invalid batch ID")
    stems = [_safe_id(f["key"]) for f in files]
    if not stems or len(set(stems)) != len(stems) or set(stems) != set(labels):
        raise ValueError("Expected distinct files with matching labels")
    metadata, images = [], []
    for record in files:
        stem = record["key"]
        order = labels[stem]
        if set(order) != {"1", "2", "3"} or len(set(order.values())) != 3:
            raise ValueError(f"Expected three distinct variants for {stem}")
        dims = record.get("dims")
        for slot in ("1", "2", "3"):
            variant = _safe_id(order[slot])
            path = (root / stem / f"{variant}.png").resolve(strict=True)
            if root not in path.parents:
                raise ValueError("Preview path escapes renders directory")
            dims, jpeg = _preview(path, dims)
            images.append(f'<script type="application/octet-stream" id="{stem}-{slot}">'
                          f'data:image/jpeg;base64,{jpeg}</script>')
        metadata.append(_metadata(record, dims))

    # In a script block even a string containing a closing script tag ends the block.
    data = json.dumps(metadata, allow_nan=False).replace("<", r"\u003c")
    template = Path(__file__).with_name("blind.html").read_text(encoding="utf-8")
    page = template.replace("__PREFS__", json.dumps(batch)).replace("__IMAGES__", "\n".join(images))
    if Path(output).suffix.lower() != ".html":
        raise ValueError("Use an .html output file")
    with Path(output).open("x", encoding="utf-8") as handle:
        handle.write(page.replace("__DATA__", data, 1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("key")
    parser.add_argument("renders")
    parser.add_argument("output")
    args = parser.parse_args()
    build(args.key, args.renders, args.output)
