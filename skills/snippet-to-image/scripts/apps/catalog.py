"""Compose software registrations once without launching Chromium."""
from scripts.apps.document import register_document
from scripts.apps.registry import Registry, ViewSpec
from scripts.arguments import app_frame
from scripts.plugins.discovery import active, by_id, unavailable
from scripts.plugins.runtime import register_plugins


def _build():
    registry = Registry()
    register_document(registry, None, ('editor', 'terminal'))
    register_plugins(registry, active())
    return registry


REGISTRY = _build()
VIEWS = REGISTRY.views
ALIASES = REGISTRY.aliases
DEFAULT_VIEWS = REGISTRY.defaults
ALL_SPECS = (*VIEWS.values(), *REGISTRY.framed.values())
LEGACY_FRAME = frozenset(p.id for p in active() if p.data.get('legacy_frame'))
LEGACY_OPTIONS = frozenset(k for s in ALL_SPECS if s.app in LEGACY_FRAME for k in s.options)
DATABASE_VIEWS = {s.view: s.panel_flag for s in ALL_SPECS if s.panel_flag}
_LAYOUT = next((p.data['layout_view'] for p in active() if 'layout_view' in p.data), None)
_INFER = {key: p.id for p in active() for key in p.data.get('infer_on', ())}
_OS = {p.data['default_for_os']: p.id for p in active() if 'default_for_os' in p.data}
_SHELL = {p.data['default_for_shell']: p.id for p in active() if 'default_for_shell' in p.data}
VIEW_OPTIONS = frozenset(key for spec in ALL_SPECS for key in spec.options)
VIEW_NAMES = tuple(dict.fromkeys(view for _, view in VIEWS))
DIAGNOSTICS = {p.id: p.data['diagnostic_view'] for p in active() if 'diagnostic_view' in p.data}


def app_name(preset):
    return ALIASES.get(preset, preset)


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
    """Choose a window for an explicit app, leaving document auto-detection intact."""
    preset = values.get('preset')
    if not preset or values.get('frame') == 'none':
        return
    key = app_name(preset)
    view = values.get('view') or DEFAULT_VIEWS.get(preset)
    if not view and not any(values.get(k) for k in ('grid', 'structure', 'messages', 'layout', 'sql_file')):
        views = [name for owner, name in REGISTRY.framed if owner == key]
        if values.get('ansi') or values.get('mysql_table') or values.get('command') is not None:
            view = 'terminal' if has_view(preset, 'terminal') else None
        elif views:
            view = views[0]
        if view:
            values['view'] = view
    if alternative := REGISTRY.framed.get((key, view)):
        values.setdefault('frame', app_frame(alternative.frames))


def default_style(system, shell):
    if shell in _SHELL and metadata(_SHELL[shell]).get('session_os') == system:
        return _SHELL[shell]
    return _OS.get(system)


def resolve(values):
    """Return the preset and registered view, or None for content-driven text styling."""
    preset, view = values.get('preset'), values.get('view')
    if not view:
        view = DEFAULT_VIEWS.get(preset) or next((key for key, flag in DATABASE_VIEWS.items() if values.get(flag)),
                                               _LAYOUT if values.get('layout') else None)
        if not view and any(values.get(k) for k in ('grid', 'structure', 'messages', 'layout')):
            raise ValueError('no enabled plugin supports the requested database panel')
    if not preset and not values.get('theme'):
        preset = REGISTRY.implicit.get(view)
        preset = preset or next((app for key, app in _INFER.items() if values.get(key)), None)
        if not preset and not view and not any(values.get(k) for k in ('lexer', 'plain_text', 'ansi')):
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
