"""Offline Workbench windows and framed MySQL Command Line Client sessions."""
from scripts.apps.registry import TABS, WORKBENCH, QueryInput, Template, ViewSpec
from .content import PANELS, configuration


def _rules(view, values):
    yield ('os',), 'is unsupported for MySQL windows. Use --ui-os windows'
    if 'panel' in values and values['panel'] not in PANELS[view]:
        yield ('panel',), f'for MySQL {view} must be one of {", ".join(PANELS[view])}'
    if view == 'connection':
        yield ('decode_escapes',), 'is unsupported for MySQL connection settings'
    if values.get('mysql_table'):
        yield ('result', 'select_cell'), 'conflicts with --mysql-table. Supply one exported table'


def register(registry):
    common = ('connection', 'database', 'panel')
    for view, width, size, minimum in (('client', 1180, 14, 640), ('connection', 750, 12, 540),
                                       ('terminal', 880, 16, 320)):
        template = Template('MySQL', 'mysql', 'renderMySQL', configuration,
                            lambda req, w=width, s=size: (w, s), min_width=minimum)
        client = view == 'client'
        terminal = view == 'terminal'
        options = (*TABS, 'tables') if client else ('width', 'rows') if terminal else ('width',)
        modes = ('plain_text', 'mysql_table') if client or terminal else ()
        registry.add(ViewSpec('mysql', view, template, WORKBENCH[:2] if terminal else WORKBENCH,
                              (*options, *common), modes=modes, allow_empty=True, rules=_rules,
                              query=QueryInput() if client else None,
                              grid=(lambda v: bool(v.get('result'))) if client else False), framed=terminal)
    registry.application('mysql')
