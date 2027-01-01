"""低有效矩阵。每次扫描只在行稳定、列反馈完成后采样。"""
from bisect import bisect_right
from operator import itemgetter

from .validation import fields as _fields
from .assertions import _wave


def validate_device(d, path):
    _fields(d, path, ('id', 'type', 'rows', 'columns', 'keys'))
    for field in ('rows', 'columns'):
        if not isinstance(d[field], list) or not 1 <= len(d[field]) <= 8:
            raise ValueError(f'{path}/{field}: 需要 1 至 8 个引脚')
    grid = d['keys']
    if (not isinstance(grid, list) or len(grid) != len(d['rows']) or
            any(not isinstance(r, list) or len(r) != len(d['columns']) for r in grid)):
        raise ValueError(f'{path}/keys: 键名与矩阵尺寸不符')
    names = [name for row in grid for name in row]
    if any(not isinstance(n, str) or not n.strip() for n in names) or len(set(names)) != len(names):
        raise ValueError(f'{path}/keys: 键名须非空且唯一')


def layout(d, mapping):
    result = {'id': d['id'], 'keys': d['keys']}
    for field in ('rows', 'columns'):
        pins = [mapping.pin(s) for s in d[field]]
        if len({pin.port for pin in pins}) != 1:
            raise ValueError(f'{d["id"]}/{field}: 同组扫描线须在同一端口')
        result[field] = [p.mask for p in pins]
        result[field+'Port'] = pins[0].port
    return result


def switches(layout, pressed):
    masks = [0] * len(layout['columns'])
    for row, names in zip(layout['rows'], layout['keys']):
        for j, name in enumerate(names):
            if name in pressed:
                masks[j] |= row
    for i, a in enumerate(masks):
        for b in masks[:i]:
            if a & b and (a | b).bit_count() > 1:
                raise ValueError('矩阵三角多键可能产生鬼键，当前模型不判定该组合')
    return masks


def validate_rule(d, r, path):
    _fields(r, path, ('peripheral', 'fromMs', 'untilMs', 'pressedKeys'))
    names = [n for row in d['keys'] for n in row]
    keys = r['pressedKeys']
    if not isinstance(keys, list) or any(k not in names for k in keys) or len(set(keys)) != len(keys):
        raise ValueError(f'{path}/pressedKeys: 键名重复或不存在')


def _at(wave, t):
    i = bisect_right(wave, t, key=itemgetter(0)) - 1
    return wave[i][1] if i >= 0 else None


def slots(rows, start, until):
    # 端口写入的 VCD 可能比指令结束早 1 µs，下一次取指时列反馈才稳定。
    times = sorted({start, until, *(t for wave in rows for t, _ in wave if start < t < until)})
    for a, b in zip(times, times[1:]):
        if b - a < 2:
            continue
        levels = [_at(wave, a) for wave in rows]
        if None not in levels and levels.count(0) == 1:
            yield levels.index(0), a+1, b


def evaluate(d, r, start, until, waves):
    visits = [0] * len(d['rows'])
    found = set()
    expected = set(r['pressedKeys'])
    for row, a, b in slots([waves[p] for p in d['rows']], start, until):
        visits[row] += 1
        errors = []
        for pin, name in zip(d['columns'], d['keys'][row]):
            wave = waves[pin]
            i = bisect_right(wave, a, key=itemgetter(0)) - 1
            while i < len(wave) and wave[i][0] < b:
                t, level = wave[i]
                if level == 0:
                    found.add(name)
                if (level == 0) != (name in expected):
                    errors.append(dict(atUs=max(t, a), kind='matrixKey', key=name,
                                       expected=name in expected, actual=level == 0))
                    break
                i += 1
        if errors:
            return dict(status='fail', actual=dict(pressedKeys=sorted(found), visits=visits),
                        firstDifference=min(errors, key=itemgetter('atUs')))
    actual = dict(pressedKeys=sorted(found), visits=visits)
    if not all(visits):
        return dict(status='untested', actual=actual, reason='窗口内未逐行完成扫描')
    return dict(status='pass', actual=actual)


def confirm(trace, layout):
    """复判时也从行线、外部驱动和列线恢复动作证据。"""
    records = [a for a in trace['actions'] if a.get('peripheral') == layout['id']]
    for record in records:
        record['confirmed'] = False
        record.pop('sampleUs', None)
    required = {layout['rowsPort'], layout['columnsPort'], 'matrix.external', 'matrix.latch'}
    signals = {name: _wave(trace['signals'].get(name), trace['endUs']) for name in required}
    if any(not wave or wave[0][0] != 0 or any(word is None for _, word in wave)
           for wave in signals.values()):
        return
    def bits(port, mask):
        result = []
        for t, word in signals[port]:
            value = int(bool(int(word, 16) & mask))
            if not result or result[-1][1] != value:
                result.append([t, value])
        return result

    rows = [bits(layout['rowsPort'], mask) for mask in layout['rows']]
    by_key = {}
    for j, row in enumerate(layout['keys']):
        for key, mask in zip(row, layout['columns']):
            by_key[key] = (j, mask)
    next_change = {}
    for record in reversed(records):
        key, t = record.get('key'), record.get('atUs')
        if (not isinstance(key, str) or key not in by_key or type(t) is not int or t < 0
                or record.get('state') not in ('pressed', 'released')):
            continue
        j, mask = by_key[key]
        stop = next_change.get(key, trace['endUs'])
        next_change[key] = t
        level = int(record['state'] == 'released')
        for row, a, b in slots(rows, t, stop):
            if row != j:
                continue
            names = (layout['columnsPort'], 'matrix.external', 'matrix.latch')
            observed = [_at(signals[name], a) for name in names]
            if all(observed) and [int(bool(int(x, 16) & mask)) for x in observed] == [level, level, 1]:
                record.update(confirmed=True, sampleUs=a)
                break
