"""SQL Server Management Studio windows and saved query output, always offline."""
import json
import re

from pygments.style import Style
from pygments.token import Comment, Keyword, Name, Operator, String

from scripts.content.source import prepare_text, read_source_text, source_lexer
from .content import DIALOGS, PANELS, selection, snapshot
from scripts.grid_data import parse_grid, selected_cell
from scripts.parsers import Theme
from scripts.apps.editor import label, names, settings, styled_lines
from scripts.sql_split import split_tsql
from scripts.apps.registry import CODE, WORKBENCH, QueryInput, Template, ViewSpec


class _SqlStyle(Style):
    styles = {Keyword: '#0000ff', Operator.Word: '#808080', Operator: '#808080',
              Name.Function: '#ff00ff', Name.Builtin: '#ff00ff', Comment: '#008000', String: '#ff0000'}


class _SqlTheme(Theme):
    code_style = _SqlStyle


_THEME = _SqlTheme((255, 255, 255), (0, 0, 0), (43, 145, 175))
_WIDTH = dict(connect=490, explorer=398, database=920, designer=1190, query=1250, result=1100,
              messages=1060, data=1190, diagram=1320, plan=1320, security=890, backup=890, restore=940)
_DOCS = ('query', 'result', 'messages', 'data', 'designer', 'diagram', 'plan')
_VERSIONS = {'ssms18': '18', 'ssms19': '19'}


def _defaults(req):
    view = req.view or 'query'
    editor = view in ('query', 'messages') or (view == 'data' and req.panel == 'select')
    return _WIDTH[view], 14 if editor else 12


def _rules(view, values):
    yield ('os', 'ansi', 'mysql_table', 'grid', 'structure', 'messages', 'layout'), 'conflicts with SSMS. Use --view'
    if view != 'query':
        yield ('sql_file', 'result', 'lexer', 'plain_text', 'decode_escapes'), 'requires --view query in SSMS'
    if view not in ('query', 'result', 'data'):
        yield ('select_cell',), 'requires a grid'
    if view in PANELS and values.get('panel', PANELS[view][0]) not in PANELS[view]:
        yield ('panel',), f'for {view} must be one of {", ".join(PANELS[view])}'


def _inherit(inherited, defaults, item):
    view = item.get('view', defaults.get('view')) or 'query'
    if view != (defaults.get('view') or 'query'):
        for key in ('panel', 'node', 'active_result', 'select_cell', 'tabs', 'active_tab'):
            inherited.pop(key, None)
    elif view == 'query' and 'result' in inherited and 'panel' in item:
        # An automatic panel with result files displays grids. Only messages reads a transcript.
        old_panel = defaults.get('panel') or 'result'
        new_panel = item['panel'] or 'result'
        if {old_panel, new_panel} == {'result', 'messages'}:
            raise ValueError('defaults.result belongs to the previous SSMS panel. '
                             'Specify item.result again or set result:null')
    if {'input', 'text', 'sql_file', 'catalog_file'} & item.keys():
        for key in ('node', 'current_line', 'highlight_lines', 'query_id', 'select_cell', 'active_result'):
            inherited.pop(key, None)
    if 'query_id' in item:
        inherited.pop('node', None)
    if item.get('panel') in ('editor', 'messages'):
        inherited.pop('select_cell', None)
        inherited.pop('active_result', None)


def register(registry):
    for view in _WIDTH:
        minimum = {'connect': 400, 'explorer': 300}.get(view, 640)
        template = Template('SSMS', 'ssms', 'renderSsms', configuration, _defaults, min_width=minimum)
        options = ['width', 'catalog_file', 'connection', 'database']
        if view not in DIALOGS:
            options.append('tables')
        if view in _DOCS:
            options.extend(('tabs', 'active_tab'))
        if view in PANELS:
            options.append('panel')
        if view in ('explorer', 'designer', 'data', 'diagram', 'plan'):
            options.append('node')
        if view == 'query':
            options.extend(('current_line', 'highlight_lines'))
        if view in ('result', 'query'):
            options.append('active_result')
        if view == 'plan':
            options.append('query_id')
        query = view == 'query'
        registry.add(ViewSpec('ssms', view, template, WORKBENCH, tuple(options), allow_empty=True, rules=_rules,
                              query=QueryInput(split_tsql, multiple=True, literal=True) if query else None,
                              modes=CODE if query else (), line_numbers=query, grid=view in ('query', 'result', 'data')))
    registry.application('ssms', default='query', aliases=('sqlserver',), versions=_VERSIONS, inherit=_inherit)


