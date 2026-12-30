"""Recognize diagnostics in plain PyCharm Run and Keil Build Output logs."""

from __future__ import annotations

import re
from dataclasses import replace

from .parsers import Span
from .presets import PRESETS


_EXIT = re.compile(r'Process finished with exit code (-?\d+)\b')
_FRAME = re.compile(r'File ".+", line \d+\b')
_EXCEPTION = re.compile(r'(?:[\w.]*?(?:Error|Exception)|KeyboardInterrupt|SystemExit|StopIteration)(?:$|:)')


def _pycharm(text):
    error = (255, 107, 104)
    status = _EXIT.match(text)
    if status:
        return (145, 145, 145) if status[1] == '0' else error
    if _FRAME.match(text):
        return (88, 157, 246)
    if text == 'Traceback (most recent call last):' or _EXCEPTION.match(text):
        return error


_SUMMARY = re.compile(r'\b(\d+) Error\(s\),\s*(\d+) Warning\(s\)', re.I)
_DIAGNOSTIC = re.compile(
    r'(?:^|:\s*|^\*{3}\s+)(?:fatal\s+)?(error|warning)(?=\s*:|\s+[a-z]*\d+)', re.I
)


def _keil(text):
    error, warning = (192, 0, 0), (170, 94, 0)
    summary = _SUMMARY.search(text)
    if summary:
        if summary[1] != '0':
            return error
        return warning if summary[2] != '0' else (0, 112, 0)
    diagnostic = _DIAGNOSTIC.search(text)
    if diagnostic:
        return error if diagnostic[1].lower() == 'error' else warning
    if text.startswith(('Build target ', 'Rebuild target ', 'Build Time Elapsed:')):
        return (0, 0, 160)


def iter_console(lines, preset: str | None):
    """Apply after plain log parsing, before adding prompts or wrapping lines."""
    color_for = {'pycharm': _pycharm, 'keil': _keil}.get(preset)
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
