import subprocess
import unittest
from unittest.mock import patch

from fontTools.ttLib import TTFont
from PIL import ImageFont

from scripts.fonts import FontFace, FontSet


class FontTests(unittest.TestCase):
    def require_font(self, pattern):
        names = subprocess.check_output(
            ["fc-list", "-f", "%{family}\n", pattern], text=True
        )
        if not any(name.split(",")[0].lstrip(".").casefold() != "lastresort"
                   for name in names.splitlines()):
            self.skipTest(f"No installed font matching {pattern}")

    def test_auto_selection(self):
        for text in ("print(42)", "|中文|"):
            with self.subTest(text=text):
                fonts = FontSet(text, None, 24)
                self.assertIsInstance(fonts.primary, FontFace)
                self.assertGreater(sum(fonts.primary.getmetrics()), 0)
                self.assertEqual(fonts.primary.size, 24)
                self.assertIs(fonts.for_char("A"), fonts.primary)

    def test_prefers_menlo(self):
        self.require_font(":family=Menlo")
        latin = FontSet("print(42)", None, 24).primary
        self.assertEqual(latin.getname()[0], "Menlo")

    def test_prefers_sarasa_and_double_cell_width(self):
        self.require_font(":family=Sarasa Mono SC")
        mixed = FontSet("|中文|", None, 24).primary
        self.assertEqual(mixed.getname()[0], "Sarasa Mono SC")
        self.assertAlmostEqual(mixed.getlength("|中文|"), mixed.getlength("|ABCD|"), delta=0.1)

    def test_collection_uses_matching_face(self):
        rows = subprocess.check_output([
            "fc-list", "-f", "%{file}\t%{index}\t%{family}\n",
            ":family=Sarasa Mono SC:style=Regular",
        ], text=True)
        for row in rows.splitlines():
            path, index, _ = row.split("\t")
            if path.lower().endswith(".ttc") and int(index) > 0:
                if ImageFont.truetype(path, 20, index=int(index)).getname()[1] == "Regular":
                    break
        else:
            self.skipTest("Sarasa Mono SC Regular collection unavailable")
        with patch("scripts.fonts.subprocess.check_output", return_value=row):
            font = FontSet("中", "SARASA MONO SC", 20).primary
        self.assertEqual(font.index, int(index))
        self.assertEqual(font.getname(), ("Sarasa Mono SC", "Regular"))

    def test_explicit_font_and_fallback(self):
        self.require_font(":family=Menlo")
        self.require_font(":charset=4e2d")
        fonts = FontSet("A中", "Menlo", 21)
        self.assertEqual(fonts.primary.getname()[0], "Menlo")
        self.assertIs(fonts.for_char("A"), fonts.primary)
        fallback = fonts.for_char("中")
        self.assertIsNot(fallback, fonts.primary)
        self.assertEqual(fallback.size, 21)
        with TTFont(fallback.path, fontNumber=fallback.index) as face:
            self.assertIn(ord("中"), face.getBestCmap())
        self.assertIs(fonts.for_char("中"), fallback)
        self.assertIs(fonts.for_char("B"), fonts.primary)

    def test_missing_glyph_warns_once(self):
        fonts = FontSet("A", None, 20)
        with self.assertWarnsRegex(UserWarning, "U\\+10FFFF") as caught:
            for _ in range(2):
                self.assertIs(fonts.for_char("\U0010ffff"), fonts.primary)
        self.assertEqual(len(caught.warnings), 1)

    def test_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, "MissingFontXYZ"):
            FontSet("hello", "MissingFontXYZ", 20)
        fonts = FontSet("hello", None, 20)
        for char in ("", "ab"):
            with self.assertRaises(ValueError):
                fonts.for_char(char)
