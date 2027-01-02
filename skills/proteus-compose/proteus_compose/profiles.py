"""Trusted MCU descriptions. User manifests select a registered id, never a file path."""
from copy import deepcopy
from functools import cache
from pathlib import Path

from .validation import read_json

_ROOT = Path(__file__).resolve().parents[1] / 'profiles'
_DATA = read_json(_ROOT / 'mcu_data.json')
STM32 = _DATA['stm32']
POWER = _DATA['power']
RAILS = ('VCC', 'GND', *POWER['vccTargets'])
_FAMILIES = _DATA['families']
V1_DEVICE, = _DATA['implicitProfiles']
V1_SYSTEM = _FAMILIES[_DATA['implicitProfiles'][V1_DEVICE]]['system']
_MODELS = {key: name for name, family in _FAMILIES.items() for key in family['models']}
_DEVICES = {model['device']: key for family in _FAMILIES.values() for key, model in family['models'].items()}
if _DATA['schemaVersion'] != 1 or len(_MODELS) != len(_DEVICES) or len(_MODELS) != sum(
        len(family['models']) for family in _FAMILIES.values()):
    raise ValueError('MCU 目录版本不符或型号、档案重复')


def profile_id_for_device(device):
    return _DEVICES.get(device) if isinstance(device, str) else None


def device_profile(device):
    key = profile_id_for_device(device)
    return deepcopy(_load(key)[0]) if key else None


def arm_device(device, *, bare=False):
    key = profile_id_for_device(device)
    if not key or not _FAMILIES[_MODELS[key]]['architecture'].startswith('cortex-'):
        return False
    return not bare or 'onboard' not in _load(key)[0]


def is_f401(device: str) -> bool:
    """Match the exact Proteus device names with a registered F401 package."""
    return _MODELS.get(profile_id_for_device(device)) == 'stm32f401'


def _expand(doc, key, model):
    package = doc.pop('packages')[model['package']]
    doc.update(doc.pop('densities')[model['density']], id=key, device=model['device'])
    doc['pinAliases'].update(package.pop('pinAliases'))
    functions = doc.pop('functions')
    functions.update(package.pop('functions', {}))
    doc['ports'] = {}
    for port, pins in package.pop('pins').items():
        labels = [functions[f'{port}{bit}'] if number is not None else None
                  for bit, number in enumerate(pins)]
        doc['ports'][port] = {'pins': pins, 'functions': labels}
    doc.update(package)


@cache
def _load(key):
    name = _MODELS[key]
    family = _FAMILIES[name]
    model = family['models'][key]
    doc = read_json(_ROOT / f'{name}.json')
    if 'packages' in doc:
        _expand(doc, key, model)
    if doc['schemaVersion'] != 1 or doc['id'] != key or doc['device'] != model['device']:
        raise ValueError(f'MCU 配置版本或名称不符 {key}')
    if doc['architecture'] != family['architecture'] or set(doc['ports']) != set(family['ports']):
        raise ValueError(f'{key} 架构或端口配置无效')
    aliases = _aliases(doc, family)
    defaults = _DATA[family['defaults']] if 'defaults' in family else {}
    system = {'package': doc['package'], **defaults, **family['system']}
    if 'package' in model:
        system.update(family['packages'][model['package']])
    if 'hiddenPowerPins' in doc:
        system['hiddenPowerPins'] = doc['hiddenPowerPins']
    if 'onboard' in doc:
        system['supply'] = doc['onboard']['supply']
    for role in ('boot', 'hse'):
        system[role + 'Pins'] = [aliases[label] for label in system.get(role + 'Labels', ())]
    return doc, aliases, system


def _aliases(doc, family):
    key = doc['id']
    sfr = doc['architecture'] == 'mcs51'
    if sfr and len({p['sfr'] for p in doc['ports'].values()}) != len(doc['ports']):
        raise ValueError(f'{key} 端口配置无效')
    aliases = {}
    # NC 计入封装完整性，不注册可连接端点。
    numbers = list(doc['systemPins'].values()) if sfr else list(doc.get('ncPins', ()))
    if not sfr:
        for name, value in doc['systemPins'].items():
            aliases[name] = name
            # 同名电源脚可对应多个焊盘，板级隐藏电源没有脚号。
            for number in str(value).split('/') if value != '' else ():
                numbers.append(int(number))
                aliases[number] = name
    for port, data in doc['ports'].items():
        if not len(data['pins']) == len(data['functions']) == family['portWidth']:
            raise ValueError(f'{key} {port} 端口配置无效')
        for bit, number in enumerate(data['pins']):
            functions = data['functions'][bit]
            if not sfr and number is None and functions is None:
                continue
            if type(number) is not int or not isinstance(functions, str):
                raise ValueError(f'{key} {port}.{bit} 引脚配置无效')
            numbers.append(number)
            base = f'{port}.{bit}'
            aliases[str(number)] = base
            if sfr:
                full = f'{base}/{functions}' if functions else base
                aliases[base] = aliases[full] = aliases[full.replace('$', '')] = base
                continue
            for label in (base, f'{port}{bit}'):
                aliases[label] = base
                for function in filter(None, functions.split('/')):
                    aliases[f'{label}/{function}'] = base

    count = doc.get('pinCount') or family['pinCount']
    expected = set(range(1, count + 1)).difference(family.get('unavailable', ()))
    for header, pins in doc.get('headers', {}).items():
        for pos, pin in enumerate(pins, 1):
            if pin in aliases:
                aliases[f'{header}.{pos}'] = aliases[pin]
    if sorted(numbers) != sorted(expected):
        raise ValueError(f'{key} 引脚缺失或重复')
    for label, base in doc.get('pinAliases', {}).items():
        if aliases.get(base) != base or label in aliases:
            raise ValueError(f'{key} 引脚别名无效 {label}')
        aliases[label] = base
    return aliases


def _key(manifest):
    mcu = manifest.get('mcu')
    if not mcu:
        raise ValueError('/mcu: 当前操作需要 MCU')
    device = mcu['device']
    key = mcu.get('profile', _DATA['implicitProfiles'].get(device) if isinstance(device, str) else None)
    if not isinstance(key, str) or key != profile_id_for_device(device):
        raise ValueError(f'/mcu/profile: 未注册或与型号不符 {key!r}')
    return key


def profile_for(manifest):
    profile = deepcopy(_load(_key(manifest))[0])
    mcu = manifest['mcu']
    if 'hseRangeHz' in profile and mcu.get('clockSource') == 'HSE':
        # 仅在返回的副本中记入实际晶振频率，固定时钟及缓存保持不变。
        hz = mcu.get('clockHz')
        low, high = profile['hseRangeHz']
        if type(hz) is int and low <= hz <= high:
            profile['clockSources']['HSE'] = hz
    return profile


def registered_profiles():
    """Return independent, expanded descriptions in registration order."""
    return {key: deepcopy(_load(key)[0]) for key in _MODELS}


def system_for(profile):
    """最小系统配置独立返回，避免改变历史档案及其摘要。"""
    return deepcopy(_load(profile['id'])[2])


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
