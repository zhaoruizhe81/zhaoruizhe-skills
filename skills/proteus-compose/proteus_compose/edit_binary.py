"""在已严格回读的 8.17 根图上按记录边界编辑。保留原始属性行、标签样式和未触及字节。"""

import re
import struct

from .evidence_io import EvidenceMissing
from .validation import require
from .profiles import V1_DEVICE, V1_SYSTEM
from . import injection_binary as binary


def _text(text):
    raw = text.encode('ascii')
    require(len(raw) <= 255, '标签长度超过 255 字节')
    return bytes([len(raw)]) + raw


def _properties(raw, changes):
    if not changes:
        return raw
    require(raw.isascii() and b'\0' not in raw, '目标属性块包含未知编码')
    lines = raw.decode('ascii').splitlines(keepends=True)
    for i, line in enumerate(lines):
        key, sep, tail = line.partition('=')
        name = key.strip().removeprefix('{').strip().upper()
        if sep and name in changes:
            lines[i] = key + '=' + changes[name] + '}' + tail.rpartition('}')[2]
    return ''.join(lines).encode('ascii')


def _body(body, changes, *, ref=None, uid=None, delta=(0, 0)):
    require(body[:2] in (b'\x00\xff', b'\x08\xff'), '只支持普通器件标签')
    pos = 1
    labels, styles = [], []
    for _ in range(4):
        text, end = binary.ProteusProjectInspector._consume_label(body, pos, strict=True)
        require(text.isascii(), '目标标签包含未知编码')
        style = bytearray(body[pos + 2 + len(text):end])
        x, y = struct.unpack_from('<ii', style)
        struct.pack_into('<ii', style, 0, x + delta[0], y + delta[1])
        labels.append(text)
        styles.append(style)
        pos = end
    size, = struct.unpack_from('<I', body, pos)
    pos += 4
    props = labels[3].encode('ascii') or body[pos:pos + size]
    pos += 0 if labels[3] else size
    props = _properties(props, changes)
    labels[0] = ref or labels[0]
    labels[1] = changes.get('VALUE', labels[1])
    labels[3] = props.decode('ascii') if len(props) <= 50 else ''
    tail = bytearray(body[pos:])
    origin = 3 + tail[2]
    require(origin + 25 == len(tail), '器件定位记录长度不符')
    x, y = struct.unpack_from('<ii', tail, origin)
    struct.pack_into('<ii', tail, origin, x + delta[0], y + delta[1])
    if uid is not None:
        struct.pack_into('<I', tail, origin + 12, uid)
    head = b''.join(b'\xff' + _text(label) + style for label, style in zip(labels, styles))
    return body[:1] + head + struct.pack('<I', len(props)) + (b'' if labels[3] else props) + tail


def _record(data, changes, *, ref=None):
    pos = 20
    fields = []
    for _ in range(4):
        length = data[pos]
        fields.append(data[pos + 1:pos + 1 + length].decode('ascii'))
        pos += length + 1
    fields[0] = ref or fields[0]
    fields[1] = changes.get('VALUE', fields[1])
    props = _properties(data[pos + 4:-1], changes) + b'\0'
    return data[:20] + b''.join(map(_text, fields)) + struct.pack('<I', 4 + len(props)) + props


