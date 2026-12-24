"""从保存的端口波形、动作和 P1 读记录复判离线场景。所有时间比较均用整数微秒。"""

import re
from bisect import bisect_left, bisect_right
from operator import itemgetter


_time = itemgetter(0)


def _byte(value):
    if isinstance(value, str) and re.fullmatch('[0-9A-Fa-f]{2}', value):
        return value.upper()
    return None


def _wave(rows, end):
    """保留同刻事件的原始顺序。未知区间用 None 截断上一个已知电平。"""
    events = []
    previous = 0
    for t, raw in rows or ():
        if type(t) is not int or t < previous:
            return []
        if t > end:
            break
        previous = t
        value = _byte(raw)
        if not events or events[-1][1] != value:
            events.append([t, value])
    return events


def _actions(requested, observed, end):
    anchors, missing = [], []
    for index, action in enumerate(requested):
        record = observed[index] if index < len(observed) else None
        t = record.get('atUs') if record else None
        valid = type(t) is int and 0 <= t <= end
        if valid and record.get('confirmed') is True:
            anchors.append(t)
        else:
            # 请求时刻只用于界定证据缺口，不用来替代实测起点。
            missing.append((t if valid else action['atMs'] * 1000, index))
            anchors.append(None)
    return anchors, min(missing, default=None)


def _coverage(trace, start, until):
    windows = []
    for lo, hi in sorted(trace.get('readWindows') or ()):
        lo, hi = max(start, lo), min(trace['endUs'], until, hi)
        if hi <= lo:
            continue
        if windows and lo <= windows[-1][1]:
            windows[-1][1] = max(windows[-1][1], hi)
        else:
            windows.append([lo, hi])
    return windows


def _reads(trace, pins, start, until):
    """读记录不去重。返回从起点起连续可信的观测终点及采样统计。"""
    windows = _coverage(trace, start, until)
    stop = windows[0][1] if windows and windows[0][0] == start else start
    rows = trace.get('reads')
    counts = dict(covered=stop >= until, samples=0, validSamples=0, activeSamples=0,
                  maxConsecutiveActive=0, byValue={})
    if rows is None:
        counts['missingLog'] = True
        return start, counts

    last, run = None, 0
    for t, raw in rows:
        if not start <= t < until or t > trace['endUs']:
            continue
        counts['samples'] += 1
        window = bisect_right(windows, t, key=_time)
        if not window or t >= windows[window - 1][1]:
            continue
        i = bisect_right(pins, t, key=_time)
        pin = pins[i - 1][1] if i else None
        value = _byte(raw)
        if value is None or value != pin:
            counts.setdefault('firstConflict', dict(atUs=t, pin=pin, read=value))
            stop = min(stop, t)
            last, run = None, 0
            continue
        counts['validSamples'] += 1
        by_value = counts['byValue']
        by_value[value] = by_value.get(value, 0) + 1
        keys = (int(value, 16) ^ trace.get('released', 255)) & trace.get('readMask', 0x0F)
        if keys:
            counts['activeSamples'] += 1
            run = run + 1 if (window, keys) == last else 1
            counts['maxConsecutiveActive'] = max(counts['maxConsecutiveActive'], run)
        last = (window, keys)
    return stop, counts


def _difference(kind, t, expected, actual, **detail):
    mask = int(expected, 16) ^ int(actual, 16)
    return dict(kind=kind, atUs=t, expected=expected, actual=actual,
                differentBits=[bit for bit in range(8) if mask & (1 << bit)], **detail)


def _holds(rule, actual, gaps):
    start, events = actual['fromUs'], actual['events']
    if not events or events[0][0] > start:
        events = [[start, actual['initial']], *events]
    for t, value in events:
        if value is None:
            gaps.append(f'{t} µs 电平未知')
        elif value != rule['holds']:
            return _difference('holds', t, rule['holds'], value)
    return None


def _measure(rule, actual, edges, stop):
    actual.update(firstResponseUs=edges[0][0] - actual['fromUs'] if edges else None,
                  intervalsUs=[b[0] - a[0] for a, b in zip(edges, edges[1:])],
                  tailUs=min(stop, actual['observedUntilUs']) - edges[-1][0] if edges else None)
    cycle = rule.get('cycleSteps')
    if cycle:
        # 节拍超限仍可量出周期。只统计值序列正确、回到起点的完整圈数。
        periods = []
        for i, ((t, value), target) in enumerate(zip(edges, rule['sequence'])):
            if value != target:
                break
            if i and i % cycle == 0:
                periods.append(t - edges[i - cycle][0])
        elapsed = sum(periods)
        actual.update(periodsUs=periods, frequencyHz=len(periods) * 1_000_000 / elapsed if elapsed else None)


