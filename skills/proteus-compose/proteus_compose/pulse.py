"""按 GPIO 有效沿复判 PWM 和蜂鸣器的数字驱动，时间单位为微秒。"""

from bisect import bisect_left
from fractions import Fraction
from math import ceil, floor
from operator import itemgetter
from sys import float_info

from .validation import choice as _choice, fields as _fields



_TIME = itemgetter(0)
_WINDOW = ('peripheral', 'fromMs', 'untilMs')
_DUTY = ('dutyPercent', 'dutyTolerance')
_SAMPLE_LIMIT = 32


def validate_device(d, path):
    buzzer = isinstance(d, dict) and d.get('type') == 'buzzer'
    fields = ('id', 'type', 'pin', 'active')
    _fields(d, path, fields + ('mode',) if buzzer else fields)
    _choice(d['type'], path + '/type', ('pwm', 'buzzer'))
    _choice(d['active'], path + '/active', ('high', 'low'))
    for key in ('id', 'pin'):
        if not isinstance(d[key], str) or not d[key].strip():
            raise ValueError(f'{path}/{key}: 必须是非空字符串')
    if buzzer:
        _choice(d['mode'], path + '/mode', ('active', 'passive'))


def validate_rule(d, r, path):
    mode = d.get('mode')
    if mode == 'active' or (mode == 'passive' and isinstance(r, dict) and 'state' in r):
        _fields(r, path, (*_WINDOW, 'state'))
        _choice(r['state'], path + '/state', ('on', 'off') if mode == 'active' else ('off',))
        return

    fields = ('frequencyHz', 'hzTolerance')
    if d['type'] == 'pwm' or (isinstance(r, dict) and any(k in r for k in _DUTY)):
        fields += _DUTY
    _fields(r, path, _WINDOW + fields)
    for key in fields:
        value = r[key]
        if type(value) not in (int, float) or not -float_info.max <= value <= float_info.max:
            raise ValueError(f'{path}/{key}: 必须是有限数值')
    if r['frequencyHz'] <= 0:
        raise ValueError(f'{path}/frequencyHz: 频率必须大于 0')
    if not 0 <= r['hzTolerance'] < r['frequencyHz']:
        raise ValueError(f'{path}/hzTolerance: 须非负且小于 frequencyHz')
    if 'dutyPercent' in r:
        if not 0 < r['dutyPercent'] < 100:
            raise ValueError(f'{path}/dutyPercent: 振荡占空比须大于 0 且小于 100')
        if not 0 <= r['dutyTolerance'] <= 100:
            raise ValueError(f'{path}/dutyTolerance: 容差须为 0 到 100 个百分点')


def _window(rows, start, until):
    # 首条是初值。起点前未知时，起点的首个已知值也只建立基线。
    left = max(1, bisect_left(rows, start, key=_TIME))
    right = bisect_left(rows, until, key=_TIME)
    if rows[left - 1][1] is None:
        left += 1
    initial = rows[left - 1][1]
    while left < right and rows[left][1] == initial:
        left += 1
    if left < right and rows[left][0] == start:
        initial = rows[left][1]
    edges = (rows[i] for i in range(left, right) if rows[i][1] != rows[i - 1][1])
    return initial, edges


def _difference(at, kind, expected, actual):
    return dict(atUs=at, kind=kind, expected=expected, actual=actual)


def _state(expected, active, edges, actual):
    state = 'on' if actual['initial'] == active else 'off'
    actual['state'] = state
    diff = None if state == expected else _difference(actual['fromUs'], 'state', expected, state)
    for at, level in edges:
        actual['edgeCount'] += 1
        observed = 'on' if level == active else 'off'
        if observed != state:
            actual['state'] = 'mixed'
        if observed != expected and diff is None:
            diff = _difference(at, 'state', expected, observed)
    return diff


def _bounds(target, tolerance):
    # 用清单的十进制数判定闭区间，避免浮点相减排除恰好压线的周期。
    center, delta = Fraction(str(target)), Fraction(str(tolerance))
    return center - delta, center + delta


