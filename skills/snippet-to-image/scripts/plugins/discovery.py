"""Read installed manifests without importing the software they describe."""
import json
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType

from . import API_VERSION

GUI_ROOT = Path(__file__).resolve().parents[2] / 'gui'
ID = re.compile(r'[a-z][a-z0-9_-]{0,63}')


@dataclass(frozen=True)
class Plugin:
    id: str
    path: Path
    data: dict
    builtin: bool = False

    @property
    def version(self):
        return self.data['version']


def home():
    override = os.environ.get('SNIPPET_PLUGIN_HOME')
    return Path(override).expanduser().absolute() if override else Path.home() / '.config/snippet-to-image'


def _unique(items):
    obj = {}
    for key, value in items:
        if key in obj:
            raise ValueError(f'duplicate JSON key {key!r}')
        obj[key] = value
    return obj


def _json(path):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024 * 1024:
            raise ValueError('expected a regular JSON file up to 1 MiB')
        return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique)
    except (OSError, ValueError, RecursionError) as exc:
        raise ValueError(f'{path}: {exc}') from None


def _valid_id(name):
    return isinstance(name, str) and ID.fullmatch(name) and name not in ('components', 'vendor')


def version_tuple(text):
    if not isinstance(text, str) or not re.fullmatch(r'(?:0|[1-9]\d{0,8})(?:\.(?:0|[1-9]\d{0,8})){2}', text, re.ASCII):
        raise ValueError(f'invalid version {text!r}, expected x.y.z')
    return tuple(map(int, text.split('.')))


def disabled_ids():
    path = home() / 'disabled.json'
    values = _json(path) if path.exists() else []
    if not isinstance(values, list) or not all(map(_valid_id, values)):
        raise ValueError(f'{path}: expected an array of plugin IDs')
    return set(values)


def read_plugin(path, *, builtin=False):
    path = Path(path).absolute()
    data = _json(path / 'plugin.json')
    if path.is_symlink() or not isinstance(data, dict) or not _valid_id(data.get('id')):
        raise ValueError(f'{path}: invalid plugin directory or id')
    name = data['id']
    if not isinstance(data.get('name'), str) or not data['name'].strip():
        raise ValueError(f'{name}: missing display name')
    version_tuple(data.get('version'))
    if type(data.get('api_version')) is not int or data['api_version'] != API_VERSION:
        raise ValueError(f'{name}: expected api_version {API_VERSION}')
    entry = data.get('entry')
    if not isinstance(entry, str) or not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]*\.py', entry):
        raise ValueError(f'{name}: missing or invalid Python entry')
    if data.get('provider', 'configure') not in ('registry', 'configure'):
        raise ValueError(f'{name}: invalid provider')
    for key in ('order', 'surface_order'):
        if type(data.get(key, 0)) is not int:
            raise ValueError(f'{name}: invalid {key}')
    requires = data.get('requires', {})
    if not isinstance(requires, dict) or not all(map(_valid_id, requires)):
        raise ValueError(f'{name}: requires must map plugin IDs to minimum versions')
    for version in requires.values():
        version_tuple(version)
    if not isinstance(data.get('views'), list) or not data['views']:
        raise ValueError(f'{name}: expected at least one view')
    return Plugin(name, path, data, builtin)


def discover(*, extra=None, disabled=None):
    """List providers including disabled ones. A staged candidate may replace a user plugin."""
    plugins = {}
    for root, builtin in ((GUI_ROOT, True), (home() / 'plugins', False)):
        if root.is_symlink():
            raise ValueError(f'plugin root cannot be a symlink: {root}')
        for path in sorted(root.glob('*/plugin.json')):
            if path.parent.name.startswith('.'):
                continue
            if extra and not builtin and path.parent.name == extra.id:
                continue
            plugin = read_plugin(path.parent, builtin=builtin)
            if plugin.id != path.parent.name or plugin.id in plugins:
                raise ValueError(f'{path}: duplicate or mismatched plugin id {plugin.id}')
            plugins[plugin.id] = plugin
    if extra:
        if extra.id in plugins:
            raise ValueError(f'cannot replace built-in plugin {extra.id}')
        plugins[extra.id] = extra
    return tuple(sorted(plugins.values(), key=lambda p: (p.data.get('order', 1000), p.id)))


def validate_enabled(plugins, disabled):
    from .schema import validate_declarations

    enabled = {p.id: p for p in plugins if p.id not in disabled}
    checked, visiting = set(), set()

    def visit(name):
        if name in checked:
            return
        if name in visiting:
            raise ValueError(f'cyclic plugin dependency involving {name}')
        visiting.add(name)
        for dep, minimum in enabled[name].data.get('requires', {}).items():
            if dep not in enabled or version_tuple(enabled[dep].version) < version_tuple(minimum):
                raise ValueError(f'{name} requires {dep} >= {minimum} to be enabled')
            visit(dep)
        visiting.remove(name)
        checked.add(name)

    for name in enabled:
        visit(name)
    validate_declarations(tuple(enabled.values()))


@lru_cache(maxsize=1)
def active():
    disabled = disabled_ids()
    entries = discover(disabled=disabled)
    validate_enabled(entries, disabled)
    return tuple(p for p in entries if p.id not in disabled)


@lru_cache(maxsize=1)
def by_id():
    return {p.id: p for p in active()}


def load_module(plugin, module):
    """Only entry names from validated manifests or fixed provider helpers reach this boundary."""
    if module not in (plugin.data['entry'][:-3], 'options', 'surface', 'document'):
        raise ValueError(f'{plugin.id}: unknown module {module}')
    if plugin.builtin:
        return import_module(f'gui.{plugin.id}.{module}')
    # Private packages permit relative imports without adding any directory to sys.path.
    package = '_snippet_provider_' + plugin.id
    if package not in sys.modules:
        mod = ModuleType(package)
        mod.__spec__ = ModuleSpec(package, loader=None, is_package=True)
        mod.__path__ = [str(plugin.path)]
        sys.modules[package] = mod
    elif sys.modules[package].__path__ != [str(plugin.path)]:
        raise ValueError(f'{plugin.id}: changed plugin directory, start a fresh process')
    return import_module(f'{package}.{module}')
