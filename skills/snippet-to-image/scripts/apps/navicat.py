"""Database view selection and the Windows query and console templates."""
import re

from wcwidth import iter_graphemes, wcswidth

from ..content.source import prepare_text, read_source_text, source_lexer
from ..grid_data import parse_grid, selected_cell
from ..presets import PRESETS
from .editor import label, names, settings, styled_lines
from .registry import TABS, WORKBENCH, Template, ViewSpec

DATABASE_VIEWS = {'result': 'grid', 'structure': 'structure', 'messages': 'messages'}


def _rules(view, values):
    if view == 'terminal':
        yield ('ansi', 'decode_escapes', 'os', 'lexer', 'sql_file'), 'is unsupported for raw session text'
    else:
        yield ('os',), 'is unsupported for a query. Use --ui-os windows'


def register(registry):
    raw = Template('Navicat', 'navicat', 'renderNavicat', console, lambda req: (600, 13))
    sql = Template('Navicat Query', 'navicat/query', 'renderNavicatQuery', query, lambda req: (1160, 14), min_width=640)
    options = (*TABS, 'connection', 'database', 'tables')
    registry.add(ViewSpec('navicat', 'terminal', raw, ('none', 'session'), ('width',), rules=_rules))
    registry.add(ViewSpec('navicat', 'query', sql, WORKBENCH, (*options, 'active_result'), rules=_rules))
    registry.add(ViewSpec('navicat', 'editor', sql, ('session', 'workspace'), options, rules=_rules), framed=True)
    registry.application('navicat', aliases=('navicat-dark',))


def database_view(request):
    """Normalize the old result flags and the bottom panel in query-result."""
    view = request.view
    legacy = next((name for name, flag in DATABASE_VIEWS.items() if getattr(request, flag)), None)
    if legacy and view and legacy != view:
        raise ValueError(f'--{DATABASE_VIEWS[legacy]} conflicts with --view {view}')
    query = view == 'query'
    if query and (request.ansi or request.mysql_table):
        raise ValueError('--view query takes SQL and optional exported grids')
    if (request.layout and not request.result) or (request.result and not request.layout and not query):
        raise ValueError('--layout query-result requires --result and vice versa')
    if request.layout and view and not query and view not in DATABASE_VIEWS:
        raise ValueError('--layout query-result expects --view result, structure or messages')
    panel = legacy or (view if view in DATABASE_VIEWS else None) or ('result' if request.layout and not query else None)
    if panel and (request.ansi or request.plain_text or request.mysql_table):
        raise ValueError('Navicat results require a grid, structure or messages')
    if request.sql_file and (request.ansi or request.plain_text or request.mysql_table
                             or (not request.layout and (panel or view not in (None, 'editor', 'query')))):
        raise ValueError('--sql-file requires SQL highlighting or --layout query-result')
    if panel or request.mysql_table or request.sql_file:
        if request.command is not None or request.decode_escapes:
            raise ValueError('SQL modes do not accept --command or --decode-escapes')
        if request.lexer and not (request.layout or request.sql_file):
            raise ValueError('--lexer requires code or a query-result layout')
    if request.select_cell is not None:
        if panel not in ('result', 'structure') and not (query and request.result):
            raise ValueError('--select-cell requires a result grid')
        if not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', request.select_cell):
            raise ValueError('--select-cell expects ROW,COL starting at 1')
    return panel


def query(plan, clock=None):
    req = plan.request
    if req.os:
        raise ValueError('Navicat query has no shell. Use --ui-os windows instead of --os')
    path = req.input or req.sql_file
    config = settings(plan, path.stem if path else '无标题')
    text = prepare_text(plan.raw, decode=req.decode_escapes)
    lexer = None if req.plain_text else source_lexer(req.lexer or 'mysql', path, text)
    config.update(dark=plan.preset == 'navicat-dark', code=styled_lines(text, PRESETS[plan.preset], lexer=lexer),
                  connection=label(req.connection if req.connection is not None else 'localhost', 'connection'),
                  database=label(req.database if req.database is not None else 'demo', 'database'),
                  tables=names(req.tables, 'tables') if req.tables is not None else [])
    active = req.active_result if req.active_result is not None else 1
    if (plan.results or req.active_result is not None) and not 1 <= active <= len(plan.results):
        raise ValueError('--active-result must select an existing --result file (first result is 1)')
    results = []
    for index, result in enumerate(plan.results, 1):
        try:
            headers, rows, numeric = parse_grid(read_source_text(result), result.suffix)
            selected = selected_cell(req.select_cell, headers, rows) if index == active else None
        except ValueError as exc:
            raise ValueError(f'--result {index} ({result.name}): {exc}') from exc
        results.append(dict(headers=headers, rows=rows, numeric=numeric, selected=selected))
    return dict(config, results=results, activeResult=active)


def console(plan, clock=None):
    request = plan.request
    if request.os or request.ansi or request.decode_escapes:
        raise ValueError('Navicat terminal takes a plain database transcript without --os, --ansi or --decode-escapes')
    if re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]', plan.raw):
        raise ValueError('Navicat terminal expects plain text. For ANSI logs use --preset mysql --ansi')
    text = plan.raw.replace('\r\n', '\n').replace('\r', '\n').removesuffix('\n')
    # Keep ASCII compact. Non-ASCII clusters carry their terminal width across the browser boundary.
    lines = [line if line.isascii() else [g if g.isascii() else (g, max(0, wcswidth(g)))
                                         for g in iter_graphemes(line)] for line in text.split('\n')]
    return dict(frame=plan.frame, dark=plan.preset == 'navicat-dark', width=plan.width,
                lines=lines, font=request.font,
                fontSize=plan.font_size, lineGap=plan.line_gap, tabSize=request.tab_size)
