"""One view catalog per registry generation, built from declarations alone."""
from scripts.apps.document import register_document
from scripts.apps.registry import Registry, ViewSpec
from scripts.capabilities import Routing
from scripts.plugins.discovery import active, by_id, unavailable
from scripts.plugins.lifecycle import scoped
from scripts.plugins.runtime import register_plugins


class Catalog:
    def __init__(self, plugins):
        registry = Registry()
        register_document(registry, None, ('editor', 'terminal'))
        register_plugins(registry, plugins)
        self.registry = registry
        self.routing = Routing(registry, plugins)
        specs = (*registry.views.values(), *registry.framed.values())
        legacy = frozenset(p.id for p in plugins if p.data.get('legacy_frame'))
        self.index = dict(
            REGISTRY=registry, VIEWS=registry.views, ALIASES=registry.aliases, DEFAULT_VIEWS=registry.defaults,
            ALL_SPECS=specs, LEGACY_FRAME=legacy, DATABASE_VIEWS=self.routing.panels,
            LEGACY_OPTIONS=frozenset(k for s in specs if s.app in legacy for k in s.options),
            VIEW_NAMES=tuple(dict.fromkeys(view for _, view in registry.views)),
            DIAGNOSTICS={p.id: p.data['diagnostic_view'] for p in plugins if 'diagnostic_view' in p.data})


@scoped
def current():
    return Catalog(active())


def __getattr__(name):
    if name.isupper() and name in current().index:
        return current().index[name]
    raise AttributeError(name)


def app_name(preset):
    return current().registry.aliases.get(preset, preset)


def metadata(preset):
    plugin = by_id().get(app_name(preset))
    return plugin.data if plugin else {}


def canonical_style(name, choices):
    if name in choices:
        return name
    styles = metadata(name).get('document', {}).get('presets', ())
    if styles:
        return styles[0]
    raise ValueError(unavailable(name) or f'未启用或未知的软件 {name}，用 snip list 查看可用软件')


def application_defaults(values):
    current().routing.application_defaults(values)


def default_style(system, shell):
    return current().routing.default_style(system, shell)


def resolve(values):
    preset, view = current().routing.select(values)
    spec = lookup(preset, view, values.get('frame')) if has_view(preset, view) else None
    return preset, view, spec


def is_grid(values):
    _, _, spec = resolve(values)
    return bool(spec and spec.has_grid(values))


def has_view(preset, view):
    return (app_name(preset), view) in current().registry.views


def lookup(preset, view, frame=None):
    registry = current().registry
    key = (app_name(preset), view)
    alternative = registry.framed.get(key)
    if alternative and frame in alternative.frames:
        return alternative
    if key not in registry.views:
        allowed = ', '.join(name for software, name in registry.views if software == key[0])
        raise ValueError(f'{preset or "generic"} does not support --view {view} (available: {allowed})')
    return registry.views[key]


def adjust_inherited(inherited, defaults, item):
    app = app_name(resolve({**inherited, **item})[0])
    if adjust := current().registry.inheritance.get(app):
        adjust(inherited, defaults, item)
