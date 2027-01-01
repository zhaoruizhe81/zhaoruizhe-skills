"""Read installed manifests without importing the software they describe."""
import json
import re
import sys
from dataclasses import dataclass
from importlib import import_module
from importlib.machinery import ModuleSpec
from pathlib import Path
from types import ModuleType

from . import API_VERSION
from .lifecycle import generation, scoped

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


@dataclass(frozen=True)
class Issue:
    id: str
    path: Path
    builtin: bool
    stage: str
    error: str
    hint: str
    disabled: bool = False
    component: str | None = None

    def as_dict(self):
        details = dict(id=self.id, path=str(self.path), builtin=self.builtin, stage=self.stage,
                       error=self.error, hint=self.hint, disabled=self.disabled)
        if self.component:
            details['component'] = self.component
        return details


@dataclass(frozen=True)
class Snapshot:
    plugins: tuple[Plugin, ...]
    active: tuple[Plugin, ...]
    disabled: frozenset[str]
    issues: tuple[Issue, ...]


def home():
    return generation().home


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
        result = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique)
        # A lone surrogate or an overflowing number would break every later JSON response.
        json.dumps(result, ensure_ascii=False, allow_nan=False).encode('utf-8')
        return result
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
    values = _json(path) if path.exists() or path.is_symlink() else []
    if not isinstance(values, list) or not all(map(_valid_id, values)):
        raise ValueError(f'{path}: expected an array of plugin IDs')
    return set(values)


def read_plugin(path, *, builtin=False, draft=False):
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
    if not draft and (not isinstance(data.get('views'), list) or not data['views']):
        raise ValueError(f'{name}: expected at least one view')
    return Plugin(name, path, data, builtin)


def _scan(root, builtin, skip, disabled, issues):
    try:
        if root.is_symlink():
            raise ValueError(f'plugin root cannot be a symlink: {root}')
        folders = sorted(root.iterdir()) if root.exists() else []
    except (OSError, ValueError) as exc:
        issues.append(Issue('@builtin' if builtin else '@plugins', root, builtin, 'discovery', str(exc),
                            '请检查插件根目录和读取权限'))
        return
    for folder in folders:
        name = folder.name
        if name.startswith('.') or name in skip or name == '__pycache__':
            continue
        try:
            if folder.is_symlink():
                raise ValueError('plugin directory cannot be a symlink')
            if not folder.is_dir():
                continue
            manifest = folder / 'plugin.json'
            if not (manifest.exists() or manifest.is_symlink() or (folder / 'plugin.py').is_file()):
                continue
            plugin = read_plugin(folder, builtin=builtin)
            if plugin.id != name:
                raise ValueError(f'mismatched plugin id {plugin.id!r}, expected {name!r}')
            yield plugin
        except (OSError, ValueError, RuntimeError) as exc:
            issues.append(Issue(name, folder, builtin, 'manifest', str(exc),
                                '请修复 plugin.json 或重新安装插件', name in disabled))


def snapshot(*, extra=None, disabled=None, exclude=None):
    """Inspect the filesystem without importing providers or changing persistent state."""
    from .resolution import resolve

    issues = []
    state_error = False
    if disabled is None:
        try:
            disabled = disabled_ids()
        except (OSError, ValueError) as exc:
            state_error = True
            disabled = set()
            issues.append(Issue('@state', home() / 'disabled.json', False, 'state', str(exc),
                                '请恢复 disabled.json 为插件 ID 数组，修复前暂停加载外接插件'))
    disabled = frozenset(disabled)
    plugins = list(_scan(GUI_ROOT, True, {'components', 'vendor'}, disabled, issues))
    reserved = {p.id for p in plugins} | {e.id for e in issues if e.builtin}
    skip = {exclude, extra.id if extra else None}
    for plugin in _scan(home() / 'plugins', False, skip, disabled, issues):
        if plugin.id in reserved:
            issues.append(Issue(plugin.id, plugin.path, False, 'conflict', 'duplicate built-in plugin id',
                                '请移走同名外接目录或修改外接插件 ID 和目录名', plugin.id in disabled))
        else:
            plugins.append(plugin)
    if extra:
        if extra.id in reserved:
            raise ValueError(f'cannot replace built-in plugin {extra.id}')
        plugins.append(extra)
    plugins.sort(key=lambda p: (p.data.get('order', 1000), p.id))
    candidates = []
    for plugin in plugins:
        if plugin.id in disabled:
            continue
        if state_error and not plugin.builtin:
            issues.append(Issue(plugin.id, plugin.path, False, 'state', 'disabled.json 损坏，启用状态未知',
                                issues[0].hint))
        else:
            candidates.append(plugin)
    enabled = resolve(candidates, issues)
    return Snapshot(tuple(plugins), enabled, disabled, tuple(issues))


def discover(*, extra=None, disabled=None):
    return snapshot(extra=extra, disabled=disabled).plugins


def validate_enabled(plugins, disabled):
    from .resolution import resolve
    issues = []
    resolve([p for p in plugins if p.id not in disabled], issues)
    if issues:
        raise ValueError(issues[0].error)


def validate_change(before, after, *, required=None, removed=None):
    """An edit may repair a broken installation, but must never evict a working provider."""
    expected = {p.id for p in before.active if p.id not in after.disabled and p.id != removed}
    if required:
        expected.add(required)
    missing = expected - {p.id for p in after.active}
    if missing:
        issue = next((e for e in after.issues if e.id in missing), None)
        if issue:
            raise ValueError(f'{issue.id}: {issue.error}。{issue.hint}')
        raise ValueError(f'插件不可用 {", ".join(sorted(missing))}')


@scoped
def report():
    # The generation owns the snapshot even if a derived cache is cleared.
    state = generation()
    if state.snapshot is None:
        state.snapshot = snapshot()
    return state.snapshot


def active():
    return report().active


def unavailable(name):
    """Explain an unavailable app or alias without mistaking a shadow for its owner."""
    state = report()
    for plugin in state.plugins:
        aliases = plugin.data.get('aliases')
        versions = plugin.data.get('versions')
        if (name == plugin.id or isinstance(aliases, list) and name in aliases or
                isinstance(versions, dict) and name in versions):
            if plugin in state.active:
                return None
            name = plugin.id
            break
    if name in state.disabled:
        return f'插件 {name} 已禁用，用 snip plugin enable {name} 启用'
    for issue in state.issues:
        if issue.id == name:
            return f'插件 {name} 已隔离（{issue.stage}） {issue.error}。{issue.hint}'
    return None


@scoped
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
