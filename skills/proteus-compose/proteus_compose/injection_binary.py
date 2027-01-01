"""在已支持的 8.17 单张根图内增加仪表实例，保留原有定义、图元正文与封装表。"""

from collections.abc import Callable
import struct

from .validation import require
from .inspection import _engine
from .instrument_data import _Object, IncompleteInspection, ProteusProjectInspector
from .instruments import DEVICES, Instrument


def _read(dsn, cdb):
    engine = _engine()
    require(dsn.startswith(b'ISIS SCHEMATIC FILE'), 'ROOT.DSN 文件头异常')
    scanner = engine.EmbeddedScanner(dsn)
    sheet = engine.EmbeddedSheet()
    reader = ProteusProjectInspector(scanner)
    reader._parse_sheet(dsn, True, embedded=sheet)
    instances, records = reader.read_cdb(cdb)
    reader.check_cdb_records(instances, records, sheet.components, embedded=scanner)
    reader._check_wire_links(sheet.components, sheet.wires, sheet.junctions, exact=True)
    return scanner, sheet, instances, records


def _objects(dsn, scanner, sheet):
    """按严格回读的图元边界切片，路由器只需处理实际槽位和以 nm 表示的点。"""
    components = {c.file_offset: c for c in sheet.components}
    wires = {w.file_offset for w in sheet.wires}
    packaged = _engine().DEFAULT_PACKAGES
    objects = []
    for pos, end in zip(sheet.object_offsets, sheet.object_offsets[1:]):
        if dsn[pos] == 0x20:  # 仅保留严格回读已识别的无引脚文字。
            objects.append(_Object(pos, dsn[pos:end], ()))
            continue
        if pos in wires:
            # 保留两种原生样式及原始整数坐标，避免网格换算损失精度。
            points = tuple(struct.unpack_from('<ii', dsn, i) for i in range(pos + 34, end, 8))
            objects.append(_Object(pos, dsn[pos:end], (), points=points))
            continue
        pins, suffix = (), b''
        if dsn[pos] == 1:
            slots = 4
        else:
            comp = components[pos]
            ref = f'{comp.ref}:{comp.part}' if comp.multi_unit else comp.ref
            package = comp.properties.get('PACKAGE') if comp.device in packaged else None
            # CDB 可以只列可见脚，已有仪表甚至为空表。DSN 指针始终对应完整的 DEVICE 槽位。
            fp = scanner.scan_device(comp.device, package=package)
            pins = tuple((ref, pin.name) for pin in fp.pins)
            slots = len(pins)
            if comp.kind == 'generator':
                suffix = dsn[end - 9:end]
        ptr = end - len(suffix) - slots * 4
        pointers = struct.unpack_from(f'<{slots}I', dsn, ptr)
        objects.append(_Object(pos, dsn[pos:ptr], pointers, pins, suffix=suffix))
    return objects


def _write_dsn(dsn, root, offsets, objects):
    """以路由器给出的顺序写回图元，先定位全部 WIRE，再回填向前或向后的绝对引用。"""
    first, stop = offsets[0], offsets[-1]  # stop 指向根图的 0xff。
    cursor = first
    addresses = {0: 0}
    for obj in objects:
        if obj.points:
            require(obj.offset not in addresses, f'WIRE 偏移重复或为零 @ {obj.offset}')
            addresses[obj.offset] = cursor
        cursor += len(obj.body) + 4 * len(obj.pointers) + len(obj.suffix)

    data = bytearray(dsn[:first])
    for obj in objects:
        data += obj.body
        for pointer in obj.pointers:
            require(pointer in addresses, f'WIRE 引用缺失 {pointer} @ {obj.offset}')
            data += struct.pack('<I', addresses[pointer])
        data += obj.suffix
    data += dsn[stop:]

    # 两张图的目录项名称是变长字段。根图起点未动，空主图和整个目录平移相同距离。
    directory, = struct.unpack_from('<I', dsn, root - 4)
    entry = directory + 2
    entry += 11 + dsn[entry + 4]
    master_ptr = entry + 7 + dsn[entry + 4]
    shift = cursor - stop
    struct.pack_into('<I', data, root - 4, directory + shift)
    struct.pack_into('<I', data, master_ptr + shift, cursor + 1)
    return bytes(data)


