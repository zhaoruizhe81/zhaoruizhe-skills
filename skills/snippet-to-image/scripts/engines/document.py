"""Shared typesetting primitives for ordinary documents and specialized paginators."""
from ..capabilities import database, terminal
from ..core.limits import scaled_font_size
from ..fonts import FontSet
from ..pages import pages, wrap_line
from ..parsers import iter_lines, parse_lines
from ..presets import font_candidates
from ..renderer import text_block


def _fonts(visible, plan, families):
    req = plan.request
    size = scaled_font_size(plan.font_size, req.scale)
    if req.font is None:
        for family in families:
            try:
                return FontSet(visible, family, size)
            except ValueError:
                continue
    return FontSet(visible, req.font, size)


def _wrapped(lines, req):
    if req.max_columns:
        return (row for line in lines for row in wrap_line(line, req.max_columns, req.tab_size))
    return lines


def _layout(lines, plan):
    req = plan.request
    visible = ''.join(span.text for line in lines for span in line)
    fonts = _fonts(visible, plan, font_candidates(plan.ui_os, plan.preset))
    if req.max_columns:
        lines = list(_wrapped(lines, req))
    return lines, fonts


def _text_rows(plan):
    return terminal.text_rows(plan, iter_lines)


class _Document:
    def __init__(self, plan, measure_grid):
        self.plan = plan
        self.measure_grid = measure_grid
        self.settings = dict(tab_size=plan.request.tab_size, scale=plan.request.scale, line_gap=plan.line_gap)

    def fonts(self, sample, families=None):
        if families is None:
            families = font_candidates(self.plan.ui_os, self.plan.preset)
        return _fonts(sample, self.plan, families)

    def text_rows(self):
        return _text_rows(self.plan)

    def literal_rows(self, text):
        return parse_lines(text, self.plan.theme)

    def wrapped(self, lines):
        return _wrapped(lines, self.plan.request)

    def layout(self, lines):
        return _layout(list(lines), self.plan)

    def draw(self, rows, fonts, **options):
        return text_block(rows, fonts, self.plan.theme, **self.settings, **options)

    def text_pages(self, lines, fonts, digits=None, *, line_numbers):
        if line_numbers and digits is None:
            digits = len(str(len(lines)))
        for start, number, rows in pages(lines, self.plan.request.split_lines):
            yield number, self.draw(rows, fonts, start_line=start, line_numbers=line_numbers, number_digits=digits)


def layout_pages(plan, measure_grid=None):
    doc = _Document(plan, measure_grid)
    if paginate := database.paginator(plan):
        yield from paginate(doc)
    else:
        layout = terminal.paged_log(doc) if terminal.streamable(plan) else doc.layout(doc.text_rows())
        yield from doc.text_pages(*layout, line_numbers=plan.request.line_numbers)
