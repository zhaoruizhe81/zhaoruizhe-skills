"""Decode ANSI styles and replay horizontal terminal edits by display column."""

from __future__ import annotations

import re
from itertools import groupby
from typing import TYPE_CHECKING

from rich.ansi import AnsiDecoder
from rich.console import Console
from wcwidth import iter_graphemes, wcswidth

if TYPE_CHECKING:
    from .parsers import Span, Theme


_EDIT = re.compile(r"(\r|\x08|\x1b\[[012]?K)")
_BLANK = (" ", None)


def _edited_row(parts, decode, tab_size):
    cells = []
    cursor = 0

    def split_wide(column):
        # An empty glyph marks a continuation column. Clear both halves if cut.
        if 0 < column < len(cells) and cells[column][0] == "":
            cells[column - 1:column + 1] = [_BLANK, _BLANK]

    for part in parts:
        if part == "\r":
            cursor = 0
        elif part == "\b":
            cursor = max(0, cursor - 1)
        elif part in ("\x1b[K", "\x1b[0K"):
            split_wide(cursor)
            del cells[cursor:]
        elif part == "\x1b[1K":
            split_wide(cursor + 1)
            end = min(cursor + 1, len(cells))
            cells[:end] = [_BLANK] * end
        elif part == "\x1b[2K":
            cells.clear()
        elif part:
            for segment in decode(part):
                for glyph in iter_graphemes(segment.text):
                    if glyph == "\t":
                        cursor += tab_size - cursor % tab_size
                        continue
                    width = wcswidth(glyph)
                    if width <= 0:
                        continue
                    if cursor > len(cells):
                        cells.extend([_BLANK] * (cursor - len(cells)))
                    split_wide(cursor)
                    split_wide(cursor + width)
                    cells[cursor:cursor + width] = [(glyph, segment.style)] + [
                        ("", segment.style)
                    ] * (width - 1)
                    cursor += width

    for style, run in groupby(cells, key=lambda cell: cell[1]):
        yield "".join(glyph for glyph, _ in run), style


def text_rows(text: str):
    """Split on LF only, without copying the whole log into a list."""
    start = 0
    while True:
        end = text.find('\n', start)
        if end < 0:
            if not start or start < len(text):
                yield text[start:]
            return
        yield text[start:end]
        start = end + 1


def iter_terminal(text: str, theme: Theme, tab_size: int = 4):
    from .parsers import Span

    decoder = AnsiDecoder()
    console = Console()
    palette = theme.palette

    def decode(part):
        return decoder.decode_line(part).render(console)

    def span(value, style):
        fg, bg = theme.foreground, None
        if not style:
            return Span(value, fg)
        if style.color and not style.color.is_default:
            fg = tuple(style.color.get_truecolor(palette))
        if style.bgcolor and not style.bgcolor.is_default:
            bg = tuple(style.bgcolor.get_truecolor(palette, foreground=False))
        if style.reverse:
            fg, bg = bg or theme.background, fg
        return Span(value, fg, bg, bool(style.bold), bool(style.italic),
                    bool(style.underline), bool(style.strike))

    for row in text_rows(text.replace("\r\n", "\n")):
        parts = _EDIT.split(row)
        if len(parts) == 1:
            # Leave tabs intact for the renderer on rows without cursor edits.
            yield [span(s.text, s.style) for s in decode(row) if s.text]
        else:
            yield [span(value, style) for value, style in _edited_row(parts, decode, tab_size)]


def terminal_lines(text: str, theme: Theme, tab_size: int = 4) -> list[list[Span]]:
    return list(iter_terminal(text, theme, tab_size))
