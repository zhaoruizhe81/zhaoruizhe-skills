"""Explicit JSON peripheral templates. No global registration or executable entry points."""
import json
import re
from copy import deepcopy
from pathlib import Path

from .evidence_io import fingerprint, sha
from .peripheral_model import BUS_MODELS, SerialPeer
from .peripheral_sensors import LINE_MODELS, VoltageSteps
from .validation import choice, fields, unpack

_BYTE_TEMPLATES = ('registers', 'readClear', 'maskedRegisters', 'stateMachine')
_TEMPLATES = {'i2c': _BYTE_TEMPLATES, 'spi': _BYTE_TEMPLATES, 'uart': ('serial',),
              'adc': ('voltageSteps',), 'ds18b20': ('ds18b20',), 'dht11': ('dht11',)}
_WIRING = {'adc': ('channel',), 'ds18b20': ('pin',), 'dht11': ('pin',)}
_ID = re.compile(r'[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*')
_VERSION = re.compile(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}')


def _files(paths):
    if isinstance(paths, (str, Path)):
        paths = [paths]
    for entry in paths:
        path = Path(entry)
        if path.is_symlink():
            raise ValueError(f'{path}: 外设插件不接受符号链接')
        if path.is_dir():
            matches = sorted(path.glob('*.peripheral.json'))
            if not matches:
                raise ValueError(f'{path}: 缺少 *.peripheral.json')
            yield from matches
        else:
            yield path


def _local_files(spec, scenario):
    if 'peripheralPlugins' not in spec:
        return
    names = spec['peripheralPlugins']
    if not isinstance(names, list) or not names:
        raise ValueError('/peripheralPlugins: 需要非空的相对 JSON 文件名数组')
    for i, name in enumerate(names):
        where = f'/peripheralPlugins/{i}'
        if (not isinstance(name, str) or not name.endswith('.json') or
                any(c in name for c in ('\\', ':', '\0')) or
                any(part in ('', '.', '..') for part in name.split('/'))):
            raise ValueError(where + ': 仅允许场景目录内的相对 JSON 文件名')
        root = Path(scenario).parent.resolve()
        path = root
        for part in name.split('/'):
            path = path / part
            if path.is_symlink() or not path.resolve().is_relative_to(root):
                raise ValueError(where + ': 外设插件不接受符号链接或目录外路径')
        yield path


def _template(meta, config, path):
    """Validate even unused defaults. Adapters construct fresh runtime state later."""
    interface, base = meta['interface'], meta['extends']
    if not isinstance(config, dict) or 'kind' in config:
        raise ValueError(path + ': 需要配置对象，模板由 extends 指定')
    if interface in ('i2c', 'spi'):
        BUS_MODELS.create(base, path, config, path, spi=interface == 'spi')
        config = dict(config, kind=base)
    elif interface == 'uart':
        SerialPeer(config, path)
    elif interface == 'adc':
        VoltageSteps(config, path)
    else:
        LINE_MODELS.create(base, path, config, path, None)
    return config


def _catalog(files):
    reserved = {name.casefold() for name in (*BUS_MODELS.names(), *LINE_MODELS.names(), *_TEMPLATES,
                                             'serial', 'voltageSteps')}
    entries = {}
    for path in files:
        if path.suffix != '.json' or path.is_symlink() or not path.is_file():
            raise ValueError(f'{path}: 外设插件必须是本地 JSON 普通文件')
        raw = path.read_bytes()
        where = str(path)
        try:
            data = unpack(json.loads(raw.decode('utf-8-sig'), object_pairs_hook=tuple), where)
        except (ValueError, RecursionError) as exc:
            raise ValueError(f'{path}: 外设声明解析失败，{exc}') from exc
        fields(data, where, ('schemaVersion', 'id', 'version', 'interface', 'extends', 'defaults'))
        if type(data['schemaVersion']) is not int or data['schemaVersion'] != 1:
            raise ValueError(where + '/schemaVersion: 仅支持外设插件协议 1')
        name, version = data['id'], data['version']
        if not isinstance(name, str) or not _ID.fullmatch(name):
            raise ValueError(where + '/id: 外设插件标识无效')
        if name.casefold() in reserved:
            raise ValueError(f'{where}/id: 外设插件 {name} 与内置名称冲突或重复声明')
        if not isinstance(version, str) or not _VERSION.fullmatch(version):
            raise ValueError(where + '/version: 需要 主版.次版.修订 三段数字')
        choice(data['interface'], where + '/interface', _TEMPLATES)
        choice(data['extends'], where + '/extends', _TEMPLATES[data['interface']])
        defaults = data.pop('defaults')
        _template(data, defaults, where + '/defaults')
        reserved.add(name.casefold())
        entries[name] = (dict(data, sha256=sha(raw)), defaults)
    return entries


