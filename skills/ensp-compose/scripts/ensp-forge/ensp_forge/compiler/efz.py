"""交换机和通用 Router 的稀疏 Flash。分配表占 4096 字节，数据块尺寸由头部指定。"""

from io import BytesIO
from struct import error as StructError, pack, pack_into, unpack_from
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as ZlibError


PAGE = 4096
FLASH = 32 << 20
ERASED = b'\xff' * PAGE
ROOT = b'\xfc' + b'\xff'*19 + pack('<III', 0, 0xffffffff, 1)
END = 0xffffffff3fffffff
DELETED = 0xffffffff1fffffff
FREE = 0xffffffffffffffff


def _records(image):
    """逐段返回 Flash 地址、EFZ 文件偏移及内容。首段省略 gap 的高四字节。"""
    if not image.startswith(b'eNSP'):
        raise ValueError('未知 EFZ 文件头')
    pos, cursor = 4, 0
    while pos < len(image) - 4:
        width = 8 if pos == 4 else 12
        if pos + width > len(image) - 8:
            raise ValueError('EFZ 记录头截断')
        gap, length = unpack_from('<II' if pos == 4 else '<QI', image, pos)
        pos += width
        start = cursor + gap
        cursor = start + length
        end = pos + length
        if (not length or gap % 16 or length % 16 or cursor > FLASH
                or end > len(image) - 8 or image[end:end+4] != ERASED[:4]):
            raise ValueError('EFZ 记录长度、对齐或填充错误')
        yield start, pos, image[pos:end]
        pos = end + 4
    if pos + 4 != len(image) or cursor + unpack_from('<I', image, pos)[0] != FLASH:
        raise ValueError('EFZ 容量或尾部错误')


def _serialize(records):
    data = bytearray(b'eNSP')
    cursor = 0
    for address, payload in sorted(records.items()):
        length = (len(payload) + 15) & ~15
        if address < cursor or address + length > FLASH:
            raise ValueError('EFZ 记录重叠或越界')
        data.extend(pack('<II' if not cursor else '<QI', address - cursor, length))
        data.extend(payload.ljust(length, b'\xff') + ERASED[:4])
        cursor = address + length
    data.extend(pack('<I', FLASH - cursor))
    return bytes(data)


def _archive(cfg: bytes) -> bytes:
    """仅接受保存格式，避免把逐行下发脚本当启动配置。"""
    from .startup import pack_startup
    lines = cfg.rstrip(b'\0').decode('utf-8-sig').strip().splitlines()
    commands = [line.strip().lower() for line in lines]
    if (not commands or commands[-1] != 'return' or '#' not in commands
            or not any(line.startswith('sysname ') for line in commands)
            or any(line in ('system-view', 'save', 'quit') or '\0' in line for line in commands)):
        raise ValueError('需要含 sysname、# 分段及末尾 return 的 VRP 启动配置，不能使用下发脚本')
    return pack_startup(('\r\n'.join(lines) + '\r\n').encode('utf-8'))


def from_config(cfg: bytes) -> bytes:
    return encode_efz(_archive(cfg))


def _check_archive(raw):
    # 替换整个 ZIP 前确认不会丢失附带文件或误删拼接数据。
    if not raw.startswith(b'PK\x03\x04') or raw[-22:-18] != b'PK\x05\x06' or raw[-2:] != b'\0\0':
        raise ValueError('启动 ZIP 边界异常或含注释')
    if unpack_from('<4H', raw, len(raw)-18) != (0, 0, 1, 1):
        raise ValueError('启动 ZIP 必须是单卷单文件')
    try:
        with ZipFile(BytesIO(raw)) as archive:
            if archive.namelist() != ['vrpcfg.cfg']:
                raise ValueError('启动 ZIP 须仅含根目录 vrpcfg.cfg')
            info = archive.infolist()[0]
            if (info.orig_filename != 'vrpcfg.cfg' or info.header_offset or info.file_size > 8 << 20
                    or info.compress_type not in (ZIP_STORED, ZIP_DEFLATED)):
                raise ValueError('启动 ZIP 格式或大小不支持')
            if len(archive.read(info)) != info.file_size:
                raise ValueError('启动配置长度错误')
    except (BadZipFile, RuntimeError, EOFError, ZlibError, StructError) as exc:
        raise ValueError('启动 ZIP 损坏') from exc


def block_size(image):
    if len(image) < 20 or image[:8] != b'eNSP' + bytes(4):
        raise ValueError('未知 EFZ 文件头')
    size = int.from_bytes(image[12:16], 'little') ^ 0x80000000
    if size not in (1024, PAGE):
        raise ValueError('未知 EFZ 分块大小')
    return size


