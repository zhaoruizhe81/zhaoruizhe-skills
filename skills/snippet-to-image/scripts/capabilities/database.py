"""Policies for query inputs, result panels and exported console tables."""


PANEL_MODES = frozenset(('grid', 'structure', 'messages'))
PANEL_INPUTS = PANEL_MODES | {'layout'}
AUTO_DOCUMENT = PANEL_INPUTS | {'sql_file'}
TABLE_MODES = frozenset(('mysql_table',))


def output_target(request):
    if request.output_dir:
        if not request.sql_file:
            raise ValueError('--output-dir requires --sql-file')
        return request.output_dir / (request.sql_file.stem + '.png')
    if request.output is None:
        raise ValueError('--output is required (or --output-dir for --sql-file)')
    return request.output


def infer_panel(values, panels, layout):
    view = next((name for name, flag in panels.items() if values.get(flag)),
                layout if values.get('layout') else None)
    if not view and any(values.get(k) for k in PANEL_INPUTS):
        raise ValueError('no enabled plugin supports the requested database panel')
    return view


def inherit(inherited, defaults, item, active, sources, panels):
    if 'layout' in item and item['layout'] is None:
        inherited.pop('result', None)
        if defaults.get('layout'):
            for key in PANEL_MODES:
                inherited.pop(key, None)
            if inherited.get('view') in panels:
                inherited.pop('view')
    if 'result' in inherited and active & sources:
        raise ValueError('defaults.result belongs to the previous SQL source. Specify item.result again or set layout:null')
    if 'result' in item and item['result'] != defaults.get('result'):
        inherited.pop('active_result', None)
        inherited.pop('select_cell', None)
    if 'active_result' in item and (item['active_result'] or 1) != defaults.get('active_result', 1):
        inherited.pop('select_cell', None)


def retains_view(spec, active, layout):
    if 'layout' in active and not (spec.query or spec.panel_flag):
        return False
    return 'sql_file' not in active or layout or spec.view in ('editor', 'query') or bool(spec.query and spec.query.splitter)


def check_pairing(check):
    values, field = check.values, check.field
    query = check.spec.query if check.spec else None
    layout = values.get('layout')
    results = values.get('result', ())
    if (layout and not results) or (results and not layout and not query):
        key = 'layout' if layout else 'result'
        raise ValueError(f'{field(key)} requires both layout and result')
    saved = query and query.from_catalog and values.get('catalog_file')
    if (layout or results) and not check.options.SOURCES.intersection(values) and not saved:
        raise ValueError(f'{field("result")} requires a SQL source. Supply input, text or sql_file or set layout:null')
    if 'sql_file' not in values:
        if 'output_dir' in values:
            raise ValueError(f'{field("output_dir")} requires sql_file. Specify output instead')
        if len(results) > 1 and not (query and query.multiple):
            raise ValueError(f'{field("result")} requires sql_file for multiple paths')
    elif not (layout or check.view in (None, 'editor') or (query and query.splitter)):
        raise ValueError(f'{field("sql_file")} requires an editor or query-result. Replace or clear sql_file')
    if layout and not (check.spec and (check.spec.panel_flag or query)):
        raise ValueError(f'{field("layout")} conflicts with {field("view")}. Set layout:null to cancel the pair')


def check_format(check):
    values, spec = check.values, check.spec
    layout = values.get('layout')
    query = spec.query if spec else None
    sql = 'sql_file' in values and not (query and query.literal)
    if (layout and not query) or sql:
        check.exclude({'plain_text', 'ansi', 'mysql_table'}, 'conflicts with SQL input')
        if not layout:
            check.exclude(PANEL_MODES, 'requires layout with sql_file')
    if sql or (spec and spec.panel_flag) or values.get('mysql_table'):
        check.exclude({'decode_escapes', 'command'}, 'conflicts with formatted data or SQL input')


def check_result(check):
    values, spec = check.values, check.spec
    if not (spec and spec.has_grid(values)):
        check.exclude({'select_cell'}, 'requires a result grid')
    formatted = (spec and spec.panel_flag) or values.get('mysql_table')
    if formatted and not values.get('layout') and not (spec and spec.query) and not check.paired:
        check.exclude({'lexer'}, 'requires code or a query-result layout')


def units(values, is_grid):
    if is_grid(values) or values.get('mysql_table'):
        return ('line+cell' if values.get('layout') else 'cell', 'record')
    return ('line', 'line')


def statements(request, spec, binary):
    from ..content.source import inputs

    entries = ((None, '', request.result),) if binary else inputs(request, spec.query)
    for index, raw, results in entries:
        if results and not raw.strip() and not (spec.query and spec.query.from_catalog and (binary or request.catalog_file)):
            raise ValueError('query-result requires nonempty SQL')
        yield index, raw, results


def boundary(spec, results):
    if results:
        return 'combined'
    return 'grid' if spec.panel_flag and spec.grid else 'ink'


def paginator(plan):
    if plan.request.mysql_table:
        from .database_pages import mysql_pages
        return mysql_pages
    if plan.spec.panel_flag:
        from .database_pages import panel_pages
        return panel_pages
