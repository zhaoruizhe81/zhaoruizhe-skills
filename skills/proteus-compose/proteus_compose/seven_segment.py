"""从 GPIO 的有效电平解码静态单字和共用段线的扫描数码管。"""

import re
from bisect import bisect_left
from fractions import Fraction
from heapq import merge
from itertools import groupby
from operator import itemgetter
from sys import float_info

from .validation import choice as _choice, fields as _fields



# 低位到高位依次为 abcdefg，B、D 使用七段字形 b、d。最高位为小数点。
_GLYPHS = {
    0x00: ' ', 0x3F: '0', 0x06: '1', 0x5B: '2', 0x4F: '3', 0x66: '4',
    0x6D: '5', 0x7D: '6', 0x07: '7', 0x7F: '8', 0x6F: '9', 0x77: 'A',
    0x7C: 'B', 0x39: 'C', 0x5E: 'D', 0x79: 'E', 0x71: 'F',
}
_SYMBOL = re.compile(r'[0-9A-F ]\.?')
_TIME = itemgetter(0)


def validate_device(d, path):
    _fields(d, path, ('id', 'type', 'segments', 'segmentActive'), ('digits', 'digitActive'))
    _choice(d['type'], path + '/type', ('seven_segment',))
    _choice(d['segmentActive'], path + '/segmentActive', ('low', 'high'))
    if 'digits' in d:
        _choice(d.get('digitActive'), path + '/digitActive', ('low', 'high'))
    elif 'digitActive' in d:
        raise ValueError(f'{path}/digitActive: 静态数码管没有位选')
    for name in ('segments', 'digits'):
        if name not in d:
            continue
        pins = d[name]
        if not isinstance(pins, list) or not 1 <= len(pins) <= 8:
            raise ValueError(f'{path}/{name}: 需要 1 至 8 个引脚')
        if name == 'segments' and len(pins) not in (7, 8):
            raise ValueError(f'{path}/segments: 请按 abcdefg 顺序给出七条段线，末尾可附加 dp')
        for i, pin in enumerate(pins):
            if not isinstance(pin, str) or not pin.strip():
                raise ValueError(f'{path}/{name}/{i}: 必须是非空端点字符串')


def validate_rule(d, r, path):
    _fields(r, path, ('peripheral', 'fromMs', 'untilMs', 'display'), ('minRefreshHz',))
    text = r['display']
    width = len(d['digits']) if 'digits' in d else 1
    symbols = _SYMBOL.findall(text) if isinstance(text, str) else []
    if len(symbols) != width or ''.join(symbols) != text:
        raise ValueError(f'{path}/display: 须为 {width} 位，每位为 0–9、A–F 或空格，可后接小数点')
    if '.' in text and len(d['segments']) != 8:
        raise ValueError(f'{path}/display: 小数点需要 dp 段线')
    if 'minRefreshHz' in r:
        if 'digits' not in d:
            raise ValueError(f'{path}/minRefreshHz: 静态数码管没有扫描周期')
        hz = r['minRefreshHz']
        if type(hz) not in (int, float) or not 0 < hz <= float_info.max:
            raise ValueError(f'{path}/minRefreshHz: 必须是有限正数')


def _changes(rows, first, until, bit, active):
    for i in range(first, len(rows)):
        t, value = rows[i]
        if t >= until:
            break
        yield t, bit, value == active


def _states(d, start, until, waves):
    """同一时刻先合并所有脚的写入，再判读有持续时间的段码和位选。"""
    n = len(d['segments'])
    streams = [[(start, 0, False)]]  # 窗内没有写入时也要检查继承的电平。
    state = 0
    for i, pin in enumerate(d['segments'] + d.get('digits', [])):
        active = d['segmentActive' if i < n else 'digitActive'] == 'high'
        rows = waves[pin]
        first = max(1, bisect_left(rows, start, key=_TIME))
        # 初值、窗前已选通或窗前未知，都不构成已观测的选通沿。
        if rows[first - 1][1] in (active, None):
            state |= 1 << i
        streams.append(_changes(rows, first, until, 1 << i, active))
    for t, changes in groupby(merge(*streams, key=_TIME), key=_TIME):
        before = state
        for _, bit, on in changes:
            state = state | bit if on else state & ~bit
        if t == start or state != before:
            yield t, state & ((1 << n) - 1), state >> n, before >> n


def evaluate(d, r, start, until, waves):
    """检查 [start, until) 内每个选通片段。调用方已校验引脚、覆盖范围和已知电平。"""
    expected = _SYMBOL.findall(r['display'])
    scan = 'digits' in d
    hz = r.get('minRefreshHz')
    max_period = 1_000_000 // Fraction(str(hz)) if hz else None
    width = len(expected)
    seen = ['?'] * width
    visits = [0] * width
    last = [start] * width
    longest = 0
    previous_digit = None
    first = None

    def difference(t, kind, want, got):
        nonlocal first
        if first is None or t < first['atUs']:
            first = dict(atUs=t, kind=kind, expected=want, actual=got)

    def check_gap(i, t, complete=False):
        # 两端残缺周期只能证明刷新过慢，不能充当完整周期计算频率。
        gap = t - last[i]
        if max_period is not None and gap > max_period:
            difference(last[i] + max_period, 'minRefreshHz', hz, 1_000_000 / gap if complete else None)
        return gap

    for t, mask, selected, before in _states(d, start, until, waves):
        if scan:
            if not selected:
                continue
            if selected.bit_count() > 1:
                difference(t, 'overlap', 1, selected.bit_count())
                break
        i = selected.bit_length() - 1 if scan else 0
        # 同一位在消隐后再次点亮可能只是调光。多位扫描须先经过其他位。
        if scan and not (before & selected) and (width == 1 or i != previous_digit):
            gap = check_gap(i, t, complete=visits[i] > 0)
            if visits[i]:
                longest = max(longest, gap)
            last[i] = t
            visits[i] += 1
        previous_digit = i
        char = _GLYPHS.get(mask & 0x7F)
        seen[i] = char + ('.' if mask & 0x80 else '') if char else '?'
        if seen[i] != expected[i]:
            unstable = t > start and (not scan or before & selected)
            difference(t, 'unstableSegments' if unstable else 'display', expected[i],
                       seen[i] if char else f'0x{mask:02X}')
            break
    else:
        t = until

    actual = dict(display=''.join(seen))
    if scan:
        for i in range(width):
            check_gap(i, t)
        actual.update(visits=visits, refreshHz=1_000_000 / longest if min(visits) >= 2 else None)
        if '?' in seen and first is None:
            difference(until - 1, 'missingDigit', r['display'], actual['display'])
    if first:
        return dict(status='fail', actual=actual, firstDifference=first)
    if hz and min(visits) < 2:
        return dict(status='untested', actual=actual, reason='每位至少需要两次可确认的选通沿才能核实刷新率')
    return dict(status='pass', actual=actual)
