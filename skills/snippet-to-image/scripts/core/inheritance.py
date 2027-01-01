"""V2 overrides only remove stale defaults. Explicit item fields win at the end."""
from ..apps import catalog
from .manifest import (APP_PRESENTATION, DATABASE, EDITOR, FLAGS, GROUPS, MODES, SOURCES,
                       STYLES)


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


def _application(values):
    return catalog.app_name(catalog.resolve(values)[0])


def _switch_view(inherited, defaults, item, active, paired, app):
    preset, _, previous = catalog.resolve(defaults)
    old_app = catalog.app_name(preset)
    if (active & STYLES or 'preset' in item) and old_app != catalog.app_name(item.get('preset')):
        if old_app:
            _drop(inherited, ('tabs', 'active_tab', 'project_tree', 'node', 'panel', 'catalog_file'))
            if app:
                inherited.pop('frame', None)
            _drop(inherited, DATABASE)
        if old_app or not catalog.has_view(item.get('preset'), inherited.get('view')):
            inherited.pop('view', None)

    if item.get('preset') in catalog.REGISTRY.versions:
        inherited.pop('ui_version', None)
    view = inherited.get('view')
    layout = item.get('layout', inherited.get('layout'))
    spec = catalog.resolve({**inherited, **item})[2]
    if view and spec and (any(not spec.retains_view(key, layout, paired) for key in active & MODES)
                 or ('layout' in active and not (spec.query or spec.panel_flag))
                 or ('sql_file' in active and not layout and view not in ('editor', 'query'))):
        inherited.pop('view')
        spec = catalog.resolve({**inherited, **item})[2]
    if previous != spec and any(s and s.isolated_source for s in (previous, spec)):
        _drop(inherited, SOURCES)
    catalog.adjust_inherited(inherited, defaults, item)
    if old_app and inherited.keys() & APP_PRESENTATION and old_app != _application({**inherited, **item}):
        _drop(inherited, APP_PRESENTATION)


def inherit(defaults, item, *, mode_given, app=False):
    # False and null replace just the named key. Only active alternatives reset a group.
    active = {k for k, v in item.items() if v is not None and v is not False}
    inherited = {k: v for k, v in defaults.items() if k not in item}
    for group in GROUPS:
        if group & active:
            _drop(inherited, group)
    paired = False
    if EDITOR & (inherited.keys() | active):
        spec = catalog.resolve({**inherited, **item})[2]
        paired = bool(spec and spec.log_frame)
    if mode_given or active & FLAGS or ('lexer' in active and not paired):
        _drop(inherited, FLAGS if paired else MODES)
    _sql(inherited, defaults, item, active)
    _switch_view(inherited, defaults, item, active, paired, app)
    inherited.update((k, v) for k, v in item.items() if v is not None)
    if app:
        catalog.application_defaults(inherited)
    return inherited
