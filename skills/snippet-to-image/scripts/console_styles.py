"""Apply document diagnostics to unstyled console output."""

from __future__ import annotations

from dataclasses import replace

from scripts.parsers import Span
from scripts.presets import DIAGNOSTIC_COLORS, PRESETS


def iter_console(lines, preset: str | None):
    """Apply after plain log parsing, before adding prompts or wrapping lines."""
    color_for = DIAGNOSTIC_COLORS.get(preset)
    if color_for is None:
        yield from lines
        return
    foreground = PRESETS[preset].foreground
    for row in lines:
        # Only a single unstyled span is eligible. Keep preformatted rows intact.
        if len(row) == 1 and row[0] == Span(row[0].text, foreground):
            color = color_for(row[0].text.strip())
            if color:
                row = [replace(row[0], fg=color)]
        yield row


def style_console(lines: list[list[Span]], preset: str | None) -> list[list[Span]]:
    return list(iter_console(lines, preset))
