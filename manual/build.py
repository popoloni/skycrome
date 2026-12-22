"""Build and check the English Skycrome guide without running the editor."""
import argparse
import hashlib
import io
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

import pymupdf
from PIL import Image, ImageChops, ImageStat
from pypdf import PdfReader

from content import chapters, pages
from layout import ASSETS, ROOT, N, W, H, draw


DEFAULT_OUTPUT = ROOT.parent / "build" / "Skycrome_Guide_3_1_3.pdf"


def png_data(path, width, height):
    """Reuse the original PNG deflate stream for 8-bit RGB, non-interlaced sources."""
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n"), path
    assert struct.unpack_from(">2I5B", data, 16) == (width, height, 8, 2, 0, 0, 0), path
    offset = 8
    chunks = []
    while offset < len(data):
        size, tag = struct.unpack_from(">I4s", data, offset)
        if tag == b"IDAT":
            chunks.append(data[offset + 8 : offset + 8 + size])
        offset += size + 12
    return b"".join(chunks)


def jpeg_stream(path):
    """Compress RGB photos and screenshots at their native dimensions and chroma resolution."""
    with Image.open(path) as image:
        buffer = io.BytesIO()
        quality = 95 if path.parent.name == "panels" else 93
        image.save(buffer, "JPEG", quality=quality, subsampling=0, optimize=True)
        return buffer.getvalue()


def compress(source, output, compact=False):
    """Use the smallest eligible stream for each picture."""
    assets = {}
    for path in sorted(ASSETS.glob("*/*.png")):
        with Image.open(path) as im:
            assert im.mode == "RGB", path
            assets[hashlib.sha256(im.tobytes()).digest()] = path

    before = {}
    jpeg_refs = set()
    with pymupdf.open(source) as doc:
        for page in doc:
            for ref, _, width, height, *_ in page.get_images():
                if ref in before:
                    continue
                digest = hashlib.sha256(doc.xref_stream(ref)).digest()
                before[ref] = digest
                stream = png_data(assets[digest], width, height)
                size = len(doc.xref_stream_raw(ref))
                if compact:
                    jpg = jpeg_stream(assets[digest])
                    if len(jpg) < min(size, len(stream)):
                        doc.update_stream(ref, jpg, compress=False)
                        doc.xref_set_key(ref, "Filter", "/DCTDecode")
                        jpeg_refs.add(ref)
                        continue
                if len(stream) < size:
                    doc.update_stream(ref, stream, compress=False)
                    doc.xref_set_key(ref, "Filter", "/FlateDecode")
                    doc.xref_set_key(
                        ref, "DecodeParms",
                        f"<< /Colors 3 /Columns {width} /BitsPerComponent 8 /Predictor 15 >>",
                    )
        doc.save(output, no_new_id=True)

    with pymupdf.open(output) as doc:
        for ref, digest in before.items():
            if ref in jpeg_refs:
                with Image.open(assets[digest]) as original:
                    pix = pymupdf.Pixmap(doc, ref)
                    assert (pix.width, pix.height) == original.size and pix.n == 3, ref
                    decoded = Image.frombytes("RGB", original.size, pix.samples)
                    difference = ImageChops.difference(original, decoded)
                    assert max(ImageStat.Stat(difference).rms) < 5, ref
            else:
                assert hashlib.sha256(doc.xref_stream(ref)).digest() == digest, ref
    print(f"Verified {len(before) - len(jpeg_refs)} lossless images and {len(jpeg_refs)} JPEGs.")


def navigation(path):
    """Resolve actual PDF destinations to page numbers using a second reader."""
    reader = PdfReader(path, strict=True)
    by_ref = {p.indirect_reference.idnum: n for n, p in enumerate(reader.pages, 1)}
    result = []
    for n, page in enumerate(reader.pages, 1):
        links = [a.get_object() for a in page["/Annots"]]
        assert all(a["/Subtype"] == "/Link" for a in links), n
        targets = [by_ref[a["/Dest"][0].idnum] for a in links]
        if n == 1:
            assert targets == [5, 11, 19, 38, 2, 46]
        elif n == 2:
            assert set(range(3, N + 1)) <= set(targets)
        elif n == N:
            assert targets[-2:] == [1, 2]
        else:
            assert targets[-4:] == [1, 2, max(i for i in chapters if i <= n), n + 1], n
        result.append([(tuple(a["/Rect"]), target) for a, target in zip(links, targets)])
    return result


def verify(path):
    links = navigation(path)
    with pymupdf.open(path) as doc:
        assert len(doc) == N
        assert set(row[2] for row in doc.get_toc()) == set(range(1, N + 1))
        for page in doc:
            assert page.rect == pymupdf.Rect(0, 0, W, H)
            assert len(links[page.number]) == len(page.get_links())
            assert "\ufffd" not in page.get_text()
            for block in page.get_text("blocks"):
                if block[-1] == 0:
                    assert page.rect.contains(pymupdf.Rect(block[:4])), page.number + 1
        for n, title, _, intro, steps, note, tag in pages:
            text = " ".join(doc[n - 1].get_text().split())
            for label in [title, intro, *[s for pair in steps for s in pair], note, tag]:
                assert " ".join(label.split()) in text, (n, label)
        print(f"Checked {N} pages, {len(doc.get_toc())} bookmarks and {sum(map(len, links))} links.")


def compare(output, reference):
    assert navigation(output) == navigation(reference), "Link destination or rectangle changed"
    with pymupdf.open(output) as actual, pymupdf.open(reference) as expected:
        assert len(actual) == len(expected)
        assert actual.get_toc() == expected.get_toc(), "Bookmarks changed"
        for n, (page, ref) in enumerate(zip(actual, expected), 1):
            assert page.get_text() == ref.get_text(), f"Different text on page {n}"
            assert page.get_pixmap().digest == ref.get_pixmap().digest, f"Different pixels on page {n}"
    print(f"All {N} pages match {reference.name} at 72 dpi, including text and navigation.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="Destination PDF path")
    parser.add_argument("--compare", type=Path, help="Require a visual match with this reference PDF")
    parser.add_argument("--compact", action="store_true", help="Allow high-quality JPEG compression")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Use normal Python mode so all build checks run.")
    output = args.output.resolve()
    if output.suffix.lower() != ".pdf":
        parser.error("The output must be a PDF file.")
    if args.compare and output == args.compare.resolve():
        parser.error("The comparison file and the output must be separate files.")

    # Use the cover date to keep PDF metadata stable when rebuilding the same edition.
    os.environ.setdefault("SOURCE_DATE_EPOCH", "1797897600")
    output.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=output.parent) as temp:
        draft = Path(temp) / "draft.pdf"
        checked = Path(temp) / "checked.pdf"
        draw(draft)
        compress(draft, checked, compact=args.compact)
        verify(checked)
        if args.compare:
            compare(checked, args.compare)
        checked.replace(output)
    print(f"Wrote {output} ({output.stat().st_size:,} bytes).")


if __name__ == "__main__":
    main()