def _pages(image):
    block = block_size(image)
    pages = {}
    for address, _, data in _records(image):
        if address + len(data) > PAGE + PAGE // 8 * block:
            raise ValueError('EFZ 超出单页分配表可寻址范围')
        pos = 0
        while pos < len(data):
            location = address + pos
            number, offset = (0, location) if location < PAGE else divmod(location-PAGE+block, block)
            size = block if number else PAGE
            count = min(size - offset, len(data) - pos)
            if number not in pages:
                pages[number] = bytearray(ERASED[:size])
            pages[number][offset:offset+count] = data[pos:pos+count]
            pos += count
    if (0 not in pages or pages[0][:8] != pack('<II', 0x80000000 | block, 0xffffffff)
            or 1 not in pages or pages[1] != ROOT.ljust(block, b'\xff')):
        raise ValueError('未知 EFZ 文件系统或根目录')
    return pages


def _entries(page, parent, *, attributes=b'\0\0\xff\xff'):
    for offset in range(0, len(page), 128):
        entry = page[offset:offset+128]
        if entry == ERASED[:128] or entry[:32] == bytes(32):
            continue
        size, owner, index = unpack_from('<II4xI', entry, 16)
        name, sep, _ = bytes(entry[32:]).partition(b'\0')
        if (owner != parent or not name or not sep or entry[1:4] != ERASED[:3]
                or entry[13:16] != ERASED[:3] or entry[24:28] != attributes
                or entry[0] not in (0xbc, 0xfc, 0xf4)):
            raise ValueError('未知 EFZ 目录项')
        yield offset, name.lower(), entry[0], size, index


def _entry(name, index, size, flags=0xfc, parent=0, second=43):
    # 使用固定时间戳复现实测的关机导入镜像，目录和数据的时间无运行时依赖。
    date = (2026, 12, 18, 10, 44, 22) if index == 8 else (2012, 9, 25, 13, 39, second)
    return (pack('<B3sI5B3sII2xHI', flags, b'\xff'*3, *date, b'\xff'*3,
                 size, parent, 0xffff, index) + name.encode('ascii') + b'\0')


def _chain(first, count):
    # 实测分配表仅占第一页。每项为前驱、后继两个带状态位的 24 位索引。
    if count < 1 or first + count > PAGE // 8:
        raise ValueError('EFZ 配置超出单页分配表容量')
    return b''.join(pack('<II', 0x3fffffff if i == first else 0x3f000000 | (i-1),
                         0xffffffff if i == first+count-1 else 0xff000000 | (i+1))
                    for i in range(first, first+count))


def _count(size):
    return (size + PAGE - 1) // PAGE


