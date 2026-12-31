"""Shared offline JSON snapshots for cluster web interfaces."""
import json
from functools import partial

from scripts.apps.registry import WORKBENCH, Template, ViewSpec


def _rules(view, values):
    yield ('decode_escapes', 'os', 'ansi', 'plain_text', 'lexer', 'sql_file'), 'conflicts with snapshot JSON'


def _inherit(inherited, defaults, item):
    if 'input' in item or 'text' in item:
        for key in ('node', 'job_id', 'stage_id', 'query_id'):
            inherited.pop(key, None)


def register_cluster(registry, app, views, snapshot, size):
    name = app.capitalize()
    template = Template(name, app, 'render' + name, partial(configuration, snapshot=snapshot), size, min_width=480)
    for view, extra in views.items():
        registry.add(ViewSpec(app, view, template, WORKBENCH, ('width', *extra), rules=_rules))
    registry.application(app, default=next(iter(views)), inherit=_inherit)


def configuration(plan, clock=None, *, snapshot):
    try:
        data = json.loads(plan.raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f'{plan.preset} requires snapshot JSON: {exc}') from None
    req, view = plan.request, plan.spec.view
    return dict(width=plan.width, fontSize=plan.font_size, font=req.font, lineGap=plan.line_gap,
                frame=plan.frame, view=view, **snapshot(data, view, req))