def discover(paths):
    """Return validated descriptors in stable ID order for explicitly supplied files/directories."""
    entries = _catalog(_files(paths))
    return [entries[name][0] for name in sorted(entries)]


def _slots(spec):
    # Only descend into declared adapter slots. Never interpret assertions or arbitrary JSON.
    bus = spec.get('bus', {})
    if isinstance(bus, dict):
        i2c = bus.get('i2c')
        devices = i2c.get('devices') if isinstance(i2c, dict) else None
        if isinstance(devices, dict):
            for address, device in devices.items():
                yield device, 'model', 'i2c', f'/bus/i2c/devices/{address}/model'
        yield bus.get('spi'), 'model', 'spi', '/bus/spi/model'
        yield bus, 'uart', 'uart', '/bus/uart'
    for interface in _WIRING:
        yield spec.get('sensors'), interface, interface, '/sensors/' + interface


def bind_plugins(spec, scenario, paths=()):
    """Expand a run-local catalog into standard adapter inputs and a replay identity."""
    if not isinstance(spec, dict):
        raise ValueError('场景必须是对象')
    entries = _catalog([*_files(paths), *_local_files(spec, scenario)])
    expanded = deepcopy(spec) if entries else spec
    if entries:
        expanded.pop('peripheralPlugins', None)
    used = {}
    for parent, key, interface, path in _slots(expanded):
        ref = parent.get(key) if isinstance(parent, dict) else None
        if not isinstance(ref, dict) or 'plugin' not in ref:
            continue
        wiring = _WIRING.get(interface, ())
        fields(ref, path, ('plugin', 'version', *wiring), ('sha256', 'overrides'))
        name = ref['plugin']
        if not isinstance(name, str) or name not in entries:
            raise ValueError(f'{path}/plugin: 未声明的外设插件 {name!r}')
        meta, defaults = entries[name]
        if meta['interface'] != interface:
            raise ValueError(f'{path}/plugin: {name} 接口为 {meta["interface"]}，需要 {interface}')
        if ref['version'] != meta['version']:
            raise ValueError(f'{path}/version: {name} 版本不匹配，声明为 {meta["version"]}')
        if 'sha256' in ref:
            expected = ref['sha256']
            if not isinstance(expected, str) or not re.fullmatch('[0-9a-f]{64}', expected):
                raise ValueError(f'{path}/sha256: 需要 64 位小写十六进制文件摘要')
            if expected != meta['sha256']:
                raise ValueError(f'{path}/sha256: {name} 文件摘要不匹配，期望 {expected}，实际 {meta["sha256"]}')
        overrides = ref.get('overrides', {})
        if not isinstance(overrides, dict):
            raise ValueError(path + '/overrides: 需要配置对象')
        config = _template(meta, deepcopy(defaults | overrides), path)
        config.update({k: ref[k] for k in wiring})
        parent[key] = config
        used.setdefault(name, {})[path] = fingerprint(config)
    if entries and not used:
        raise ValueError('已声明外设插件，但没有实例引用')
    binding = [dict(entries[name][0], instances=used[name]) for name in sorted(used)]
    return expanded, binding
