"""Compatibility API for callers listing or registering all creative workspaces."""
from scripts.apps._plugins import compatibility_group, implementation
from scripts.apps.creative_scene import configuration as _configuration
from scripts.apps.workflow import workflow


_APPS = compatibility_group('creative')
NAMES = {key: p.data['name'] for key, p in _APPS.items()}
VIEWS = {key: tuple(v['view'] for v in p.data['views']) for key, p in _APPS.items()}
VIEW_NAMES = frozenset(view for views in VIEWS.values() for view in views)


def register(registry):
    for plugin in _APPS.values():
        implementation(plugin).register(registry)


def configuration(plan, clock=None):
    return _configuration(plan, clock, scenes=implementation(_APPS[plan.spec.app]).SCENES)
