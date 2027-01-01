"""Dev-C++ source, build diagnostics and saved program output."""
from scripts.apps.ide import register_ide, workspace
from scripts.apps.registry import Template
from scripts.shared.themes import LIGHT_EDITOR
from .document import PRESETS


def register(registry):
    template = Template('Dev-C++', 'devcpp', 'renderDevCpp', configuration,
                        lambda req: (1030, 14), min_width=520)
    register_ide(registry, template, {'editor': (), 'build': (), 'run': ('run_name',)})


def configuration(plan, clock=None):
    return workspace(plan, 'main.cpp', LIGHT_EDITOR, 'zh-CN',
                     console_theme=PRESETS['devcpp'] if plan.spec.view == 'run' else None)
