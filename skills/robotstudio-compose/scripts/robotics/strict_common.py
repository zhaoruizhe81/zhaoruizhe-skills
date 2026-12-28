"""Shared contract checks and write-once evidence for strict batch trials."""

from planning import require

from .project import encode, put, sha


def fields(obj, required, optional=''):
    keys = set(required.split())
    require(
        isinstance(obj, dict) and keys <= obj.keys() <= keys | set(optional.split()),
        f'必填字段 {required}，可选字段 {optional or "无"}',
    )


def evidence(path, data, record):
    blob = data if isinstance(data, bytes) else encode(data)
    if record:
        put(path, blob)
    require(
        path.is_file() and not path.is_symlink() and path.read_bytes() == blob,
        f'实测输入或重放内容不符 {path.name}',
    )
    return sha(blob)


def check(key, expected, actual, ok=None, kind='engineering'):
    return {
        'id': key,
        'kind': kind,
        'expected': expected,
        'actual': actual,
        'ok': expected == actual if ok is None else bool(ok),
    }
