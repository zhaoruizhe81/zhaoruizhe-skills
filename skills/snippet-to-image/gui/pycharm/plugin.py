"""PyCharm editor, consoles, debugger and local interpreter snapshots."""
from scripts.apps.editor import label
from scripts.apps.ide import register_ide, workspace
from scripts.apps.registry import Template, ViewSpec, WORKBENCH
from .document import PRESETS


def register(registry):
    template = Template('PyCharm', 'pycharm', 'renderPyCharm', configuration,
                        lambda req: (1140, 14), min_width=560)
    register_ide(registry, template, {'editor': (), 'terminal': (), 'run': ('run_name',),
                                      'debug': ('variable', 'run_name')}, shared=('interpreter',))
    registry.add(ViewSpec('pycharm', 'interpreter', template, WORKBENCH, ('width', 'interpreter', 'project'),
                          allow_empty=True))


def configuration(plan, clock=None):
    data = workspace(plan, 'main.py', PRESETS['pycharm'], 'en-US')
    name = plan.request.interpreter
    data.update(interpreter=label(name, 'interpreter') if name is not None else 'Python 3', packages=[])
    if plan.spec.view == 'interpreter':
        for line in plan.raw.splitlines():
            parts = line.split()
            if not parts:
                continue
            if len(parts) > 3:
                raise ValueError('expected one package per line: NAME [VERSION [LATEST]]')
            name, version, latest = (parts + ['', ''])[:3]
            data['packages'].append(dict(name=name, version=version, latest=latest))
    return data
