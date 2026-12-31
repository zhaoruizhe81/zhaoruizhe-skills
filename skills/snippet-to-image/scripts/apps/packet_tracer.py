"""Cisco Packet Tracer logical workspace, Desktop, IOS and WRT300N views."""
from ..content import packet_tracer as pt
from ..content.scene import fields
from ..content.source import prepare_text
from .registry import WORKBENCH, Template, ViewSpec


_SIZES = {'topology': (1330, 11), 'desktop': (980, 11), 'config': (800, 11),
          'terminal': (800, 12), 'console': (800, 12), 'browser': (860, 20), 'setup': (1150, 11)}


def _rules(view, values):
    yield ('lexer', 'sql_file', 'plain_text', 'os'), 'is unsupported by Packet Tracer'
    if view not in ('terminal', 'console'):
        yield ('ansi', 'decode_escapes'), 'conflicts with Packet Tracer data'


def _inherit(inherited, defaults, item):
    if 'input' in item or 'text' in item:
        inherited.pop('node', None)


def _binary(path):
    return path and path.suffix.lower() in ('.pkt', '.pka')


def register(registry):
    template = Template('Cisco Packet Tracer', 'packet-tracer', 'renderPacketTracer', configuration,
                        lambda req: _SIZES[req.view or 'topology'], min_width=480)
    for view, options in [('topology', ('node', 'show_ports')), ('desktop', ()), ('config', ('node',)),
                          ('terminal', ('rows', 'box')), ('console', ('rows', 'box')),
                          ('browser', ()), ('setup', ('node',))]:
        registry.add(ViewSpec('packet-tracer', view, template, WORKBENCH, ('width', *options),
                              rules=_rules, allow_empty=view in ('desktop', 'config'), binary=_binary,
                              modes=('ansi',) if view in ('terminal', 'console') else ()))
    registry.application('packet-tracer', aliases=('pt', 'cisco'), default='topology', inherit=_inherit)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    config = dict(view=view, frame=plan.frame, width=plan.width, font=req.font, fontSize=plan.font_size,
                  lineGap=plan.line_gap, locale=req.locale or 'en-US')
    if _binary(req.input):
        if req.input.suffix.lower() == '.pka':
            raise ValueError('Packet Tracer: supply a .pkt or exported JSON, not a .pka activity')
        if view not in ('topology', 'config', 'setup'):
            raise ValueError(f'Packet Tracer {view} does not use .pkt files')
        data = pt.read_project(req.input)
    elif view in ('terminal', 'console'):
        if req.rows is not None and not 1 <= req.rows <= 512:
            raise ValueError('Packet Tracer --rows must be between 1 and 512')
        text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
        return dict(config, rows=req.rows, tabSize=req.tab_size, focus=0, panes=[dict(text=text, boxes=req.box)])
    elif view == 'desktop':
        if plan.raw.strip():
            raise ValueError('Packet Tracer desktop requires no input. Use --view config for IP settings')
        return config
    else:
        data = pt.snapshot(plan.raw, view)
    if view == 'topology':
        return dict(config, **pt.topology(data, req))
    if view == 'config':
        return dict(config, network=pt.network(data, req.node))
    if view == 'setup':
        return dict(config, router=pt.router(data, req.node))
    page = fields(data.get('browser', data), 'Packet Tracer browser', url='', title='', text='')
    return dict(config, browser=page)