class Root:
    def __init__(self, files):
        self.files = files
        self.dsn, cdb = files['ROOT.DSN'], files['ROOT.CDB']
        self.scanner, self.sheet, instances, records = binary._read(self.dsn, cdb)
        self.objects = binary._objects(self.dsn, self.scanner, self.sheet)
        # CDB 实例通过 packageId 关联封装记录，不能把 UID 当作行号。
        positions = [r['offset'] for r in records] + [len(cdb) - 4]
        bounds = [i['offset'] for i in instances] + [positions[0] - 18]
        self.header = cdb[:bounds[0] - 4]
        self.table = cdb[bounds[-1]:positions[0] - 4]
        self.instances = {i['uid']: cdb[a:b] for i, a, b in zip(instances, bounds, bounds[1:])}
        self.records = {r['id']: cdb[a:b] for r, a, b in zip(records, positions, positions[1:])}

    def package(self, uid):
        return struct.unpack_from('<I', self.instances[uid], len(self.instances[uid]) - 8)[0]

    def object(self, row):
        return next(obj for obj in self.objects if obj.offset == row['dsnOffset'])

    def change(self, row, changes):
        obj = self.object(row)
        obj.body = _body(obj.body, changes)
        key = self.package(row['uid'])
        if key:
            self.records[key] = _record(self.records[key], changes)
        elif 'VALUE' in changes:
            raise ValueError(f"{row['ref']} 缺少 CDB 主值记录")

    def clone(self, row, ref, delta, changes):
        from dataclasses import replace
        uid = max(self.instances) + 1
        require(uid <= 0xffffffff, '器件 UID 溢出')
        obj = self.object(row)
        key = min(0, *(item.offset for item in self.objects)) - 1
        body = _body(obj.body, changes, ref=ref, uid=uid, delta=delta)
        self.objects.append(replace(obj, offset=key, body=body, pointers=(0,) * len(obj.pointers),
                                    pins=tuple((ref, name) for _, name in obj.pins)))
        raw = self.instances[row['uid']]
        package = self.package(row['uid'])
        if package:
            new_id = len(self.records) + 1
            self.records[new_id] = _record(self.records[package], changes, ref=ref)
            raw = raw[:-8] + struct.pack('<I', new_id) + raw[-4:]
        self.instances[uid] = struct.pack('<4I', uid, 1, 0, uid) + _text(ref) + raw[17 + raw[16]:]
        return key, uid

    def remove(self, row):
        package = self.package(row['uid'])
        if package:
            del self.records[package]
        del self.instances[row['uid']]
        self.objects.remove(self.object(row))

    def save(self):
        dsn = binary._write_dsn(self.dsn, self.scanner.root_offset, self.sheet.object_offsets, self.objects)
        index = {old: new for new, old in enumerate(self.records, 1)}
        index[0] = 0
        cdb = bytearray(self.header + struct.pack('<I', len(self.instances)))
        for uid, data in self.instances.items():
            cdb += data[:-8] + struct.pack('<I', index[self.package(uid)]) + data[-4:]
        cdb += self.table + struct.pack('<I', len(self.records))
        for key, data in self.records.items():
            cdb += struct.pack('<I', index[key]) + data[4:]
        return {**self.files, 'ROOT.DSN': dsn, 'ROOT.CDB': bytes(cdb) + bytes(4)}


def changes(row, field, old, new):
    ref, model, props = row['ref'], row['device'], row['properties']
    require(field in props and props[field] == old, f'{ref}.{field} 期望 {old!r}，实际 {props.get(field)!r}')
    require(isinstance(new, str) and 0 < len(new) <= 120 and new.isascii() and new != old,
            f'{ref}.{field} 需要不同的 ASCII 新值')
    if field == 'PROGRAM':
        require(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_. -]*\.(?:hex|elf|axf)', new, re.I),
                f'{ref}.PROGRAM 只接受同目录的 HEX、ELF 或 AXF 文件名')
        return {field: new}
    rules = {('RES', 'VALUE'): ('RES40', r'[RkKM]?'), ('CAP', 'VALUE'): ('CAP10', r'[pnum]?F'),
             ('CRYSTAL', 'VALUE'): ('XTAL18', r'[kKM]?Hz'), ('CRYSTAL', 'FREQ'): ('XTAL18', r'[kKM]?Hz'),
             ('CLOCK', 'CLOCK'): ('NULL', r'[kKM]?Hz'), (V1_DEVICE, 'CLOCK'): (V1_SYSTEM['package'], '')}
    if (model, field) not in rules:
        raise EvidenceMissing(f'尚未验证 {ref} {model}.{field} 的写入')
    package, suffix = rules[model, field]
    require(props.get('PACKAGE') == package, f'{ref} {model} 需要封装 {package}')
    valid = re.fullmatch(r'[0-9]+(?:\.[0-9]+)?' + suffix, new)
    if model == 'RES':
        valid = valid or re.fullmatch(r'[0-9]+[RkKM][0-9]+', new)
    require(len(new) <= 24 and valid
            and re.search('[1-9]', new), f'{ref}.{field} 数值或单位错误 {new!r}')
    if model == V1_DEVICE:
        limit = V1_SYSTEM['maxClockHz']
        require(new.isdigit() and int(new) <= limit, f'{ref}.CLOCK 需要整数 Hz，最高 {limit / 1e6:g} MHz')
    if model == 'CRYSTAL':
        require(props.get('VALUE') == props.get('FREQ'), f'{ref} VALUE 与 FREQ 冲突')
        return dict(VALUE=new, FREQ=new)
    return {field: new}
