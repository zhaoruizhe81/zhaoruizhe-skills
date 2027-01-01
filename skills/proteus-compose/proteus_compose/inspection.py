"""只读已有工程。导出的网络来自图纸指针及供电绑定，不读取旁边的 SDF 或清单。"""

from collections import defaultdict
from pathlib import Path, PureWindowsPath
import re
import struct
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile
import zlib

from .command_registry import add_command
from .evidence_io import digest
from .runtime import ensure_bundled_core



def register(sub):
    for command in ('inspect', 'extract'):
        parser = add_command(sub, command)
        parser.add_argument('project', type=Path, metavar='PROJECT', help='已有 .pdsprj 文件')
        parser.add_argument('-o', '--output', required=command == 'extract', type=Path, help='新的 JSON 报告')


def _engine():
    ensure_bundled_core()
    from core import project_inspector
    return project_inspector


def read_archive(path, *, full=False):
    """核对整个容器，默认只保留根图及其元数据，写副本时保留全部成员。"""
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            if len({name.casefold() for name in names}) != len(names):
                raise ValueError('ZIP 中含重复成员')
            for name in ('ROOT.DSN', 'ROOT.CDB'):
                if name not in names or not z.getinfo(name).file_size:
                    raise ValueError(f'ZIP 缺少 {name} 或内容为空')
            wanted = {'ROOT.DSN', 'ROOT.CDB', 'PROJECT.XML', 'SCRIPTS/PWRRAILS.DAT'}
            if sum(z.getinfo(k).file_size for k in wanted.intersection(names)) > 64 * 1024**2:
                raise ValueError('根图及元数据合计超过 64 MiB')
            if not full:
                bad = z.testzip()
                if bad is not None:
                    raise ValueError(f'ZIP 校验失败: {bad}')
            files = {key: z.read(key) for key in names if full or key in wanted}
    except (BadZipFile, zlib.error, EOFError, RuntimeError) as exc:
        raise ValueError(f'ZIP 工程读取失败: {exc}') from exc
    if not files['ROOT.DSN'].startswith(b'ISIS SCHEMATIC FILE'):
        raise ValueError('ROOT.DSN 不是 ISIS 原理图')
    return files, names


_archive = read_archive


def _power(data):
    """8.17 缺省的 VCC/VDD 与图面 +5V 为不同网，ARM 工程会显式改绑 VCC。"""
    bindings = {'VSS': 'GND', 'GND': 'GND', 'VDD': 'VCC/VDD', 'VCC': 'VCC/VDD', '+5V': '+5V'}
    rails, custom = {}, {}
    sections = {'*RAILS': rails, '*BINDINGS': custom}
    section = None
    seen = []
    for line in data.decode('latin1').splitlines():
        line = line.strip()
        if line.startswith('{') != line.endswith('}'):
            raise ValueError(f'电源记录括号不匹配 {line!r}')
        line = line.removeprefix('{').removesuffix('}')
        if line in sections:
            section = sections[line]
            seen.append(line)
        elif line:
            name, _, value = line.partition('=')
            if section is None or not name or not value or name in section:
                raise ValueError(f'未知或重复的电源记录 {line!r}')
            section[name] = value
    if seen != list(sections) or not set(custom.values()) <= rails.keys():
        raise ValueError('供电绑定表不完整')
    bindings.update(custom)
    return dict(rails=rails, bindings=bindings, explicitBindings=custom)


