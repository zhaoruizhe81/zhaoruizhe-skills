"""按目标芯片的物理地址范围检查 Intel HEX 和 ARM ELF32/AXF。"""

from struct import Struct

from .ihex import _decode_record


_FLASH, _SRAM = 0x08000000, 0x20000000
_ELF_HEADER = Struct('<16sHHIIIIIHHHHHH')
_PROGRAM_HEADER = Struct('<8I')
_SECTION_HEADER = Struct('<10I')
_VECTORS = Struct('<II')


def _put(image, start, data, where, flash_end):
    if not _FLASH <= start < flash_end or start + len(data) > flash_end:
        raise ValueError(f'{where} Flash 越界，0x{start:08X} 起 {len(data)} 字节超出目标的 {(flash_end-_FLASH)//1024} KiB')
    for address, value in enumerate(data, start):
        if image.setdefault(address, value) != value:
            raise ValueError(f'{where} Flash 地址 0x{address:08X} 与已有数据重叠冲突')


def _hex(raw, flash_end):
    image = {}
    base = 0
    entry = None
    lines = raw.splitlines()
    for number, line in enumerate(lines, 1):
        where = f'Intel HEX 第 {number} 行'
        kind, offset, data = _decode_record(line, where)
        if kind == 0:
            _put(image, base + offset, data, where, flash_end)
        elif kind == 1:
            if number != len(lines):
                raise ValueError(f'{where} EOF 后仍有内容')
            return image, entry
        elif kind in (2, 4):
            base = int.from_bytes(data, 'big') << (4 if kind == 2 else 16)
        elif kind == 5:
            if entry is not None:
                raise ValueError(f'{where} 重复指定起始线性地址')
            entry = int.from_bytes(data, 'big')
        else:
            raise ValueError(f'{where} Cortex-M 不支持 03 段式入口')
    raise ValueError('Intel HEX 缺少 EOF')


def _check_ram(ranges, ram_end):
    end = _SRAM
    for start, size in sorted(ranges):
        if start < end:
            raise ValueError(f'ELF SRAM 运行范围在 0x{start:08X} 重叠冲突')
        end = start + size
        if end > ram_end:
            raise ValueError(f'ELF SRAM 越界，0x{start:08X} 起 {size} 字节')


def _sections(raw, offset, stride, count, strings, flash_end, ram_end):
    # ARMCC5 可将 Flash 代码、RAM 初值和 ZI 合在一个 PT_LOAD 中。
    # 节表给出各自的运行地址，不用于提取烧录数据。
    if not count and not offset and not strings:
        return [], {}
    if offset < _ELF_HEADER.size or stride != _SECTION_HEADER.size or strings >= count:
        raise ValueError('ELF 节头表字段无效')
    if offset + count * stride > len(raw):
        raise ValueError('ELF 节头表截断')
    code = []
    ram = []
    zi = {}
    for index in range(count):
        _, kind, flags, addr, pos, size, *_ = _SECTION_HEADER.unpack_from(raw, offset + index * stride)
        if not size or kind == 0:
            continue
        if kind != 8 and pos + size > len(raw):  # SHT_NOBITS 不占文件空间
            raise ValueError(f'ELF 节 {index} 数据截断')
        if not flags & 2:  # SHF_ALLOC
            continue
        if _SRAM <= addr < ram_end:
            ram.append((addr, size))
            if kind == 8:
                zi[pos] = zi.get(pos, 0) + size
        elif not _FLASH <= addr < addr + size <= flash_end:
            raise ValueError(f'ELF 节 {index} 运行地址 0x{addr:08X} 越界')
        if flags & 4 and kind != 8:  # SHF_EXECINSTR
            code.append(range(addr, addr + size))
    _check_ram(ram, ram_end)
    return code, zi


