"""Shared JSON readers and field checks with the original per-format diagnostics."""

import json
from pathlib import Path


def require(test, message):
    if not test:
        raise ValueError(message)


def integer(value, lo, hi, where):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'{where} 应为 {lo}..{hi} 的整数')


def keys(data, required, optional, where):
    require(isinstance(data, dict), f'{where}: expected an object')
    require(required <= data.keys() <= required | optional, f'{where}: missing or unknown fields')


def _unique(pairs, message):
    obj = dict(pairs)
    require(len(obj) == len(pairs), message)
    return obj


def read_json(path):
    """Read a UTF-8 plan without a BOM. Accept a path string or a Path."""
    text = Path(path).read_text(encoding='utf-8')
    return json.loads(text, object_pairs_hook=lambda pairs: _unique(pairs, 'duplicate JSON key'))


def _snapshot_object(pairs):
    return _unique(pairs, '重复的 JSON 字段')


def read_snapshot_json(path):
    """Read a snapshot Path, accepting a UTF-8 BOM and reporting duplicates in Chinese."""
    return json.loads(path.read_text(encoding='utf-8-sig'), object_pairs_hook=_snapshot_object)


def child(path, key):
    """Append an escaped object key to a JSON Pointer."""
    return path + '/' + key.replace('~', '~0').replace('/', '~1')


def unpack(value, path=''):
    """Resolve JSON objects read with object_pairs_hook=tuple once their paths are known."""
    if isinstance(value, tuple):
        result = {}
        for key, item in value:
            field = child(path, key)
            if key in result:
                raise ValueError(f'{field}: 重复 JSON 键')
            result[key] = unpack(item, field)
        return result
    if isinstance(value, list):
        return [unpack(item, f'{path}/{i}') for i, item in enumerate(value)]
    return value


def fields(obj, path, required, optional=()):
    require(isinstance(obj, dict), f"{path or '/'}: 必须是对象")
    for key in obj:
        if key not in required and key not in optional:
            raise ValueError(f'{child(path, key)}: 未知字段')
    for key in required:
        if key not in obj:
            raise ValueError(f'{path}/{key}: 缺少必填字段')


def choice(value, path, options):
    if not isinstance(value, str) or value not in options:
        raise ValueError(f"{path}: 仅支持 {', '.join(options)}")
