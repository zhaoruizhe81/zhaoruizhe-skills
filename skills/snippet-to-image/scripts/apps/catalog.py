"""Compose software registrations once without launching Chromium."""
from scripts.apps._plugins import documents, plugins
from scripts.apps.document import register_document
from scripts.apps.registry import Registry, ViewSpec


_PROVIDERS = dict(plugins())
navicat = _PROVIDERS['navicat']
DATABASE_VIEWS = navicat.DATABASE_VIEWS


def _build():
    registry = Registry()
    register_document(registry, None, ('editor', 'terminal'))
    for _, provider in documents(views=True):
        provider.register(registry)
    for provider in _PROVIDERS.values():
        provider.register(registry)
    return registry


REGISTRY = _build()
VIEWS = REGISTRY.views
ALIASES = REGISTRY.aliases
DEFAULT_VIEWS = REGISTRY.defaults
XSHELL_OPTIONS = _PROVIDERS['xshell'].OPTIONS
ALL_SPECS = (*VIEWS.values(), *REGISTRY.framed.values())
VIEW_OPTIONS = frozenset(key for spec in ALL_SPECS for key in spec.options)
VIEW_NAMES = tuple(dict.fromkeys(view for _, view in VIEWS))
DIAGNOSTICS = {app: view for (app, view), spec in VIEWS.items()
               if view in ('run', 'build') and not spec.template}


def app_name(preset):
    return ALIASES.get(preset, preset)


def resolve(values):
    """Return the preset and registered view, or None for content-driven text styling."""
    preset, view = values.get('preset'), values.get('view')
    if not view:
        view = DEFAULT_VIEWS.get(preset) or navicat.panel(values)
    if not preset and not values.get('theme'):
        preset = REGISTRY.implicit.get(view)
        if not preset and values.get('sql_file'):
            preset = 'navicat'
        elif not preset and values.get('mysql_table'):
            preset = 'mysql'
        elif not view and not any(values.get(k) for k in ('lexer', 'plain_text', 'ansi')):
            path = values.get('input')
            if path:
                preset = REGISTRY.suffixes.get(path.suffix.lower())
        view = view or DEFAULT_VIEWS.get(preset)
    key = (app_name(preset), view)
    spec = lookup(preset, view, values.get('frame')) if key in VIEWS else None
    return preset, view, spec


def is_grid(values):
    _, _, spec = resolve(values)
    return bool(spec and spec.has_grid(values))


def has_view(preset, view):
    return (app_name(preset), view) in VIEWS


def lookup(preset, view, frame=None):
    key = (app_name(preset), view)
    alternative = REGISTRY.framed.get(key)
    if alternative and frame in alternative.frames:
        return alternative
    if key not in VIEWS:
        allowed = ', '.join(name for software, name in VIEWS if software == key[0])
        raise ValueError(f'{preset or "generic"} does not support --view {view} (available: {allowed})')
    return VIEWS[key]


def adjust_inherited(inherited, defaults, item):
    app = app_name(resolve({**inherited, **item})[0])
    if adjust := REGISTRY.inheritance.get(app):
        adjust(inherited, defaults, item)
