import unittest

from pygments.lexers import get_lexer_by_name
from pygments.style import Style
from rich.color import Color
from rich.terminal_theme import TerminalTheme

from scripts.presets import PRESETS


class PresetTests(unittest.TestCase):
    def test_render_defaults(self):
        self.assertEqual(set(PRESETS), {
            "navicat", "navicat-dark",
            "vscode-dark", "vscode-light", "cmd", "powershell", "ubuntu", "mysql", "python-idle", "idea",
        })
        for name, preset in PRESETS.items():
            with self.subTest(name=name):
                self.assertIsInstance(preset.palette, TerminalTheme)
                self.assertTrue(issubclass(preset.code_style, Style))
                self.assertIsInstance(preset.fonts, tuple)
                self.assertTrue(preset.fonts and all(font.strip() for font in preset.fonts))
                self.assertGreater(preset.font_size, 0)
                self.assertGreaterEqual(preset.line_gap, 0)
                self.assertNotIn(preset.background, (preset.foreground, preset.line_number))
                default = Color.default()
                self.assertEqual(default.get_truecolor(preset.palette), preset.foreground)
                self.assertEqual(default.get_truecolor(preset.palette, foreground=False), preset.background)
                for index in range(16):
                    self.assertEqual(len(Color.from_ansi(index).get_truecolor(preset.palette)), 3)

    def test_terminal_normal_and_bright_red(self):
        for name, normal, bright in [
            ("idea", "f0524f", "ff4050"),
            ("cmd", "800000", "ff0000"), ("powershell", "800000", "ff0000"),
            ("mysql", "800000", "ff0000"), ("ubuntu", "cc0000", "ef2929"),
        ]:
            with self.subTest(name=name):
                palette = PRESETS[name].palette
                self.assertEqual(bytes(Color.from_ansi(1).get_truecolor(palette)).hex(), normal)
                self.assertEqual(bytes(Color.from_ansi(9).get_truecolor(palette)).hex(), bright)

    def test_python_editor_colors(self):
        lexer = get_lexer_by_name("python")
        source = 'def greet():\n    return "hi"  # note'
        for name, expected in [
            ("idea", ["cc7832", "ffc66d", "6a8759", "808080"]),
            ("vscode-dark", ["569cd6", "dcdcaa", "ce9178", "6a9955"]),
            ("vscode-light", ["0000ff", "795e26", "a31515", "008000"]),
            ("python-idle", ["ff7700", "0000ff", "00aa00", "dd0000"]),
        ]:
            with self.subTest(name=name):
                style = PRESETS[name].code_style
                colors = {value: style.style_for_token(token)["color"]
                          for _, token, value in lexer.get_tokens_unprocessed(source)}
                self.assertEqual([colors[s] for s in ("def", "greet", "hi", "# note")], expected)
