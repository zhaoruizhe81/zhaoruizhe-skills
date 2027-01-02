"""按次加载动态电气描述。只接受声明的数据，不执行插件或搜索目录。"""

import json
import re
from fractions import Fraction
from pathlib import Path

from .evidence_io import ROOT, sha
from .validation import fields, require, unpack


def _text(value, path):
    require(isinstance(value, str) and value and value == value.strip() and value.isprintable(),
            f'{path} 需要非空文本')


def _names(items, path):
    require(isinstance(items, list) and items, f'{path} 需要非空数组')
    for item in items:
        _text(item, path)
    require(len(set(items)) == len(items), f'{path} 有重复项')


def _numbers(row, path, keys):
    for key in keys:
        value = row[key]
        require(type(value) in (float, int) and -1e10 <= value <= 1e10, f'{path}/{key} 需要有限数值')


def _pins(profile, path):
    signals = profile['pins']
    require(isinstance(signals, dict) and signals, f'{path}/pins 需要非空引脚表')
    names, pads = set(), set()

    def add(name, values):
        _text(name, path)
        _names(values, f'{path}/{name}/pads')
        require(name not in names and pads.isdisjoint(values), f'{path} 引脚或焊盘重复 {name}')
        names.add(name)
        pads.update(values)

    for name, values in signals.items():
        add(name, values)
    supply = profile['supply']
    where = path + '/supply'
    limits = ('activeMinV', 'minV', 'maxV', 'absoluteMaxV')
    fields(supply, where, ('power', 'ground', 'section', *limits))
    _text(supply['section'], where + '/section')
    _numbers(supply, where, limits)
    require(0 < supply['activeMinV'] <= supply['minV'] < supply['maxV'] <= supply['absoluteMaxV'],
            where + ' 供电范围无效')
    if 'reference' in profile:
        ref = profile['reference']
        fields(ref, path + '/reference', ('power', 'ground', 'maxDeltaV'))
        _numbers(ref, path + '/reference', ('maxDeltaV',))
        require(ref['maxDeltaV'] >= 0, path + '/reference 最大压差应非负')
    for group in ('supply', 'reference'):
        if group in profile:
            for role in ('power', 'ground'):
                pin = profile[group][role]
                fields(pin, f'{path}/{group}/{role}', ('name', 'pads'))
                add(pin['name'], pin['pads'])


def _digital(d, supply, path):
    keys = ('absoluteMinV', 'absoluteAboveSupplyV', 'minV')
    fields(d, path, (*keys, 'section', 'absoluteSection'), ('maxV', 'aboveSupplyV', 'pulledAboveSupplyV'))
    _text(d['section'], path + '/section')
    _text(d['absoluteSection'], path + '/absoluteSection')
    require(('maxV' in d) != ('aboveSupplyV' in d), path + ' 须选用 maxV 或 aboveSupplyV 之一')
    _numbers(d, path, d.keys() - {'section', 'absoluteSection'})
    require(d['absoluteMinV'] <= d['minV'] <= 0 and d['absoluteAboveSupplyV'] >= 0,
            path + ' 电压下限或绝对上限无效')
    for name in ('aboveSupplyV', 'pulledAboveSupplyV'):
        if name in d:
            require(0 <= d[name] <= d['absoluteAboveSupplyV'], f'{path}/{name} 超出绝对限值')
    if 'maxV' in d:
        maximum = Fraction(str(supply['minV'])) + Fraction(str(d['absoluteAboveSupplyV']))
        require(0 < Fraction(str(d['maxV'])) <= maximum,
                path + '/maxV 超出绝对限值')


def _validate(profile, path):
    fields(profile, path, ('devices', 'package', 'source', 'version', 'pins', 'supply'),
           ('guidance', 'reference', 'digital', 'analog', 'sink'))
    _names(profile['devices'], path + '/devices')
    for key in ('package', 'source', 'version', 'guidance'):
        if key in profile:
            _text(profile[key], f'{path}/{key}')
    require(re.fullmatch(r'(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}', profile['version']),
            path + '/version 需要三段数字版本')
    _pins(profile, path)
    supply = profile['supply']
    require(profile.keys() & {'digital', 'analog', 'sink'}, path + ' 缺少引脚限值')
    if 'digital' in profile:
        _digital(profile['digital'], supply, path + '/digital')
    if 'analog' in profile:
        analog = profile['analog']
        fields(analog, path + '/analog', ('pins', 'section'))
        _names(analog['pins'], path + '/analog/pins')
        _text(analog['section'], path + '/analog/section')
        require('reference' in profile and set(analog['pins']) <= profile['pins'].keys(),
                path + '/analog 需要参考电源和已登记的引脚')
    if 'sink' in profile:
        bands = profile['sink']
        require(isinstance(bands, list) and bands, path + '/sink 需要非空分档')
        prev = 0
        for i, band in enumerate(bands):
            where = f'{path}/sink/{i}'
            fields(band, where, ('fromV', 'iolMa', 'volMaxV'))
            _numbers(band, where, band)
            require(supply['minV'] <= band['fromV'] <= supply['maxV'] and band['fromV'] > prev and
                    1e-12 <= band['iolMa'] and 0 <= band['volMaxV'] < band['fromV'], where + ' 灌电流分档无效')
            prev = band['fromV']


def _load(path, index, expected=None):
    if path.is_symlink():
        raise ValueError('电气描述不接受符号链接')
    if not path.is_file():
        raise FileNotFoundError(f'缺少电气描述普通文件 {path.name}')
    raw = path.read_bytes()
    digest = sha(raw)
    if expected is not None and digest != expected:
        raise ValueError(f'{path.name} 电气描述摘要不符')
    try:
        doc = unpack(json.loads(raw.decode('utf-8-sig'), object_pairs_hook=tuple), path.name)
    except RecursionError as exc:
        raise ValueError(f'{path.name} 电气描述嵌套过深') from exc
    fields(doc, path.name, ('schemaVersion', 'profiles'))
    require(type(doc['schemaVersion']) is int and doc['schemaVersion'] == 1, '电气描述 schemaVersion 需要整数 1')
    require(isinstance(doc['profiles'], list) and doc['profiles'], '电气描述 profiles 需要非空数组')
    summaries = []
    for i, profile in enumerate(doc['profiles']):
        _validate(profile, f'{path.name}/profiles/{i}')
        for device in profile['devices']:
            key = device.upper()
            require(key not in index, f'{device} 电气型号重复或与内置描述冲突')
            index[key] = profile
        summaries.append({k: profile[k] for k in ('devices', 'package', 'source', 'version')})
    return {'file': path.name, 'sha256': digest, 'schemaVersion': doc['schemaVersion'], 'profiles': summaries}


def load_profiles(spec, directory=None):
    index = {}
    records = {'builtIn': _load(ROOT / 'profiles/electrical.json', index)}
    if 'electricalProfile' in spec:
        entry = spec['electricalProfile']
        where = '/dynamic/electricalProfile'
        fields(entry, where, ('file', 'sha256'))
        name, expected = entry['file'], entry['sha256']
        _text(name, where + '/file')
        require(directory is not None and re.fullmatch(r'[^/\\:]+\.json', name),
                where + ' 仅允许工况同目录 JSON 文件名，需明确指定目录')
        require(isinstance(expected, str) and re.fullmatch('[0-9a-f]{64}', expected), where + ' 需要小写 SHA-256')
        records['project'] = _load(Path(directory) / name, index, expected)
    return index, records
