"""Visual Studio Code workspaces use the same palettes as plain snippets."""
from scripts.apps.ide import register_ide, workspace
from scripts.apps.registry import Template
from .document import PRESETS


def register(registry):
    template = Template('Visual Studio Code', 'vscode', 'renderVSCode', configuration,
                        lambda req: (1120, 14), min_width=540)
    register_ide(registry, template, {'editor': (), 'terminal': (), 'debug': ('variable', 'run_name'),
                                      'problems': ()}, aliases=tuple(PRESETS))


def configuration(plan, clock=None):
    data = workspace(plan, 'main.py', PRESETS[plan.preset], 'zh-CN')
    data['dark'] = plan.preset == 'vscode-dark'
    return data
