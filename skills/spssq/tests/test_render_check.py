import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageDraw

from spssq.errors import AppError
from spssq.render_check import verify
from spssq.spv_chart import write_chart


class RenderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.source = self.root / "counts.spv"
        self.png = self.root / "counts.png"
        write_chart(dict(title="Count", labels=["A", "B"], values=[2, 3], color="#167D89"), self.source)

    def draw(self, heights=(80, 120), *, alpha=255, baseline=0):
        image = Image.new("RGBA", (300, 200), "white")
        canvas = ImageDraw.Draw(image)
        canvas.text((80, 5), "Frequency", fill="black")
        for i, height in enumerate(heights):
            start = 30 + i * 115
            end = 170 - i * baseline
            canvas.rectangle((start, end - height + 1, start + 89, end), fill=(22, 125, 137, alpha))
        image.save(self.png)
        return image

    def test_proportional_bars(self):
        self.draw()
        result = verify(self.source, 2, self.png)
        self.assertTrue(result["bar_geometry_verified"])
        self.assertEqual(result["heights_px"], [80, 120])
        self.assertIn("text", result["unverified"])
        self.assertEqual(len(result["png_sha256"]), 64)

    def test_transparent_blank_incomplete_or_wrong_geometry(self):
        for changes in [
            {"alpha": 0},
            {"alpha": 120},
            {"baseline": 8},
            {"heights": (80,)},
            {"heights": (120, 80)},
            {"heights": (80, 105)},
        ]:
            with self.subTest(changes=changes), self.assertRaises(AppError):
                self.draw(**changes)
                verify(self.source, 2, self.png)
        for color in ["#ffffff", "#00000000", "#000000"]:
            Image.new("RGBA", (300, 200), color).save(self.png)
            with self.assertRaisesRegex(AppError, "空白"):
                verify(self.source, 2, self.png)
        self.draw()
        self.png.write_bytes(self.png.read_bytes()[:200])
        with self.assertRaises(AppError):
            verify(self.source, 2, self.png)

    def test_occluded_fill(self):
        image = self.draw()
        ImageDraw.Draw(image).rectangle((40, 130, 104, 155), fill="white")
        image.save(self.png)
        with self.assertRaises(AppError):
            verify(self.source, 2, self.png)

    def test_nonbar_records_only_nonblank_in_native_mode(self):
        source = self.root / "line.spv"
        write_chart(dict(title="Line", kind="line", x=[1, 2], y=[2, 3]), source)
        self.draw()
        with self.assertRaises(AppError):
            verify(source, 2, self.png)
        result = verify(source, 2, self.png, native=True)
        self.assertFalse(result["bar_geometry_verified"])
        self.assertIn("geometry", result["unverified"])

    def test_ibm_exports(self):
        package = Path(os.getenv("SPSSQ_DEMO", "dist/spssq-0.11-demo.zip"))
        if not package.is_file():
            self.skipTest("需要 0.11 原生导出图")
        with ZipFile(package) as archive:
            if "render/group.png" not in archive.namelist():
                self.skipTest("旧版样例不含原生导出图")
            for name, values in [
                ("group", [2, 3]),
                ("library", [1260, 945, 680, 1085]),
                ("labelled", [2, 3]),
            ]:
                with self.subTest(name=name):
                    spv = archive.extract("render/" + name + ".spv", self.root)
                    png = archive.extract("render/" + name + ".png", self.root)
                    result = verify(spv, 6, png)
                    self.assertEqual(result["values"], values)
                    self.assertTrue(result["bar_geometry_verified"])
