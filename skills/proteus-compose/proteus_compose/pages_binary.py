"""只读多页二进制记录。每个图页有自己的读取上限，未知记录不跨页猜测。"""
from collections import deque
from hashlib import sha256
import re
from struct import calcsize, unpack_from


class Cursor:
    def __init__(self, data, start=0, end=None):
        self.data = data
        self.pos = start
        self.end = len(data) if end is None else end

    def take(self, count):
        start = self.pos
        if count < 0 or count > self.end - start:
            raise ValueError(f'记录越界 @ {start}，长度 {count}，上限 {self.end}')
        self.pos += count
        return self.data[start:self.pos]

    def fields(self, fmt):
        return unpack_from('<' + fmt, self.take(calcsize('<' + fmt)))

    def number(self):
        return self.fields('I')[0]

    def pointer(self, slots):
        offset = self.pos
        value = self.number()
        if slots is not None:
            slots[offset] = value
        return value

    def text(self):
        return self.take(self.take(1)[0]).decode('latin1')

    def expect(self, expected):
        start = self.pos
        if self.take(len(expected)) != expected:
            raise ValueError(f'缺少 {expected!r} @ {start}')

    def label(self):
        self.expect(b'\xff')
        text = self.text()
        self.take(14)
        self.take(self.number() - 4)
        return text

    def properties(self):
        inline = self.label()
        length = self.number()
        if inline and len(inline) == length:
            return inline
        return self.take(length).decode('latin1')


def read_database(data, result):
    c = Cursor(data)
    revision = result['revision'] = c.number()
    if revision not in (2, 3, 4, 7):
        raise ValueError(f'CDB 版本 {revision} 未验证')
    for _ in range(c.number()):
        offset = c.pos
        ident, parent = c.fields('II')
        name = c.text()
        mode, uid, flags = c.fields('BII')
        result['modules'].append(dict(id=ident, parentPage=parent, name=name, mode=mode, uid=uid,
                                      flags=flags, cdbOffset=offset))
    if c.number() != 1:
        raise ValueError('未支持的 CDB 页表头')
    for _ in range(c.number()):
        offset = c.pos
        ident, definition, module = c.fields('III')
        title = c.text()
        order, flags = c.fields('II')
        result['pages'].append(dict(id=ident, definitionId=definition, moduleId=module, title=title,
                                    order=order, flags=flags, cdbOffset=offset))
    for _ in range(c.number()):
        offset = c.pos
        ident, page, flags, uid = c.fields('IIII')
        ref = c.text()
        pins = [(c.text(), c.text()) for _ in range(c.number())]
        extra = c.number()
        c.take(extra)
        package, unit = c.fields('Ii')
        result['parts'].append(dict(id=ident, pageId=page, uid=uid, ref=ref, flags=flags, pins=pins,
                                    packageId=package, unit=unit, extraBytes=extra, cdbOffset=offset))
    if revision < 7:
        return  # 老版只取页和实例，不按新版解释封装及属性。
    if c.fields('IIHI') != (1, 1, 0, 1):
        raise ValueError(f'未知封装表头 @ {c.pos-14}')
    for _ in range(c.number()):
        offset = c.pos
        ident, owner, a, b, flags = c.fields('IIIII')
        ref = c.text()
        value_offset = c.pos + 1
        value, device, package = c.text(), c.text(), c.text()
        properties = c.take(c.number() - 4)
        if not properties.endswith(b'\0'):
            raise ValueError(f'封装属性未结束 @ {offset}')
        result['packages'].append(dict(id=ident, owner=owner, flags=[a, b, flags], ref=ref, value=value,
                                       device=device, package=package, properties=properties[:-1].decode('latin1'),
                                       cdbOffset=offset, valueOffset=value_offset))
    c.expect(bytes(4))
    if c.pos != c.end:
        raise ValueError(f'CDB 尾部有未解析记录 @ {c.pos}')


