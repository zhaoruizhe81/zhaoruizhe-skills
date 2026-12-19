"""Render a Navicat-style result set with fixed column widths across pages."""
from dataclasses import dataclass
from functools import lru_cache
from itertools import chain
from math import ceil

from PIL import Image, ImageDraw
from wcwidth import iter_graphemes, wcswidth

if __package__:
    from .renderer import paste_glyph, raster_glyph
else:
    from renderer import paste_glyph, raster_glyph


@dataclass(frozen=True)
class GridColors:
    body: str
    text: str
    header: str
    gutter: str
    muted: str
    rule: str
    selection: str


GRIDS = {
    'navicat': GridColors('#ffffff', '#202124', '#f0f1f3', '#f7f8f9', '#777d84', '#d5d8dc', '#2675d8'),
    'navicat-dark': GridColors('#252526', '#e5e5e5', '#37383b', '#303134', '#a1a5ac', '#494b50', '#225fb2'),
}


def grid_fonts(system):
    first = {'windows': 'Segoe UI', 'macos': 'Helvetica Neue', 'linux': 'Noto Sans'}
    return (first.get(system, 'Segoe UI'), 'Arial', 'Liberation Sans', 'DejaVu Sans')


def cell_lines(value, tab_size, limit):
    if value is None:
        return ['(NULL)']
    lines = []
    for line in value.replace('\r\n', '\n').replace('\r', '\n').split('\n'):
        if not limit and '\t' not in line:
            lines.append(line)
            continue
        parts, column = [], 0
        for glyph in iter_graphemes(line):
            width = tab_size - column % tab_size if glyph == '\t' else max(0, wcswidth(glyph))
            if limit and column and column + width > limit:
                lines.append(''.join(parts))
                parts, column = [], 0
                if glyph == '\t':
                    width = tab_size
            parts.append(' ' * width if glyph == '\t' else glyph)
            column += width
        lines.append(''.join(parts))
    return lines


class Grid:
    def __init__(self, headers, rows, numeric, fonts, colors, *, scale, line_gap,
                 tab_size, max_columns, selected):
        self.colors, self.numeric, self.selected = colors, numeric, selected
        self.rule = max(1, round(scale))
        size = fonts.primary.size
        self.pad = max(2, round(size * .55))
        self.vpad = max(1, round(size * .23))
        self.gap = round(line_gap * scale)
        self.ascent, self.descent = fonts.primary.getmetrics()

        @lru_cache(maxsize=max(16, min(4096, 4_000_000 // size ** 2)))
        def glyph_info(glyph):
            face = fonts.for_cluster(glyph)
            advance = size if fonts.is_color(face) else face.getlength(glyph)
            ink = raster_glyph(fonts, glyph, advance) if advance and glyph != ' ' else None
            return advance, ink

        self.glyph_info = glyph_info

        def convert(row):
            return [cell_lines(value, tab_size, max_columns) for value in row]

        self.header = convert(headers)
        self.rows = [convert(row) for row in rows]
        self.nulls = {(r, c) for r, row in enumerate(rows, 1)
                      for c, value in enumerate(row, 1) if value is None}
        widths = [3 * size] * len(headers)
        for row in chain([self.header], self.rows):
            for col, cell in enumerate(row):
                for line in cell:
                    widths[col] = max(widths[col], self.measure(line))
        digit_width = max(self.measure(digit) for digit in '0123456789')
        gutter = max(2 * size, digit_width * len(str(len(rows))) + 2 * self.pad)
        self.edges = [0, gutter + self.rule]
        for width in widths:
            self.edges.append(self.edges[-1] + width + 2 * self.pad + self.rule)

    def measure(self, text):
        width = 0
        for glyph in iter_graphemes(text):
            advance, ink = self.glyph_info(glyph)
            width += advance
            if ink:
                bitmap, _, dy = ink
                self.ascent = max(self.ascent, -dy)
                self.descent = max(self.descent, dy + bitmap.height)
        return ceil(width)

    def save(self, rows, start, output, dpi):
        colors, rule = self.colors, self.rule
        line_height = self.ascent + self.descent + self.gap
        page = [self.header, *rows]
        heights = [max(map(len, row)) * line_height + 2 * self.vpad + rule for row in page]
        width, height = self.edges[-1] + rule, sum(heights) + rule
        if width * height > 64_000_000:
            raise ValueError('grid exceeds 64 million pixels; use --split-lines or reduce --scale')
        with Image.new('RGB', (width, height), colors.rule) as image:
            draw = ImageDraw.Draw(image)
            top = 0
            for index, (row, height) in enumerate(zip(page, heights)):
                number = start + index - 1 if index else 0
                gutter = [str(number)] if number else ['']
                for col, lines in enumerate([gutter, *row]):
                    left, right = self.edges[col:col + 2]
                    bg = colors.header if not number else (colors.gutter if not col else colors.body)
                    fg = colors.muted if not col or (number, col) in self.nulls else colors.text
                    if self.selected == (number, col):
                        bg, fg = colors.selection, '#ffffff'
                    draw.rectangle((left + rule, top + rule, right - 1, top + height - 1), bg)
                    baseline = top + rule + (height - rule - len(lines) * line_height) // 2
                    baseline += self.ascent + self.gap // 2
                    for line in lines:
                        x = left + rule + self.pad
                        if not col or (number and self.numeric[col - 1]):
                            x = right - self.pad - self.measure(line)
                        for glyph in iter_graphemes(line):
                            advance, ink = self.glyph_info(glyph)
                            if ink:
                                paste_glyph(image, ink, round(x), baseline, fg)
                            x += advance
                        baseline += line_height
                top += height
            image.save(output, format='PNG', dpi=(dpi, dpi))
