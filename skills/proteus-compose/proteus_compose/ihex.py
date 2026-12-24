"""AT89C51 片内程序存储器的 Intel HEX 装载与重放。"""

import re


_ROM_SIZE = 4096
_CONTROL_LENGTHS = {1: 0, 2: 2, 3: 4, 4: 2, 5: 4}


def _decode_record(line: bytes, where: str) -> tuple[int, int, bytes]:
    # bytes.fromhex 会跳过字节间的空白，须先检查原始字符。
    if not re.fullmatch(rb":[0-9A-Fa-f]*", line):
        raise ValueError(f"{where} 缺少冒号或含无效字符")
    if len(line) < 11 or len(line) != 11 + 2 * int(line[1:3], 16):
        raise ValueError(f"{where} 记录长度与字节数不符")
    row = bytes.fromhex(line[1:].decode("ascii"))
    if sum(row) % 256:
        raise ValueError(f"{where} 校验和错误")

    offset = int.from_bytes(row[1:3], "big")
    kind = row[3]
    if kind != 0:
        if kind not in _CONTROL_LENGTHS:
            raise ValueError(f"{where} 不支持记录类型 0x{kind:02X}")
        if offset != 0 or row[0] != _CONTROL_LENGTHS[kind]:
            raise ValueError(f"{where} 类型 0x{kind:02X} 的地址须为 0，数据长度须为 {_CONTROL_LENGTHS[kind]}")
    return kind, offset, row[4:-1]


def parse_hex(raw: bytes) -> dict[int, int]:
    """按绝对字节地址装载，保留孔洞。复位入口 0x0000 必须有数据。"""
    image = {}
    base = 0
    entry_line = None
    lines = raw.splitlines()
    for number, line in enumerate(lines, 1):
        where = f"Intel HEX 第 {number} 行"
        kind, offset, data = _decode_record(line, where)
        if kind == 0:
            for address, value in enumerate(data, base + offset):
                if address >= _ROM_SIZE:
                    raise ValueError(f"{where} 地址 0x{address:04X} 越界，AT89C51 仅有 4 KiB (0x0000–0x0FFF)")
                if address in image:
                    raise ValueError(f"{where} 地址 0x{address:04X} 与已有数据重叠")
                image[address] = value
        elif kind == 1:
            if number != len(lines):
                raise ValueError(f"Intel HEX 第 {number + 1} 行 EOF 后仍有内容")
            if 0 not in image:
                raise ValueError(f"{where} 复位入口 0x0000 缺少数据")
            return image
        elif kind in (2, 4):
            # 段基址和线性基址相互替换，只影响后续数据记录。
            base = int.from_bytes(data, "big") << (4 if kind == 2 else 16)
        else:
            if any(data):
                raise ValueError(f"{where} 类型 0x{kind:02X} 指定非零入口，复位入口必须为 0x0000")
            if entry_line is not None:
                raise ValueError(f"{where} 与第 {entry_line} 行重复指定入口")
            entry_line = number
    raise ValueError(f"Intel HEX 第 {len(lines) + 1} 行缺少 EOF")


def _data_record(address: int, data: bytearray) -> str:
    record = bytes([len(data)]) + address.to_bytes(2, "big") + b"\x00" + data
    return f":{record.hex().upper()}{-sum(record) & 0xFF:02X}"


def encode_hex(image: dict[int, int]) -> bytes:
    """按地址升序输出 uCsim 重放用 HEX，每行最多 16 个连续字节。"""
    for address, value in image.items():
        if type(address) is not int or not 0 <= address < _ROM_SIZE:
            raise ValueError(f"Intel HEX 地址 {address!r} 必须是 0 到 4095 的整数")
        if type(value) is not int or not 0 <= value <= 255:
            raise ValueError(f"Intel HEX 地址 0x{address:04X} 的数据必须是 0 到 255 的整数")
    if 0 not in image:
        raise ValueError("Intel HEX 复位入口 0x0000 缺少数据")

    lines = []
    start = 0
    data = bytearray()
    for address in sorted(image):
        if address != start + len(data) or len(data) == 16:
            lines.append(_data_record(start, data))
            start = address
            data.clear()
        data.append(image[address])
    lines.append(_data_record(start, data))
    lines.append(":00000001FF")
    return ("\n".join(lines) + "\n").encode("ascii")
