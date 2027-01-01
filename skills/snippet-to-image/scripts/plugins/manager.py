"""Offline management of trusted local plugins. Only check/test import the runtime."""
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unicodedata
import zipfile
from contextlib import contextmanager
from functools import partial
from pathlib import Path

from scripts.core.artifacts import atomic_writer
from scripts.core.limits import MAX_INPUT_BYTES
from . import discovery
from .lifecycle import PluginRegistry, generation


MAX_ENTRIES = 4096
CLI = Path(__file__).resolve().parents[1] / 'snip.py'


def _installed(state):
    # An unreadable manifest has only an Issue. A shadowed ID still has two paths.
    entries = {plugin.path: plugin for plugin in state.plugins}
    for issue in state.issues:
        if not issue.id.startswith('@'):
            entries.setdefault(issue.path, issue)
    return entries.values()


def _find(state, name, *, optional=False):
    item = max((p for p in _installed(state) if p.id == name), key=lambda p: p.builtin, default=None)
    if item is None and not optional:
        raise ValueError(f'找不到插件 {name}')
    return item


def _issue(state, item):
    return next((issue for issue in state.issues if issue.path == item.path), None)


def _summary(item, state, *, details=False, disabled=None):
    data = item.data if isinstance(item, discovery.Plugin) else {}
    result = data.copy() if details else {}
    enabled = item.id not in (state.disabled if disabled is None else disabled)
    issue = _issue(state, item)
    status = 'disabled' if not enabled else 'quarantined' if issue else 'active'
    result.update(id=item.id, name=data.get('name', item.id), version=data.get('version'),
                  path=str(item.path), builtin=item.builtin, enabled=enabled, status=status)
    if issue:
        result.update(issue.as_dict())
    return result


def inventory():
    state = discovery.snapshot()
    result = dict(plugins=[_summary(item, state) for item in _installed(state)])
    if issues := [issue.as_dict() for issue in state.issues if issue.id.startswith('@')]:
        result['issues'] = issues
    return result


def list_plugins():
    return inventory()['plugins']


def info(name):
    state = discovery.snapshot()
    return _summary(_find(state, name), state, details=True)


def _verify(name, *, render=False, preview=None):
    try:
        from .runtime import check_plugin
        result = check_plugin(name, render=render, preview=preview)
        if result.get('ok') is False:
            raise ValueError(result.get('error', '检查失败'))
        return {**result, 'id': name}
    except (Exception, SystemExit) as exc:
        raise ValueError(f'{name} 检查失败，{str(exc) or type(exc).__name__}') from exc


def check(name=None, *, render=False, preview=None):
    state = discovery.snapshot()
    with PluginRegistry(home=discovery.home(), snapshot=state).use():
        return _check(state, name, render, preview)


def _check(state, name, render, preview):
    if name is not None:
        item = _find(state, name)
        if name in state.disabled:
            raise ValueError(f'插件 {name} 已禁用')
        if issue := _issue(state, item):
            raise ValueError(f'{name} 检查失败，{issue.error}。{issue.hint}')
        return _verify(name, render=render, preview=preview)

    checks = [dict(ok=False, **issue.as_dict()) for issue in state.issues if not issue.disabled]
    for plugin in state.active:
        try:
            report = _verify(plugin.id)
            checks.append({**report, 'ok': True, 'builtin': plugin.builtin, 'path': str(plugin.path)})
        except (Exception, SystemExit) as exc:
            issue = discovery.Issue(id=plugin.id, path=plugin.path, builtin=plugin.builtin,
                                    stage='runtime', error=str(exc) or type(exc).__name__,
                                    hint=f'检查 {plugin.data["entry"]} 的入口和依赖')
            checks.append(dict(ok=False, **issue.as_dict()))
    result = dict(checks=checks, disabled=sorted(state.disabled))
    errors = [f"{item['id']}  {item['error']}" for item in checks if not item['ok']]
    if errors:
        result.update(ok=False, error='\n'.join(errors))
    return result


def _directory(path):
    if path.is_symlink() or (path.exists() and not path.is_dir()):
        raise ValueError(f'需要普通目录 {path}')


@contextmanager
def _editing():
    root = discovery.home()
    _directory(root)
    _directory(root / 'plugins')
    state = root / 'disabled.json'
    if state.is_symlink() or (state.exists() and not state.is_file()):
        raise ValueError(f'需要普通文件 {state}')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    # One writer at a time. Never clean a pre-existing directory, even after a crash.
    work = root / '.plugin-update'
    try:
        work.mkdir(mode=0o700)
    except FileExistsError:
        raise ValueError(f'插件目录正在更新，或上次更新中断，请检查 {work}') from None
    try:
        yield work, discovery.disabled_ids()
        generation().owner.refresh()
    finally:
        shutil.rmtree(work)


