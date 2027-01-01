"""Proteus 8.17.02 F401 instrument records, limited to the measured native layout."""

from collections import Counter, defaultdict
from dataclasses import dataclass
import os
from pathlib import Path
import re
import struct
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile
import zlib

from .evidence_io import digest, sha
from .runtime import ensure_bundled_core
from .validation import read_json, require
from .arm_image import load_arm_image
from .instruments import AnalogTap
from .instruments import (
    DEVICES, RAILS, DigitalTap, JointStimulus, RunFixture, _settings, decimal_value, extend_expected_networks,
    load_plan, verify_instrument_sdf,
)
from .profiles import profile_for

ensure_bundled_core()
from core.dsn_builder import WIRE_STYLE_HEADER, _nm, _pack_label, _read_dsn_table
from core.lib_scanner import GRID_UNIT, static_device_records
from core.project_inspector import IncompleteInspection, ProteusProjectInspector


_NATIVE = Path(__file__).resolve().parent / 'resources/native'
_NAME = 'f401-native.pdsprj'
_PROGRAM = 'native.hex'
_POWER = 'SCRIPTS/PWRRAILS.DAT'
_MEMBERS = {_POWER, 'GRAPHS.DAT', 'ROOT.DSN', 'ROOT.CDB', 'PROJECT.XML'}
_BASE_SHA = '86e74d8be249dce72b94a86663c34b1660916b1fe657f78f8509f5665d386008'
# Pin the original independent reopen reports, not a mutable digest next to a new project.
_REPORTS = {
    'virtualTerminal': ('terminal', 'a8e89aa3df0f25c161cffe7abb933bed348246e980d8ae726cedf7d028e9d81c'),
    'oscilloscope': ('scope', '7836caf4936f7b8a0019d563e4ad52dff1f762ba314d959441934497b5996545'),
}


def _archive(path):
    require(path.suffix.lower() == '.pdsprj' and path.stat().st_size <= 1024**2, f'工程类型或大小异常 {path}')
    raw = path.read_bytes()
    # The measured projects use a plain ZIP with a final, comment-free end record.
    require(raw.startswith(b'PK\x03\x04') and raw[-22:-18] == b'PK\x05\x06' and raw.endswith(b'\0\0'),
            f'工程 ZIP 含未知前后缀或目录不完整 {path}')
    before = sha(raw)
    try:
        with ZipFile(path) as z:
            names = z.namelist()
            require(len(names) == len(_MEMBERS) and set(names) == _MEMBERS, f'ZIP 成员缺失、重复或未知 {names}')
            require(all(0 < z.getinfo(n).file_size <= 1024**2 for n in names), 'ZIP 成员大小异常')
            require(all(z.getinfo(n).compress_type in (0, ZIP_DEFLATED) for n in names), '不支持该 ZIP 压缩方式')
            files = {n: z.read(n) for n in names}
    except (BadZipFile, zlib.error, RuntimeError, EOFError) as exc:
        raise ValueError(f'ZIP 工程读取失败 {path}: {exc}') from exc
    require(digest(path) == before, f'工程读取期间摘要变化 {path}')
    xml = files['PROJECT.XML']
    require(xml.count(b'<TIMESTAMP ') == 1 and b'RELEASE="817" FILEVER="847"' in xml and
            len(re.findall(rb' MODIFIED="[0-9]+"', xml)) == 1,
            'PROJECT.XML 仅支持 RELEASE=817 FILEVER=847')
    return before, files


def _baseline(path):
    source_sha, files = _archive(path)
    if source_sha != _BASE_SHA:
        # compose changes ZIP metadata and MODIFIED even when the entire board is identical.
        checked, reference = _archive(_NATIVE / 'base' / _NAME)
        require(checked == _BASE_SHA, '基准样本 SHA-256 不符')
        for name, raw in files.items():
            expected = reference[name]
            if name == 'PROJECT.XML':
                raw, expected = (re.sub(rb' MODIFIED="[0-9]+"', b' MODIFIED=""', v) for v in (raw, expected))
            require(raw == expected, f'{name} 与已验证的 F401 基准工程不符')
    return source_sha, files


def _plan(path):
    plan_sha = digest(path)
    plan = load_plan(path)
    require(plan.base and len(plan.instruments) == 1, '需要包含完整基准电路的单仪表清单')
    require(digest(path) == plan_sha, '读取期间仪表清单摘要变化')
    return plan, plan_sha


