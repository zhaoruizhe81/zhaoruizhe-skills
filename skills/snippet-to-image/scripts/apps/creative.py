"""Compatibility API for callers listing or registering all creative workspaces."""
from scripts.apps._plugins import plugins
from scripts.apps.creative_scene import configuration as _configuration
from scripts.apps.workflow import workflow


_APPS = {key: plugin for key, plugin in plugins() if hasattr(plugin, 'SCENES')}
NAMES = {key: plugin.NAME for key, plugin in _APPS.items()}
VIEWS = {key: tuple(plugin.SCENES) for key, plugin in _APPS.items()}
VIEW_NAMES = frozenset(view for views in VIEWS.values() for view in views)


def register(registry):
    for plugin in _APPS.values():
        plugin.register(registry)


def configuration(plan, clock=None):
    return _configuration(plan, clock, scenes=_APPS[plan.spec.app].SCENES)
