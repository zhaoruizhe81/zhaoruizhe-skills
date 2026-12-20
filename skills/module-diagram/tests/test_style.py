import os
import sys
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts.diagram_style import Style, parse_style, text_width, vertical_lines


class StyleTests(unittest.TestCase):
    def test_defaults_are_frozen(self):
        style = parse_style({})
        self.assertEqual(style, Style())
        self.assertEqual((style.layout, style.page, style.background), ("classic", "natural", "white"))
        self.assertEqual((style.font_size, style.stroke_width, style.corner_radius), (14, 1.5, 2))
        self.assertEqual((style.level_gap, style.sibling_gap, style.group_gap), (40, 10, 34))
        self.assertEqual((style.margin, style.png_scale, style.font_path), (20, 1, None))
        with self.assertRaises(FrozenInstanceError):
            style.margin = 9

    def test_supported_options(self):
        for layout in ("horizontal", "compact", "left-right", "balanced", "auto"):
            self.assertEqual(parse_style({"layout": layout}).layout, layout)
        for page in ("a4-portrait", "a4-landscape", "a4-auto"):
            self.assertEqual(parse_style({"page": page}).page, page)
        for background in ("transparent", "#fA3", "#00Ff88"):
            self.assertEqual(parse_style({"background": background}).background, background)
        raw = {"font_family": "宋体, Noto Sans CJK SC, sans-serif", "font_size": 12.5,
               "stroke_width": 0.5, "corner_radius": 0, "level_gap": 0, "sibling_gap": 0,
               "group_gap": 0, "margin": 0, "png_scale": 4, "font_path": None}
        style = parse_style(raw)
        for key, value in raw.items():
            self.assertEqual(getattr(style, key), value)
        self.assertEqual(parse_style({"png_scale": 1.5}).png_scale, 1.5)

    def test_invalid_objects_and_unknown_fields(self):
        for raw in (None, [], "classic", {1: 10}, {"fontSize": 10}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_style(raw)

    def test_invalid_options_identify_the_field(self):
        invalid = {
            "layout": ([], "vertical"), "page": ({}, "a4"),
            "background": (None, "black", "#abcd", "#12345678", "#abg", 'white"/>'),
            "font_family": (False, "", " ", ",Arial", "宋体, ,serif", "Arial,", "Arial\n",
                            "A&B", "<font>", 'Arial" onload="x', "url(x)", "A;fill:red"),
            "font_path": (5, "", "  ", "a\x00b"),
            "font_size": (0,), "stroke_width": (0,), "png_scale": (0.99, 4.01),
        }
        for key, values in invalid.items():
            for value in values:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    parse_style({key: value})

    def test_reject_invalid_numbers_in_every_dimension(self):
        for key in ("font_size", "stroke_width", "corner_radius", "level_gap",
                    "sibling_gap", "group_gap", "margin", "png_scale"):
            for value in (None, False, True, "2", -1, float("nan"), float("inf"), 10**400):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, key):
                    parse_style({key: value})


