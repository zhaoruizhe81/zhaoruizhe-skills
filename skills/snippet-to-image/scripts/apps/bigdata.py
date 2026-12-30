"""Offline Hadoop and Spark Web UI views over one snapshot per application."""
import json

from ..content.hadoop import hadoop_snapshot
from ..content.spark import spark_snapshot
from .registry import WORKBENCH, Template, ViewSpec


VIEWS = {
    'hadoop': {'namenode': (), 'datanodes': (), 'datanode': ('node',), 'yarn': ()},
    'spark': {'jobs': (), 'job': ('job_id',), 'stages': (), 'stage': ('stage_id',),
              'executors': (), 'sql': ('query_id',)},
}


def _rules(view, values):
    yield ('decode_escapes', 'os', 'ansi', 'plain_text', 'lexer', 'sql_file'), 'conflicts with snapshot JSON'


def _inherit(inherited, defaults, item):
    if 'input' in item or 'text' in item:
        for key in ('node', 'job_id', 'stage_id', 'query_id'):
            inherited.pop(key, None)


def register(registry):
    for app, views in VIEWS.items():
        name = app.capitalize()
        template = Template(name, app, 'render' + name, configuration, _size, min_width=480)
        for view, extra in views.items():
            registry.add(ViewSpec(app, view, template, WORKBENCH, ('width', *extra), rules=_rules))
        registry.application(app, default=next(iter(views)), inherit=_inherit)


def _size(req):
    return (1280 if req.preset == 'hadoop' and req.view != 'yarn' else 1440), 14


def configuration(plan, clock=None):
    try:
        data = json.loads(plan.raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f'{plan.preset} requires snapshot JSON: {exc}') from None
    req, view = plan.request, plan.spec.view
    if plan.spec.app == 'hadoop':
        snapshot = hadoop_snapshot(data, view, req.node)
    else:
        snapshot = spark_snapshot(data, view, req.job_id, req.stage_id, req.query_id)
    return dict(width=plan.width, fontSize=plan.font_size, font=req.font, lineGap=plan.line_gap,
                frame=plan.frame, view=view, **snapshot)