def _editor(config, req):
    sql = prepare_text(config.pop('sql'), decode=req.decode_escapes)
    lexer = None if req.plain_text else source_lexer(req.lexer or 'tsql', req.input, sql)
    code = styled_lines(sql, _THEME, lexer=lexer)
    selected = selection(req.highlight_lines, len(code))
    current = req.current_line if req.current_line is not None else selected[0] if selected else 1
    if not 1 <= current <= len(code):
        raise ValueError('--current-line outside the SSMS query')
    config.update(code=code, lineNumbers=req.line_numbers or config['lineNumbers'],
                  selection=selected, currentLine=current)


def _grid(raw, suffix, cell):
    if not isinstance(raw, str):
        raw = json.dumps(raw, ensure_ascii=False, allow_nan=False)
        suffix = '.json'
    headers, rows, numeric = parse_grid(raw, suffix)
    if len(headers) > 512 or len(rows) > 5000 or len(headers) * len(rows) > 100000:
        raise ValueError('SSMS grid exceeds 512 columns, 5000 rows or 100000 cells')
    selected = selected_cell(cell, headers, rows)
    return dict(headers=headers, rows=rows, numeric=numeric,
                selected=[v - 1 for v in selected] if selected else None)


def _top_query(database, table, headers):
    """Match the text SSMS shows for Select Top 1000 Rows. Never run it."""
    def quote(name):
        return '[' + name.replace(']', ']]') + ']'

    columns = '\n      ,'.join(map(quote, headers))
    target = '.'.join(map(quote, (database, *table.split('.'))))
    return f'SELECT TOP (1000) {columns}\n  FROM {target}'


def _query(config, plan):
    req, view = plan.request, plan.spec.view
    sources = config.pop('results')
    source_suffix = config.pop('resultSuffix', '')
    if sources and plan.results:
        raise ValueError('supply either inline results or --result files')
    if view == 'query':
        _editor(config, req)
        if req.panel is None:
            config['panel'] = ('result' if sources or plan.results else
                               'messages' if config['messages'] else 'editor')
        if config['panel'] == 'messages' and plan.results:
            if len(plan.results) != 1 or config['messages']:
                raise ValueError('messages expects a single transcript')
            config['messages'] = read_source_text(plan.results[0])
        if config['panel'] == 'editor' and plan.results:
            raise ValueError('remove --result or select the result or messages panel')
    elif config['panel'] != 'select':
        config.pop('sql')
    messages = view == 'messages' or config['panel'] == 'messages'
    grid = view in ('data', 'result') or config['panel'] == 'result'
    config.update(results=[], rowCount=None, activeResult=1)
    if messages and not config['messages'].strip():
        raise ValueError('supply the saved SSMS messages')
    if not grid:
        if req.active_result is not None or req.select_cell is not None:
            raise ValueError('--active-result and --select-cell require a visible grid')
        return
    count = len(plan.results or sources)
    if not 1 <= count <= (1 if view == 'data' else 32):
        raise ValueError('SSMS expects 1–32 grids, or exactly one for data')
    active = req.active_result if req.active_result is not None else 1
    if not 1 <= active <= count:
        raise ValueError('--active-result outside the SSMS result sets')
    if req.select_cell is not None and not re.fullmatch(r'[1-9][0-9]*,[1-9][0-9]*', req.select_cell):
        raise ValueError('--select-cell expects ROW,COL starting at 1')
    for index, item in enumerate(plan.results or sources, 1):
        raw, suffix = (read_source_text(item), item.suffix) if plan.results else (item, source_suffix)
        try:
            config['results'].append(_grid(raw, suffix, req.select_cell if active == index else None))
        except ValueError as exc:
            raise ValueError(f'SSMS result {index}: {exc}') from None
    config.update(activeResult=active, rowCount=sum(len(g['rows']) for g in config['results']))
    if config['panel'] == 'select':
        if not config['sql']:
            config['sql'] = _top_query(config['database'], config['table']['name'], config['results'][0]['headers'])
        _editor(config, req)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    catalog = json.loads(read_source_text(req.catalog_file)) if req.catalog_file else None
    config = snapshot(plan.raw, view, catalog=catalog, panel=req.panel, suffix=req.input.suffix if req.input else '',
                      node=label(req.node, 'node') if req.node is not None else None,
                      statement=req.query_id if req.query_id is not None else 1,
                      connection=label(req.connection, 'connection') if req.connection is not None else None,
                      database=label(req.database, 'database') if req.database is not None else None,
                      tables=names(req.tables, 'tables') if req.tables is not None else None)
    path = req.sql_file or req.input
    tab = path.name if path and path.suffix.lower() in ('.sql', '.sqlplan') else 'SQLQuery1.sql'
    if view == 'designer' or (view == 'data' and config['panel'] == 'edit'):
        tab = config['table']['name']
    elif view == 'diagram':
        tab = 'Diagram_1'
    config.update(settings(plan, tab), view=view, locale=req.locale or 'zh-CN',
                  version=req.ui_version or _VERSIONS.get(req.preset, '19'))
    if view in ('query', 'result', 'messages', 'data'):
        _query(config, plan)
    return config