class LabelTests(unittest.TestCase):
    def test_vertical_words_versions_and_han(self):
        self.assertEqual(vertical_lines("用户API V2.0管理"), ["用", "户", "API", "V2.0", "管", "理"])
        self.assertEqual(vertical_lines("Wi-Fi接入V2.1-beta_3"), ["Wi-Fi", "接", "入", "V2.1-beta_3"])
        self.assertEqual(vertical_lines("A12B，注册"), ["A12B", "，", "注", "册"])
        self.assertEqual(vertical_lines("Cafe\u0301系统"), ["Cafe\u0301", "系", "统"])

    def test_blank_labels_still_have_one_row(self):
        for label in ("", " \t\n"):
            self.assertEqual(vertical_lines(label), [" "])

    def test_estimates_without_pillow(self):
        with patch.dict(sys.modules, {"PIL": None}):
            style = Style()
            self.assertEqual(text_width("", style), 0.0)
            self.assertEqual(text_width("中文Ａ", style), 42.0)
            self.assertGreaterEqual(text_width("WMW", style), 42.0)
            self.assertGreater(text_width("www", style), text_width("iii", style))
            self.assertEqual(text_width("e\u0301", style), text_width("e", style))
            self.assertAlmostEqual(text_width("用户API", Style(font_size=28)),
                                   2 * text_width("用户API", style))

    def test_missing_pillow_explains_requirement(self):
        with patch.dict(sys.modules, {"PIL": None}), self.assertRaisesRegex(ValueError, "Pillow"):
            text_width("API", Style(font_path=__file__))

    def test_special_files_rejected_before_open(self):
        with tempfile.TemporaryDirectory() as directory:
            paths = [directory, os.devnull]
            if hasattr(os, "mkfifo"):
                fifo = Path(directory) / "pipe"
                os.mkfifo(fifo)
                paths.append(str(fifo))
            with patch("os.open", side_effect=AssertionError("opened a special file")):
                for path in paths:
                    with self.subTest(path=path), self.assertRaisesRegex(ValueError, "font_path.*regular file"):
                        text_width("API", Style(font_path=path))

    def test_recheck_descriptor_before_read(self):
        # Simulate replacement with a device between stat and open, without touching its data.
        device = os.stat(os.devnull)
        with patch.dict(sys.modules, {"PIL": SimpleNamespace(ImageFont=None)}), \
                patch("os.open", wraps=os.open) as opened, patch("os.fstat", return_value=device), \
                patch("os.read", side_effect=AssertionError("read a device")):
            with self.assertRaisesRegex(ValueError, "font_path.*regular file"):
                text_width("API", Style(font_path=__file__))
            if hasattr(os, "O_NONBLOCK"):
                self.assertTrue(opened.call_args[0][1] & os.O_NONBLOCK)

    def test_font_limit_and_growth(self):
        def truetype(source, size):
            self.assertEqual(source.read(), b"abcd")
            return SimpleNamespace(getlength=lambda label: 17)

        pillow = SimpleNamespace(ImageFont=SimpleNamespace(truetype=truetype))
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, {"PIL": pillow}), \
                patch("scripts.diagram_style._MAX_FONT_BYTES", 4):
            path = Path(directory) / "sample.ttf"
            style = Style(font_path=str(path))
            path.write_bytes(b"abcd")
            self.assertEqual(text_width("API", style), 17)
            path.write_bytes(b"abcde")
            with patch("os.read", side_effect=AssertionError("read an oversized file")):
                with self.assertRaisesRegex(ValueError, "font_path.*exceeds 4 bytes"):
                    text_width("API", style)

            # A growing file must be caught even if both stat calls reported a safe size.
            path.write_bytes(b"abcd")
            with patch("os.read", return_value=b"abcde") as read:
                with self.assertRaisesRegex(ValueError, "font_path.*size changed"):
                    text_width("API", Style(font_path=str(path), font_size=18))
                self.assertLessEqual(read.call_args[0][1], 5)

    def test_font_files(self):
        try:
            from PIL import ImageFont
        except ImportError:
            self.skipTest("Pillow is optional")
        for path in (Path(__file__), Path(__file__).with_suffix(".missing.ttf")):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "font_path"):
                text_width("API", Style(font_path=str(path)))

        candidates = ("/System/Library/Fonts/Supplemental/Arial.ttf",
                      "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf")
        path = next((name for name in candidates if Path(name).is_file()), None)
        if not path:
            self.skipTest("No known system font available")
        style = parse_style({"font_path": path, "font_size": 19})
        font = ImageFont.truetype(path, 19)
        self.assertAlmostEqual(text_width("Wi-Fi V2.0", style), font.getlength("Wi-Fi V2.0"))

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            nested = root / "fonts" / "nested"
            nested.mkdir(parents=True)
            (root / "alias").symlink_to(nested, target_is_directory=True)
            (nested.parent / "font.ttf").symlink_to(path)
            linked = root / "alias" / ".." / "font.ttf"
            linked_style = Style(font_path=str(linked), font_size=20)
            self.assertAlmostEqual(text_width("API", linked_style), ImageFont.truetype(path, 20).getlength("API"))


if __name__ == "__main__":
    unittest.main()
