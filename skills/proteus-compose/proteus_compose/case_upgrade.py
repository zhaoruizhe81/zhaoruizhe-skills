"""本地案例版本切换。备份保持原安装目录名，沿用已有收据和完整性检查。"""

import re
from contextlib import ExitStack
from pathlib import Path
from shutil import copytree
from tempfile import TemporaryDirectory
from time import time_ns
from uuid import uuid4

from . import case_store as storage

_BACKUP = re.compile(r'[0-9]{20}-[0-9a-f]{32}')


def _history(store, name):
    return storage._root(store / '.versions' / storage.validate_id(name))


def _ids(folder):
    if not folder.exists():
        return []
    return sorted((p.name for p in folder.iterdir() if _BACKUP.fullmatch(p.name)), reverse=True)


def _summary(check):
    return dict(version=check['manifest'].get('version'), engineVersion=check['manifest']['engineVersion'],
                **{k: check[k] for k in ('coreManifestSha256', 'manifestSha256', 'publishedSha256', 'zipSha256')})


def _describe(parent, name):
    result = {'path': str(parent / name)}
    try:
        result.update(_summary(storage.inspect(parent, name)), state='verified')
    except (ValueError, OSError) as exc:
        result.update(state='damaged', error=str(exc))
    return result


def versions(store, name):
    store = storage._root(store)
    folder = _history(store, name)
    current = _describe(store, name) if name in storage.candidates(store) else None
    backups = [dict(backupId=key, **_describe(folder / key, name)) for key in _ids(folder)]
    return {'case': name, 'current': current, 'backups': backups, 'total': len(backups)}


def _move(source, target):
    storage._root(source.parent)
    storage._stat(source, directory=True)
    storage._root(target.parent)
    storage._vacant(target)
    source.rename(target)


def _restore(backup, slot):
    try:
        _move(backup, slot)
    except (OSError, ValueError) as exc:
        raise ValueError(f'自动恢复受阻，原件保留在 {backup}，目标 {slot}。{exc}') from exc
    backup.parent.rmdir()


def _withdraw(slot, stage, expected):
    # 切换后若出现额外内容，移到独立目录保留，避免临时目录清理时删除用户文件。
    try:
        intact = storage.inspect(slot.parent, slot.name)['row'] == expected
    except (OSError, ValueError):
        intact = False
    if not intact:
        stage = slot.parent / f'.failed-{uuid4().hex}' / slot.name
        stage.parent.mkdir(mode=0o700)
    _move(slot, stage)


def _verify_target(store, name, core, release, *, historical):
    if historical:
        check = storage.inspect(store, name)
        doc = check['manifest']
        storage._check_core(core, doc, engine=doc['engineVersion'])
    else:
        check = storage.verify(store, name, core)
    if release is not None and not storage.matches(check, release):
        raise ValueError(f'{name} 与指定发行清单不符')
    return check


def _switch(store, stage, old, target, core, release, undo, *, historical=False):
    name = old['case']
    slot = storage._separate(store, name, core)
    history = _history(store, name)
    history.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = f'{time_ns():020d}-{uuid4().hex}'
    backup = history / key / name
    # 预检后可能又有人改动当前包。切换前重读，并在移出后复核原件。
    if storage.inspect(store, name)['row'] != old['row']:
        raise ValueError(f'{name} 安装已改变，请重新检查')
    backup.parent.mkdir(mode=0o700)
    try:
        _move(slot, backup)
    except BaseException:
        backup.parent.rmdir()
        raise
    undo.callback(_restore, backup, slot)
    if storage.inspect(backup.parent, name)['row'] != old['row']:
        raise ValueError(f'{name} 备份与原件不符')
    _move(stage / name, slot)
    undo.callback(_withdraw, slot, stage / name, target['row'])
    check = _verify_target(store, name, core, release, historical=historical)
    if check['row'] != target['row']:
        raise ValueError(f'{name} 切换结果与暂存包不符')
    return {'case': name, 'changed': True, 'previous': _summary(old), 'current': _summary(check),
            'backupId': key, 'backupPath': str(backup), 'path': check['path']}


def _paths(store, core, release):
    store, core = storage._root(store), storage._root(core)
    if store.is_relative_to(core) or core.is_relative_to(store):
        raise ValueError('案例存储必须与核心目录分开')
    if release is not None and storage.read_manifest(core / 'manifest.json')[1] != release['coreManifestSha256']:
        raise ValueError('发行清单绑定的 Core 不匹配')
    return store, core


def update(store, name, core, release, archives, archive=None):
    """name 为 None 代表 --all。先试装全部目标，再统一切换，失败时按相反顺序恢复。"""
    store, core = _paths(store, core, release)
    if name is None and archive is not None:
        raise ValueError('--archive 仅用于更新单个案例')
    names = storage.candidates(store) if name is None else [storage.validate_id(name)]
    plans, results = [], []
    for key in names:
        if key not in release['cases']:
            if name is not None:
                raise ValueError(f'发行清单未收录 {key}')
            results.append({'case': key, 'changed': False, 'state': 'unavailable'})
            continue
        old = storage.inspect(store, key)
        if storage.matches(old, release):
            storage.verify(store, key, core)
            results.append({'case': key, 'changed': False, 'state': 'current', 'current': _summary(old)})
        else:
            plans.append(old)
    if plans:
        with TemporaryDirectory(dir=store, prefix='.update-') as tmp, ExitStack() as undo:
            stage = Path(tmp)
            targets = {}
            for old in plans:
                key = old['case']
                source = archive or archives / f'{key}.zip'
                targets[key] = storage.install(stage, key, source, release['cases'][key], core,
                                               expected_core=release['coreManifestSha256'])
            for old in plans:
                result = _switch(store, stage, old, targets[old['case']], core, release, undo)
                results.append(dict(result, state='updated'))
            undo.pop_all()
    if name is not None:
        return results[0]
    return {'total': len(results), 'updated': len(plans), 'cases': results}


def rollback(store, name, core, release=None, backup=None):
    store, core = _paths(store, core, release)
    folder = _history(store, name)
    keys = _ids(folder)
    if not keys or (backup is not None and backup not in keys):
        raise ValueError(f'{name} 没有指定的版本备份')
    key = keys[0] if backup is None else backup
    old = storage.inspect(store, name)
    target = _verify_target(folder / key, name, core, release, historical=True)
    if target['row'] == old['row']:
        return {'case': name, 'changed': False, 'state': 'current', 'current': _summary(old)}
    with TemporaryDirectory(dir=store, prefix='.rollback-') as tmp, ExitStack() as undo:
        stage = Path(tmp)
        copytree(folder / key / name, stage / name, symlinks=True)
        if storage.inspect(stage, name)['row'] != target['row']:
            raise ValueError(f'{name} 备份在复制期间发生变化')
        result = _switch(store, stage, old, target, core, release, undo, historical=True)
        undo.pop_all()
    return dict(result, state='rolled-back', restoredFrom=key)
