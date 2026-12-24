"""Trusted MCU descriptions. User manifests select a registered id, never a file path."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path


_ROOT = Path(__file__).resolve().parents[1] / 'profiles'
_FILES = {key: _ROOT / f'{key}.json' for key in ('at89c51', 'stm32f103c8t6', 'bluepill')}


@lru_cache(maxsize=None)
def _load(key):
    doc = json.loads(_FILES[key].read_text(encoding='utf-8'))
    if doc['schemaVersion'] != 1 or doc['id'] != key:
        raise ValueError(f'MCU 配置版本或名称不符 {key}')
    if key != 'at89c51':
        return doc, _stm32_aliases(doc)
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


def _stm32_aliases(doc):
    key = doc['id']
    if doc['architecture'] != 'cortex-m3' or set(doc['ports']) != {'PA', 'PB', 'PC', 'PD'}:
        raise ValueError(f'{key} 架构或端口配置无效')
    aliases = {}
    numbers = []
    for name, value in doc['systemPins'].items():
        aliases[name] = name
        # Proteus 的 VDD/VSS 各代表三个焊盘，板级隐藏电源没有脚号。
        if value != '':
            for number in str(value).split('/'):
                numbers.append(int(number))
                aliases[number] = name
    for port, data in doc['ports'].items():
        if len(data['pins']) != 16 or len(data['functions']) != 16:
            raise ValueError(f'{key} {port} 端口配置无效')
        for bit, number in enumerate(data['pins']):
            functions = data['functions'][bit]
            if number is None and functions is None:
                continue
            if type(number) is not int or not isinstance(functions, str):
                raise ValueError(f'{key} {port}.{bit} 引脚配置无效')
            numbers.append(number)
            base = f'{port}.{bit}'
            aliases[str(number)] = base
            for label in (base, f'{port}{bit}'):
                aliases[label] = base
                for function in functions.split('/'):
                    aliases[f'{label}/{function}'] = base

    expected = set(range(1, 49))
    if key == 'bluepill':
        # 排针编号独立于 BluePill.LIB 的号码。SWD 专口未在板级符号引出。
        expected -= {5, 6, 8, 9, 20, 23, 24, 34, 35, 36, 37, 44, 47, 48}
        for header, pins in doc['headers'].items():
            for pos, pin in enumerate(pins, 1):
                if pin in aliases:
                    aliases[f'{header}.{pos}'] = aliases[pin]
    if sorted(numbers) != sorted(expected):
        raise ValueError(f'{key} 引脚缺失或重复')
    for label, base in doc['pinAliases'].items():
        if aliases.get(base) != base or label in aliases:
            raise ValueError(f'{key} 引脚别名无效 {label}')
        aliases[label] = base
    return aliases


def _key(manifest):
    mcu = manifest.get('mcu')
    if not mcu:
        raise ValueError('/mcu: 当前操作需要 MCU')
    key = mcu.get('profile', 'at89c51' if mcu['device'] == 'AT89C51' else None)
    if not isinstance(key, str) or key not in _FILES or _load(key)[0]['device'] != mcu['device']:
        raise ValueError(f'/mcu/profile: 未注册或与型号不符 {key!r}')
    return key


def profile_for(manifest):
    return deepcopy(_load(_key(manifest))[0])


def canonical_pin(manifest, ep, *, strict=False):
    """Resolve GPIO labels and package numbers, preserving non-MCU endpoints."""
    ref, _, pin = ep.partition('.')
    if manifest.get('mcu', {}).get('ref') == ref:
        name = _load(_key(manifest))[1].get(pin.upper())
        if name:
            return f'{ref}.{name}'
        if strict:
            raise ValueError(f'MCU 引脚未引出、越界或复用功能不符 {ep}')
    return ep
