"""Offline comparison checks with generated color patches only."""

import base64
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from training.vespera.build_blind import build


class BlindViewerTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "review.html"
        self.key = self.root / "private.json"
        self.order = {"3": "red", "2": "green", "1": "blue"}
        record = {"key": "demo", "sha256": "a" * 64, "group": "test",
                  "title": "</script><img src=x onerror=alert(1)>", "recipe": "secret-parameter"}
        self.manifest = {"batch": "trial-1", "labels": {"demo": self.order}, "files": [record]}
        self.render = self.root / "renders" / "demo"
        self.render.mkdir(parents=True)
        for label in self.order.values():
            Image.new("RGB", (10, 8), label).save(self.render / (label + ".png"))

    def generate(self):
        self.key.write_text(json.dumps(self.manifest), encoding="utf-8")
        build(self.key, self.render.parent, self.out)
        return self.out.read_text(encoding="utf-8")

    def test_blind_order_and_script_safety(self):
        html = self.generate()
        self.assertIn("skycrome-blind-v1", html)
        self.assertNotIn("secret-parameter", html)
        self.assertNotIn("</script><img", html)
        self.assertNotIn('"blue"', html)
        data = json.loads(re.search(r"const data=(.*), el=id", html).group(1))
        self.assertEqual(data[0]["title"], self.manifest["files"][0]["title"])
        self.assertEqual(data[0]["dims"], [10, 8])
        patches = re.findall(r'id="demo-(\d)">data:image/jpeg;base64,([^<]+)', html)
        self.assertEqual([slot for slot, _ in patches], ["1", "2", "3"])
        for slot, payload in patches:
            with Image.open(io.BytesIO(base64.b64decode(payload))) as im:
                rgb = im.getpixel((0, 0))
                self.assertEqual(rgb.index(max(rgb)), 3 - int(slot))

    def test_reject_unsafe_paths_or_repeated_variants(self):
        for value in ("../../private", "other/sub", "foo\\bar", "red"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.order["1"] = value
                self.generate()
        self.assertFalse(self.out.exists())

    def test_reject_misaligned_variants(self):
        Image.new("RGB", (8, 8)).save(self.render / "red.png")
        with self.assertRaisesRegex(ValueError, "dimensions"):
            self.generate()
        self.assertFalse(self.out.exists())

    def test_reject_unsafe_stem(self):
        self.manifest["files"][0]["key"] = '../demo'
        with self.assertRaises(ValueError):
            self.generate()

    def test_existing_file_is_preserved(self):
        self.out.write_text("existing", encoding="utf-8")
        with self.assertRaises(FileExistsError):
            self.generate()
        self.assertEqual(self.out.read_text(encoding="utf-8"), "existing")