def _table(c):
    names = {}
    while name := c.text():
        if name in names:
            raise ValueError(f'重名定义 {name}')
        c.take(4)
        size = c.number()
        names[name] = (c.pos - 4, size)
        c.take(size - 4)
    return names


def read_directory(data, *, slots=None):
    if not data.startswith(b'ISIS SCHEMATIC FILE\x1a'):
        raise ValueError('缺少 ISIS 原理图头')
    # 标题/二进制参数内也可能有 FE FF。需连续验证两表、绝对指针和图纸头。
    for marker in re.finditer(b'\xfe\xff', data[:65536]):
        c = Cursor(data, marker.end())
        try:
            _table(c)
            c.expect(b'\xfe\xff')
            devices = _table(c)
            directory = c.number()
            first = c.pos
            c.expect(b'ISIS CIRCUIT FILE\x1a')
            break
        except ValueError:
            continue
    else:
        raise ValueError('未找到连续的符号表、器件表和第一页')
    if not first < directory < len(data):
        raise ValueError(f'图纸目录越界 @ {directory}')
    if slots is not None:
        slots[first - 4] = directory
    c = Cursor(data, directory)
    sheets = []
    for _ in range(c.fields('H')[0]):
        entry = c.pos
        ident, name = c.number(), c.text()
        flags, offset = c.fields('H')[0], c.pointer(slots)
        sheets.append(dict(id=ident, name=name, flags=flags, directoryOffset=entry, dsnOffset=offset,
                           modules=[], terminals=[], components=[], wires=[], wireLabels=[], junctions=[], annotations=0,
                           complete=False))
    starts = [d['dsnOffset'] for d in sheets]
    if not starts or starts[0] != first or starts != sorted(set(starts)) or starts[-1] >= directory:
        raise ValueError(f'图页目录偏移不符 @ {directory}')
    for sheet, end in zip(sheets, starts[1:] + [directory]):
        sheet.update(endOffset=end, sha256=sha256(data[sheet['dsnOffset']:end]).hexdigest())
    return sheets, devices


def device_pins(data, devices, device):
    start, size = devices[device]
    c = Cursor(data, start, start + size)
    length, props, count, frames, first = c.fields('IIHH4xI')
    if length != size or not 12 <= first <= props - 16 or props > size:
        raise ValueError(f'嵌入引脚区异常 @ {start}')
    c.pos, c.end = start + 16 + first, start + props
    pins = []
    for _ in range(count):
        header = c.take(16)
        fields = []
        for _ in range(3):
            end = data.index(b'\0', c.pos, c.end)
            fields.append(c.take(end - c.pos + 1)[:-1].decode('latin1'))
        pins.append(dict(name=fields[1], number=fields[2], type=header[0], flag=header[1]))
    power = []
    link = re.search(rb'(?m)^PINOUT=([^\n\r\x00]+)', data[start+props:start+size])
    if link:
        key = '[' + link[1].decode('latin1') + ']'
        if key not in devices:
            raise ValueError(f'缺少 {key}')
        offset, length = devices[key]
        power = [n.decode('latin1') for n in re.findall(rb'(?m)^PP +\(([^)]+)\) *=', data[offset:offset+length])]
    return pins, power


def _component(c, offset, legacy, slots):
    ref = c.label()
    value_offset = c.pos + 2
    value, sub, props = c.label(), c.label(), c.properties()
    count, device = c.fields('H')[0], c.text()
    x, y, angle, mirror, uid, flags, active = c.fields('iiHHIIB')
    extension = 0 if legacy else c.number()
    pointers = [c.pointer(slots) for _ in range(count)]
    return dict(ref=ref, value=value, circuit=sub, device=device, properties=props, uid=uid,
                flags=[flags, active, extension], wireOffsets=pointers, dsnOffset=offset, valueOffset=value_offset)