def _component(obj, scanner, engine):
    ref = f'{obj.ref}:{obj.part}' if obj.multi_unit else obj.ref
    pins = []
    row = dict(ref=ref, kind=obj.kind, device=obj.device, uid=obj.uid, dsnOffset=obj.file_offset,
               part=obj.part, properties=obj.properties, position=list(obj.pos), rotation=obj.rotation, pins=pins)
    visible = {p.pin_name: p for p in obj.pins}
    package = obj.properties.get('PACKAGE') if obj.device in engine.DEFAULT_PACKAGES else None
    fp = scanner.scan_device(obj.device, package=package)
    row['ncPads'] = list(fp.nc_pads)
    for slot, pin in enumerate(fp.pins):
        live = visible.get(pin.name)
        if live:
            role = 'visible'
        elif pin.name in fp.unavailable_pins:
            role = 'unbonded'
        else:
            role = 'hiddenPower' if pin.pin_type == 7 else 'hidden'
        number = live.pin_number if live else pin.number
        pads = fp.package_pins.get(pin.name, [number] if number else [])
        item = dict(name=pin.name, number=number, pads=list(pads), slot=slot, role=role, type=pin.pin_type_name,
                    wireOffset=live.wire_ptr if live and live.wire_ptr else None)
        if live:
            item.update(root=list(live.root_xy), tip=list(live.tip_xy), direction=live.direction)
        pins.append(item)
    # 多单元逻辑芯片的共享供电脚只在关联的 [PINOUT] 中，没有实例导线槽。
    names = {p.name for p in fp.pins}
    for name, number in fp.hidden_power_pins.items():
        if name not in names:
            pins.append(dict(name=name, number=number, pads=[number], slot=None, role='hiddenPower',
                             type='POWER', wireOffset=None))
    return row


def _nets(rows, roots, bindings):
    # 每个物理连通分量单独归并。同名供电终端依绑定表跨导线合并。
    power, wires = {}, defaultdict(list)
    for ptr, root in roots.items():
        wires[root].append(ptr)
    for obj in rows:
        if obj['kind'] == 'terminal':
            root = roots[obj['pins'][0]['wireOffset']]
            rail = bindings[obj['properties']['LABEL'] or 'GND']
            if power.setdefault(root, rail) != rail:
                raise ValueError(f'同一导线连接不同电源 {power[root]} / {rail} @ {root}')

    groups, assignments = {}, []
    for obj in rows:
        for pin in obj['pins']:
            endpoint = f"{obj['ref']}.{pin['name']}"
            ptr = pin['wireOffset']
            if ptr is not None:
                root = roots[ptr]
                rail = power.get(root)
                key = ('rail', rail) if rail else ('wire', root)
            elif pin['role'] in ('hiddenPower', 'hidden'):
                target = obj['properties'].get(pin['name'], pin['name'])
                rail = bindings.get(target)
                if not rail or pin['type'] != 'POWER':
                    raise ValueError(f'未知隐藏引脚绑定 {endpoint}')
                key = ('rail', rail)
            else:
                rail = None
                key = ('single', endpoint)
            net = groups.setdefault(key, dict(id=f'NET_{len(groups) + 1:04d}', rail=rail, pins=[],
                                               terminals=[], wireOffsets=[]))
            assignments.append((pin, net['id']))
            if obj['kind'] == 'terminal':
                net['terminals'].append(obj['ref'])
            else:
                net['pins'].append(endpoint)
            if ptr is not None:
                net['wireOffsets'].extend(wires.pop(root, []))
    if wires:
        raise ValueError(f'导线未连接器件或终端 @ {min(wires)}')
    for pin, net_id in assignments:
        pin['net'] = net_id
    return list(groups.values())


def is_firmware_name(name):
    """PROGRAM 只解析同目录下可移植到 Windows 的普通固件文件名。"""
    return (isinstance(name, str) and bool(name) and PureWindowsPath(name).name == name
            and not re.search(r'[<>:"|?*\x00-\x1f]', name)
            and not re.match(r'^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]) *\.', name, re.I)
            and Path(name).suffix.lower() in ('.hex', '.elf', '.axf'))


def _firmware(project, obj):
    program = obj['properties']['PROGRAM']
    item = dict(ref=obj['ref'], program=program, status='external' if program else 'unset')
    # PROGRAM 是输入文件中的数据。只核对相邻的普通固件文件，不跟随绝对路径、目录或链接。
    if is_firmware_name(program):
        path = project.parent / program
        if not path.is_symlink():
            item['status'] = 'missing'
            if path.is_file():
                item.update(status='present', sha256=digest(path))
    return item