def _save_disabled(root, disabled):
    with atomic_writer(root / 'disabled.json', 0o600) as stream:
        stream.write((json.dumps(sorted(disabled), ensure_ascii=False) + '\n').encode('utf-8'))


def _local_entries(root, folder):
    for path in folder.iterdir():
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            yield relative, None, None
            yield from _local_entries(root, path)
        elif stat.S_ISREG(info.st_mode):
            yield relative, info.st_size, partial(path.open, 'rb')
        else:
            raise ValueError(f'插件含符号链接或特殊文件 {path}')


def _entries(source):
    info = source.lstat()
    if stat.S_ISDIR(info.st_mode):
        yield from _local_entries(source, source)
        return
    if not stat.S_ISREG(info.st_mode) or source.suffix.lower() != '.zip':
        raise ValueError('请指定受信任的本地插件目录或 ZIP 文件')
    if info.st_size > MAX_INPUT_BYTES:
        raise ValueError('插件压缩包过大')
    with zipfile.ZipFile(source) as archive:
        for item in archive.infolist():
            kind = stat.S_IFMT(item.external_attr >> 16)
            directory = item.is_dir()
            if (kind not in (0, stat.S_IFDIR if directory else stat.S_IFREG) or item.flag_bits & 1 or
                    item.orig_filename != item.filename or (directory and item.file_size)):
                raise ValueError(f'ZIP 成员类型无效 {item.orig_filename!r}')
            yield item.filename.removesuffix('/'), None if directory else item.file_size, partial(archive.open, item)


