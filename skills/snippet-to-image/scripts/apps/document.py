"""Shared document types, palettes and view factory. No application imports."""
from __future__ import annotations

from dataclasses import dataclass

from pygments.style import Style
from pygments.styles.monokai import MonokaiStyle
from pygments.token import Comment, Error, Keyword, Name, Number, Operator, String, Token
from rich.terminal_theme import TerminalTheme

from scripts.apps.registry import CODE, LOG, ViewSpec


RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Preset:
    background: RGB
    foreground: RGB
    line_number: RGB
    palette: TerminalTheme
    font_size: int
    line_gap: int
    fonts: tuple[str, ...]
    code_style: type[Style]
    default_lexer: str | None = None


def register_document(registry, app, views, *, prompt=True, mysql_table=True, rules=None):
    for view in views:
        modes = CODE if view == 'editor' else LOG
        if view == 'terminal' and mysql_table:
            modes += ('mysql_table',)
        registry.add(ViewSpec(app, view, modes=modes, prompt=view == 'terminal' and prompt, rules=rules))


def preset(background: str, foreground: str, line_number: str, ansi: str,
           font_size: int, line_gap: int, fonts: tuple[str, ...],
           code_style: type[Style] = MonokaiStyle, default_lexer: str | None = None) -> Preset:
    bg, fg, gutter = (tuple(bytes.fromhex(s)) for s in (background, foreground, line_number))
    colors = [tuple(bytes.fromhex(s)) for s in ansi.split()]
    palette = TerminalTheme(bg, fg, colors[:8], colors[8:])
    return Preset(bg, fg, gutter, palette, font_size, line_gap, fonts, code_style, default_lexer)


# Keil and VS Code share the light token colors.
class VSCodeLightStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Comment: "#008000", Keyword: "#0000ff",
        Keyword.Type: "#267f99", Keyword.Namespace: "#af00db",
        Operator.Word: "#0000ff", Name: "#001080", Name.Class: "#267f99",
        Name.Function: "#795e26", Name.Builtin: "#795e26", Name.Tag: "#800000",
        String: "#a31515", String.Escape: "#ee0000", Number: "#098658",
        Error: "#cd3131",
    }


class DarculaStyle(Style):
    background_color = "#2b2b2b"
    styles = {
        Token: "#a9b7c6", Comment: "#808080", Keyword: "#cc7832",
        Operator.Word: "#cc7832", Name.Function: "#ffc66d", String: "#6a8759",
        Number: "#6897bb", Error: "#ff6b68",
    }


# ANSI order, normal row followed by bright row.
# IntelliJ IDEA DefaultColorSchemesManager.xml, Darcula CONSOLE_*_OUTPUT.
DARCULA = """
000000 f0524f 5c962c a68a0d 3993d4 a771bf 00a3a3 808080
595959 ff4050 4fc414 e5bf00 1fb0ff ed7eed 00e5e5 ffffff
"""
DARK = """
000000 cd3131 0dbc79 e5e510 2472c8 bc3fbc 11a8cd e5e5e5
666666 f14c4c 23d18b f5f543 3b8eea d670d6 29b8db ffffff
"""
LIGHT = """
000000 cd3131 00bc00 949800 0451a5 bc05bc 0598bc 555555
666666 cd3131 14ce14 b5ba00 0451a5 bc05bc 0598bc a5a5a5
"""
WINDOWS = """
000000 800000 008000 808000 000080 800080 008080 c0c0c0
808080 ff0000 00ff00 ffff00 0000ff ff00ff 00ffff ffffff
"""

EDITOR = ('Consolas', 'Menlo', 'DejaVu Sans Mono')
CONSOLE = ('Consolas', 'Lucida Console', 'Courier New')
SYSTEM_FONTS = {
    'windows': CONSOLE,
    'linux': ('Ubuntu Mono', 'DejaVu Sans Mono', 'Liberation Mono'),
    'macos': ('Menlo', 'Monaco', 'SF Mono'),
}
JETBRAINS_CONSOLE = preset('2b2b2b', 'bbbbbb', '606366', DARCULA, 14, 2, ('JetBrains Mono', *EDITOR), DarculaStyle)
WINDOWS_CONSOLE = preset('000000', 'c0c0c0', '808080', WINDOWS, 16, 0, CONSOLE)


def jetbrains_fonts(system):
    return ('JetBrains Mono', *SYSTEM_FONTS[system])
