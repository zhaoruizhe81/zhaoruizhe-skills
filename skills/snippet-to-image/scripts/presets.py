"""Approximate classic editor and terminal defaults for snippet rendering."""

from __future__ import annotations

from dataclasses import dataclass, replace

from pygments.style import Style
from pygments.styles.monokai import MonokaiStyle
from pygments.token import Comment, Error, Generic, Keyword, Name, Number, Operator, String, Token
from rich.terminal_theme import TerminalTheme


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


class VSCodeDarkStyle(Style):
    background_color = "#1e1e1e"
    styles = {
        Token: "#d4d4d4", Comment: "#6a9955", Keyword: "#569cd6",
        Keyword.Type: "#4ec9b0", Keyword.Namespace: "#c586c0",
        Operator.Word: "#569cd6", Name: "#9cdcfe", Name.Class: "#4ec9b0",
        Name.Function: "#dcdcaa", Name.Builtin: "#dcdcaa", Name.Tag: "#569cd6",
        String: "#ce9178", String.Escape: "#d7ba7d", Number: "#b5cea8",
        Error: "#f44747",
    }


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


class NavicatStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Keyword: "#0000ff", Keyword.Type: "#006699",
        Operator.Word: "#0000ff", Name.Function: "#800080", Name.Builtin: "#800080",
        Name.Quoted: "#004e75", String: "#a31515", Number: "#005f80",
        Comment: "#008000", Error: "#cc0000",
    }


class NavicatDarkStyle(Style):
    background_color = "#252526"
    styles = {
        Token: "#e0e0e0", Keyword: "#70b7ff", Keyword.Type: "#54c8bb",
        Operator.Word: "#70b7ff", Name.Function: "#d6a6ff", Name.Builtin: "#d6a6ff",
        Name.Quoted: "#9cdcfe", String: "#f1af84", Number: "#b5cea8",
        Comment: "#83b76b", Error: "#ff7676",
    }


class IDLEStyle(Style):
    background_color = "#ffffff"
    styles = {
        Token: "#000000", Comment: "#dd0000", Keyword: "#ff7700",
        Operator.Word: "#ff7700", Name.Builtin: "#900090",
        Name.Function: "#0000ff", Name.Class: "#0000ff", String: "#00aa00",
        Generic.Prompt: "#770000", Generic.Output: "#0000ff", Generic.Error: "#ff0000",
        Error: "#ff0000",
    }


# ANSI order, normal row followed by bright row.
# IntelliJ IDEA DefaultColorSchemesManager.xml, Darcula CONSOLE_*_OUTPUT.
_DARCULA = """
000000 f0524f 5c962c a68a0d 3993d4 a771bf 00a3a3 808080
595959 ff4050 4fc414 e5bf00 1fb0ff ed7eed 00e5e5 ffffff
"""
_DARK = """
000000 cd3131 0dbc79 e5e510 2472c8 bc3fbc 11a8cd e5e5e5
666666 f14c4c 23d18b f5f543 3b8eea d670d6 29b8db ffffff
"""
_LIGHT = """
000000 cd3131 00bc00 949800 0451a5 bc05bc 0598bc 555555
666666 cd3131 14ce14 b5ba00 0451a5 bc05bc 0598bc a5a5a5
"""
_WINDOWS = """
000000 800000 008000 808000 000080 800080 008080 c0c0c0
808080 ff0000 00ff00 ffff00 0000ff ff00ff 00ffff ffffff
"""
_TANGO = """
2e3436 cc0000 4e9a06 c4a000 3465a4 75507b 06989a d3d7cf
555753 ef2929 8ae234 fce94f 729fcf ad7fa8 34e2e2 eeeeec
"""

_EDITOR = ("Consolas", "Menlo", "DejaVu Sans Mono")
_CONSOLE = ("Consolas", "Lucida Console", "Courier New")

SYSTEM_FONTS = {
    'windows': _CONSOLE,
    'linux': ('Ubuntu Mono', 'DejaVu Sans Mono', 'Liberation Mono'),
    'macos': ('Menlo', 'Monaco', 'SF Mono'),
}


def font_candidates(system, preset):
    if not system or (system == 'windows' and preset == 'devcpp'):
        return PRESETS[preset].fonts if preset else ()
    fonts = SYSTEM_FONTS[system]
    return ('JetBrains Mono', *fonts) if preset in ('idea', 'pycharm') else fonts


def _preset(background: str, foreground: str, line_number: str, ansi: str,
            font_size: int, line_gap: int, fonts: tuple[str, ...],
            code_style: type[Style] = MonokaiStyle, default_lexer: str | None = None) -> Preset:
    bg, fg, gutter = (tuple(bytes.fromhex(s)) for s in (background, foreground, line_number))
    colors = [tuple(bytes.fromhex(s)) for s in ansi.split()]
    palette = TerminalTheme(bg, fg, colors[:8], colors[8:])
    return Preset(bg, fg, gutter, palette, font_size, line_gap, fonts, code_style, default_lexer)


_JETBRAINS_CONSOLE = _preset("2b2b2b", "bbbbbb", "606366", _DARCULA, 14, 2,
                             ("JetBrains Mono", *_EDITOR), DarculaStyle)
_WINDOWS_CONSOLE = _preset("000000", "c0c0c0", "808080", _WINDOWS, 16, 0, _CONSOLE)


PRESETS = {
    "navicat": _preset("ffffff", "000000", "808080", _LIGHT, 14, 2, _EDITOR,
                       NavicatStyle, default_lexer="mysql"),
    "navicat-dark": _preset("252526", "e0e0e0", "929292", _DARK, 14, 2, _EDITOR,
                            NavicatDarkStyle, default_lexer="mysql"),
    "idea": _JETBRAINS_CONSOLE,
    "pycharm": _JETBRAINS_CONSOLE,
    "keil": _preset("ffffff", "000000", "808080", _LIGHT, 13, 1,
                    ("Courier New", "Consolas", "Liberation Mono"), VSCodeLightStyle),
    "vscode-dark": _preset("1e1e1e", "d4d4d4", "858585", _DARK, 14, 3, _EDITOR, VSCodeDarkStyle),
    "vscode-light": _preset("ffffff", "000000", "237893", _LIGHT, 14, 3, _EDITOR, VSCodeLightStyle),
    "cmd": _WINDOWS_CONSOLE,
    "devcpp": replace(_WINDOWS_CONSOLE, fonts=("Consolas", "Lucida Console", "Sarasa Mono SC", "Courier New")),
    "powershell": _preset("012456", "eeedf0", "92aacf", _WINDOWS, 16, 0, _CONSOLE),
    "ubuntu": _preset("300a24", "eeeeec", "9a95a3", _TANGO, 15, 1,
                      SYSTEM_FONTS['linux']),
    "mysql": _preset("000000", "c0c0c0", "808080", _WINDOWS, 16, 0,
                     ("Sarasa Mono SC", *_CONSOLE)),
    "python-idle": _preset("ffffff", "000000", "808080", _LIGHT, 13, 1,
                           ("Courier New", "Courier", "Liberation Mono"), IDLEStyle),
}
