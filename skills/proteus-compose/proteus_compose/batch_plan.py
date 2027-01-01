"""Validate the experiment and measure its independent variables before scheduling."""

from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
from xml.etree import ElementTree as ET

from . import edit_compare, injection
from .instruments import keys, read_json, require
from .pipeline import EvidenceMissing, digest


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def fingerprint(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def tree(root):
    if root.is_symlink() or not root.is_dir():
        raise EvidenceMissing(f'缺少证据目录 {root}')
    files = {}
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), f'证据目录中含链接 {path}')
        if path.is_dir():
            continue
        require(path.is_file(), f'证据必须为普通文件 {path}')
        h = hashlib.sha256()
        with path.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''):
                h.update(block)
        files[path.relative_to(root).as_posix()] = h.hexdigest()
    return files


def number(value):
    return type(value) is int or type(value) is float and math.isfinite(value)


def _expect(spec):
    require(isinstance(spec, dict) and spec, 'expect 需要非空结果判据')
    for path, expected in spec.items():
        require(path.startswith('result.') and all(path.split('.')), f'结果路径无效 {path}')
        if isinstance(expected, dict):
            keys(expected, {'value', 'tolerance'}, set(), path)
            require(number(expected['value']) and number(expected['tolerance']) and expected['tolerance'] >= 0,
                    f'{path} 需要数值和非负绝对容差')
        else:
            require(isinstance(expected, (str, bool)) or number(expected), f'{path} 需要标量期望值')


