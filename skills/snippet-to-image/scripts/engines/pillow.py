"""Measure each document once, keeping the query image alive only across its own pages."""
from contextlib import ExitStack
from functools import partial

from ..console_styles import style_console
from ..content.source import read_source_text
from ..core.output import Page
from ..fonts import FontSet
from ..grid import GRIDS, Grid, grid_fonts
from ..grid_data import parse_grid, selected_cell
from ..pages import pages, wrap_line
from ..parsers import parse_lines
from ..presets import font_candidates
from ..renderer import text_image
from ..sql_output import compose, message_lines
from ..sql_tables import mysql_table, parse_structure


def _fonts(visible, plan, families):
    req = plan.request
    size = max(1, round(plan.font_size * req.scale))
    if req.font is None:
        for family in families:
            try:
                return FontSet(visible, family, size)
            except ValueError:
                continue
    return FontSet(visible, req.font, size)


def _grid(plan, raw, suffix):
    req = plan.request
    parse = parse_structure if plan.spec.view == 'structure' else parse_grid
    headers, rows, numeric = parse(raw, suffix)
    selected = selected_cell(req.select_cell, headers, rows)
    fonts = _fonts(raw, plan, grid_fonts(plan.ui_os))
    return Grid(headers, rows, numeric, fonts, GRIDS[plan.preset], scale=req.scale,
                line_gap=plan.line_gap, tab_size=req.tab_size, max_columns=req.max_columns, selected=selected)


def _layout(lines, plan):
    req = plan.request
    visible = ''.join(span.text for line in lines for span in line)
    fonts = _fonts(visible, plan, font_candidates(plan.ui_os, plan.preset))
    if req.max_columns:
        lines = [row for line in lines for row in wrap_line(line, req.max_columns, req.tab_size)]
    return lines, fonts


def _text(plan):
    source = plan.source
    lines = parse_lines(source.text, plan.theme, lexer=source.lexer, ansi=source.ansi,
                        tab_size=plan.request.tab_size)
    if source.diagnostics:
        lines = style_console(lines, plan.preset)
    # Prompt paths never participate in escape decoding or terminal replay.
    if plan.prompt is not None:
        lines = parse_lines(plan.prompt, plan.theme) + (lines if source.text else [])
    return _layout(lines, plan)


def _combined(draw, query, plan, grid):
    with draw() as result:
        return compose(query, result, plan.theme, scale=plan.request.scale, grid=grid,
                       rule=GRIDS[plan.preset].rule)


def layout_pages(plan):
    req, theme = plan.request, plan.theme
    layout = dict(tab_size=req.tab_size, scale=req.scale, line_gap=plan.line_gap)
    with ExitStack() as stack:
        query = None
        result = plan.results[0] if plan.results else None
        if result:
            lines, fonts = _text(plan)
            query = stack.enter_context(text_image(lines, fonts, theme, line_numbers=req.line_numbers, **layout))
        raw = read_source_text(result) if result else plan.raw
        path = result or req.input
        suffix = path.suffix if path else ''
        grid = None
        if plan.spec.view == 'messages':
            lines, fonts = _layout(message_lines(raw, suffix, theme), plan)
        elif req.mysql_table:
            tables = mysql_table(*parse_grid(raw, suffix), max_columns=req.max_columns,
                                 tab_size=req.tab_size, split_lines=req.split_lines)
            fonts = _fonts(raw, plan, font_candidates(plan.ui_os, plan.preset))
            lines = [parse_lines(table, theme) for table in tables]
        elif plan.spec.view in ('result', 'structure'):
            grid = _grid(plan, raw, suffix)
            if query is not None:
                grid.fit_width(query.width)
            lines = grid.rows
        else:
            lines, fonts = _text(plan)

        page_size = 1 if req.mysql_table and req.split_lines else req.split_lines
        digits = len(str(sum(map(len, lines)) if req.mysql_table else len(lines)))
        next_line = 1
        for start, number, rows in pages(lines, page_size):
            if grid is not None:
                draw = partial(grid.image, rows, start)
            else:
                if req.mysql_table:
                    rows, start = rows[0], next_line
                    next_line += len(rows)
                draw = partial(text_image, rows, fonts, theme, **layout, start_line=start,
                               line_numbers=req.line_numbers and query is None, number_digits=digits)
            if query is not None:
                draw = partial(_combined, draw, query, plan, grid is not None)
            yield Page(number, draw)