def _stage(source, destination, *, exclude=None):
    destination.mkdir(mode=0o700, parents=True)
    total = 0
    names = set()
    for relative, size, reader in _entries(source):
        parts = relative.split('/')
        if ('\\' in relative or ':' in relative or len(parts) > 64 or
                any(part in ('', '.', '..') or part.endswith(('.', ' ')) for part in parts)):
            raise ValueError(f'无效的插件文件路径 {relative!r}')
        key = unicodedata.normalize('NFC', relative).casefold()
        if key in names:
            raise ValueError(f'插件文件名重复 {relative!r}')
        names.add(key)
        total += size or 0
        if total > MAX_INPUT_BYTES or len(names) > MAX_ENTRIES:
            raise ValueError('插件解包大小或文件数量超限')
        if '__pycache__' in parts or key.endswith(('.pyc', '.pyo')) or (exclude and exclude(parts)):
            continue
        path = destination.joinpath(*parts)
        if size is None:
            path.mkdir(parents=True, exist_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        with reader() as stream, path.open('xb') as output:
            remaining = size
            while block := stream.read(min(remaining + 1, 1024 * 1024)):
                remaining -= len(block)
                if remaining < 0:
                    break
                output.write(block)
            if remaining:
                raise ValueError(f'插件文件大小有变化 {relative}')
    # Accept ZIPs made from the plugin folder as well as ZIPs of its contents.
    if not (destination / 'plugin.json').is_file():
        children = list(destination.iterdir())
        if len(children) == 1 and children[0].is_dir():
            destination = children[0]
    return discovery.read_plugin(destination)


def _preflight(work, state, name, *, isolated=False, preview=None):
    """Run normal discovery against a temporary home. Do not run plugin test scripts."""
    _save_disabled(work, state.disabled)
    for plugin in state.active:
        if plugin.builtin:
            continue
        target = work / 'plugins' / plugin.id
        if isolated or plugin.id == name:
            _stage(plugin.path, target)
        else:
            # Writes by an entry must not change an installed dependency via a hard link.
            shutil.copytree(plugin.path, target, symlinks=True)
    return _probe(name, work=work, preview=preview)


def _probe(name, *, work, preview=None):
    action = ['test', name, '-o', preview] if preview else ['check', name]
    env = {**os.environ, 'SNIPPET_PLUGIN_HOME': str(work.resolve())}
    # Each hook and browser operation has its own deadline. Killing the supervising
    # CLI first would leave its isolated worker without a process to reap it.
    proc = subprocess.run([sys.executable, '-I', '-B', CLI, 'plugin', *action, '--json'],
                          cwd=work, env=env, capture_output=True, text=True, errors='replace',
                          stdin=subprocess.DEVNULL)
    try:
        report = json.loads(proc.stdout)
        if not isinstance(report, dict):
            raise ValueError
    except ValueError:
        raise ValueError(f'{name} 注册检查异常退出（退出码 {proc.returncode}）{proc.stderr.strip()}') from None
    if (proc.returncode or report.get('ok') is not True or report.get('id') != name or
            type(report.get('views')) is not int or report['views'] <= 0):
        raise ValueError(report.get('error') or f'{name} 注册检查失败')
    report.pop('command', None)
    return report


def set_enabled(name, enabled):
    with _editing() as (work, disabled):
        before = discovery.snapshot(disabled=disabled)
        item = _find(before, name)
        if not discovery._valid_id(name):
            raise ValueError(f'无效的插件 ID {name}')
        updated = disabled - {name} if enabled else disabled | {name}
        after = discovery.snapshot(disabled=updated)
        discovery.validate_change(before, after, required=name if enabled else None)
        if enabled:
            _preflight(work, after, name)
        if updated != disabled:
            _save_disabled(work.parent, updated)
        return _summary(item, after)


def _external(plugin, target):
    if plugin.builtin:
        raise ValueError(f'{plugin.id} 是内置插件，只能启用或禁用')
    _directory(target)
    if plugin.path.resolve() != target.resolve() or not target.is_dir():
        raise ValueError(f'插件目录不匹配 {target}')


@contextmanager
def _backup(target):
    """Move an existing plugin outside discovery, preserving any local edits on success too."""
    backups = target.parent.parent / 'backups'
    _directory(backups)
    backups.mkdir(exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(dir=backups, prefix=target.name + '-'))
    old = folder / target.name
    try:
        os.rename(target, old)
        try:
            yield str(old)
        except BaseException:
            try:
                if os.path.lexists(target):
                    raise FileExistsError(f'目标已被占用 {target}')
                os.rename(old, target)
            except OSError as exc:
                raise ValueError(f'自动恢复失败，原目录保留在 {old}，{exc}') from exc
            raise
    finally:
        if not os.path.lexists(old):
            folder.rmdir()


def _local_source(source):
    source = Path(source).expanduser()
    if str(source).startswith(('//', '\\\\')) or (source.parts and not source.drive and ':' in source.parts[0]):
        raise ValueError('请指定受信任的本地插件目录或 ZIP 文件')
    return source


def _candidate(candidate, disabled):
    """Validate the proposed replacement even if its installed copy is disabled."""
    before = discovery.snapshot(disabled=disabled)
    target = discovery.home() / 'plugins' / candidate.id
    previous = _find(before, candidate.id, optional=True)
    if previous:
        _external(previous, target)
        if (isinstance(previous, discovery.Plugin) and
                discovery.version_tuple(candidate.version) < discovery.version_tuple(previous.version)):
            raise ValueError(f'{candidate.id} 已安装更高版本 {previous.version}')
    elif os.path.lexists(target):
        raise ValueError(f'目标已存在且未识别为插件 {target}')
    after = discovery.snapshot(extra=candidate, disabled=disabled - {candidate.id})
    discovery.validate_change(before, after, required=candidate.id)
    return previous, after


def _manifest_stamp(target):
    # A broken manifest cannot be parsed for the post-probe comparison.
    _directory(target)
    try:
        info = (target / 'plugin.json').lstat()
    except FileNotFoundError:
        info = target.lstat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def install(source):
    source = _local_source(source)
    with _editing() as (work, disabled):
        root = work.parent / 'plugins'
        if work.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(root.resolve()):
            raise ValueError('插件源与安装目录重叠')
        candidate = _stage(source, work / 'package')
        name = candidate.id
        target = root / name
        stage = work / 'plugins' / name
        stage.parent.mkdir(mode=0o700)
        os.rename(candidate.path, stage)
        candidate = discovery.read_plugin(stage)
        previous, after = _candidate(candidate, disabled)
        stamp = _manifest_stamp(target) if previous else None
        _preflight(work / 'probe', after, name)
        result = {**_summary(candidate, after, disabled=disabled), 'path': str(target)}
        # A manual change during the subprocess must not be mistaken for the old installation.
        _directory(root)
        if previous:
            if _manifest_stamp(target) != stamp:
                raise ValueError(f'检查期间插件目录已变化 {target}')
            with _backup(target) as result['backup']:
                os.rename(stage, target)
        else:
            root.mkdir(exist_ok=True, mode=0o700)
            if os.path.lexists(target):
                raise ValueError(f'检查期间目标已被占用 {target}')
            os.rename(stage, target)
        return result


def uninstall(name):
    with _editing() as (work, disabled):
        before = discovery.snapshot(disabled=disabled)
        plugin = _find(before, name)
        target = work.parent / 'plugins' / name
        _external(plugin, target)
        updated = disabled - {name}
        after = discovery.snapshot(disabled=updated, exclude=name)
        discovery.validate_change(before, after, removed=name)
        with _backup(target) as backup:
            if updated != disabled:
                _save_disabled(work.parent, updated)
        return dict(id=name, version=getattr(plugin, 'version', None), backup=backup)