def _inspect(path, files, members, *, detailed):
    engine = _engine()
    reader = engine.ProteusProjectInspector
    sheet = engine.EmbeddedSheet()
    omissions = []
    coverage = dict(rootSheet=False, componentDatabase=False, wireLinks=False, networks=False)
    result = dict(scope='ROOT.DSN / ROOT.CDB', rebuildable=False, coverage=coverage, omissions=omissions,
                  limits=['单张根图，网名和电源终端位号按读取顺序生成。',
                          'DSN 和 CDB 字符串按 Latin-1 保留字节，其他代码页的文字需要另行解码。',
                          '网格坐标精度为 0.001 格。未还原图形样式、PCB、仿真状态或原始清单。',
                          '网络由工程推导，未运行原生 SDF 编译、ERC 或固件。'])

    def omit(code, source, reason, offset=None):
        omissions.append(dict(code=code, source=source, offset=offset, reason=str(reason)))

    power_declared = False
    try:
        xml = ET.fromstring(files.get('PROJECT.XML', b''))
        stamps = xml.findall('TIMESTAMP')
        if xml.tag != 'PROJECT' or len(stamps) != 1:
            raise ValueError('工程版本标记缺失或重复')
        result.update(release=stamps[0].get('RELEASE'), fileVersion=stamps[0].get('FILEVER'))
        if (result['release'], result['fileVersion']) != ('817', '847'):
            omit('VERSION', 'PROJECT.XML', '只验证过 RELEASE=817 FILEVER=847')
        power_declared = [node.text for node in xml.findall('SCRIPTS/STRING')].count('PWRRAILS.DAT') == 1
        if not power_declared:
            omit('POWER_SCRIPT', 'PROJECT.XML', '未确认工程加载了 PWRRAILS.DAT')
    except (ET.ParseError, ValueError, LookupError) as exc:
        omit('METADATA', 'PROJECT.XML', exc)
    other = [m for m in members if m.upper().endswith(('.DSN', '.CDB')) and m not in ('ROOT.DSN', 'ROOT.CDB')]
    if other:
        omit('EXTRA_SHEETS', 'ZIP', f'未读取其他图纸或数据库 {other}')

    instances = records = scanner = None
    try:
        instances, records = reader.read_cdb(files['ROOT.CDB'])
    except (ValueError, engine.IncompleteInspection) as exc:
        omit('CDB', 'ROOT.CDB', exc)
    dsn = files['ROOT.DSN']
    try:
        scanner = engine.EmbeddedScanner(dsn)
        reader(scanner)._parse_sheet(dsn, True, embedded=sheet)
        coverage['rootSheet'] = True
    except (ValueError, engine.IncompleteInspection, struct.error) as exc:
        omit('SHEET', 'ROOT.DSN', exc, sheet.offset)

    if coverage['rootSheet'] and instances is not None:
        try:
            reader.check_cdb_records(instances, records, sheet.components, embedded=scanner)
            coverage['componentDatabase'] = True
        except (ValueError, engine.IncompleteInspection) as exc:
            omit('CDB_MISMATCH', 'ROOT.CDB', exc)
    if not coverage['componentDatabase'] and instances is not None:
        result['database'] = dict(instanceCount=len(instances), recordCount=len(records))
        if detailed:
            result['database'].update(instances=instances, records=records)

    rows = [_component(c, scanner, engine) for c in sheet.components]
    devices = [r for r in rows if r['kind'] in ('component', 'instrument')]
    if coverage['componentDatabase']:
        for item, obj in zip(instances, devices):
            obj['cdbOffset'] = item['offset']
            obj['cdbPinCount'] = len(item['pins'])
            # CDB 可能为原本只有名称的引脚补入编号，保留实际记录，避免代猜焊盘。
            numbers = dict(item['pins'])
            for pin in obj['pins']:
                if pin['name'] in numbers:
                    pin['cdbNumber'] = numbers[pin['name']]
    instruments = [r for r in devices if r['kind'] == 'instrument']
    terminals = [r for r in rows if r['kind'] == 'terminal']
    generators = [r for r in rows if r['kind'] == 'generator']
    nets = None
    if coverage['rootSheet']:
        try:
            reader._check_wire_links(sheet.components, sheet.wires, sheet.junctions, exact=True)
            coverage['wireLinks'] = True
            if power_declared:
                result['power'] = _power(files.get('SCRIPTS/PWRRAILS.DAT', b''))
                roots = reader.wire_roots(sheet.wires, sheet.junctions)
                nets = _nets(rows, roots, result['power']['bindings'])
                coverage['networks'] = True
        except ValueError as exc:
            omit('CONNECTIVITY', 'ROOT.DSN / SCRIPTS/PWRRAILS.DAT', exc)
    result['counts'] = dict(components=len(devices), instruments=len(instruments), terminals=len(terminals),
                            generators=len(generators), pins=sum(len(d['pins']) for d in devices),
                            wires=len(sheet.wires), junctions=len(sheet.junctions), nets=None if nets is None else len(nets))
    result['firmware'] = [_firmware(path, d) for d in devices if 'PROGRAM' in d['properties']]
    if not coverage['componentDatabase'] and records:
        for item in result['firmware']:
            item['source'] = 'ROOT.DSN'
        for record in records:
            if 'PROGRAM' in record['properties']:
                result['firmware'].append(dict(_firmware(path, record), source='ROOT.CDB'))
    result['instruments'] = [dict(ref=d['ref'], device=d['device'], properties=d['properties'],
                                  pins={p['name']: p.get('net') for p in d['pins']}) for d in instruments]
    if detailed:
        if sheet.annotations:
            result['annotations'] = sheet.annotations
        result.update(components=devices, terminals=terminals, generators=generators, nets=nets,
                      wires=[dict(dsnOffset=w.file_offset, points=[list(p) for p in w.points]) for w in sheet.wires],
                      junctions=[dict(position=list(j.pos), wireOffsets=j.wire_ptrs) for j in sheet.junctions])
    else:
        result['components'] = [dict(ref=d['ref'], device=d['device'], kind=d['kind'], pinCount=len(d['pins']))
                                for d in devices]
        instrument_nets = {net for inst in result['instruments'] for net in inst['pins'].values()}
        if instruments and nets is not None:
            result['instrumentNets'] = [net for net in nets if net['id'] in instrument_nets]
    result['complete'] = not omissions
    if omissions:
        result['reason'] = omissions[0]['reason']
    return result