def _evidence(kind, plan_sha):
    require(kind in _REPORTS, f'没有校验过的 {kind} 仪表模板')
    folder, expected = _REPORTS[kind]
    root = _NATIVE / folder
    receipt = root / 'instrument.report.json'
    require(digest(receipt) == expected, f'模板报告摘要不符 {receipt}')
    report = read_json(receipt)
    require(digest(receipt) == expected and report['sourceSha256'] == _BASE_SHA, f'模板报告摘要不符 {receipt}')
    require(plan_sha == report['planSha256'], '仪表清单 SHA-256 与模板不符')
    return root, report


def _reopen_evidence(path, project_sha, plan_sha):
    """The desktop reopen path copies a project unchanged and exports from a fresh process."""
    signature = digest(path)
    report = read_json(path)
    require(isinstance(report, dict) and report.get('status') == 'pass' and report.get('stage') == 'compare' and
            report.get('originalsUnchanged') is True and report.get('planSha256') == plan_sha and
            report.get('sourceSha256') == report.get('projectSha256') == project_sha and
            type(report.get('verificationPid')) is int and report['verificationPid'] > 0 and
            not {'error', 'placementPid', 'profileSha256'} & report.keys(), f'SDF 报告与原样重开记录不符 {path}')
    return report, signature


def _instances(data):
    """Locate CDB instances by length. ISIS gives an instrument a nameless, pinless row."""
    start = data.index(b'Master Sheet') + len(b'Master Sheet') + 8
    count, = struct.unpack_from('<I', data, start)
    pos = start + 4
    rows = {}

    def text():
        nonlocal pos
        size = data[pos]
        pos += 1 + size
        return data[pos - size:pos].decode('latin1')

    for uid in range(1, count + 1):
        offset = pos
        require(struct.unpack_from('<4I', data, pos) == (uid, 1, 0, uid), f'ROOT.CDB ID 异常 @ {pos}')
        pos += 16
        ref = text()
        n, = struct.unpack_from('<I', data, pos)
        pos += 4
        pins = []
        for _ in range(n):
            pins.append(text())
            text()  # Pad number, independent of the logical pin name.
        flags = struct.unpack_from('<IIi', data, pos)
        pos += 12
        require(ref not in rows, f'ROOT.CDB 重复位号 {ref!r}')
        if not ref:
            require(not pins and flags == (0, 0, -1), f'ROOT.CDB 仪表行异常 @ {offset}')
        rows[ref] = (uid, pins, offset)
    packages, = struct.unpack_from('<I', data, pos + 14)
    return rows, start, pos, packages


@dataclass
class _Object:
    offset: int
    body: bytes
    pointers: tuple
    pins: tuple = ()
    points: tuple = ()
    suffix: bytes = b''  # DCLOCK stores nine more bytes after the WIRE pointer.


@dataclass
class _Sheet:
    info: dict
    instrument: dict
    objects: list[_Object]
    parts: dict
    symbols: dict
    devices: dict
    flags: dict


