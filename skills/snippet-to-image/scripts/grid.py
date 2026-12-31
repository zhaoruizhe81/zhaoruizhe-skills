"""Prepare Navicat result pages for measurement and layout in Chromium."""
from dataclasses import asdict, dataclass
from itertools import chain
from math import ceil

from .content.display import cell_lines
from .core import limits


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


class Grid:
    def __init__(self, headers, rows, numeric, fonts, colors, *, scale, line_gap,
                 tab_size, max_columns, selected):
        self.colors, self.numeric, self.selected = colors, numeric, selected
        self.rule = max(1, round(scale))
        self.font = fonts.primary
        size = self.font.size
        self.pad = max(2, round(size * .55))
        self.vpad = max(1, round(size * .23))
        self.gap = round(line_gap * scale)
        self.min_width = 0

        def convert(row):
            return [cell_lines(value, tab_size, max_columns) for value in row]

        self.header = convert(headers)
        self.rows = []
        self.nulls = set()
        for number, row in enumerate(rows, 1):
            self.rows.append(convert(row))
            self.nulls.update((number, c) for c, value in enumerate(row, 1) if value is None)

    def fit_width(self, width):
        self.min_width = max(self.min_width, ceil(width))

    def _metrics(self):
        return dict(kind='grid', font=self.font.getname()[0], size=self.font.size,
                    pad=self.pad, total=len(self.rows))

    def measure_block(self):
        """Send distinct display lines once, including lines on later pages."""
        samples = [dict.fromkeys(cell) for cell in self.header]
        for row in self.rows:
            for column, lines in zip(samples, row):
                for line in lines:
                    column[line] = None
        return dict(**self._metrics(), samples=list(map(list, samples)))

    def block(self, rows, start, *, widths=None):
        """Widths include the gutter and cell padding, but exclude all rules."""
        size, columns = self.font.size, len(self.header)
        if widths is None:
            # A lower bound until Chromium measures the text in the actual font.
            content_width = 2 * size + columns * (3 * size + 2 * self.pad)
        else:
            if len(widths) != columns + 1 or any(type(w) is not int or w <= 0 for w in widths):
                raise ValueError('Expected one positive pixel width per grid column including the gutter')
            content_width = sum(widths)
        width = max(self.min_width, content_width + (columns + 2) * self.rule)
        ascent, descent = self.font.getmetrics()
        line_height = ascent + descent + self.gap
        lines = sum(max(map(len, row)) for row in chain([self.header], rows))
        height = lines * line_height + (len(rows) + 1) * (2 * self.vpad + self.rule) + self.rule
        limits.check_canvas(width, height)

        # A standalone partial page can still be drawn without a separate measurement pass.
        data = self.measure_block() if widths is None and len(rows) < len(self.rows) else self._metrics()
        if self.nulls:
            rows = [[None if (r, c) in self.nulls else lines for c, lines in enumerate(row, 1)]
                    for r, row in enumerate(rows, start)]
        return dict(**data, header=self.header, rows=rows, start=start, numeric=self.numeric,
                    selected=self.selected, colors=asdict(self.colors), widths=widths,
                    minWidth=self.min_width, rule=self.rule, vpad=self.vpad, gap=self.gap,
                    lineHeight=line_height, ascent=ascent, height=height, maxPixels=limits.MAX_PIXELS)
