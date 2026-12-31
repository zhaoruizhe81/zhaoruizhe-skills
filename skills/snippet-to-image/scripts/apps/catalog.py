"""Compose software registrations once. Neither engine starts at import time."""
from . import (access, bigdata, creative, ensp, java_workspace, jupyter, navicat, packet_tracer,
               ssms, vmware, windows_client, windows_server, wireshark, xshell)
from .navicat import DATABASE_VIEWS
from .registry import Registry, ViewSpec


def _idle_rules(view, values):
    yield ('mysql_table',), 'requires a plain text terminal'


def _build():
    registry = Registry()
    content = {
        None: ('editor', 'terminal'), 'vscode': ('editor', 'terminal'), 'idea': ('editor', 'terminal'),
        'pycharm': ('editor', 'terminal', 'run'), 'devcpp': ('run',), 'keil': ('build',),
        'python-idle': ('editor', 'terminal'), 'cmd': ('terminal',), 'powershell': ('terminal',),
        'ubuntu': ('terminal',), 'mysql': ('terminal',), 'navicat': ('editor', *DATABASE_VIEWS),
    }
    for app, views in content.items():
        for view in views:
            registry.add(ViewSpec(app, view, prompt=view == 'terminal' and app not in ('mysql', 'python-idle'),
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


def app_name(preset):
    return ALIASES.get(preset, preset)


def infer_notebook(path, view, theme, literal):
    if view == 'notebook' or (not view and not theme and not literal and path and path.suffix.lower() == '.ipynb'):
        return 'jupyter'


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
    app = app_name(item.get('preset', inherited.get('preset')))
    if adjust := REGISTRY.inheritance.get(app):
        adjust(inherited, defaults, item)


def mode_fits(key, view, layout, paired_editor=False):
    if view in DATABASE_VIEWS:
        return DATABASE_VIEWS[view] == key or (key == 'lexer' and bool(layout))
    if key in DATABASE_VIEWS.values():
        return False
    if view == 'console':
        return key == 'ansi'
    if view == 'notebook':
        return key == 'lexer'
    if view not in ('editor', 'query', 'terminal', 'run', 'debug', 'build'):
        return False
    if key == 'lexer':
        return view in ('editor', 'query') or paired_editor
    if key == 'mysql_table':
        return view == 'terminal'
    return not (view in ('editor', 'query') and key == 'ansi')