def _sheet(files, inst=None):
    """Read complete records, including unconnected slots and junctions, in stream order."""
    dsn = files['ROOT.DSN']
    rows, _, _, package_count = _instances(files['ROOT.CDB'])
    symbols, last = _read_dsn_table(dsn, dsn.index(b'\xfe\xff') + 2)
    require(dsn.startswith(b'\xfe\xff', last + 1), 'ROOT.DSN 缺少 DEVICE 表')
    devices, last = _read_dsn_table(dsn, last + 3)
    root = last + 5
    directory, = struct.unpack_from('<I', dsn, root - 4)
    master, = struct.unpack_from('<I', dsn, directory + 37)
    require(struct.unpack_from('<I', dsn, directory + 15)[0] == root and
            all(dsn.startswith(b'ISIS CIRCUIT FILE', i) for i in (root, master)) and
            dsn[master:directory].endswith(b'OBJECT DATA\0\xff'), 'ROOT.DSN 双页目录偏移不符')
    pos = first = dsn.index(b'OBJECT DATA\0', root, master) + 12
    objects, parts, instrument, flags_by_ref = [], {}, {}, {}
    label = ProteusProjectInspector._consume_label
    while pos < master - 1:
        offset = pos
        tag = dsn[pos]
        pos += 1
        pins = points = ()
        if tag == 0 and dsn[pos:pos + 4] == b'\x1d\0\0\0':
            require(dsn[pos + 24:pos + 31] == b'WIRE\0\0\0', f'WIRE 样式异常 @ {offset}')
            n, = struct.unpack_from('<H', dsn, pos + 31)
            require(n >= 2, f'WIRE 点数异常 @ {offset}')
            pos += 33
            points = tuple(struct.unpack_from('<ii', dsn, pos + 8*i) for i in range(n))
            pos += 8*n
            slots = 0
        elif tag == 1:
            pos += 8
            slots = 4
        elif tag == 16:
            pos += 13 + dsn[pos + 12] + 6
            name, pos = label(dsn, pos, strict=True)
            pins = (('@RAIL', RAILS[name or 'GND']),)
            slots = 1
        elif tag in (0, 8):
            ref, pos = label(dsn, pos, strict=True)
            value, pos = label(dsn, pos, strict=True)
            model, pos = label(dsn, pos, strict=True)
            props, pos = label(dsn, pos, strict=True)
            length, = struct.unpack_from('<I', dsn, pos)
            pos += 4
            if not props:
                props = dsn[pos:pos + length].decode('latin1')
                pos += length
            slots, size = struct.unpack_from('<HB', dsn, pos)
            pos += 3
            require(dsn[pos:pos + size] == model.encode('latin1') and model in devices,
                    f'DEVICE 名称不符 @ {pos}')
            pos += size
            x, y, angle, mirror, uid, flags, active, ext = struct.unpack_from('<iiHHIIBI', dsn, pos)
            pos += 25
            row_id, names, row_offset = rows[ref]
            require(row_id == uid and ref not in parts, f'ROOT.CDB 与 ROOT.DSN 实例 ID 不符 @ {offset}')
            parts[ref] = (model, value, props, x, y, angle, mirror, uid)
            if ref:
                flags_by_ref[ref] = [tag, flags, active, ext]
            if not ref or ref == 'U1':
                # The generated CDB lists U1's 42 visible pins. DSN pointers address all 92 slots.
                _, records, _ = static_device_records(devices[model][1])
                names = [name for _, name, _ in records]
            require(len(names) == slots, f'{model} 引脚槽数不符 @ {pos}')
            if not ref:
                require(inst and model == DEVICES[inst.kind][0] and not value and active == 16 and
                        not (angle or mirror or flags or ext), f'仪表实例类型或属性异常 @ {offset}')
                ref = inst.ref
                instrument = dict(ref=ref, model=model, uid=uid, sdfRef=f'{model}#{uid:04X}',
                                  dsnOffset=offset, cdbOffset=row_offset, bodySha256=sha(dsn[offset:pos]),
                                  definitionSha256=sha(devices[model][1]), cdbRef='', cdbPinCount=len(rows[''][1]),
                                  position=[x/GRID_UNIT, y/GRID_UNIT], tag=tag,
                                  properties=ProteusProjectInspector._parse_props_dict(props, strict=True),
                                  pinOrder=names, wireOffsets=dict(zip(names, struct.unpack_from(f'<{slots}I', dsn, pos))))
            pins = tuple((ref, name) for name in names)
        else:
            raise ValueError(f'ROOT.DSN 未知图元 0x{tag:02X} @ {offset}')
        pointers = struct.unpack_from(f'<{slots}I', dsn, pos)
        objects.append(_Object(offset, dsn[offset:pos], pointers, pins, points))
        pos += 4*slots
    require(pos == master - 1 and dsn[pos] == 255 and parts.keys() == rows.keys(), '根图边界或器件集合不符')
    require(bool(instrument) == bool(inst), '仪表数量不符')
    info = dict(rootOffset=root, objectsOffset=first, masterOffset=master, directoryOffset=directory,
                instances=len(parts), packages=package_count, mcuCdbPins=len(rows['U1'][1]),
                wireCount=sum(bool(o.points) for o in objects), junctionCount=sum(o.body[0] == 1 for o in objects),
                symbolCount=len(symbols), deviceCount=len(devices))
    return _Sheet(info, instrument, objects, parts, symbols, devices, flags_by_ref)


