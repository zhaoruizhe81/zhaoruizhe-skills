"""Database view selection and the Windows query and console templates."""
import re

from wcwidth import iter_graphemes, wcswidth

from scripts.content.source import prepare_text, read_source_text, source_lexer
from scripts.grid_data import parse_grid, selected_cell
from scripts.sql_split import split_sql
from scripts.apps.editor import label, names, settings, styled_lines
from scripts.apps.registry import CODE, TABS, WORKBENCH, QueryInput, Template, ViewSpec
from .document import PRESETS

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
    registry.add(ViewSpec('navicat', 'editor', modes=CODE))
    for view, flag in DATABASE_VIEWS.items():
        registry.add(ViewSpec('navicat', view, panel_flag=flag, grid=view != 'messages'))
    registry.add(ViewSpec('navicat', 'terminal', raw, ('none', 'session'), ('width',),
                          modes=('plain_text',), rules=_rules))
    registry.add(ViewSpec('navicat', 'query', sql, WORKBENCH, (*options, 'active_result'), rules=_rules,
                          modes=CODE, query=QueryInput(split_sql, multiple=True), grid=lambda v: bool(v.get('result'))))
    registry.add(ViewSpec('navicat', 'editor', sql, ('session', 'workspace'), options, rules=_rules,
                          modes=CODE), framed=True)
    registry.application('navicat', aliases=('navicat-dark',), implicit=(*DATABASE_VIEWS, 'query'))


def panel(values):
    return next((name for name, flag in DATABASE_VIEWS.items() if values.get(flag)),
                'result' if values.get('layout') else None)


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
        raise ValueError('Navicat terminal expects plain text. For ANSI logs use --app mysql --frame none --ansi')
    text = plan.raw.replace('\r\n', '\n').replace('\r', '\n').removesuffix('\n')
    # Keep ASCII compact. Non-ASCII clusters carry their terminal width across the browser boundary.
    lines = [line if line.isascii() else [g if g.isascii() else (g, max(0, wcswidth(g)))
                                         for g in iter_graphemes(line)] for line in text.split('\n')]
    return dict(frame=plan.frame, dark=plan.preset == 'navicat-dark', width=plan.width,
                lines=lines, font=request.font,
                fontSize=plan.font_size, lineGap=plan.line_gap, tabSize=request.tab_size)