def _terminal(c, offset, slots):
    x, y, angle, mirror = c.fields('iiHH')
    symbol = c.text()
    c.take(6)
    name = c.label()
    return dict(name=name, symbol=symbol, position=[x, y], direction=symbol[4:],
                wireOffset=c.pointer(slots), dsnOffset=offset)


def _source(c, offset, tag):
    c.take(12)
    uid = c.fields('H')[0]
    ref, symbol, label = c.text(), c.text(), c.label()
    props = c.properties()
    c.take(2)
    wires = [c.number(), c.number()]
    if tag != 0x30:
        c.take(1)
        c.take(c.number() - 4)
    return dict(ref=ref, uid=uid, device=symbol, label=label, properties=props, wireOffsets=wires,
                kind='probe' if tag == 0x30 else 'generator', dsnOffset=offset)


def read_objects(data, sheet, *, legacy=False, slots=None):
    c = Cursor(data, sheet['dsnOffset'], sheet['endOffset'])
    c.expect(b'ISIS CIRCUIT FILE\x1a\x00')
    c.take(16)
    c.expect(b'OBJECT DATA\0')
    seen, pending = set(), deque()
    while c.pos < c.end:
        offset = sheet['cursor'] = c.pos
        tag = c.take(1)[0]
        # 8.17 在第二个端点后立即读对应的线，多个槽位按记录次序排列。
        if pending and offset != pending[0]:
            raise ValueError(f'导线记录顺序错误，第二个端点后应为 WIRE @ {pending[0]}')
        pointers = ()
        if tag == 255:
            if c.pos != c.end:
                raise ValueError('图页提前结束')
            del sheet['cursor']
            sheet['complete'] = True
            return
        if tag == 0 and data.startswith(b'\x1d\0\0\0', c.pos) and data[offset+25:offset+30] == b'WIRE\0':
            if not pending:
                raise ValueError('导线出现在第二个端点之前')
            pending.popleft()
            c.take(29)
            for _ in range(c.fields('H')[0]):
                sheet['wireLabels'].append(dict(wireOffset=offset, name=c.label()))
            count = c.fields('H')[0]
            if count < 2:
                raise ValueError('导线缺少端点')
            c.take(8 * count)
            sheet['wires'].append(offset)
        elif tag == 1:
            c.take(8)
            pointers = [w for w in c.fields('IIII') if w]
            sheet['junctions'].append(dict(dsnOffset=offset, wireOffsets=pointers))
        elif tag in (0, 8) and data.startswith(b'\xff', c.pos):
            sheet['components'].append(_component(c, offset, legacy, slots))
            pointers = sheet['components'][-1]['wireOffsets']
        elif tag == 2:
            c.take(12)
            c.properties()
            sheet['annotations'] += 1
        elif tag == 5:
            x1, y1, x2, y2, uid = c.fields('iiiiH')
            sheet['modules'].append(dict(uid=uid, name=c.label(), circuit=c.label(), properties=c.properties(),
                                         bounds=[x1, y1, x2, y2], ports=[], dsnOffset=offset))
        elif tag == 16:
            sheet['terminals'].append(_terminal(c, offset, slots))
            pointers = [sheet['terminals'][-1]['wireOffset']]
        elif tag == 32:
            c.take(12)
            c.take(c.number() - 4)
            sheet['annotations'] += 1
        elif tag == 0x21:
            c.take(20)
            c.take(c.number())
            sheet['annotations'] += 1
        elif tag == 0x23:
            c.take(20)
            sheet['annotations'] += 1
        elif tag in (0x30, 0x39, 0x3b, 0x3e, 0x42, 0xbb, 0xbc):
            sheet['components'].append(_source(c, offset, tag))
            pointers = sheet['components'][-1]['wireOffsets']
        else:
            raise ValueError(f'未知图元 0x{tag:02X}')
        for wire in pointers:
            if wire and wire in seen:
                pending.append(wire)
            seen.add(wire)
    raise ValueError('图页缺少结束标记')