def _elf(raw, flash_end, ram_end):
    if len(raw) < _ELF_HEADER.size:
        raise ValueError('ELF 文件头截断')
    (ident, kind, machine, version, entry, phoff, shoff, _, ehsize,
     phsize, phnum, shsize, shnum, shstr) = _ELF_HEADER.unpack_from(raw)
    if ident[:7] != b'\x7fELF\x01\x01\x01' or version != 1 or ehsize != _ELF_HEADER.size:
        raise ValueError('ELF 文件头无效，要求小端 ELF32 版本 1')
    if kind != 2 or machine != 40:
        raise ValueError('ELF 架构或文件类型错误，要求 ARM (EM_ARM) 可执行文件 (ET_EXEC)')
    if phoff < ehsize or phsize != _PROGRAM_HEADER.size or not phnum:
        raise ValueError('ELF 程序头表字段无效')
    if phoff + phnum * phsize > len(raw):
        raise ValueError('ELF 程序头表截断')

    code, zi = _sections(raw, shoff, shsize, shnum, shstr, flash_end, ram_end)
    image = {}
    ram = []
    executable = []
    for index in range(phnum):
        ptype, pos, vma, lma, filesz, memsz, flags, align = _PROGRAM_HEADER.unpack_from(raw, phoff + index * phsize)
        if ptype != 1:  # PT_LOAD
            continue
        where = f'ELF PT_LOAD 段 {index}'
        if filesz > memsz or align & (align - 1):
            raise ValueError(f'{where} 大小或对齐无效')
        if filesz and pos + filesz > len(raw):
            raise ValueError(f'{where} 文件数据截断')
        if not memsz:
            continue
        if _SRAM <= vma < ram_end:
            ram.append((vma, memsz))
        elif _FLASH <= vma < flash_end:
            # 仅扣除节表明确标在当前段文件尾的 RAM ZI 字节。
            combined = filesz and memsz - filesz == zi.get(pos + filesz)
            if vma + (filesz if combined else memsz) > flash_end:
                raise ValueError(f'{where} Flash 运行范围越界')
        else:
            raise ValueError(f'{where} 运行地址 0x{vma:08X} 越界')
        if not filesz:
            continue
        # RAM 中的 RW 数据按物理装载地址写入 Flash，零初始化尾部不补字节。
        _put(image, lma, raw[pos:pos + filesz], where, flash_end)
        if flags & 1 and vma == lma:  # PF_X，复位时可直接取指
            executable.append(range(vma, vma + filesz))
    _check_ram(ram, ram_end)
    if not image:
        raise ValueError('ELF 缺少可装载的 Flash PT_LOAD 数据')
    return image, entry, (executable, code) if code else (executable,)


def _check_entry(image, entry, where, constraints, *, thumb=True):
    if thumb and not entry & 1:
        raise ValueError(f'{where} 0x{entry:08X} 缺少 Thumb 标志')
    address = entry & ~1
    if address < _FLASH + _VECTORS.size or address not in image or address + 1 not in image:
        raise ValueError(f'{where} 0x{entry:08X} 未指向已装载的 Flash 代码半字')
    # Thumb-2 的 11101、11110、11111 前缀还需要第二个半字。
    last = address + (3 if image[address + 1] >> 3 >= 0b11101 else 1)
    if last not in image or last - 1 not in image:
        raise ValueError(f'{where} 0x{entry:08X} 的 Thumb-2 指令截断')
    for ranges in constraints:
        if not any(address in r and last in r for r in ranges):
            raise ValueError(f'{where} 0x{entry:08X} 不在 ELF 可执行范围')


def load_arm_image(raw: bytes, suffix: str, profile=None) -> dict[int, int]:
    """返回 Flash 物理地址到字节的映射，保留空洞。格式或启动检查失败抛出 ValueError。"""
    flash_end = _FLASH + (profile['programBytes'] if profile else 65536)
    ram_end = _SRAM + (profile['sramBytes'] if profile else 20480)
    suffix = suffix.lower()
    if suffix == '.hex':
        image, entry = _hex(raw, flash_end)
        constraints = ()
    elif suffix in ('.elf', '.axf'):
        image, entry, constraints = _elf(raw, flash_end, ram_end)
    else:
        raise ValueError(f'不支持 ARM 固件格式 {suffix!r}，要求 .hex、.elf 或 .axf')

    try:
        sp, reset = _VECTORS.unpack(bytes(image[_FLASH + i] for i in range(_VECTORS.size)))
    except KeyError as exc:
        raise ValueError(f'Flash 复位向量表缺少 0x{exc.args[0]:08X} 的数据') from None
    if not _SRAM < sp <= ram_end or sp % 4:
        raise ValueError(f'初始 SP 0x{sp:08X} 须在 {(ram_end-_SRAM)//1024} KiB SRAM 内或栈顶，且按 4 字节对齐')
    _check_entry(image, reset, '复位入口', constraints)
    if entry is not None:
        # Keil 的入口通常是 __main，可以与 Reset_Handler 不同。
        where = 'Intel HEX 起始线性地址' if suffix == '.hex' else 'ELF 入口'
        _check_entry(image, entry, where, constraints, thumb=suffix != '.hex')
    return image
