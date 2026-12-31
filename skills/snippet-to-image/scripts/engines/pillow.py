"""Measure each document once, keeping the query image alive only across its own pages."""
from contextlib import ExitStack
from functools import partial

from pygments.lexers import TextLexer

from ..console_styles import iter_console
from ..content.source import read_source_text
from ..core.limits import scaled_font_size
from ..core.output import Page
from ..fonts import FontSet, has_wide
from ..grid import GRIDS, Grid, grid_fonts
from ..grid_data import parse_grid, selected_cell
from ..pages import pages, wrap_line
from ..parsers import iter_lines, parse_lines
from ..presets import font_candidates
from ..renderer import text_image
from ..sql_output import compose, message_lines
from ..sql_tables import MySQLPages, parse_structure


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


def _grid(plan, raw, suffix):
    req = plan.request
    parse = parse_structure if plan.spec.view == 'structure' else parse_grid
    headers, rows, numeric = parse(raw, suffix)
    selected = selected_cell(req.select_cell, headers, rows)
    fonts = _fonts(raw, plan, grid_fonts(plan.ui_os))
    return Grid(headers, rows, numeric, fonts, GRIDS[plan.preset], scale=req.scale,
                line_gap=plan.line_gap, tab_size=req.tab_size, max_columns=req.max_columns, selected=selected)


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
    source = plan.source
    # Prompt paths never participate in escape decoding or terminal replay.
    if plan.prompt is not None:
        yield from iter_lines(plan.prompt, plan.theme)
        if not source.text:
            return
    lines = iter_lines(source.text, plan.theme, lexer=source.lexer, ansi=source.ansi,
                       tab_size=plan.request.tab_size)
    yield from iter_console(lines, plan.preset) if source.diagnostics else lines


def _paged_log(plan):
    """Preflight only the information shared by pages. Keep one decoder across page breaks."""
    req = plan.request
    sample = plan.prompt or ''
    if not has_wide(sample) and not plan.source.ansi:
        sample = plan.source.text
    # An ANSI cursor edit can erase the only wide character in the source.
    need_sample = plan.source.ansi and not plan.source.text.isascii() and not has_wide(sample)
    count = 0
    if need_sample or req.line_numbers:
        for row in _text_rows(plan):
            if need_sample:
                sample = next((span.text for span in row if has_wide(span.text)), '')
                need_sample = not sample
            if req.line_numbers:
                count += sum(1 for _ in wrap_line(row, req.max_columns, req.tab_size)) if req.max_columns else 1
            elif not need_sample:
                break
    fonts = _fonts(sample, plan, font_candidates(plan.ui_os, plan.preset))
    digits = len(str(count)) if req.line_numbers else None
    return _wrapped(_text_rows(plan), req), fonts, digits


def _combined(draw, query, plan, grid):
    with draw() as result:
        return compose(query, result, plan.theme, scale=plan.request.scale, grid=grid,
                       rule=GRIDS[plan.preset].rule)


def _mysql_pages(plan, layout):
    req = plan.request
    suffix = req.input.suffix if req.input else ''
    tables = MySQLPages(*parse_grid(plan.raw, suffix), max_columns=req.max_columns,
                        tab_size=req.tab_size, split_lines=req.split_lines)
    fonts = _fonts(plan.raw, plan, font_candidates(plan.ui_os, plan.preset))
    digits = len(str(tables.line_count)) if req.line_numbers else None
    start = 1
    for number, table in enumerate(tables, 1):
        rows = parse_lines(table, plan.theme)
        draw = partial(text_image, rows, fonts, plan.theme, **layout, start_line=start,
                       line_numbers=req.line_numbers, number_digits=digits)
        yield Page(number if req.split_lines else None, draw)
        start += len(rows)


def layout_pages(plan):
    req, theme = plan.request, plan.theme
    layout = dict(tab_size=req.tab_size, scale=req.scale, line_gap=plan.line_gap)
    if req.mysql_table:
        yield from _mysql_pages(plan, layout)
        return
    with ExitStack() as stack:
        query = None
        result = plan.results[0] if plan.results else None
        if result:
            lines, fonts = _layout(list(_text_rows(plan)), plan)
            query = stack.enter_context(text_image(lines, fonts, theme, line_numbers=req.line_numbers, **layout))
        raw = read_source_text(result) if result else plan.raw
        path = result or req.input
        suffix = path.suffix if path else ''
        grid = digits = None
        if plan.spec.view == 'messages':
            lines, fonts = _layout(message_lines(raw, suffix, theme), plan)
        elif plan.spec.view in ('result', 'structure'):
            grid = _grid(plan, raw, suffix)
            if query is not None:
                grid.fit_width(query.width)
            lines = grid.rows
        elif req.split_lines and (plan.source.lexer is None or isinstance(plan.source.lexer, TextLexer)):
            lines, fonts, digits = _paged_log(plan)
        else:
            lines, fonts = _layout(list(_text_rows(plan)), plan)

        if req.line_numbers and query is None and digits is None:
            digits = len(str(len(lines)))
        for start, number, rows in pages(lines, req.split_lines):
            if grid is not None:
                draw = partial(grid.image, rows, start)
            else:
                draw = partial(text_image, rows, fonts, theme, **layout, start_line=start,
                               line_numbers=req.line_numbers and query is None, number_digits=digits)
            if query is not None:
                draw = partial(_combined, draw, query, plan, grid is not None)
            yield Page(number, draw)