def _networks(objects):
    """Walk actual pointer links. A crossing without a junction does not join two nets."""
    wires = {o.offset for o in objects if o.points}
    counts = Counter(p for o in objects for p in o.pointers if p)
    require(counts == {w: 2 for w in wires}, 'WIRE 引用缺失、重复或越界')
    graph = defaultdict(set)

    def link(a, b):
        graph[a].add(b)
        graph[b].add(a)

    for obj in objects:
        if obj.pins:
            for pin, ptr in zip(obj.pins, obj.pointers):
                link(pin, ptr or pin)
        elif obj.body[0] == 1:
            ptrs = [p for p in obj.pointers if p]
            require(len(set(ptrs)) == len(ptrs) >= 2, f'JUNCTION 槽位异常 @ {obj.offset}')
            for p in ptrs[1:]:
                link(ptrs[0], p)
    # These are the only hidden supplies on this hash-checked board.
    link(('U1', 'VSS'), ('@RAIL', 'GND'))
    link(('U1', 'VDD'), ('@RAIL', '3V3'))
    nets = set()
    while graph:
        pending = {next(iter(graph))}
        pins = set()
        while pending:
            node = pending.pop()
            pending.update(n for n in graph.pop(node) if n in graph)
            if isinstance(node, tuple):
                pins.add(node)
        require(pins, 'WIRE 网络缺少端点')
        nets.add(frozenset(pins))
    return nets


def _difference(base, files, plan):
    inst, = plan.instruments
    try:
        before = _sheet(base)
        after = _sheet(files, inst)
    except (KeyError, IndexError, struct.error, IncompleteInspection) as exc:
        raise ValueError(f'ROOT.DSN / ROOT.CDB 记录不完整 {exc}') from exc
    require(before.parts == {k: v for k, v in after.parts.items() if k}, '基准器件型号、标签、属性、坐标或实例编号变化')
    require((set(before.parts), _networks(before.objects)) == plan.base, '基准器件或网络与清单不符')
    require(files[_POWER] == base[_POWER] and files['GRAPHS.DAT'] == base['GRAPHS.DAT'], '电源或图表数据不符')
    instrument = after.instrument
    model = instrument['model']
    require(before.devices[model] == after.devices[model], f'{model} 仪表定义变化')
    expected_parts, expected_nets = extend_expected_networks(*plan.base, plan)
    nets = _networks(after.objects)
    require(nets == expected_nets, f'ROOT.DSN 接线不符，缺少 {len(expected_nets-nets)} 网，多出 {len(nets-expected_nets)} 网')
    instrument['networks'] = {pin: sorted('.'.join(ep) for ep in net) for pin in instrument['pinOrder']
                              for net in nets if (inst.ref, pin) in net}
    old_lines = {o.points: o.offset for o in before.objects if o.points}
    new_lines = {o.points: o.offset for o in after.objects if o.points}
    members = {k: dict(baseBytes=len(base[k]), projectBytes=len(v), changed=base[k] != v,
                       baseSha256=sha(base[k]), projectSha256=sha(v)) for k, v in files.items()}
    return dict(base=before.info, project=after.info, members=members, instrument=instrument,
                release='817', fileVersion='847', embeddedInstruments=sorted(k for k in before.devices if k.startswith('$I')),
                instanceFlagsChanged={k: dict(base=v, project=after.flags[k]) for k, v in before.flags.items()
                                      if after.flags[k] != v},
                symbolsAdded=sorted(after.symbols.keys() - before.symbols.keys()),
                devicesChanged=sorted(k for k in before.devices.keys() | after.devices.keys()
                                      if before.devices.get(k) != after.devices.get(k)),
                wiresAdded=sorted(new_lines[k] for k in new_lines.keys() - old_lines.keys()),
                wiresRemoved=sorted(old_lines[k] for k in old_lines.keys() - new_lines.keys()),
                expectedParts=len(expected_parts), actualParts=len(after.parts), expectedNets=len(expected_nets),
                actualNets=len(nets), matched=True)


