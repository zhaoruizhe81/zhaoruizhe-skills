"""Index the declared GUI surfaces independently of the rendering engines."""
from scripts.apps._plugins import surfaces
from scripts.apps.surface import Surface
from scripts.plugins.lifecycle import scoped


@scoped
def current():
    return dict(surfaces())


def __getattr__(name):
    if name == 'SURFACES':
        return current()
    raise AttributeError(name)
