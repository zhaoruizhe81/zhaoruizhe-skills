"""V2 overrides only remove stale defaults. Explicit item fields win at the end."""
from ..apps import catalog
from .manifest import (APP_PRESENTATION, DATABASE, EDITOR, FLAGS, GROUPS, MODES, SOURCES,
                       STYLES, is_grid)


def _drop(fields, keys):
    for key in keys:
        fields.pop(key, None)


def _sql(inherited, defaults, item, active):
    if 'layout' in item and item['layout'] is None:
        inherited.pop('result', None)
        if defaults.get('layout'):
            _drop(inherited, DATABASE)
            if inherited.get('view') in catalog.DATABASE_VIEWS:
                inherited.pop('view')
    if 'result' in inherited and active & SOURCES:
        raise ValueError('defaults.result belongs to the previous SQL source. Specify item.result again or set layout:null')
    if 'result' in item and item['result'] != defaults.get('result'):
        _drop(inherited, ('active_result', 'select_cell'))
    if 'active_result' in item and (item['active_result'] or 1) != defaults.get('active_result', 1):
        inherited.pop('select_cell', None)


def _selections(inherited, defaults, item, active):
    changed = {key for key in item if item[key] != defaults.get(key)}
    if active & SOURCES:
        _drop(inherited, ('cell_output', 'execution_count', 'packet_number', 'packet_field'))
    if 'packet_number' in changed:
        inherited.pop('packet_field', None)
    if 'cells' in changed:
        inherited.pop('active_cell', None)
    preset = item.get('preset', inherited.get('preset'))
    view = item.get('view', inherited.get('view')) or catalog.DEFAULT_VIEWS.get(preset)
    if active & EDITOR or (active & SOURCES and view == 'editor'):
        _drop(inherited, ('current_line', 'breakpoints', 'variable'))
    if changed & {'current_line', 'project', 'active_tab', 'tabs'}:
        inherited.pop('variable', None)
    if 'project' in changed:
        inherited.pop('project_tree', None)


def inferred_preset(values):
    return values.get('preset') or catalog.infer_notebook(
        values.get('input'), values.get('view'), values.get('theme'),
        any(values.get(k) for k in ('ansi', 'plain_text', 'lexer')))


def _application(values):
    app = catalog.app_name(values.get('preset'))
    if not app and (values.get('view') in (*catalog.DATABASE_VIEWS, 'query')
                    or is_grid(values) or values.get('messages')):
        return 'navicat'
    return app


def _switch_view(inherited, defaults, item, active, paired):
    old_app = _application(defaults)
    if (active & STYLES or 'preset' in item) and old_app != catalog.app_name(item.get('preset')):
        if old_app:
            _drop(inherited, ('tabs', 'active_tab', 'project_tree', 'node', 'panel', 'catalog_file'))
        if old_app or not catalog.has_view(item.get('preset'), inherited.get('view')):
            inherited.pop('view', None)

    view = inherited.get('view')
    layout = item.get('layout', inherited.get('layout'))
    if view and (any(not catalog.mode_fits(key, view, layout, paired) for key in active & MODES)
                 or ('layout' in active and view not in (*catalog.DATABASE_VIEWS, 'query'))
                 or ('sql_file' in active and not layout and view not in ('editor', 'query'))):
        inherited.pop('view')
    catalog.adjust_inherited(inherited, defaults, item)

    project_view = item.get('view', inherited.get('view')) == 'project'
    if project_view != (defaults.get('view') == 'project') or (project_view and 'project_tree' in active):
        _drop(inherited, SOURCES)
    if project_view:
        _drop(inherited, EDITOR)
        if active & SOURCES:
            inherited.pop('project_tree', None)
    if inherited.keys() & APP_PRESENTATION:
        # A notebook can establish an application even without an explicit preset.
        previous = old_app or inferred_preset(defaults)
        target = {**inherited, **item}
        if previous and previous != (_application(target) or inferred_preset(target)):
            _drop(inherited, APP_PRESENTATION)


def inherit(defaults, item, *, mode_given):
    # False and null replace just the named key. Only active alternatives reset a group.
    active = {k for k, v in item.items() if v is not None and v is not False}
    inherited = {k: v for k, v in defaults.items() if k not in item}
    for group in GROUPS:
        if group & active:
            _drop(inherited, group)
    paired = (item.get('view', inherited.get('view')) in ('run', 'debug')
              and bool(EDITOR & (inherited.keys() | active)))
    if mode_given or active & FLAGS or ('lexer' in active and not paired):
        _drop(inherited, FLAGS if paired else MODES)
    _sql(inherited, defaults, item, active)
    _selections(inherited, defaults, item, active)
    _switch_view(inherited, defaults, item, active, paired)
    inherited.update((k, v) for k, v in item.items() if v is not None)
    return inherited