def _instrument_properties(inst, metadata, *, defaults_only):
    model, dll, _ = DEVICES[inst.kind]
    marker = b'{*COMPONENT}\n'
    require(metadata.count(marker) == 1, f'{model} 缺少或重复 COMPONENT 属性区')
    props = metadata.partition(marker)[2].rstrip(b'\0').decode('latin1')
    defaults = ProteusProjectInspector._parse_props_dict(props, strict=True)
    require(defaults.pop('PACKAGE', 'NULL') == 'NULL', f'{model} 仪表封装异常')
    require(defaults.get('MODDLL', '').upper() == dll, f'{model} MODDLL 不符')
    if isinstance(inst, AnalogTap):
        require(not defaults_only and inst.kind == 'oscilloscope' and
                set(inst.config) == {'PRQGROUP', 'PRQCOUNT', 'PRQSTOP', 'PRQSTEP', 'PRQSOURCE'} and
                all(type(v) is int for v in inst.config.values()) and 0 <= inst.config['PRQGROUP'] < 16 and
                1 <= inst.config['PRQCOUNT'] <= 4 and 0 <= inst.config['PRQSOURCE'] <= inst.config['PRQCOUNT'] and
                0 < inst.config['PRQSTEP'] <= inst.config['PRQSTOP'] <= 3600 * 10**12, '模拟记录器配置无效')
        props = dict(PRIMITIVE='ANALOG', MODDLL=inst.dll, **inst.config)
        return ''.join(f'{{{key}={value}}}\n' for key, value in props.items()).encode('ascii')
    if isinstance(inst, RunFixture):
        group = inst.config.get('PRQGROUP')
        require(not defaults_only and set(inst.config) == {'PRQGROUP', 'PRQTICK'} and
                all(type(v) is int for v in inst.config.values()) and 1 <= inst.config['PRQTICK'] <= 100 and
                ((inst.kind == 'virtualTerminal' and 100 <= group < 132) or
                 (inst.kind == 'oscilloscope' and (0 <= group < 64 or 200 <= group < 216))), '闭环输入配置无效')
        props = dict(PRIMITIVE='ANALOG' if group >= 200 else 'DIGITAL', MODDLL=inst.dll, **inst.config)
        return ''.join(f'{{{key}={value}}}\n' for key, value in props.items()).encode('ascii')
    if isinstance(inst, JointStimulus):
        require(not defaults_only and inst.kind == 'virtualTerminal' and set(inst.config) == {'PRQGROUP'}
                and type(inst.config['PRQGROUP']) is int and 0 <= inst.config['PRQGROUP'] <= 2, '关节输入配置无效')
    if isinstance(inst, DigitalTap):
        require(not defaults_only and inst.kind == 'oscilloscope' and set(inst.config) == {'PRQGROUP', 'PRQSTOP'}
                and all(type(v) is int for v in inst.config.values()) and 0 <= inst.config['PRQGROUP'] < 64
                and 0 < inst.config['PRQSTOP'] <= 3600 * 10**12, '数字记录器配置无效')
    if isinstance(inst, (DigitalTap, JointStimulus)):
        props = dict(PRIMITIVE='DIGITAL', MODDLL=inst.dll, **inst.config)
        return ''.join(f'{{{key}={value}}}\n' for key, value in props.items()).encode('ascii')
    if inst.kind == 'i2cDebugger':
        require(defaults.get('AUTOLOAD') == '0' and not any(defaults.get(k) for k in ('ADDRESS1', 'ADDRESS2')),
                'I2C DEBUGGER 仅支持被动监听')

    # Direct callers may specify just one setting. Validate it with the same rules as a full plan.
    required = {}
    if inst.kind == 'virtualTerminal':
        required = {key: int(defaults.get(key, '')) for key in ('BAUDRATE', 'DATABITS', 'STOPBITS')}
        required['PARITY'] = defaults.get('PARITY')
    elif inst.kind == 'oscilloscope':
        required['HORIZVAL'] = defaults.get('HORIZVAL')
    require(isinstance(inst.config, dict), f'{inst.ref}.config 需要属性字典')
    if inst.config or inst.kind in ('dcVoltmeter', 'dcAmmeter', 'logicAnalyser'):
        _settings(inst.kind, required | inst.config)
    for key, value in inst.config.items():
        require(key in defaults and key not in ('MODDLL', 'PRIMITIVE'), f'{inst.ref}.{key} 不是可配置属性')
        actual = defaults[key]
        if inst.kind in ('oscilloscope', 'logicAnalyser') and type(value) is not bool:
            number = decimal_value(value)
            if decimal_value(actual) == number:
                continue  # Preserve the native spelling (e.g. 1.e-003) for unchanged settings.
            text = str(number)
        else:
            text = value if key == 'LOAD' else str(value).upper()
        if actual != text:
            require(not defaults_only, f'{inst.ref}.{key} 仅支持内嵌默认值 {actual!r}')
            defaults[key] = text
    return ''.join(f'{{{key}={value}}}\n' for key, value in defaults.items()).encode('latin1')


