"""Wrap styled text on grapheme boundaries, then paginate the visual rows."""
from dataclasses import replace

from wcwidth import iter_graphemes, wcswidth


def wrap_line(line, limit, tab_size):
    text = ''.join(span.text for span in line)
    spans = iter(line)
    position = end = column = 0
    row = []
    chunk = []
    for glyph in iter_graphemes(text):
        while position >= end:
            if chunk:
                row.append(replace(span, text=''.join(chunk)))
                chunk.clear()
            span = next(spans)
            end += len(span.text)
        position += len(glyph)
        width = tab_size - column % tab_size if glyph == '\t' else max(0, wcswidth(glyph))
        if column and column + width > limit:
            if chunk:
                row.append(replace(span, text=''.join(chunk)))
                chunk.clear()
            yield row
            row = []
            column = 0
            if glyph == '\t':
                width = tab_size
        if glyph == '\t':
            width = min(width, limit)
            glyph = ' ' * width
        chunk.append(glyph)
        column += width
    if chunk:
        row.append(replace(span, text=''.join(chunk)))
    yield row


def pages(lines, output, split_lines):
    if not split_lines:
        yield 1, output, lines
        return
    for i in range(0, max(1, len(lines)), split_lines):
        name = f'{output.stem}-{i // split_lines + 1:03d}{output.suffix}'
        yield i + 1, output.with_name(name), lines[i:i + split_lines]
