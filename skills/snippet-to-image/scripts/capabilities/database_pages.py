"""Paginate exported records, not their wrapped text rows. Reuse measured columns and SQL."""
from ..content.source import read_source_text
from ..grid import GRIDS, Grid, grid_fonts
from ..grid_data import parse_grid, selected_cell
from ..pages import pages
from ..sql_output import message_lines, query_result
from ..sql_tables import MySQLPages, parse_structure


def mysql_pages(doc):
    plan, req = doc.plan, doc.plan.request
    suffix = req.input.suffix if req.input else ''
    tables = MySQLPages(*parse_grid(plan.raw, suffix), max_columns=req.max_columns,
                        tab_size=req.tab_size, split_lines=req.split_lines)
    fonts = doc.fonts(plan.raw)
    digits = len(str(tables.line_count)) if req.line_numbers else None
    start = 1
    for number, table in enumerate(tables, 1):
        rows = doc.literal_rows(table)
        block = doc.draw(rows, fonts, start_line=start, line_numbers=req.line_numbers, number_digits=digits)
        yield (number if req.split_lines else None), block
        start += len(rows)


def _grid_pages(doc, raw, suffix):
    plan, req = doc.plan, doc.plan.request
    parse = parse_structure if plan.spec.panel_flag == 'structure' else parse_grid
    headers, rows, numeric = parse(raw, suffix)
    selected = selected_cell(req.select_cell, headers, rows)
    fonts = doc.fonts(raw, grid_fonts(plan.ui_os))
    grid = Grid(headers, rows, numeric, fonts, GRIDS[plan.preset], scale=req.scale,
                line_gap=plan.line_gap, tab_size=req.tab_size, max_columns=req.max_columns, selected=selected)
    widths = None
    if doc.measure_grid and req.split_lines and len(grid.rows) > req.split_lines:
        widths = doc.measure_grid(grid.measure_block())
    for start, number, rows in pages(grid.rows, req.split_lines):
        yield number, grid.block(rows, start, widths=widths)


def panel_pages(doc):
    plan, req = doc.plan, doc.plan.request
    result = plan.results[0] if plan.results else None
    query = None
    if result:
        query = doc.draw(*doc.layout(doc.text_rows()), line_numbers=req.line_numbers)
    raw = read_source_text(result) if result else plan.raw
    path = result or req.input
    suffix = path.suffix if path else ''
    if plan.spec.panel_flag == 'messages':
        lines, fonts = doc.layout(message_lines(raw, suffix, plan.theme))
        blocks = doc.text_pages(lines, fonts, line_numbers=req.line_numbers and query is None)
    else:
        blocks = _grid_pages(doc, raw, suffix)
    for number, block in blocks:
        if plan.spec.panel_flag == 'messages':
            block['role'] = 'messages'
        if query is not None:
            block = query_result(query, block, req.scale, GRIDS[plan.preset].rule)
        yield number, block
