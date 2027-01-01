"""Proteus 图页目录、层次实例和展开的逻辑网表。独立于单根图的读写器。"""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile
import zlib

from .command_registry import add_command
from .evidence_io import EvidenceMissing, digest
from .net_targets import MARKERS, PIN_TYPES, sdf_fields as _fields, sdf_unquote as _unquote
from . import pages_binary as binary
from .pages_edit import write_copy
from .pages_net import expand


def register(sub):
    cmd = add_command(sub, 'pages')
    cmd.add_argument('project', type=Path)
    cmd.add_argument('--sdf', type=Path, help='同一工程的 Whole Design / Flatten / Logical SDF')
    cmd.add_argument('--instance', help='查询实例路径，例如 /ROOT/SR1/FF0')
    cmd.add_argument('--page-id', type=int, help='查询 CDB 页实例编号')
    cmd.add_argument('--set-resistor', nargs=3, action='append', metavar=('REF', 'OLD', 'NEW'),
                     help='指定页 RES 改值，可重复。需基线 SDF、原件摘要和新副本路径')
    cmd.add_argument('--scope', choices=['page', 'instance', 'definition'],
                     help='根页、独立子图实例或共享定义')
    cmd.add_argument('--allow-instance', action='append', metavar='PATH',
                     help='共享定义须逐一授权所有受影响实例，按完整路径指定')
    cmd.add_argument('--resize-values', action='store_true', help='允许主值长度变化及相应的 DSN 指针重定位')
    cmd.add_argument('--source-sha256', help='预期原件 SHA-256')
    cmd.add_argument('--copy-to', type=Path, help='只写新的 .pdsprj 副本')
    cmd.add_argument('-o', '--output', type=Path, help='新的 JSON 报告')


def _bindings(raw):
    result = {'VCC': 'VCC/VDD', 'VDD': 'VCC/VDD', 'VSS': 'GND', 'GND': 'GND'}
    if not raw:
        return result
    sections = {'*RAILS': {}, '*BINDINGS': {}}
    section, seen = None, []
    for line in raw.decode('latin1').upper().splitlines():
        name = line.strip().removeprefix('{').removesuffix('}')
        if name in sections:
            section = sections[name]
            seen.append(name)
        elif name:
            key, _, value = name.partition('=')
            if not key or not value or section is None or key in section:
                raise ValueError(f'未知电源定义 {name}')
            section[key] = value
    if seen != list(sections) or not set(sections['*BINDINGS'].values()) <= sections['*RAILS'].keys():
        raise ValueError('电源轨绑定缺失')
    return result | {key: key for key in sections['*RAILS']} | sections['*BINDINGS']


