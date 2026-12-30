"""Convert plain, syntax-highlighted and terminal text to unmeasured spans."""

from __future__ import annotations

from dataclasses import dataclass

from pygments.lexer import Lexer
from pygments.lexers import TextLexer
from pygments.styles.default import DefaultStyle
from pygments.styles.monokai import MonokaiStyle
from pygments.token import Token
from rich.terminal_theme import DEFAULT_TERMINAL_THEME, MONOKAI

from .terminal import iter_terminal, text_rows


RGB = tuple[int, int, int]


@dataclass(frozen=True)
class Theme:
    background: RGB
    foreground: RGB
    line_number: RGB

    @property
    def dark(self) -> bool:
        return sum(self.background) < sum(self.foreground)

    @property
    def palette(self):
        return MONOKAI if self.dark else DEFAULT_TERMINAL_THEME

    @property
    def code_style(self):
        return MonokaiStyle if self.dark else DefaultStyle


@dataclass(frozen=True)
class Span:
    text: str
    fg: RGB
    bg: RGB | None = None
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False


THEMES = {
    "light": Theme((255, 255, 255), (17, 24, 39), (107, 114, 128)),
    "dark": Theme((17, 24, 39), (249, 250, 251), (156, 163, 175)),
    "ubuntu": Theme((48, 10, 36), (238, 238, 236), (154, 149, 163)),
    "bw": Theme((0, 0, 0), (255, 255, 255), (163, 163, 163)),
    "navy": Theme((15, 23, 42), (248, 250, 252), (148, 163, 184)),
    "paper": Theme((243, 244, 246), (17, 24, 39), (107, 114, 128)),
    "graphite": Theme((36, 41, 47), (243, 244, 246), (156, 163, 175)),
}


def _code_lines(text: str, theme: Theme, lexer: Lexer) -> list[list[Span]]:
    style = theme.code_style
    default_color = style.style_for_token(Token)["color"]
    lines: list[list[Span]] = [[]]
    # Bypass lexer preprocessing, which can strip blank lines and expand tabs.
    for _, token, value in lexer.get_tokens_unprocessed(text):
        while token not in style.styles:
            token = token.parent
        colors = style.style_for_token(token)
        color = colors["color"]
        fg = theme.foreground if not color or color == default_color else tuple(bytes.fromhex(color))
        bg = tuple(bytes.fromhex(colors["bgcolor"])) if colors["bgcolor"] else None
        for index, part in enumerate(value.split("\n")):
            if index:
                lines.append([])
            if part:
                lines[-1].append(Span(part, fg, bg))
    if text.endswith("\n"):
        lines.pop()
    return lines


def iter_lines(
    text: str, theme: Theme, *, lexer: Lexer | None = None, ansi: bool = False, tab_size=4
):
    """Keep tabs and blank rows, treating a final newline as a terminator."""
    if ansi:
        if lexer is not None:
            raise ValueError("ansi and lexer are mutually exclusive")
        yield from iter_terminal(text, theme, tab_size)
        return
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if lexer is not None and not isinstance(lexer, TextLexer):
        yield from _code_lines(text, theme, lexer)
        return
    for row in text_rows(text):
        yield [Span(row, theme.foreground)] if row else []


def parse_lines(text: str, theme: Theme, **options) -> list[list[Span]]:
    return list(iter_lines(text, theme, **options))