def _locate(pages):
    table = pages[0]
    block = len(pages[1])
    used = {1}
    if table[8:16] != pack('<Q', END) or 2 not in pages:
        raise ValueError('EFZ 根目录索引异常')
    files = {}
    for parent, page in ((0, 2), (1, 3)):
        if page not in pages:
            raise ValueError('EFZ 缺少目录')
        for offset, name, flags, size, first in _entries(pages[page], parent):
            count = max(1, (size + block - 1) // block)
            chain = _chain(first, count)
            if (not first or table[first*8:(first+count)*8] != chain
                    or used.intersection(range(first, first+count)) or (parent, name) in files):
                raise ValueError('EFZ 块链异常、交叉引用或文件重名')
            used.update(range(first, first+count))
            files[parent, name] = offset, flags, size, first
    # Router 首次启动会在 dhcp 子目录写入 DUID；该页仍需参与交叉引用检查。
    dhcp = files.get((0, b'dhcp'))
    if block == 1024 and dhcp and dhcp[1:3] == (0xbc, 0) and dhcp[3]+1 in pages:
        for _, name, flags, size, first in _entries(pages[dhcp[3]+1], 1, attributes=b'\0\x02\xff\xff'):
            if (name != b'dhcp-duid.txt' or flags != 0xfc or size > block or first in used
                    or not first or table[first*8:first*8+8] != _chain(first, 1)):
                raise ValueError('Router DHCP 目录异常')
            used.add(first)
    for index in range(1, PAGE // 8):
        if index not in used:
            state = unpack_from('<Q', table, index*8)[0]
            if state != DELETED and (state != FREE or index+1 in pages):
                raise ValueError('EFZ 含未知分配记录')
    if files.get((0, b'src'), ())[1:] != (0xbc, 0, 2):
        raise ValueError('EFZ 目录或分配表布局不支持')
    for name in (b'patchfile.src', b'patchfilenext.src'):
        entry = files.get((1, name))
        if not entry or entry[1:3] != (0xfc, 772):
            raise ValueError('EFZ 启动路径记录异常')
        data = pages.get(entry[3]+1, ERASED)
        if data[128:146].lower() != b'flash:/vrpcfg.zip\0':
            raise ValueError('EFZ 启动路径未唯一指向 vrpcfg.zip')
    target = files.get((0, b'vrpcfg.zip'))
    if not target or target[1] != 0xfc or not target[2]:
        raise ValueError('EFZ 缺少有效的 vrpcfg.zip')
    offset, _, size, first = target
    data = b''.join(pages.get(i+1, ERASED[:block]) for i in range(first, first+(size+block-1)//block))
    if data[size:].strip(b'\xff'):
        raise ValueError('EFZ 配置块尾含未知数据')
    _check_archive(data[:size])
    return offset, first, data[:size]


def startup_archive(image: bytes) -> tuple[bytes, list[tuple[int, int]]]:
    """返回已核对的启动 ZIP 与组成它的 EFZ 物理字节区间，空洞按 FF 还原。"""
    _, first, archive = _locate(_pages(image))
    start = PAGE + first * block_size(image)
    end = start + len(archive)
    spans = []
    for address, pos, data in _records(image):
        left = max(start, address)
        right = min(end, address + len(data))
        if left < right:
            spans.append((pos + left - address, pos + right - address))
    return archive, spans


def update_efz(image: bytes, cfg: bytes) -> bytes:
    """仅更新可唯一定位的启动文件，保留历史数据和无关记录。"""
    if block_size(image) != PAGE:
        raise ValueError('仅支持更新 4 KiB 交换机镜像')
    archive = _archive(cfg)
    _check_archive(archive)
    pages = _pages(image)
    offset, first, old = _locate(pages)
    if archive == old:
        return image
    table = pages[0]
    count = _count(len(archive))
    stop = first + _count(len(old))
    table[first*8:stop*8] = b'\xff' * ((stop-first)*8)
    # 相邻块已占用时整体迁到表尾，避开其他文件及已删除的历史块。
    new = first
    if table[first*8:(first+count)*8].strip(b'\xff'):
        new = _count_slots(table)
    chain = _chain(new, count)
    table[new*8:(new+count)*8] = chain
    pack_into('<I', pages[2], offset+16, len(archive))
    pack_into('<I', pages[2], offset+28, new)
    records = {}
    for addr, _, raw in _records(image):
        end = addr + len(raw)
        if end <= PAGE or ((first+1)*PAGE <= addr and end <= (stop+1)*PAGE):
            continue
        if addr < PAGE or (addr < (stop+1)*PAGE and end > (first+1)*PAGE):
            raise ValueError('EFZ 数据记录跨越文件边界')
        if 2*PAGE <= addr < 3*PAGE:
            if end > 3*PAGE:
                raise ValueError('EFZ 目录跨页')
            raw = pages[2][addr-2*PAGE:end-2*PAGE]
        records[addr] = raw
    records[0] = table[:_count_slots(table)*8]
    records[(new+1)*PAGE] = archive
    result = _serialize(records)
    if _locate(_pages(result))[2] != archive:
        raise ValueError('EFZ 回读不一致')
    return result


def _count_slots(table):
    return (len(table.rstrip(b'\xff')) + 7) // 8


def encode_router(archive: bytes) -> bytes:
    _check_archive(archive)
    records = {
        0: pack('<II', 0x80000400, 0xffffffff) + pack('<Q', END)*5 + _chain(6, (len(archive)+1023)//1024),
        4096: ROOT, 5120: _entry('src', 2, 0, 0xbc), 5248: _entry('logfile', 3, 0, 0xbc),
        5376: _entry('vrpcfg.zip', 6, len(archive)), 10240: archive,
    }
    for i, name in enumerate(('patchfile.src', 'patchfilenext.src')):
        records[6144+i*128] = _entry(name, 4+i, 772, parent=1)
        records[8192+i*1024] = (bytes(128) + b'flash:/vrpcfg.zip').ljust(772, b'\0')
    return _serialize(records)


def encode_efz(archive: bytes) -> bytes:
    """将 pack_startup 生成的 vrpcfg.zip 写入连续的 4 KiB 块。"""
    if not archive.startswith(b'PK\x03\x04'):
        raise ValueError('S5700 需要 ZIP')
    header = pack('<II', 0x80001000, 0xffffffff) + pack('<Q', END)*7
    records = {
        0: header + _chain(8, _count(len(archive))),
        0x1000: ROOT,
        0x2000: _entry('src', 2, 0, 0xbc, second=0),
        0x2080: _entry('compatible', 5, 0, 0xbc),
        0x2100: _entry('rr.dat', 6, 836, 0xf4),
        0x2180: _entry('rr.bak', 7, 836, 0xf4),
        0x2200: _entry('vrpcfg.zip', 8, len(archive)),
        0x7000: bytes(836), 0x8000: bytes(836), 0x9000: archive,
    }
    for i, name in enumerate(('patchfile.src', 'patchfilenext.src')):
        records[0x3000 + i*128] = _entry(name, 3+i, 772, parent=1, second=1)
    for i, path in enumerate((b'flash:/vrpcfg.zip', b'Flash:/vrpcfg.zip')):
        records[0x4000 + i*PAGE] = (bytes(128) + path).ljust(772, b'\0')
    return _serialize(records)