def inspect_members(path, files, members=None, *, detailed=True, expected=None):
    """解析内存中的根图。只有绑定源文件摘要时才签发 source 记录。"""
    members = list(files) if members is None else members
    result = _inspect(path, files, members, detailed=detailed)
    if expected is not None:
        if digest(path) != expected:
            raise ValueError(f'读取期间工程摘要变化 {path}')
        result['source'] = dict(path=str(path), sha256=expected, unchanged=True, members=members)
    return result


def _load(path, detailed, report=None):
    path = Path(path).absolute()
    if path.suffix.lower() != '.pdsprj':
        raise ValueError('需要 .pdsprj 工程文件')
    before = digest(path)
    if report is not None:
        report.setdefault('inputs', {})['project'] = before
    files, members = read_archive(path)
    if report is not None:
        report['stage'] = 'readback'
    return inspect_members(path, files, members, detailed=detailed, expected=before)


def inspect_project(path, *, detailed=False, report=None):
    """只读检查，允许按 complete、omissions 判断尚未覆盖的部分。"""
    if report is not None:
        report['stage'] = 'input'
    return _load(path, detailed, report)


def execute(args, report):
    result = report['result'] = inspect_project(args.project, detailed=args.command == 'extract', report=report)
    return 0 if result['complete'] else 3