def expand(data):
    canonical(data)
    keys(data, {'schemaVersion', 'command', 'backend', 'baseline', 'factors', 'limits'},
         {'groups', 'scan', 'repeat', 'seed'}, 'batch')
    require(type(data['schemaVersion']) is int and data['schemaVersion'] == 1, '需要 schemaVersion=1')
    action, backend = data['command'], data['backend']
    require((action == 'extract' and backend == 'offline') or
            (action in ('run', 'wave', 'analog') and backend in ('desktop', 'replay')), '命令或后端组合无效')
    limits = data['limits']
    keys(limits, {'maxRuns', 'workers', 'timeoutSeconds', 'maxRawBytes'}, {'rawBytesPerRun'}, 'limits')
    for name, lo, hi in [('maxRuns', 1, 10000), ('workers', 1, 32), ('maxRawBytes', 0, 2**63 - 1),
                         ('rawBytesPerRun', 1, 2**63 - 1)]:
        if name in limits:
            require(type(limits[name]) is int and lo <= limits[name] <= hi, f'limits.{name} 越界')
    seconds = limits['timeoutSeconds']
    require(number(seconds) and 0 < seconds <= 7200, 'timeoutSeconds 须大于 0 且不超过 7200')
    if backend == 'desktop':
        require('rawBytesPerRun' in limits and type(seconds) is int, '桌面采集须给每轮预计字节数和整数秒数')
    repeat, seed = data.get('repeat', 1), data.get('seed', 0)
    require(type(repeat) is int and 1 <= repeat <= limits['maxRuns'], 'repeat 超出运行上限')
    require(type(seed) is int and 0 <= seed <= 2**32 - repeat, 'seed 超出范围')
    factors = data['factors']
    require(isinstance(factors, dict), 'factors 需要对象')
    used = set()
    for name, fields in factors.items():
        require(name and isinstance(fields, list) and fields, f'参数组 {name!r} 为空')
        for field in fields:
            require(isinstance(field, str) and field and field not in used, f'重复或无效字段 {field}')
            used.add(field)
    base = data['baseline']
    keys(base, {'project', 'expect', 'values'}, {'scenario', 'firmware', 'replay'}, 'baseline')
    require(isinstance(base['values'], dict) and base['values'].keys() == factors.keys(), '基准值须覆盖所有参数组')
    _expect(base['expect'])
    require(('scenario' in base) == (action != 'extract'), '采集需要 scenario，extract 仅核对结构')
    require(not ('groups' in data and 'scan' in data), 'groups 和 scan 互斥')
    groups = data.get('groups', [])
    common = {'project', 'scenario', 'firmware', 'replay', 'edit', 'expect'}
    if 'scan' in data:
        scan = data['scan']
        keys(scan, {'factor', 'points'}, set(), 'scan')
        require(isinstance(scan['factor'], str) and scan['factor'] in factors, '未知扫描变量')
        require(isinstance(scan['points'], list) and scan['points'], '扫描点不能为空')
        for point in scan['points']:
            keys(point, {'id', 'value'}, common, 'scan.points')
            rest = dict(point)
            value = rest.pop('value')
            groups.append(dict(rest, values={scan['factor']: value}))
    require(isinstance(groups, list) and (1 + len(groups)) * repeat <= limits['maxRuns'], '试验数超过 maxRuns')
    rows = [dict(base, id='base')]
    names = {'base'}
    for group in groups:
        keys(group, {'id', 'values'}, common, 'groups')
        name = group['id']
        require(isinstance(name, str) and re.fullmatch('[a-zA-Z0-9_-]{1,48}', name)
                and name.casefold() not in names, f'无效或重复组名 {name!r}')
        names.add(name.casefold())
        values = group['values']
        require(isinstance(values, dict) and values.keys() <= factors.keys(), f'{name} 含未知参数组')
        require(type(group.get('edit', False)) is bool, 'edit 需要布尔值')
        if group.get('edit'):
            require(not {'project', 'firmware', 'scenario'}.intersection(group) and len(values) == 1,
                    'edit 只允许单项工程改值，输入继承基准')
        require(all(canonical(v) != canonical(base['values'][k]) for k, v in values.items()),
                f'{name} 声明的变化与基准相同')
        inherited = {k: v for k, v in base.items() if k not in ('replay', 'values', 'expect')}
        if 'project' in group:
            inherited.pop('firmware', None)
        require(isinstance(group.get('expect', {}), dict), f'{name}.expect 需要对象')
        rows.append({**inherited, **group, 'expect': {**base['expect'], **group.get('expect', {})}})
    for row in rows:
        _expect(row['expect'])
        require(('replay' in row) == (backend == 'replay'), f"{row['id']} 复判必须逐组指定 replay，其他模式禁用")
        require(action != 'extract' or 'scenario' not in row, 'extract 无场景')
        require(isinstance(row.get('firmware', {}), dict), 'firmware 需要位号到文件的映射')
        for value in row['values'].values():
            require(isinstance(value, (str, bool)) or number(value), '参数组取值须为标量')
        for path in [row[k] for k in ('project', 'scenario', 'replay') if k in row] + list(row.get('firmware', {}).values()):
            require(isinstance(path, str) and path.strip() and '\0' not in path, '需要有效输入路径')
    return rows


def _scenario(value, fields, path='scenario'):
    if isinstance(value, (dict, list)):
        fields[path] = {} if isinstance(value, dict) else []
        for key, child in (value.items() if isinstance(value, dict) else enumerate(value)):
            key = str(key).replace('~', '~0').replace('/', '~1')
            _scenario(child, fields, f'{path}/{key}')
    else:
        fields[path] = value


def _project(sheet, members):
    """C01 compares DSN/CDB. Retain other archive members except save metadata."""
    fields = {}
    fixed = {k: sheet.get(k) for k in ('release', 'fileVersion', 'counts')}
    for section in ('components', 'generators'):
        for obj in sheet[section]:
            for key, value in obj['properties'].items():
                field = f"{obj['ref']}.{key}"
                require(field not in fields, f'歧义属性 {field}')
                fields[field] = value
    for name, blob in members.items():
        if name in ('ROOT.DSN', 'ROOT.CDB'):
            continue
        if name == 'PROJECT.XML':
            root = ET.fromstring(blob)
            stamp = root.find('TIMESTAMP')
            for attr in ('CREATED', 'MODIFIED', 'CUSTID'):
                stamp.attrib.pop(attr, None)
            blob = ET.tostring(root)
        fixed['archive/' + name] = hashlib.sha256(blob).hexdigest()
    return fields, {k: fingerprint(v) for k, v in fixed.items()}