def _tail(onset, release, until, shortest, longest, duty):
    # 右端不给周期补边沿。只有任何合规周期都容不下这段脉宽时才报错。
    if duty is not None and shortest <= longest:
        minimum = max(1, ceil(shortest * duty[0] / 100))
        maximum = min(longest - 1, floor(longest * duty[1] / 100))
        width = (until if release is None else release) - onset
        if minimum <= maximum < width:
            return _difference(onset + maximum, 'activeUs', [minimum, maximum], width)
        if release is not None and width < minimum <= maximum:
            return _difference(release, 'activeUs', [minimum, maximum], width)
        if release is not None and duty[0] > 0 and minimum <= width <= maximum:
            # 已见释放沿时，占空比下限也约束下一有效沿的最迟时刻。
            longest = min(longest, floor(100 * width / duty[0]))
    if onset + longest < until:
        return _difference(onset + longest, 'timeout', 'activeEdge', None)
    return None


def _oscillation(r, active, edges, actual):
    low, high = _bounds(r['frequencyHz'], r['hzTolerance'])
    shortest, longest = ceil(1_000_000 / high), floor(1_000_000 / low)
    duty = _bounds(r['dutyPercent'], r['dutyTolerance']) if 'dutyPercent' in r else None

    start, until = actual['fromUs'], actual['untilUs']
    actual.update(periodsUs=[], activeUs=[], frequencyHz=None, dutyPercent=None, firstActiveEdgeUs=None)
    count = elapsed = driven = 0
    onset = release = previous = diff = None
    for at, level in edges:
        actual['edgeCount'] += 1
        if at == previous and diff is None:
            diff = _difference(at, 'pulseWidthUs', '>0', 0)
        previous = at
        if level != active:
            release = at
            continue
        if onset is None:
            actual['firstActiveEdgeUs'] = at
            if at - start > longest and diff is None:
                diff = _difference(start + longest, 'timeout', 'activeEdge', None)
            onset, release = at, None
            continue
        period, width = at - onset, release - onset
        onset, release = at, None
        if not 0 < width < period:
            continue  # 同刻反转已记录偏差，不计为有宽度的周期。
        count += 1
        elapsed += period
        driven += width
        if count <= _SAMPLE_LIMIT:
            actual['periodsUs'].append(period)
            actual['activeUs'].append(width)
        if diff is None:
            if not shortest <= period <= longest:
                diff = _difference(at, 'frequencyHz', r['frequencyHz'], 1_000_000 / period)
            elif duty is not None and not duty[0] <= Fraction(100 * width, period) <= duty[1]:
                diff = _difference(at, 'dutyPercent', r['dutyPercent'], 100 * width / period)

    actual.update(cycleCount=count, omittedCycles=max(0, count - _SAMPLE_LIMIT), lastActiveEdgeUs=onset,
                  tailUs=None if onset is None else until - onset)
    if elapsed:
        actual.update(frequencyHz=count * 1_000_000 / elapsed, dutyPercent=100 * driven / elapsed)
    if diff is not None:
        return diff
    if not actual['edgeCount']:
        return _difference(start, 'noDrive', 'oscillation', actual['initial'])
    if onset is not None:
        return _tail(onset, release, until, shortest, longest, duty)
    if start + longest < until:
        return _difference(start + longest, 'timeout', 'activeEdge', None)
    return None


def evaluate(d, r, start, until, waves):
    """公用层已核实 [start, until) 的覆盖和电平，按原始端点名取波形。"""
    initial, edges = _window(waves[d['pin']], start, until)
    actual = dict(fromUs=start, untilUs=until, pin=d['pin'], active=d['active'], initial=initial, edgeCount=0)
    active = int(d['active'] == 'high')
    if 'state' in r:
        diff = _state(r['state'], active, edges, actual)
    else:
        diff = _oscillation(r, active, edges, actual)
    if diff is not None:
        return dict(status='fail', actual=actual, firstDifference=diff)
    if 'state' not in r and actual['cycleCount'] < 2:
        return dict(status='untested', actual=actual, reason='至少需要两个由实测有效沿界定的完整周期')
    return dict(status='pass', actual=actual)
