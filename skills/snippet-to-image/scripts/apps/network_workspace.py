"""Shared node selection and recorded consoles for network workspaces."""
from scripts.content.source import prepare_text


def inherit_node(inherited, defaults, item):
    if 'input' in item or 'text' in item:
        inherited.pop('node', None)


def console(plan, config, name):
    req = plan.request
    if req.rows is not None and not 1 <= req.rows <= 512:
        raise ValueError(f'{name} --rows must be between 1 and 512')
    text = prepare_text(plan.raw, ansi=True, decode=req.decode_escapes)
    return dict(config, rows=req.rows, tabSize=req.tab_size, focus=0, panes=[dict(text=text, boxes=req.box)])
