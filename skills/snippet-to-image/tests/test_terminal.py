import unittest

from scripts.parsers import THEMES, Span
from scripts.terminal import terminal_lines


class TerminalTests(unittest.TestCase):
    theme = THEMES["dark"]

    def rows(self, text, tab_size=4):
        return ["".join(s.text for s in row)
                for row in terminal_lines(text, self.theme, tab_size)]

    def test_cross_line_styles_and_selective_resets(self):
        text = ("\033[1;3;4;9;7;38;2;1;2;3;48;5;196mA\r\n\nB"
                "\033[22;24;27mC\033[0mD\n")
        red, rgb = (255, 0, 0), (1, 2, 3)
        self.assertEqual(terminal_lines(text, self.theme), [
            [Span("A", red, rgb, True, True, True, True)], [],
            [Span("B", red, rgb, True, True, True, True),
             Span("C", rgb, red, italic=True, strike=True),
             Span("D", self.theme.foreground)],
        ])

    def test_tabs_preserved_per_unedited_row(self):
        self.assertEqual(self.rows("\033[32m中\t2\r\nabc\rX\n\t\n"),
                         ["中\t2", "Xbc", "\t"])

    def test_overwrite_retains_styled_tail(self):
        text = "\033[1mhello\r\033[0mOK"
        fg = self.theme.foreground
        self.assertEqual(terminal_lines(text, self.theme),
                         [[Span("OK", fg), Span("llo", fg, bold=True)]])

    def test_progress_and_erase_modes(self):
        for text, expected in [
            ("[    ] 0%\r[==  ] 50%\rDone\033[K", "Done"),
            ("abcdef\rXY\033[0K", "XY"),
            ("abcdef\rXY\033[1K", "   def"),
            ("abcdef\rXY\033[2K!", "  !"),
            ("abc\r\033[2K", ""),
            ("a\b\bZ\r", "Z"),
        ]:
            with self.subTest(text=text):
                self.assertEqual(self.rows(text), [expected])

    def test_display_columns(self):
        self.assertEqual(self.rows("中X\rA"), ["A X"])
        self.assertEqual(self.rows("中\b!"), [" !"])
        self.assertEqual(self.rows("e\u0301X\b!"), ["e\u0301!"])
        self.assertEqual(self.rows("中\033[1m\tX\bY", 6), ["中    Y"])
        self.assertEqual(self.rows("abcdef\r\t!"), ["abcd!f"])
