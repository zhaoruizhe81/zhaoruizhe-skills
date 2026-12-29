"""Supplement ReadStat with SAV variable roles, attributes and write formats."""

import hashlib
import re

from .errors import AppError
from .table_model import ROLES


def _attributes(raw, encoding, variables):
    # SAV extension 18 stores long names, separated by '/' *outside* attributes.
    text = raw.decode(encoding or "utf-8").rstrip("\x00")
    pos = 0
    while pos < len(text):
        end = text.index(":", pos)
        var = variables[text[pos:end].casefold()]
        pos = end + 1
        while pos < len(text) and text[pos] != "/":
            start = text.index("(", pos)
            name = text[pos:start]
            end = text.index("\n)", start)
            value = text[start + 1 : end]
            if name.casefold() == "$@role":
                if not re.fullmatch("'[0-5]'", value):
                    raise ValueError("未知变量角色")
                var["role"] = ROLES[int(value[1])]
            else:
                var.setdefault("attributes", []).append([name, value])
            pos = end + 2
        pos += 1


def supplement(path, info, encoding):
    """Walk dictionary records only. Never scan case bytes for apparent tags."""
    try:
        with path.open("rb") as stream:
            size = path.stat().st_size

            def read(n):
                if n < 0 or n > size - stream.tell():
                    raise ValueError("记录长度异常")
                b = stream.read(n)
                if len(b) != n:
                    raise ValueError("记录不完整")
                return b

            header = read(176)
            order = "little" if int.from_bytes(header[64:68], "little") in (2, 3) else "big"

            def integer():
                return int.from_bytes(read(4), order, signed=True)

            variables = {v["name"].casefold(): v for v in info["variables"]}
            different_formats = []
            while True:
                record = integer()
                if record == 999:
                    break
                if record == 2:
                    kind, label, missing = integer(), integer(), integer()
                    print_fmt, write_fmt, short = integer(), integer(), read(8)
                    if kind >= 0 and print_fmt != write_fmt:
                        different_formats.append([short.hex(), write_fmt])
                    if label:
                        read((integer() + 3) // 4 * 4)
                    read(8 * abs(missing))
                elif record == 3:
                    for _ in range(integer()):
                        read(8)
                        read((read(1)[0] + 8) // 8 * 8 - 1)
                elif record == 4:
                    read(4 * integer())
                elif record == 6:
                    read(80 * integer())
                elif record == 7:
                    subtype, unit, count = integer(), integer(), integer()
                    raw = read(unit * count)
                    if subtype == 18:
                        _attributes(raw, encoding, variables)
                    elif subtype not in (3, 4, 11, 13, 14, 16, 20, 21, 22):
                        # Includes file attributes, variable sets and opaque extensions.
                        info.setdefault("extensions", []).append(
                            [subtype, hashlib.sha256(raw).hexdigest()]
                        )
                else:
                    raise ValueError(f"未知字典记录 {record}")
            if different_formats:
                info["write_formats"] = different_formats
    except (OSError, ValueError, LookupError) as exc:
        raise AppError(5, f"SAV 扩展字典读取失败 {path}（{exc}）") from exc
