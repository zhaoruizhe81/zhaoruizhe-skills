"""Trusted MCU descriptions. User manifests select a registered id, never a file path."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path


_FILES = {'at89c51': Path(__file__).resolve().parents[1] / 'profiles/at89c51.json'}


@lru_cache(maxsize=None)
def _load(key):
    doc = json.loads(_FILES[key].read_text(encoding='utf-8'))
    if doc['schemaVersion'] != 1 or doc['id'] != key:
        raise ValueError(f'MCU 配置版本或名称不符 {key}')
    numbers = list(doc['systemPins'].values())
    registers = set()
    aliases = {}
    for port, data in doc['ports'].items():
        if len(data['pins']) != 8 or len(data['functions']) != 8 or data['sfr'] in registers:
            raise ValueError(f'{key} {port} 端口配置无效')
        registers.add(data['sfr'])
        numbers.extend(data['pins'])
        for bit, number in enumerate(data['pins']):
            base = f'{port}.{bit}'
            function = data['functions'][bit]
            full = f'{base}/{function}' if function else base
            for alias in (base, full, full.replace('$', ''), str(number)):
                aliases[alias] = base
    if sorted(numbers) != list(range(1, 41)):
        raise ValueError(f'{key} DIP40 引脚缺失或重复')
    return doc, aliases


def _key(manifest):
    mcu = manifest.get('mcu')
    if not mcu:
        raise ValueError('/mcu: 当前操作需要 MCU')
    key = mcu.get('profile', str(mcu['device']).lower())
    if not isinstance(key, str) or key not in _FILES or _load(key)[0]['device'] != mcu['device']:
        raise ValueError(f'/mcu/profile: 未注册或与型号不符 {key!r}')
    return key


def profile_for(manifest):
    return deepcopy(_load(_key(manifest))[0])


def canonical_pin(manifest, ep):
    """Resolve GPIO names, including multiplexed library labels and DIP numbers."""
    ref, _, pin = ep.partition('.')
    if manifest.get('mcu', {}).get('ref') == ref:
        name = _load(_key(manifest))[1].get(pin.upper())
        if name:
            return f'{ref}.{name}'
    return ep
