"""Index the declared GUI surfaces independently of the rendering engines."""
from scripts.apps._plugins import surfaces
from scripts.apps.surface import Surface, surface as _surface


SURFACES: dict[str, Surface] = dict(surfaces())
