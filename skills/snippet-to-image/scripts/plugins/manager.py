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


MAX_ENTRIES = 4096
CLI = Path(__file__).resolve().parents[1] / 'snip.py'


def _find(plugins, name):
    for plugin in plugins:
        if plugin.id == name:
            return plugin
    raise ValueError(f'找不到插件 {name}')


def _summary(plugin, disabled):
    return dict(id=plugin.id, name=plugin.data['name'], version=plugin.data['version'],
                path=str(plugin.path), builtin=plugin.builtin, enabled=plugin.id not in disabled)


def list_plugins():
    disabled = discovery.disabled_ids()
    return [_summary(p, disabled) for p in discovery.discover(disabled=disabled)]


def info(name):
    disabled = discovery.disabled_ids()
    plugin = _find(discovery.discover(disabled=disabled), name)
    return {**plugin.data, **_summary(plugin, disabled)}


def check(name=None, *, render=False, preview=None):
    disabled = discovery.disabled_ids()
    plugins = discovery.discover(disabled=disabled)
    if name is not None:
        _find(plugins, name)
        if name in disabled:
            raise ValueError(f'插件 {name} 已禁用')
    discovery.validate_enabled(plugins, disabled)
    from .runtime import check_plugin

    def verify(key):
        try:
            result = check_plugin(key, render=render, preview=preview)
            if result.get('ok') is False:
                raise ValueError(result.get('error', '检查失败'))
            return {**result, 'id': key}
        except (Exception, SystemExit) as exc:
            raise ValueError(f'{key} 检查失败，{exc}') from exc

    if name is not None:
        return verify(name)
    return dict(checks=[verify(p.id) for p in plugins if p.id not in disabled], disabled=sorted(disabled))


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


def _preflight(work, plugins, disabled, name, *, isolated=False, preview=None):
    """Run normal discovery against a temporary home. Do not run plugin test scripts."""
    _save_disabled(work, disabled)
    for plugin in plugins:
        if plugin.builtin or plugin.id in disabled:
            continue
        target = work / 'plugins' / plugin.id
        if target == plugin.path:
            continue
        if isolated or plugin.id == name:
            # Development probes must not write through links into the user's installation.
            _stage(plugin.path, target)
        else:
            # The temporary home shares a volume with existing external dependencies.
            shutil.copytree(plugin.path, target, copy_function=os.link, symlinks=True)
    action = ['test', name, '-o', preview] if preview else ['check', name]
    proc = subprocess.run([sys.executable, '-I', '-B', CLI, 'plugin', *action, '--json'],
                          cwd=work, env={**os.environ, 'SNIPPET_PLUGIN_HOME': str(work.resolve())},
                          capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    try:
        report = json.loads(proc.stdout)
    except ValueError:
        raise ValueError(f'{name} 注册检查异常退出 {proc.stderr.strip()}') from None
    if proc.returncode or not report.get('ok') or report.get('id') != name:
        raise ValueError(report.get('error') or f'{name} 注册检查失败')
    return report


def set_enabled(name, enabled):
    with _editing() as (work, disabled):
        updated = disabled - {name} if enabled else disabled | {name}
        plugins = discovery.discover(disabled=updated)
        plugin = _find(plugins, name)
        discovery.validate_enabled(plugins, updated)
        if updated != disabled:
            if enabled:
                _preflight(work, plugins, updated, name)
            _save_disabled(work.parent, updated)
        return _summary(plugin, updated)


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


def _upgrade(candidate, target, disabled):
    previous = next((p for p in discovery.discover(disabled=disabled) if p.id == candidate.id), None)
    if previous:
        _external(previous, target)
        if discovery.version_tuple(candidate.version) < discovery.version_tuple(previous.version):
            raise ValueError(f'{candidate.id} 已安装更高版本 {previous.version}')
    elif os.path.lexists(target):
        raise ValueError(f'目标已存在且未识别为插件 {target}')
    return previous


def install(source):
    source = _local_source(source)
    with _editing() as (work, disabled):
        root = work.parent / 'plugins'
        if work.resolve().is_relative_to(source.resolve()) or source.resolve().is_relative_to(root.resolve()):
            raise ValueError('插件源与安装目录重叠')
        candidate = _stage(source, work / 'package')
        name = candidate.id
        target = root / name
        previous = _upgrade(candidate, target, disabled)
        stage = work / 'plugins' / name
        stage.parent.mkdir(mode=0o700)
        os.rename(candidate.path, stage)
        candidate = discovery.read_plugin(stage)
        # Test even a disabled upgrade, without changing the user's enabled set.
        checking = disabled - {name}
        plugins = discovery.discover(extra=candidate, disabled=checking)
        discovery.validate_enabled(plugins, checking)
        _preflight(work, plugins, checking, name)
        result = {**_summary(candidate, disabled), 'path': str(target)}
        # A manual change during the subprocess must not be mistaken for the old installation.
        _directory(root)
        if previous:
            if discovery.read_plugin(target).data != previous.data:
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
        plugins = discovery.discover(disabled=disabled)
        plugin = _find(plugins, name)
        target = work.parent / 'plugins' / name
        _external(plugin, target)
        updated = disabled - {name}
        remaining = tuple(p for p in plugins if p.id != name)
        discovery.validate_enabled(remaining, updated)
        with _backup(target) as backup:
            if updated != disabled:
                _save_disabled(work.parent, updated)
        return dict(id=name, version=plugin.data['version'], backup=backup)