_METER_DEFINITIONS = {
    '$IDC VOLTMETER': '3d7a91504296bd9de8d3ff4343fde3f02c7d01127099083529d88f817333e01a',
    '$IDC AMMETER': 'bcbb8bd9c2fecee4ea8472bf4fea4b3752308ff274275ee0513b3b2b120ead17',
    '$ILOGIC ANALYSER': 'a28bc6e093d5e14c1f89f6b8739b74e3f75709ca2be52c0d75885882eb847bab',
}


def _device_records(model, device):
    if model in _METER_DEFINITIONS:
        require(sha(device) == _METER_DEFINITIONS[model], f'{model} 8.17 仪表定义摘要不符')
        if model.startswith('$IDC '):
            # READOUT has seven animation frames between the two PINSHORT rows and the attributes.
            # Parse a static view only. The embedded definition in the project stays byte-identical.
            props, = struct.unpack_from('<I', device, 4)
            end = 16 + struct.unpack_from('<I', device, 16)[0] + 2 * (16 + len(b'$PINSHORT\0+\0\0'))
            view = bytearray(device[:end] + device[props:])
            struct.pack_into('<IIHH', view, 0, len(view), end, 2, 0)
            device = bytes(view)
    return static_device_records(device)


def _instrument(inst, device, uid, center, pointers, *, defaults_only=False):
    """Encode a fresh COMPONENT in embedded DEVICE pin order, retaining untouched defaults."""
    model, _, pins = DEVICES[inst.kind]
    _, slots, metadata = _device_records(model, device)
    names = [name for _, name, _ in slots]
    require(len(names) == len(pins) and set(names) == pins.keys() == pointers.keys(), f'{model} 引脚集合不符')
    require(inst.sdf_ref in (None, f'{model}#{uid:04X}'), f'{inst.ref}.sdfRef 不符')
    props = _instrument_properties(inst, metadata, defaults_only=defaults_only)

    x, y = center
    active = b'{ACTIVE=' in metadata
    left = _nm(x + struct.unpack_from('<i', slots[0][0], 4)[0]/GRID_UNIT - .08)
    top = struct.unpack_from('<i', slots[0][0], 8)[0]/GRID_UNIT + 1.08
    body = bytes([8 if active else 0])
    body += _pack_label('', left, _nm(y + top), 'COMPONENT ID', font_h=0x5D048, color=0, flags_extra=0)
    body += _pack_label('', left, _nm(y - top), 'COMPONENT VALUE', color=0, flags_extra=4)
    body += _pack_label(model, left, _nm(y - top - 1), 'SUBCKT NAME', color=0, flags_extra=4,
                        style_flags=0, vis_byte=0)
    inline = props.decode('latin1') if len(props) <= 50 else ''
    body += _pack_label(inline, left, _nm(y - top - 1), 'PROPERTIES', color=0, flags_extra=4)
    body += struct.pack('<I', len(props)) + (b'' if inline else props)
    body += struct.pack('<HB', len(names), len(model)) + model.encode('ascii')
    body += struct.pack('<iiHHIIBI', _nm(x), _nm(y), 0, 0, uid, 0, 16, 0)
    return _Object(0, body, tuple(pointers[name] for name in names), tuple((inst.ref, name) for name in names))


def _wire(key, points):
    body = b'\0' + WIRE_STYLE_HEADER + struct.pack('<H', len(points))
    return _Object(key, body + b''.join(struct.pack('<ii', *p) for p in points), (), points=points)


def _point(x, y):
    return _nm(x), _nm(y)


