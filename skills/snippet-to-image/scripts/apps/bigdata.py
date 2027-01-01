"""Compatibility entry point for Hadoop and Spark snapshots."""
from scripts.apps._plugins import compatibility_group, implementation
from scripts.apps.cluster_workspace import configuration as _configuration


_APPS = compatibility_group('bigdata')
VIEWS = {key: {v['view']: tuple(k for k in v['options'] if k != 'width') for v in p.data['views']}
         for key, p in _APPS.items()}


def __getattr__(name):
    app = name.removesuffix('_snapshot')
    if app not in _APPS:
        raise AttributeError(name)
    entry = implementation(_APPS[app])
    return entry if name == app else getattr(entry, name)


def register(registry):
    for plugin in _APPS.values():
        implementation(plugin).register(registry)


def configuration(plan, clock=None):
    provider = implementation(_APPS[plan.spec.app])
    return _configuration(plan, clock, snapshot=provider.snapshot)