def _sequence(rule, actual, stop, gaps):
    start, level = actual['fromUs'], actual['initial']
    expected = rule['sequence']
    if level is None:
        gaps.append(f'{start} µs 缺少已知的起始电平')
        return None
    # 未知段内的变化次数不可知，恢复后的首个读数不能当成下一步。
    edges = actual['events']
    for i, (t, value) in enumerate(edges):
        if value is None:
            stop = t
            gaps.append(f'{t} µs 电平未知')
            edges = edges[:i]
            break
    _measure(rule, actual, edges, stop)

    previous = start
    for i, target in enumerate(expected):
        if i == 0:
            earliest, latest = start, start + rule['firstWithinMs'] * 1000
        else:
            nominal = previous + rule['stepMs'] * 1000
            tolerance = rule['toleranceMs'] * 1000
            earliest, latest = nominal - tolerance, nominal + tolerance
        if i >= len(edges) or edges[i][0] > latest:
            if latest >= stop:
                gaps.append(f'未观测到第 {i + 1} 步的最晚允许时刻 {latest} µs')
                return None
            return _difference('timeout', latest, target, level, stepIndex=i)
        t, value = edges[i]
        if value != target:
            return _difference('sequence', t, target, value, stepIndex=i)
        if t < earliest:
            return _difference('early', t, level, value, stepIndex=i, earliestUs=earliest)
        previous, level = t, value
    if len(edges) > len(expected):
        t, value = edges[len(expected)]
        return _difference('extra', t, level, value, stepIndex=len(expected))
    # 序列已完成，未知段之后的已知电平仍可直接检验末值是否保持。
    for t, value in actual['events'][len(edges):]:
        if value is not None and value != level:
            return _difference('holds', t, level, value)
    return None


def _evaluate_one(index, rule, duration, trace, end, waves, anchors, missing):
    signal = rule['signal']
    anchor = rule.get('afterAction')
    start = rule['fromMs'] * 1000 if anchor is None else anchors[anchor]
    until = rule.get('untilMs', duration) * 1000
    actual = dict(fromUs=start, untilUs=until)
    item = dict(index=index, signal=signal, expected=rule, actual=actual, status='untested')
    if start is None:
        return dict(item, reason=f'动作 {anchor} 未证实')
    if start >= until or start > end:
        return dict(item, reason='未覆盖断言起点')

    # endUs 是最后一次实测的时刻。断言右端及第一个证据缺口均不属于可信区间。
    gaps = []
    stop = min(until, end + 1)
    if end < until:
        gaps.append(f'轨迹在 {end} µs 截断')
    if missing and missing[0] < until and (trace.get('generic') or signal == 'U1.P3' or anchor is not None):
        stop = min(stop, missing[0])
        gaps.append(f'动作 {missing[1]} 未证实')
    if rule.get('requireReads'):
        read_end, actual['reads'] = _reads(trace, waves[trace.get('readPort', 'U1.P1')], start, until)
        if read_end < until:
            stop = min(stop, read_end)
            gaps.append(f'{read_end} µs 起缺少可信的 P1 读取证据')
    if start < stop:
        wave = waves[signal]
        left = bisect_left(wave, start, key=_time)
        if start == 0 and wave and wave[0][0] == 0:
            left = 1  # 只有首条复位记录是初值，后续同刻变化仍参与判定。
        right = bisect_left(wave, stop, key=_time)
        actual.update(initial=wave[left - 1][1] if left else None,
                      events=wave[left:right], observedUntilUs=min(stop, end))
        if 'holds' in rule:
            diff = _holds(rule, actual, gaps)
        else:
            diff = _sequence(rule, actual, stop, gaps)
        if diff:
            item.update(status='fail', firstDifference=dict(diff, index=index, signal=signal))
        elif not gaps:
            item['status'] = 'pass'
    if gaps:
        item['reason'] = '，'.join(gaps)
    return item


def evaluate(scenario: dict, trace: dict) -> dict:
    """复判已校验的场景。只依据实测时间和有效边沿，偏差同刻时保留声明顺序。"""
    end = trace.get('endUs')
    if type(end) is not int:
        end = -1
    signals = trace.get('signals') or {}
    from .peripherals import endpoints, evaluate_one
    devices = trace.get('devices', {})
    names = {trace.get('readPort', 'U1.P1')}
    for rule in scenario['expect']:
        if 'peripheral' in rule:
            names.update(endpoints(devices[rule['peripheral']]))
        else:
            names.add(rule['signal'])
    waves = {name: _wave(signals.get(name), end) for name in names}
    anchors, missing = _actions(scenario.get('actions', []), trace.get('actions') or [], end)
    items = [evaluate_one(i, rule, devices, waves, end, missing) if 'peripheral' in rule else
             _evaluate_one(i, rule, scenario['durationMs'], trace, end, waves, anchors, missing)
             for i, rule in enumerate(scenario['expect'])]
    first = min((item['firstDifference'] for item in items if item['status'] == 'fail'),
                key=itemgetter('atUs'), default=None)
    status = 'untested'
    if first:
        status = 'fail'
    elif items and all(item['status'] == 'pass' for item in items):
        status = 'pass'
    return dict(status=status, assertions=items, firstDifference=first)