@dataclass
class Snapshot:
    sources: dict
    inputs: dict
    fields: dict
    fixed: dict
    sheet: dict
    replay: Path | None
    raw_bytes: int


def snapshot(folder, row):
    path = (folder / row['project']).resolve()
    require(path.suffix.lower() == '.pdsprj', f'需要 .pdsprj 工程 {path}')
    sheet, members = injection._read(path, digest(path))
    fields, fixed = _project(sheet, members)
    sources = {'project/' + path.name: path}
    inputs = {'project/' + path.name: sheet['source']['sha256']}
    overrides = row.get('firmware', {})
    require(overrides.keys() <= {f['ref'] for f in sheet['firmware']}, '固件覆盖位号未绑定 PROGRAM')
    for fw in sheet['firmware']:
        ref, program = fw['ref'], fw['program']
        require(fw['status'] in ('present', 'missing'), f'{ref}.PROGRAM 需要同目录固件')
        source = folder / overrides[ref] if ref in overrides else path.parent / program
        if not source.is_file() or source.is_symlink() or not source.stat().st_size:
            raise FileNotFoundError(f'{ref} 缺少固件 {source}')
        require(source.suffix.lower() == Path(program).suffix.lower(), f'{ref} 固件格式和 PROGRAM 不一致')
        sha = digest(source)
        if ref not in overrides:
            require(sha == fw.get('sha256'), f'{ref} 固件读取期间变化')
        key = 'project/' + program
        require(key not in inputs or inputs[key] == sha, f'{ref} 同名固件内容冲突 {program}')
        sources[key] = source.resolve()
        inputs[key] = sha
        fields['firmware.' + ref] = sha
    require(len({k.casefold() for k in sources}) == len(sources), '工程文件名大小写冲突')
    if 'scenario' in row:
        plan = sources['scenario.json'] = (folder / row['scenario']).resolve()
        inputs['scenario.json'] = digest(plan)
        obj = read_json(plan)
        require(isinstance(obj, dict), '场景必须是 JSON 对象')
        _scenario(obj, fields)
    require(all(inputs[k] == digest(p) for k, p in sources.items()), '工程、固件或场景读取期间变化')
    replay, size = None, 0
    if 'replay' in row:
        replay = folder / row['replay']
        files = tree(replay)
        if not files:
            raise EvidenceMissing(f'空证据目录 {replay}')
        inputs['replay'] = fingerprint(files)
        size = sum((replay / f).stat().st_size for f in files if f.lower().endswith('.raw'))
    return Snapshot(sources, inputs, fields, fixed, sheet, replay, size)


def compare(base, current, factors, row):
    expected = {field: value for name, value in row['values'].items() for field in factors[name]}
    if row.get('edit'):
        require(len(expected) == 1 and next(iter(expected)).endswith('.VALUE'), 'edit 需要一个 REF.VALUE')
        require(isinstance(next(iter(expected.values())), str), 'edit 需要字符串属性值')
    diffs, errors = [], []
    delta = edit_compare.diff(base.sheet, current.sheet)
    for section in ('components', 'power', 'geometry', 'terminals', 'nets'):
        changes = delta[section]
        if any(changes.values() if isinstance(changes, dict) else changes):
            errors.append(dict(signal=section, expected='unchanged', actual=changes, reason='C01 读回差异'))
    for category in sorted(base.fixed.keys() | current.fixed.keys()):
        if base.fixed.get(category) != current.fixed.get(category):
            errors.append(dict(signal=category, expected=base.fixed.get(category), actual=current.fixed.get(category),
                               reason='非参数字段发生变化'))
    for field in sorted(base.fields.keys() | current.fields.keys() | expected.keys()):
        before, actual = base.fields.get(field), current.fields.get(field)
        wanted = expected.get(field, before)
        if field not in base.fields or field not in current.fields or canonical(wanted) != canonical(actual):
            errors.append(dict(signal=field, expected=wanted, actual=actual, reason='缺少字段或实际变化与声明不一致'))
        if canonical(before) != canonical(actual):
            diffs.append(dict(field=field, before=before, after=actual))
    return diffs, errors
