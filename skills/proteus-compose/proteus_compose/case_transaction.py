"""案例整批切换的撤销日志。日志存在即未提交，恢复只依赖本地目录和收据。"""

import json
import os
import re
from contextlib import contextmanager
from hashlib import sha256
from time import time_ns
from uuid import uuid4

from . import case_store as storage
from .validation import require

BACKUP = re.compile(r'[0-9]{20}-[0-9a-f]{32}')


def move(source, target):
    storage._root(source.parent)
    storage._stat(source, directory=True)
    storage._root(target.parent)
    storage._vacant(target)
    source.rename(target)


def _identity(slot):
    info = storage._stat(slot, directory=True)
    return [info.st_dev, info.st_ino]


def _stamp(slot, row):
    return [*_identity(slot), sha256(storage._receipt(slot.name, row)).hexdigest()]


def _check(slot, expected):
    check = storage._inspect(slot)
    require(_stamp(slot, check['row']) == expected, f'案例目录或收据已变动，保留现场 {slot}')
    return check


def _encode(record):
    body = json.dumps(record, sort_keys=True, allow_nan=False).encode()
    return json.dumps(dict(record, sha256=sha256(body).hexdigest()), sort_keys=True).encode()


def _read(store):
    raw = storage._read(store / storage.JOURNAL, storage._MAX_MANIFEST)
    doc = storage._document(raw)
    doc.pop('sha256', None)
    key, cases = doc.get('backupId'), doc.get('cases')
    require(_encode(doc) == raw and type(doc.get('formatVersion')) is int and doc['formatVersion'] == 1
            and doc.get('store') == _identity(store)
            and doc.get('operation') in ('update', 'rollback') and isinstance(key, str) and BACKUP.fullmatch(key)
            and isinstance(cases, list) and cases, '案例事务日志损坏或存储位置不符')
    names = set()
    for item in cases:
        require(isinstance(item, dict), '案例事务条目无效')
        name = storage.validate_id(item.get('case'))
        require(name not in names, f'重复案例 {name}')
        names.add(name)
        for field in ('old', 'new'):
            stamp = item.get(field)
            require(isinstance(stamp, list) and len(stamp) == 3
                    and all(type(n) is int for n in stamp[:2]), '案例事务标识无效')
            storage._digest(stamp[2], name)
    return doc


def _locations(store, doc):
    key = doc['backupId']
    stage = storage._root(store / f".{doc['operation']}-{key}")
    require(_identity(stage) == doc.get('stage'), f'暂存目录已变动 {stage}')
    require({p.name for p in stage.iterdir()} <= {r['case'] for r in doc['cases']}, f'暂存目录含额外内容 {stage}')
    for row in reversed(doc['cases']):
        name = row['case']
        parent = storage._root(store / '.versions' / name / key)
        if parent.exists():
            require({p.name for p in parent.iterdir()} <= {name}, f'备份目录含额外内容 {parent}')
        yield row, store / name, parent / name, stage / name


def _restore(store, doc):
    # 每次移动均可由槽、备份和暂存目录的位置判定。先检查全批，冲突时不碰其余槽。
    changes = list(_locations(store, doc))
    for row, slot, backup, staged in changes:
        saved, pending = os.path.lexists(backup), os.path.lexists(staged)
        require(sum((os.path.lexists(slot), saved, pending)) == 2,
                f'槽位被占用或目录缺失，保留现场 {slot}，备份 {backup}')
        _check(backup if saved else slot, row['old'])
        _check(staged if pending else slot, row['new'])
    for row, slot, backup, staged in changes:
        if not os.path.lexists(staged):
            move(slot, staged)
        if os.path.lexists(backup):
            move(backup, slot)
        _check(slot, row['old'])
        if backup.parent.exists():
            backup.parent.rmdir()


def _discard(slot, stamp):
    # 清理只涉及已复核的清单条目。新出现的文件或目录会阻止 rmdir。
    check = _check(slot, stamp)
    package = slot / 'package'
    folders = set()
    for item in check['manifest']['files']:
        path = package / item['path']
        path.unlink()
        while path.parent != package:
            path = path.parent
            folders.add(path)
    for path in sorted(folders, key=lambda p: len(p.parts), reverse=True):
        path.rmdir()
    (package / 'manifest.json').unlink()
    package.rmdir()
    (slot / 'receipt.json').unlink()
    slot.rmdir()


def recover(store):
    with storage.store_lock(store, recovery=True) as root:
        path = root / storage.JOURNAL
        if not os.path.lexists(path):
            return {'state': 'clean', 'recovered': False, 'total': 0, 'cases': []}
        doc = _read(root)
        _restore(root, doc)
        require(_read(root) == doc, f'案例事务日志已变动 {path}')
        path.unlink()
        for row, _, _, staged in _locations(root, doc):
            _discard(staged, row['new'])
        staged.parent.rmdir()
        names = [r['case'] for r in doc['cases']]
        return {'state': 'recovered', 'recovered': True, 'operation': doc['operation'],
                'transactionId': doc['backupId'], 'total': len(names), 'cases': names}


@contextmanager
def transaction(store, operation, plans, prepare):
    """调用者持有 store_lock。全部试装后先持久化计划，再允许移动任何原件。"""
    key = f'{time_ns():020d}-{uuid4().hex}'
    stage = store / f'.{operation}-{key}'
    stage.mkdir(mode=0o700)
    cases, targets = [], {}
    doc = {'formatVersion': 1, 'operation': operation, 'backupId': key, 'cases': cases,
           'store': _identity(store), 'stage': _identity(stage)}
    journal = store / storage.JOURNAL
    temp = stage / 'journal.tmp'
    identity = None
    try:
        for old in plans:
            name = old['case']
            storage._vacant(storage._root(store / '.versions' / name) / key)
            target = targets[name] = prepare(stage, name)
            cases.append({'case': name, 'old': _stamp(store / name, old['row']),
                          'new': _stamp(stage / name, target['row'])})
        raw = _encode(doc)
        require(len(raw) <= storage._MAX_MANIFEST, '案例事务日志过大')
        with temp.open('xb') as stream:
            identity = os.fstat(stream.fileno())
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        storage._vacant(journal)
        temp.rename(journal)
    except BaseException:
        if identity and os.path.lexists(journal) and os.path.samestat(journal.lstat(), identity):
            # 更名已生效但调用被中断。按已登记的事务恢复，保留全部恢复依据。
            recover(store)
            raise
        if identity and os.path.lexists(temp) and os.path.samestat(temp.lstat(), identity):
            temp.unlink()
        for row in cases:
            _discard(stage / row['case'], row['new'])
        if not any(stage.iterdir()):
            stage.rmdir()
        raise
    try:
        yield stage, key, targets
        for row, slot, backup, _ in _locations(store, doc):
            _check(slot, row['new'])
            _check(backup, row['old'])
        require(_read(store) == doc, f'案例事务日志已变动 {journal}')
        journal.unlink()
    except BaseException:
        recover(store)
        raise
    stage.rmdir()
