"""数字总线解码与离线复判共用的边沿和字模处理。"""

import re

from .signal_time import simultaneous


def merge_changes(scl, sda):
    """按时间合并两条有序边沿流，每个变化时刻只返回一次前后电平。"""
    changes = simultaneous(((t, 0, v) for t, v in scl), ((t, 1, v) for t, v in sda))
    levels = [None, None]
    for at, group in changes:
        clock, data = levels
        for _, line, value in group:
            levels[line] = value
        if (clock, data) != tuple(levels):
            yield at, clock, data, *levels


def load_font(path):
    """读取默认格式的 C 字模表，返回五列字节到字符的映射。"""
    alphabet = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ- "
    source = path.read_text(encoding="utf-8")
    table = re.search(r"\bfont\s*\[\s*\]\s*\[5\]\s*=\s*\{(.*?)\}\s*;", source, re.S)
    entries = re.findall(r"\{([^{}]*)\}", table[1]) if table else []
    if len(entries) != len(alphabet):
        raise ValueError("font[][5] 应有 38 个字模")
    glyphs = {}
    for char, entry in zip(alphabet, entries):
        columns = bytes(int(v, 0) for v in entry.rstrip(", ").split(","))
        # C 的末项 {0} 会补足五列。
        if char == " " and columns == b"\0":
            columns = bytes(5)
        if (
            len(columns) != 5
            or columns in glyphs
            or (columns == bytes(5)) != (char == " ")
        ):
            raise ValueError(f"字模 {char!r} 重复、空白或列数异常")
        glyphs[columns] = char
    return glyphs


def port_byte(value):
    if isinstance(value, str) and re.fullmatch('[0-9A-Fa-f]{2}', value):
        return value.upper()
    return None


def port_wave(rows, end):
    """保留同刻事件的原始顺序。未知区间用 None 截断上一个已知电平。"""
    events = []
    previous = 0
    for t, raw in rows or ():
        if type(t) is not int or t < previous:
            return []
        if t > end:
            break
        previous = t
        value = port_byte(raw)
        if not events or events[-1][1] != value:
            events.append([t, value])
    return events
