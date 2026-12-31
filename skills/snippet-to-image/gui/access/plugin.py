"""Microsoft Access 2019 windows. All inputs represent saved data."""
import json

from . import access_native
from .content import PANELS, snapshot
from scripts.content.source import read_source_text
from scripts.apps.editor import label, settings
from scripts.apps.registry import WORKBENCH, QueryInput, Template, ViewSpec


def _rules(view, values):
    yield ('sql_file', 'layout', 'grid', 'structure', 'messages', 'mysql_table', 'os', 'lexer',
           'ansi', 'plain_text', 'decode_escapes'), 'conflicts with Access. Use --view and --input'
    panel = values.get('panel')
    if panel and panel not in PANELS[view]:
        yield ('panel',), f'for {view} must be one of {", ".join(PANELS[view])}'
    if view != 'query' or panel not in (None, 'result'):
        yield ('result',), 'requires an Access query result'
        if view != 'datasheet':
            yield ('select_cell',), 'requires a datasheet or query result'
    if panel and panel != 'sql':
        yield ('highlight_lines',), 'requires the SQL panel'


def _inherit(inherited, defaults, item):
    changed = (item.get('view', defaults.get('view')) or 'datasheet') != (defaults.get('view') or 'datasheet')
    if changed:
        for key in ('panel', 'tabs', 'active_tab', 'result'):
            inherited.pop(key, None)
    source = bool({'input', 'text', 'catalog_file'} & item.keys())
    if changed or source or 'tabs' in item or 'active_tab' in item:
        inherited.pop('node', None)
    if changed or source or {'node', 'panel', 'tabs', 'active_tab'} & item.keys():
        for key in ('select_cell', 'record', 'highlight_lines', 'result'):
            inherited.pop(key, None)


def register(registry):
    template = Template('Access', 'access', 'renderAccess', configuration, lambda req: (1260, 13), min_width=640)
    for view, panels in PANELS.items():
        options = ['width', 'catalog_file', 'database', 'node']
        if view != 'explorer':
            options.extend(('tabs', 'active_tab'))
        if panels:
            options.append('panel')
        if view == 'query':
            options.append('highlight_lines')
        if view == 'form':
            options.append('record')
        registry.add(ViewSpec('access', view, template, WORKBENCH, tuple(options), allow_empty=True,
                              rules=_rules, binary=access_native.native,
                              query=QueryInput(from_catalog=True) if view == 'query' else None,
                              grid=(lambda v: v.get('panel') in (None, 'result')) if view == 'query' else view == 'datasheet'))
    registry.application('access', default='datasheet', aliases=('msaccess',), inherit=_inherit)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    if access_native.native(req.input) and req.catalog_file:
        raise ValueError('Access: supply the native database or --catalog-file, not both')
    native = next((p for p in (req.input, req.catalog_file) if access_native.native(p)), None)
    if len(req.result) > 1:
        raise ValueError('Access expects one exported query result')
    catalog = json.loads(read_source_text(req.catalog_file), parse_float=str) if req.catalog_file and not native else {}
    config = settings(plan, '')
    active = config.pop('activeTab') - 1
    node = label(req.node, 'node') if req.node is not None else None
    if req.tabs and view != 'relationships':
        if node and req.active_tab is None and node in config['tabs']:
            active = config['tabs'].index(node)
        if node and node != config['tabs'][active]:
            raise ValueError('Access: --node must match the active document tab')
        node = config['tabs'][active]
    locale = req.locale or 'zh-CN'
    content = snapshot(plan.raw, view, panel=req.panel, node=node, catalog=catalog, native=native,
                       suffix=req.input.suffix.lower() if req.input else '', locale=locale,
                       result=req.result[0] if req.result else None, cell=req.select_cell,
                       current=req.record, highlight=req.highlight_lines)
    if req.database is not None:
        content['database'] = label(req.database, 'database')
    if not req.tabs:
        tab = ('Relationships' if locale == 'en-US' else '关系') if view == 'relationships' else content['object']
        config['tabs'] = [tab] if view != 'explorer' else []
    return dict(config, **content, view=view, active=active, locale=locale, version='2019',
                gridOnly=req.region == 'grid')
