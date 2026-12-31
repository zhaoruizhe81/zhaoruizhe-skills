"""Compose software registrations once. Neither engine starts at import time."""
from . import (access, bigdata, creative, ensp, java_workspace, jupyter, navicat, packet_tracer,
               ssms, vmware, windows_client, windows_server, wireshark, xshell)
from .navicat import DATABASE_VIEWS
from .registry import CODE, LOG, Registry, ViewSpec


def _idle_rules(view, values):
    yield ('mysql_table',), 'requires a plain text terminal'


def _build():
    registry = Registry()
    content = {
        None: ('editor', 'terminal'), 'vscode': ('editor', 'terminal'), 'idea': ('editor', 'terminal'),
        'pycharm': ('editor', 'terminal', 'run'), 'devcpp': ('run',), 'keil': ('build',),
        'python-idle': ('editor', 'terminal'), 'cmd': ('terminal',), 'powershell': ('terminal',),
        'ubuntu': ('terminal',), 'mysql': ('terminal',),
    }
    for app, views in content.items():
        for view in views:
            modes = CODE if view == 'editor' else LOG
            if view == 'terminal' and app != 'python-idle':
                modes += ('mysql_table',)
            registry.add(ViewSpec(app, view, modes=modes, prompt=view == 'terminal' and app not in ('mysql', 'python-idle'),
                                  rules=_idle_rules if app == 'python-idle' else None))
    registry.application('vscode', aliases=('vscode-dark', 'vscode-light'))
    for provider in (xshell, navicat, vmware, wireshark, creative, java_workspace, jupyter, bigdata,
                     ensp, packet_tracer, windows_server, windows_client, ssms, access):
        provider.register(registry)
    return registry


REGISTRY = _build()
VIEWS = REGISTRY.views
ALIASES = REGISTRY.aliases
DEFAULT_VIEWS = REGISTRY.defaults
XSHELL_OPTIONS = xshell.OPTIONS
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