def inspect(project):
    project = Path(project)
    if project.suffix.lower() != '.pdsprj':
        raise ValueError('需要 .pdsprj 工程')
    before = digest(project)
    result = dict(source=dict(path=str(project.absolute()), sha256=before), definitions=[], modules=[], pages=[],
                  parts=[], portMap=[], nets=[], omissions=[], warnings=[], complete=False, writable=False, rebuildable=False,
                  scope='ROOT.DSN / ROOT.CDB · scalar logical connectivity')

    def issue(code, obj, expected, actual):
        category = 'warnings' if code == 'PORT_DIRECTION' else 'omissions'
        result[category].append(dict(code=code, object=obj, expected=expected, actual=actual))

    try:
        with ZipFile(project) as z:
            names = z.namelist()
            if len(names) != len({n.casefold() for n in names}):
                raise ValueError('重复的工程成员')
            for name in names:
                if name.upper().endswith(('.DSN', '.CDB')) and name not in ('ROOT.DSN', 'ROOT.CDB'):
                    issue('EXTRA_MEMBER', name, '单一根数据库', name)
            wanted = {'ROOT.DSN', 'ROOT.CDB', 'PROJECT.XML', 'SCRIPTS/PWRRAILS.DAT', 'GRAPHS.DAT'}.intersection(names)
            if sum(z.getinfo(k).file_size for k in wanted) > 64 * 1024**2:
                raise ValueError('图纸与数据库超过 64 MiB')
            files = {key: z.read(key) for key in sorted(wanted)}
    except (BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        raise ValueError(f'工程归档损坏 {exc}') from exc
    result['source'].update(members=names, hashes={k: sha256(v).hexdigest() for k, v in files.items()})
    if not files.get('ROOT.DSN'):
        raise ValueError('缺少 ROOT.DSN')
    try:
        xml = ET.fromstring(files.get('PROJECT.XML', b''))
        stamps = xml.findall('TIMESTAMP')
        if xml.tag != 'PROJECT' or len(stamps) != 1:
            raise ValueError('版本字段缺失或重复')
        result.update(release=stamps[0].get('RELEASE'), fileVersion=stamps[0].get('FILEVER'),
                      title=xml.get('TITLE') or project.name)
        if (result['release'], result['fileVersion']) not in {('817','847'), ('814','840'), ('813','830'), ('804','805')}:
            issue('VERSION', 'PROJECT.XML', '已验证的存档版本', [result['release'], result['fileVersion']])
        if ('SCRIPTS/PWRRAILS.DAT' in files) != ('PWRRAILS.DAT' in [e.text for e in xml.findall('SCRIPTS/STRING')]):
            issue('POWER_SCRIPT', 'PROJECT.XML', '电源脚本与声明一致', None)
    except (ET.ParseError, ValueError, LookupError) as exc:
        issue('METADATA', 'PROJECT.XML', '可读版本', str(exc))
    try:
        result['bindings'] = _bindings(files.get('SCRIPTS/PWRRAILS.DAT'))
    except ValueError as exc:
        issue('POWER_SCRIPT', 'PWRRAILS.DAT', '已知供电绑定', str(exc))
        result['bindings'] = {}
    database = dict(modules=result['modules'], pages=result['pages'], parts=[], packages=[])
    try:
        binary.read_database(files.get('ROOT.CDB', b''), database)
    except ValueError as exc:
        issue('CDB', 'ROOT.CDB', '完整实例表', str(exc))
    result['cdbRevision'] = database.get('revision')
    dsn = files['ROOT.DSN']
    try:
        sheets, devices = binary.read_directory(dsn)
    except ValueError as exc:
        issue('DIRECTORY', 'ROOT.DSN', '可核对的图页目录', str(exc))
    else:
        result['definitions'] = sheets
        for sheet in sheets:
            try:
                binary.read_objects(dsn, sheet, legacy=result['cdbRevision'] in (2,3,4))
            except ValueError as exc:
                issue('OBJECT', [sheet['name'], sheet.get('cursor', sheet['dsnOffset'])], '已知完整记录', str(exc))
        expand(result, dsn, devices, database, issue)
    if digest(project) != before:
        raise ValueError('读取期间工程已变化')
    result['source']['unchanged'] = True
    result['complete'] = not result['omissions']
    result['counts'] = {key: len(result[key]) for key in ('definitions','pages','modules','parts','nets','portMap')}
    result['counts']['pins'] = sum(len(n['pins']) for n in result['nets'])
    return result


def _logical_sdf(path, bindings):
    raw = Path(path).read_bytes()
    lines = [line.strip() for line in raw.decode('latin1').splitlines() if line.strip()]
    if not lines or not lines[0].startswith('ISIS SCHEMATIC DESCRIPTION FORMAT '):
        raise ValueError('SDF 文件头无效')
    sections = {}
    design = None
    for i, line in enumerate(lines):
        if line.startswith('Design:'):
            if design is not None:
                raise ValueError('SDF Design 重复')
            design = line.partition(':')[2].strip()
        if line.startswith(('*PARTLIST', '*NETLIST')):
            section, _, count = line.partition(',')
            if section in sections or not count.isdecimal():
                raise ValueError(f'SDF 重复段或无效计数 {line}')
            sections[section] = i + 1, int(count)
    if not design or set(sections) != {'*PARTLIST', '*NETLIST'}:
        raise ValueError('SDF 缺少 Design、PARTLIST 或 NETLIST')
    cursor, part_count = sections['*PARTLIST']
    start, net_count = sections['*NETLIST']
    if cursor + part_count != start - 1:
        raise ValueError('SDF PARTLIST 计数不符')
    parts, nets, seen = {}, Counter(), set()
    plain_resistors = bool(part_count) and lines[0] == 'ISIS SCHEMATIC DESCRIPTION FORMAT 8.0'
    for line in lines[cursor:start-1]:
        fields = _fields(line)
        eid = [s[4:] for s in fields[3:] if s.startswith('EID=')]
        if len(eid) != 1 or not re.fullmatch('[a-fA-F0-9]+', eid[0]) or int(eid[0],16) in parts:
            raise ValueError(f'SDF 缺少唯一 EID {fields[0]}')
        plain_resistors &= fields[1] == 'RES' and sorted(fields[3:]) == [
            'EID=' + eid[0], 'PACKAGE=RES40', 'PRIMTYPE=RESISTOR']
        parts[int(eid[0],16)] = tuple(_unquote(s) for s in fields[:3])
    cursor = start
    while cursor < len(lines):
        fields = _fields(lines[cursor])
        cursor += 1
        name = _unquote(fields[0]).upper()
        if len(fields) < 2 or not name or name in seen or not fields[1].isdecimal():
            raise ValueError(f'SDF 网络头异常 {name}')
        count = int(fields[1])
        if not count or count > len(lines) - cursor:
            raise ValueError(f'SDF 网络截断 {name}')
        seen.add(name)
        pins, power, markers = [], False, set()
        for line in lines[cursor:cursor+count]:
            row = [_unquote(s) for s in _fields(line)]
            if len(row) == 2 and row[1] in MARKERS:
                if not row[0] or tuple(row) in markers:
                    raise ValueError(f'SDF 空白或重复端子 {line}')
                markers.add(tuple(row))
                power |= row[1] in ('PR','PT')
                marker = row[0].upper()
                if row[1] == 'PT':
                    marker = bindings.get(marker, marker)
                if marker != name:
                    raise ValueError(f'SDF 端子网名冲突 {name}')
            elif len(row) == 3 and row[1] in PIN_TYPES and row[0] and row[2]:
                pins.append(tuple(row))
            else:
                raise ValueError(f'SDF 端点异常 {line}')
        cursor += count
        label = name if power or not re.fullmatch(r'#\d+', name) else ''
        nets[(label, power, tuple(sorted(pins)))] += 1
    if len(seen) != net_count:
        raise ValueError('SDF NETLIST 计数不符')
    return design, parts, nets, sha256(raw).hexdigest(), plain_resistors


def compare(result, path):
    design, parts, nets, checksum, plain_resistors = _logical_sdf(path, result['bindings'])
    expected = Counter()
    ports = {(link['instancePath'], link['name']) for link in result['portMap']}
    for net in result['nets']:
        # 展开后，子图端口本身不另起网名。留下的局部端子以实例名限定。
        labels = [('_'.join(n['scope'].split('/')[2:] + [n['name']])).upper()
                  for n in net['names'] if (n['scope'], n['name']) not in ports]
        label = net['rail'] or (labels[0] if labels else '')
        pins = tuple(sorted((p['ref'], p['type'], p['pin']) for p in net['pins']))
        expected[(label, bool(net['rail']), pins)] += 1
    devices = {p['eid']: p for p in result['parts']}
    errors, unchecked = [], []
    if design.casefold() != result.get('title', '').casefold():
        errors.append(dict(object='Design', expected=result.get('title'), actual=design))
    for eid in sorted(set(devices) | set(parts)):
        obj = devices.get(eid)
        actual = parts.get(eid)
        target = (obj['ref'], obj['device']) if obj else None
        if target and (obj['device'] in ('RES', 'RESISTOR') or obj['device'].startswith('CHIPRES')):
            if '<' in obj['value']:
                unchecked.append(dict(eid=eid, value=obj['value'], reason='未展开参数表达式'))
            else:
                target += (obj['value'],)
        if not actual or not target or actual[:len(target)] != target:
            errors.append(dict(object=f'EID={eid:X}', expected=target, actual=actual))
    def delta(a, b):
        return [dict(name=label or None, power=power, pins=list(pins)) for label, power, pins in (a-b).elements()]
    ambiguous = sorted(k for k, count in Counter(p[0] for p in parts.values()).items() if count > 1)
    return dict(sha256=checksum, design=design, partCount=len(parts), netCount=sum(nets.values()),
                plainRes40PartList=plain_resistors,
                missingNets=delta(expected, nets), extraNets=delta(nets, expected), partDifferences=errors,
                ambiguousRefs=ambiguous, uncheckedResistorValues=unchecked, projectedMatch=not errors and nets == expected,
                verified=result['complete'] and not errors and nets == expected and not ambiguous)


def execute(args, report):
    if args.set_resistor:
        if not all((args.scope, args.page_id, args.source_sha256, args.copy_to)):
            raise ValueError('改值须指定 --scope、--page-id、--source-sha256 和 --copy-to')
    elif args.resize_values or any(v is not None for v in (args.scope, args.source_sha256, args.copy_to, args.allow_instance)):
        raise ValueError('副本参数须配合 --set-resistor')
    report['stage'] = 'readback'
    result = report['result'] = inspect(args.project)
    report.setdefault('inputs', {})['project'] = result['source']['sha256']
    checks = report.setdefault('checks', {})
    for key in ('readback', 'sdf', 'nativeReopen', 'execution', 'input', 'capture', 'function'):
        checks[key] = dict(status='untested')
    if args.instance is not None or args.page_id is not None:
        selected = [p['id'] for p in result['pages'] if 'instancePath' in p
                    and (args.instance is None or args.instance == p['instancePath'])
                    and (args.page_id is None or args.page_id == p['id'])]
        if not selected and result['complete']:
            raise ValueError('查无对应图页或实例路径')
        result['selection'] = dict(pageIds=selected, parts=[r for r in result['parts'] if r['pageId'] in selected],
                                   nets=[n['id'] for n in result['nets'] if any(pid in selected for pid, w in n['wires'])
                                         or any(p['pageId'] in selected for p in n['pins'])])
    if not result['complete']:
        first = result['omissions'][0]
        report['evaluation'] = dict(firstDifference=dict(first, signal=first['object'], reason=first['code']))
        return 3
    checks['readback']['status'] = 'pass'
    if args.sdf:
        report['stage'] = 'sdf'
        comparison = result['sdf'] = compare(result, args.sdf)
        report['inputs']['sdf'] = comparison['sha256']
        if not comparison['projectedMatch']:
            checks['sdf']['status'] = 'fail'
            diff = comparison['partDifferences'] or [dict(object='SDF', expected=comparison['missingNets'][:1],
                                                         actual=comparison['extraNets'][:1])]
            report['evaluation'] = dict(firstDifference=dict(diff[0], signal=diff[0]['object']))
            return 1
        if comparison['ambiguousRefs']:
            report['reason'] = f"SDF 端点无实例标记，位号重复 {comparison['ambiguousRefs']}"
            report['evaluation'] = dict(firstDifference=dict(signal='SDF', reason=report['reason'],
                                        expected='唯一位号', actual=comparison['ambiguousRefs']))
            return 3
        checks['sdf']['status'] = 'pass'
    if args.set_resistor:
        try:
            write_copy(args, report, inspect, compare)
        except EvidenceMissing as exc:
            report['reason'] = str(exc)
            report['evaluation'] = dict(firstDifference=dict(signal=args.set_resistor[0][0], reason=str(exc),
                                        expected='已核验的页结构和完整授权', actual=result.get('editTarget')))
            return 3
    report['stage'] = 'complete'
    return 0
