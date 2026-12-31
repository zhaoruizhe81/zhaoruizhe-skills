"""Cisco Packet Tracer logical workspace, Desktop, IOS and WRT300N views."""
from scripts.apps.network_workspace import console, inherit_node
from scripts.apps.registry import WORKBENCH, Template, ViewSpec
from scripts.content.scene import fields
from . import content as pt


_SIZES = {'topology': (1330, 11), 'desktop': (980, 11), 'config': (800, 11),
          'terminal': (800, 12), 'console': (800, 12), 'browser': (860, 20), 'setup': (1150, 11)}


def _rules(view, values):
    yield ('lexer', 'sql_file', 'plain_text', 'os'), 'is unsupported by Packet Tracer'
    if view not in ('terminal', 'console'):
        yield ('ansi', 'decode_escapes'), 'conflicts with Packet Tracer data'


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
    registry.application('packet-tracer', aliases=('pt', 'cisco'), default='topology', inherit=inherit_node)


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
        return console(plan, config, 'Packet Tracer')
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
