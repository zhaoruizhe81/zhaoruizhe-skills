"""Windows eNSP workspace, PC panels and recorded VRP / PC consoles."""
from ..content.ensp import pc_config, snapshot, topology
from ..content.scene import fields
from ..content.source import prepare_text
from .registry import WORKBENCH, Template, ViewSpec


_SIZES = {'topology': (1230, 12), 'terminal': (755, 15), 'console': (658, 13),
          'config': (755, 13), 'client': (708, 13)}


def _rules(view, values):
    yield ('lexer', 'sql_file', 'plain_text', 'os'), 'is unsupported by eNSP'
    if view not in ('terminal', 'console'):
        yield ('ansi', 'decode_escapes'), 'conflicts with eNSP project data'


def _inherit(inherited, defaults, item):
    if 'input' in item or 'text' in item:
        inherited.pop('node', None)


def register(registry):
    template = Template('eNSP', 'ensp', 'renderEnsp', configuration,
                        lambda req: _SIZES[req.view or 'topology'], min_width=480)
    for view, options in [('topology', ('node', 'icon_color', 'show_ports')), ('config', ('node',)),
                          ('client', ()), ('terminal', ('rows', 'box')), ('console', ('rows', 'box'))]:
        registry.add(ViewSpec('ensp', view, template, WORKBENCH, ('width', *options), rules=_rules,
                              modes=('ansi',) if view in ('terminal', 'console') else ()))
    registry.application('ensp', default='topology', inherit=_inherit)


def configuration(plan, clock=None):
    req, view = plan.request, plan.spec.view
    config = dict(view=view, frame=plan.frame, width=plan.width, font=req.font, fontSize=plan.font_size,
                  lineGap=plan.line_gap, locale=req.locale or 'zh-CN')
    if view in ('terminal', 'console'):
        if req.rows is not None and not 1 <= req.rows <= 512:
            raise ValueError('eNSP --rows must be between 1 and 512')
        if view == 'console' and req.line_gap is None:
            config['lineGap'] = 1
        text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
        return dict(config, rows=req.rows, tabSize=req.tab_size, focus=0, panes=[dict(text=text, boxes=req.box)])
    data = snapshot(plan.raw)
    if view == 'topology':
        return dict(config, **topology(data, req))
    if view == 'config':
        return dict(config, **pc_config(data, req.node))
    client = fields(data.get('client', data), 'eNSP HTTP client', url='', response='', download=False,
                    filename='', type='', **{'from': ''})
    return dict(config, client=client)
