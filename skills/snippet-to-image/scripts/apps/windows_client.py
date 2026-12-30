"""Offline Windows 10 and Windows 11 client views."""
from ..content.scene import local_image
from ..content.source import prepare_text
from ..content.windows_client import PANELS, snapshot
from ..prompts import make_prompt
from .registry import WORKBENCH, Template, ViewSpec


_WIDTHS = {'desktop': 1280, 'login': 1280, 'explorer': 1100, 'domain': 448, 'ipv4': 430,
           'sharing': 480, 'terminal': 980, 'browser': 1120, 'control': 1080, 'settings': 1120,
           'devices': 760, 'disks': 1100, 'services': 1140, 'registry': 1060, 'events': 1200,
           'policy': 1120, 'tasks': 1020}
_PANELS = {('explorer', 'map'): 660, ('domain', 'welcome'): 400, ('domain', 'join'): 420,
            ('ipv4', 'connections'): 910, ('ipv4', 'details'): 516, ('devices', 'properties'): 860}
_SELECTABLE = {'explorer', 'ipv4', 'sharing', 'devices', 'disks', 'services', 'registry', 'policy',
                'tasks', 'settings', 'control', 'events'}
_MINIMUM = {'desktop': 640, 'login': 640, 'domain': 400, 'ipv4': 400, 'sharing': 400}
_VERSIONS = {'win10': '10', 'win11': '11'}


def _defaults(req):
    view = req.view or 'desktop'
    panel = req.panel or PANELS.get(view, (None,))[0]
    width = _PANELS.get((view, panel), _WIDTHS[view])
    if view == 'terminal':
        return width, 16
    return width, 13 if view in ('desktop', 'explorer', 'login', 'control', 'settings', 'tasks', 'browser') else 12


def _rules(view, values):
    yield ('lexer', 'sql_file', 'plain_text'), 'conflicts with the Windows client'
    if view != 'terminal':
        yield ('ansi', 'decode_escapes', 'os'), 'requires a terminal log'
    elif values.get('os', 'windows') != 'windows' or values.get('shell', 'cmd') not in ('cmd', 'powershell'):
        yield ('os', 'shell'), 'requires Windows CMD or PowerShell'
    version = _VERSIONS.get(values.get('preset'))
    if version and values.get('ui_version', version) != version:
        yield ('ui_version',), f'conflicts with win{version}'
    if view in PANELS:
        panel = values.get('panel', PANELS[view][0])
        if panel not in PANELS[view]:
            yield ('panel',), f'for {view} must be one of {", ".join(PANELS[view])}'
        if (view, panel) in (('explorer', 'map'), ('tasks', 'performance'), ('settings', 'about'),
                             ('sharing', 'sharing')):
            yield ('node',), f'is unavailable on {view} {panel}'
        if view == 'terminal' and 'panel' in values and values.get('shell', panel) != panel:
            yield ('panel',), 'must agree with --shell'


def _inherit(inherited, defaults, item):
    if item.get('preset') in _VERSIONS:
        inherited.pop('ui_version', None)
    if item.get('view', defaults.get('view')) != defaults.get('view'):
        inherited.pop('panel', None)
        inherited.pop('node', None)
    if 'input' in item or 'text' in item or item.get('panel', defaults.get('panel')) != defaults.get('panel'):
        inherited.pop('node', None)
    if item.get('view', inherited.get('view')) == 'terminal':
        if 'shell' in item:
            inherited.pop('panel', None)
        if 'panel' in item:
            inherited.pop('shell', None)


def register(registry):
    for view in _WIDTHS:
        template = Template('Windows client', 'windows-client', 'renderWindowsClient', configuration,
                            _defaults, min_width=_MINIMUM.get(view, 480))
        options = ['width']
        if view in PANELS:
            options.append('panel')
        if view in _SELECTABLE:
            options.append('node')
        if view == 'terminal':
            options.extend(('rows', 'box'))
        registry.add(ViewSpec('windows-client', view, template, WORKBENCH, tuple(options),
                              prompt=view == 'terminal', allow_empty=view in ('desktop', 'control', 'login'),
                              rules=_rules))
    registry.application('windows-client', aliases=('windows', *_VERSIONS), default='desktop', inherit=_inherit)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    config = dict(view=view, frame=plan.frame, width=plan.width, font=req.font, fontSize=plan.font_size,
                  lineGap=plan.line_gap, locale=req.locale or 'zh-CN', version=req.ui_version or _VERSIONS.get(req.preset, '11'))
    if view == 'terminal':
        if req.rows is not None and not 1 <= req.rows <= 512:
            raise ValueError('Windows --rows must be between 1 and 512')
        panel = req.panel or req.shell or 'cmd'
        text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
        if req.command is not None:
            prompt = make_prompt('windows', panel, req.username, req.hostname, req.cwd, req.command, panel)
            text = prompt + '\n' + text
        return dict(config, panel=panel, rows=req.rows, tabSize=req.tab_size, focus=0,
                    panes=[dict(text=text, boxes=req.box)])
    data = snapshot(plan.raw, view, req.panel, req.node)
    if view == 'browser' and data['screen']:
        if not req.input or req.input.suffix.lower() != '.json':
            raise ValueError('screen requires a local .json input file')
        data['screen'] = local_image(data['screen'], req.input.parent, 'screen')
    return dict(config, **data)
