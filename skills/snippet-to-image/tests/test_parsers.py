import unittest

from pygments.lexers import PythonLexer, TextLexer

from scripts.parsers import THEMES, Span, Theme, parse_lines


class ParserTests(unittest.TestCase):
    def test_themes(self):
        backgrounds = {
            "light": "ffffff", "paper": "f3f4f6", "dark": "111827",
            "ubuntu": "300a24", "graphite": "24292f", "navy": "0f172a", "bw": "000000",
        }
        self.assertEqual(THEMES.keys(), backgrounds.keys())
        for name, theme in THEMES.items():
            self.assertIsInstance(theme, Theme)
            self.assertEqual(theme.background, tuple(bytes.fromhex(backgrounds[name])))
            self.assertEqual(parse_lines("OK", theme), [[Span("OK", theme.foreground)]])
            self.assertNotEqual(theme.line_number, theme.background)

    def test_text_lexer_matches_plain_for_all_themes(self):
        text = "\t中文 OK\n\n  done\n"
        for name, theme in THEMES.items():
            with self.subTest(theme=name):
                self.assertEqual(parse_lines(text, theme, lexer=TextLexer()), parse_lines(text, theme))

    def test_preserves_layout(self):
        for mode in ({}, {"ansi": True}, {"lexer": PythonLexer(stripall=True, tabsize=8)}):
            for text, expected in [
                ("", [""]), ("\n", [""]), ("a\n", ["a"]), ("a\n\n", ["a", ""]),
                ("\r\n\t 中文  \r\n\n  x", ["", "\t 中文  ", "", "  x"]),
                (r"a\n\tb", [r"a\n\tb"]),
            ]:
                with self.subTest(mode=mode, text=text):
                    lines = parse_lines(text, THEMES["light"], **mode)
                    self.assertEqual(["".join(s.text for s in row) for row in lines], expected)

    def test_multiline_code(self):
        for theme in THEMES.values():
            first, second = parse_lines('return """abc\nxyz"""\n', theme, lexer=PythonLexer())
            self.assertNotEqual(first[0].fg, first[-1].fg)
            self.assertEqual(first[-1].fg, second[0].fg)
            self.assertNotEqual(first[-1].fg, theme.background)

    def test_ansi_continuation_and_reset(self):
        theme = THEMES["dark"]
        first, second = parse_lines("\033[32mOK\n\tOK\033[0m done\n", theme, ansi=True)
        red, green, blue = first[0].fg
        self.assertGreater(green, max(red, blue))
        self.assertEqual(second, [Span("\tOK", first[0].fg), Span(" done", theme.foreground)])

    def test_reverse_and_default_colors(self):
        theme = THEMES["navy"]
        text = "\033[7mA\033[38;2;1;2;3;48;5;196mB\033[27;39;49mC"
        self.assertEqual(parse_lines(text, theme, ansi=True), [[
            Span("A", theme.background, theme.foreground),
            Span("B", (255, 0, 0), (1, 2, 3)),
            Span("C", theme.foreground),
        ]])