def _route(objects, inst, device, uid, *, defaults_only=False):
    """New wire IDs are negative until serialization. Existing IDs are original file offsets."""
    mcu = next(o for o in objects if o.pins and o.pins[0][0] == 'U1')
    slot = dict(zip(mcu.pins, mcu.pointers))
    if inst.kind == 'virtualTerminal':
        require(slot['U1', 'PA2'] == 0, 'U1.PA2 已连接')
        mcu.pointers = tuple(-1 if pin == ('U1', 'PA2') else p for pin, p in zip(mcu.pins, mcu.pointers))
        objects.append(_instrument(inst, device, uid, (5, 16), dict(RXD=-1, RTS=-2, TXD=0, CTS=-2),
                                   defaults_only=defaults_only))
        objects.append(_wire(-1, [_point(14, 21), _point(-6, 21), _point(-6, 19), _point(-4, 19)]))
        objects.append(_wire(-2, [_point(-4, 15), _point(-5, 15), _point(-5, 13), _point(-4, 13)]))
        return

    # Split one measured horizontal segment per input. The fourth junction slot stays unused.
    if inst.kind == 'oscilloscope':
        center, pointers = (-6, 15), dict(A=-3, B=0, C=0, D=0)
        taps = [('PA6', (-15, 10), (-13, 18))]
    else:
        require(inst.kind == 'i2cDebugger', f'未知仪表 {inst.kind}')
        center, pointers = (-26, -7), dict(SDA=-3, SCL=-6, TRIG=0)
        taps = [('PB7', (-36, 1), (-33, -5)), ('PB6', (-38, 2), (-33, -7))]
    objects.append(_instrument(inst, device, uid, center, pointers, defaults_only=defaults_only))
    for i, (pin, (x, y), (tx, ty)) in enumerate(taps):
        old = slot['U1', pin]
        wire = next(o for o in objects if o.offset == old)
        objects.remove(wire)
        pos = _point(x, y)
        path = wire.points
        cuts = [j for j, (a, b) in enumerate(zip(path, path[1:]), 1)
                if a[1] == b[1] == pos[1] and min(a[0], b[0]) < pos[0] < max(a[0], b[0])]
        require(len(cuts) == 1, f'U1.{pin} 分支点未落在原导线上')
        cut, = cuts
        ids = tuple(-3*i-j for j in (1, 2, 3))
        ends = [o for o in objects if old in o.pointers]
        require(len(ends) == 2, f'U1.{pin} 原导线端点异常')
        for obj, key in zip(ends, ids):
            obj.pointers = tuple(key if p == old else p for p in obj.pointers)
        objects.append(_Object(0, struct.pack('<Bii', 1, *pos), (*ids, 0)))
        objects.append(_wire(ids[0], (*path[:cut], pos)))
        objects.append(_wire(ids[1], (*reversed(path[cut:]), pos)))
        objects.append(_wire(ids[2], (_point(tx, ty), _point(x, ty), pos)))


def _direct(base, plan):
    """Serialize the single root sheet twice, preserving all opaque blocks and package data."""
    inst, = plan.instruments
    sheet = _sheet(base)
    info, objects = sheet.info, sheet.objects
    uid = len(sheet.parts) + 1
    _route(objects, inst, sheet.devices[DEVICES[inst.kind][0]][1], uid, defaults_only=True)
    first = info['objectsOffset']
    offsets = {0: 0}
    end = first
    for obj in objects:
        if obj.points:
            offsets[obj.offset] = end
        end += len(obj.body) + 4*len(obj.pointers)
    body = bytearray()
    for obj in objects:
        body += obj.body
        for pointer in obj.pointers:
            body += struct.pack('<I', offsets[pointer])
    dsn = base['ROOT.DSN']
    root, master, directory = info['rootOffset'], info['masterOffset'], info['directoryOffset']
    shift = end + 1 - master
    # Offsets 15 and 37 are the CCT000 and __DEFAULT__ entries of this checked directory.
    new_dsn = (dsn[:root-4] + struct.pack('<I', directory + shift) + dsn[root:first] + body + b'\xff'
               + dsn[master:directory+37] + struct.pack('<I', master + shift) + dsn[directory+41:])
    cdb = base['ROOT.CDB']
    _, count_at, packages_at, _ = _instances(cdb)
    row = struct.pack('<4IBIIIi', uid, 1, 0, uid, 0, 0, 0, 0, -1)
    new_cdb = cdb[:count_at] + struct.pack('<I', uid) + cdb[count_at+4:packages_at] + row + cdb[packages_at:]
    return {**base, 'ROOT.DSN': new_dsn, 'ROOT.CDB': new_cdb}


