"""Windows Server 2019 desktop tools, backed by one offline snapshot."""
from ..content.windows_server import PANELS, snapshot
from .registry import WORKBENCH, Template, ViewSpec


_WIDTHS = {'dashboard': 1260, 'roles': 810, 'dns': 1100, 'dhcp': 1190, 'iis': 1230,
           'ad': 1050, 'gpo': 1180, 'ipv4': 410, 'sharing': 480}


def _defaults(req):
    if req.view == 'ipv4' and req.panel == 'connections':
        return 910, 12
    return _WIDTHS[req.view or 'dashboard'], 12


def _rules(view, values):
    yield ('lexer', 'sql_file', 'plain_text', 'os', 'ansi', 'decode_escapes'), 'conflicts with Windows Server data'
    if view in PANELS and 'panel' in values and values['panel'] not in PANELS[view]:
        yield ('panel',), f'for {view} must be one of {", ".join(PANELS[view])}'
    if view == 'sharing' and values.get('panel', 'sharing') == 'sharing':
        yield ('node',), 'requires the security panel for folder permissions'


def _inherit(inherited, defaults, item):
    if item.get('view', defaults.get('view')) != defaults.get('view'):
        inherited.pop('panel', None)
        inherited.pop('node', None)
    if 'input' in item or 'text' in item or item.get('panel', defaults.get('panel')) != defaults.get('panel'):
        inherited.pop('node', None)


def register(registry):
    for view in _WIDTHS:
        template = Template('Windows Server', 'windows-server', 'renderWindowsServer', configuration,
                            _defaults, min_width=400 if view in ('ipv4', 'sharing') else 480)
        options = ['width']
        if view in PANELS:
            options.append('panel')
        if view != 'dashboard':
            options.append('node')
        registry.add(ViewSpec('windows-server', view, template, WORKBENCH, tuple(options), rules=_rules))
    registry.application('windows-server', aliases=('winserver', 'server'), default='dashboard', inherit=_inherit)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    return dict(view=view, frame=plan.frame, width=plan.width, font=req.font, fontSize=plan.font_size,
                lineGap=plan.line_gap, locale=req.locale or 'zh-CN',
                **snapshot(plan.raw, view, req.panel, req.node))