def _write_cdb(cdb, instances, records, uids):
    # 读入时已经验证封装表头、各行和末尾的零。封装表为空时表头紧邻末尾。
    first_package = records[0]['offset'] if records else len(cdb) - 4
    end = first_package - struct.calcsize('<IIHII')
    count = (instances[0]['offset'] if instances else end) - 4
    rows = b''.join(struct.pack('<4IBIIIi', uid, 1, 0, uid, 0, 0, 0, 0, -1) for uid in uids)
    return (cdb[:count] + struct.pack('<I', len(instances) + len(uids)) + cdb[count + 4:end]
            + rows + cdb[end:])


def inject(files: dict[str, bytes], instruments: list[Instrument],
           router: Callable[[list[_Object], Instrument, bytes, int], None]) -> dict[str, bytes]:
    """依次调用 router(objects, inst, device, uid)，返回新成员字典，不读写 ZIP。

    原 WIRE 使用原始 DSN 偏移作键。新 WIRE 可用唯一负数，全部仪表就位后统一重定位。
    路由器负责图元顺序，调用方负责容器、版本、供电绑定与目标网络的核对。
    """
    require(instruments, '至少需要一台新仪表')
    require({'ROOT.DSN', 'ROOT.CDB'} <= files.keys(), '缺少 ROOT.DSN 或 ROOT.CDB')
    dsn, cdb = files['ROOT.DSN'], files['ROOT.CDB']
    try:
        scanner, sheet, instances, records = _read(dsn, cdb)
        objects = _objects(dsn, scanner, sheet)
        original = {o.offset: (o.body, o.suffix) for o in objects if o.pins}
        refs = {c.ref.upper() for c in sheet.components}
        start = max((row['uid'] for row in instances), default=0) + 1
        uids = range(start, start + len(instruments))
        require(uids[-1] <= 0xffffffff, 'ROOT.CDB 仪表实例 ID 溢出')
        definitions = {}
        for inst, uid in zip(instruments, uids):
            require(inst.ref.upper() not in refs, f'仪表位号重复 {inst.ref}')
            refs.add(inst.ref.upper())
            require(inst.kind in DEVICES, f'未知仪表 {inst.kind}')
            model = DEVICES[inst.kind][0]
            require(inst.sdf_ref in (None, f'{model}#{uid:04X}'), f'{inst.ref}.sdfRef 不符')
            if model not in definitions:
                scanner.scan_device(model)  # 同时核对嵌入符号，禁止回退到别的版本或工程。
                off = scanner._offsets[model]
                size, = struct.unpack_from('<I', dsn, off)
                definitions[model] = dsn[off:off + size]

        for inst, uid in zip(instruments, uids):
            router(objects, inst, definitions[DEVICES[inst.kind][0]], uid)
        require(original == {o.offset: (o.body, o.suffix) for o in objects if o.offset in original},
                '路由过程中原有器件、端子或发生器记录变化')

        new_dsn = _write_dsn(dsn, scanner.root_offset, sheet.object_offsets, objects)
        new_cdb = _write_cdb(cdb, instances, records, uids)
        _, result, _, _ = _read(new_dsn, new_cdb)
        actual = [(c.device, c.uid) for c in result.components if c.kind == 'instrument' and c.uid in uids]
        require(actual == [(DEVICES[i.kind][0], uid) for i, uid in zip(instruments, uids)], '仪表实例或顺序不符')
        return {**files, 'ROOT.DSN': new_dsn, 'ROOT.CDB': new_cdb}
    except (IncompleteInspection, struct.error, IndexError, KeyError) as exc:
        raise ValueError(f'ROOT.DSN / ROOT.CDB 记录不完整 {exc}') from exc