def analyze_instrument_data(base, project, plan, *, sdf=None):
    """Compare F401 binary records. A recorded template SDF never certifies new native output."""
    base, project, plan = map(Path, (base, project, plan))
    description, plan_sha = _plan(plan)
    source_sha, original = _baseline(base)
    project_sha, files = _archive(project)
    receipt = None
    report = dict(status='pass', stage='readback', project=str(project), sourceSha256=source_sha,
                  sourceMatch='exact' if source_sha == _BASE_SHA else 'sameMembersExceptModified',
                  referenceSha256=_BASE_SHA,
                  projectSha256=project_sha, planSha256=plan_sha, sdfStatus='untested')
    if files['PROJECT.XML'] == original['PROJECT.XML']:
        expected = _direct(original, description)
        for name, raw in files.items():
            require(raw == expected[name], f'{name} 与直接生成的仪表结构不符')
        report['mode'] = 'direct'
    else:
        root, receipt = _evidence(description.instruments[0].kind, plan_sha)
        require(project_sha == receipt['projectSha256'], f'仪表模板工程 SHA-256 不符 {project}')
        report.update(mode='template', evidence=str(root / 'instrument.report.json'),
                      evidenceSha256=_REPORTS[description.instruments[0].kind][1])
        if sdf is None:
            sdf = (root / _NAME).with_suffix('.SDF')
    diff = _difference(original, files, description)
    comparison = {k: diff[k] for k in ('matched', 'expectedParts', 'actualParts', 'expectedNets', 'actualNets')}
    if sdf is not None:
        sdf = Path(sdf)
        before = digest(sdf)
        source = 'recorded' if receipt else 'supplied'
        sidecar = sdf.with_name('instrument.report.json')
        if not receipt and os.path.lexists(sidecar):
            # A file name and identical logical nets are not a binding to the opened project.
            receipt, signature = _reopen_evidence(sidecar, project_sha, plan_sha)
            source = 'reopen'
            report.update(evidence=str(sidecar), evidenceSha256=signature)
        if receipt:
            require(before == receipt.get('sdfSha256'), f'SDF SHA-256 不符 {sdf}')
        comparison = verify_instrument_sdf(sdf, description, design=_NAME if source == 'recorded' else project.name)
        require(comparison['matched'] and comparison['instruments'].get(diff['instrument']['ref']) ==
                diff['instrument']['sdfRef'] and (not receipt or comparison == receipt.get('comparison')),
                '仪表 SDF 复判不符')
        require(digest(sdf) == before, '分析期间 SDF 摘要变化')
        report.update(sdfSha256=before, sdf=str(sdf), sdfSource=source, sdfBound=bool(receipt))
        if receipt:
            require(digest(Path(report['evidence'])) == report['evidenceSha256'], '分析期间 SDF 报告摘要变化')
            report['sdfStatus'] = 'pass'
    require(digest(base) == source_sha and digest(project) == project_sha and digest(plan) == plan_sha,
            '分析期间工程或清单摘要变化')
    return dict(report, comparison=comparison, structure=diff, originalsUnchanged=True)


def generate_instrument(base, plan, out, *, firmware=None, mode='template'):
    """Publish a fresh project and checked companion HEX. No desktop application is launched."""
    base, plan, out = map(Path, (base, plan, out))
    require(mode in ('template', 'direct'), f'未知生成方式 {mode}')
    require(not os.path.lexists(out), f'请指定全新输出目录 {out}')
    fw = Path(firmware) if firmware is not None else base.with_name(_PROGRAM)
    require(fw.name == _PROGRAM, f'固件须命名为 {_PROGRAM}')
    raw = fw.read_bytes()
    profile = profile_for(dict(mcu=dict(device='STM32F401CC', profile='stm32f401ccu6')))
    load_arm_image(raw, '.hex', profile)
    source_sha, original = _baseline(base)
    description, plan_sha = _plan(plan)
    if mode == 'template':
        root, receipt = _evidence(description.instruments[0].kind, plan_sha)
        template = (root / _NAME).read_bytes()
        require(sha(template) == receipt['projectSha256'], '仪表模板工程 SHA-256 不符')
    else:
        files = _direct(original, description)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'stage'
        stage.mkdir()
        project = stage / _NAME
        if mode == 'template':
            project.write_bytes(template)
        else:
            # Retain input timestamps and compression for reproducible project digests.
            with ZipFile(base) as source, ZipFile(project, 'w') as archive:
                for name, data in files.items():
                    archive.writestr(source.getinfo(name), data)
        (stage / _PROGRAM).write_bytes(raw)
        result = analyze_instrument_data(base, project, plan)
        require(result['mode'] == mode and result['sourceSha256'] == source_sha and
                result['planSha256'] == plan_sha and sha(raw) == digest(fw) == digest(stage / _PROGRAM),
                '发布前工程、固件或清单摘要变化')
        require(not os.path.lexists(out), f'输出目录已存在 {out}')
        stage.rename(out)
    return dict(result, stage='publish', project=str(out / _NAME), firmware=str(out / _PROGRAM),
                firmwareSha256=sha(raw), openStatus='untested', executionStatus='untested')
