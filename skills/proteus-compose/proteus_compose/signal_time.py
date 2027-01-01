"""单段仿真时钟。数字点为 [整数 ps, 四态字符串]，协议事件保留原字典格式。

采集窗口有正时长，两端的实测点都计入。点查询取该刻最后一次更新后的值，
保持时长按 [起点, 终点) 累积。查询只在调用方已确认有序且覆盖的记录上操作，
不补初值或尾帧。模拟解算器的原始秒数和接受顺序独立于舍入后的 ps 标签。
"""

import re
from bisect import bisect_left, bisect_right
from heapq import merge
from itertools import groupby, pairwise
from operator import itemgetter

_PLACES = {'ps': 0, 'ns': 3, 'us': 6, 'µs': 6, 'ms': 9, 's': 12}
_TIME = re.compile(r'([0-9]+)(?:\.([0-9]+))?\s*(ps|ns|us|µs|ms|s)')
PS_PER_NS = 10**_PLACES['ns']
PS_PER_US = 10**_PLACES['us']
MS = PS_PER_MS = 10**_PLACES['ms']
PS_PER_SECOND = 10**_PLACES['s']
SECONDS_PER_PS = 1 / PS_PER_SECOND
MAX_PS = 2**63 - 1  # VSM 调度时钟
MAX_WAVE_PS = 3600 * PS_PER_SECOND
FS_PER_UNIT = {'fs': 1, **{unit: 10**(places + 3) for unit, places in _PLACES.items() if unit != 'µs'}}

BINARY = ('0', '1')
UNKNOWN = ('x', 'z')
LEVELS = BINARY + UNKNOWN
# VSM STATE 只接受已知完整编码，不能按极性掩码推断其余值。
VSM_LEVELS = {0: 'x', 4: 'x', 12: 'x', 2: 'z',
              5: '0', 13: '0', 21: '0', 29: '0',
              7: '1', 15: '1', 23: '1', 31: '1'}

ROW_PS = itemgetter(0)
EVENT_PS = itemgetter('ps')


def ps(value: int | str) -> int:
    """时序断言使用精确十进制时间。整数默认 ps，拒绝亚皮秒余数。"""
    if type(value) is int and value >= 0:
        return value
    match = _TIME.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError('时间需非负整数皮秒或带 ps/ns/us/µs/ms/s 单位的十进制字符串')
    digits = _PLACES[match[3]]
    fraction = (match[2] or '').rstrip('0')
    if len(fraction) > digits:
        raise ValueError('时间无法精确表示为整数皮秒')
    return int(match[1] + fraction.ljust(digits, '0'))


def ms_to_ps(value: int | float) -> int:
    """旧场景按数值毫秒就近舍入，恰半时取偶。调用处先检查类型和字段界限。"""
    return round(value * MS)


def valid_window(start: int, end: int, maximum: int | None = None) -> bool:
    return (type(start) is int and type(end) is int and 0 <= start < end
            and (maximum is None or end <= maximum))


def gpio_level(value: int | str) -> str:
    """仅 GPIO 条件兼容整数 0/1。采集点仍须是 LEVELS 中的字符串。"""
    if type(value) not in (str, int) or str(value) not in LEVELS:
        raise ValueError('expected a GPIO level (0, 1, x, z)')
    return str(value)


def signal_event(ps: int, source: str, kind: str, value, **extra) -> dict:
    """事件以 ps 定位，附加证据保留各自的时刻、区间和原始点。"""
    if type(ps) is not int or ps < 0:
        raise ValueError('事件时刻须为非负整数皮秒')
    return {'ps': ps, 'source': source, 'kind': kind, 'value': value, **extra}


def simultaneous(*streams):
    """惰性合并有序 (ps, 线名, 值) 流。同刻整组更新后再判读，组内保持输入顺序。"""
    return groupby(merge(*streams, key=ROW_PS), key=ROW_PS)


def settled_rows(rows):
    """同一 ps 取最后一条，保留跨时刻的重复值和原始点对象。"""
    result = [a for a, b in pairwise(rows) if a[0] != b[0]]
    if rows:
        result.append(rows[-1])
    return result


def after_index(rows, at: int, *, hi=None) -> int:
    """首个严格晚于 at 的下标。hi 限制已确认前缀，不读取未来点。"""
    return bisect_right(rows, at, hi=len(rows) if hi is None else hi, key=ROW_PS)


def sample_index(rows, at: int) -> int:
    """最后一个不晚于 at 的点，缺少基线时返回 -1。"""
    return after_index(rows, at) - 1


def sample_at(rows, at: int):
    """数字保持值，缺少基线返回 None，x/z 原样保留。"""
    i = sample_index(rows, at)
    return rows[i][1] if i >= 0 else None


def point_range(rows, start: int, end: int, *, hi=None) -> tuple[int, int]:
    """闭窗 [start, end] 内的实测点切片下标 [left, right)，不含窗前基线。"""
    if hi is None:
        hi = len(rows)
    left = bisect_left(rows, start, hi=hi, key=ROW_PS)
    return left, bisect_right(rows, end, lo=left, hi=hi, key=ROW_PS)
