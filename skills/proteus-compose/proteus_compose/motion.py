"""从标量 VCD 独立解码 8N1 和正交反馈，复核 F401 关节实验。时间单位为 ps。"""

from bisect import bisect_right
from operator import itemgetter
import re


_TIME = itemgetter(0)
_MS = 1_000_000_000
_SECOND = 1000 * _MS
_RX_STOP = 19 * _SECOND // (2 * 9600)
_PERIOD = 10 * _MS
_QUIET = 10 * _PERIOD


def _binary(rows, name):
    edges = []
    last = -1
    for t, level in rows:
        if type(t) is not int or t <= last:
            raise ValueError(f'{name} 时间戳异常 @ {t} ps')
        last = t
        if not edges and level in ('z', 'x'):
            continue
        if level not in ('0', '1'):
            raise ValueError(f'{name} 电平未知 @ {t} ps')
        if not edges or edges[-1][1] != int(level):
            edges.append((t, int(level)))
    if not edges:
        raise ValueError(f'{name} 缺少有效电平')
    return edges


def _at(rows, t):
    return _last(rows, t)[1]


def _last(rows, t):
    i = bisect_right(rows, t, key=_TIME) - 1
    if i < 0:
        raise ValueError(f'{t} ps 时缺少有效初值')
    return rows[i]


def uart(rows, baud=9600) -> list[tuple[int, int]]:
    """从空闲高电平后的下降沿同步，在各位中心采样，返回起始时刻和字节。"""
    if type(baud) is not int or not 0 < baud <= _SECOND:
        raise ValueError('波特率须为正整数且位宽至少 1 ps')
    edges = _binary(rows, 'UART')
    centers = [(2 * i + 1) * _SECOND // (2 * baud) for i in range(10)]
    frames = []
    stop = -1
    for t, bit in edges[1:]:
        if bit or t <= stop or _at(edges, t + centers[0]):
            continue
        stop = t + centers[-1]
        if not _at(edges, stop):
            raise ValueError(f'UART 停止位错误，起始沿 @ {t} ps')
        value = sum(_at(edges, t + dt) << i for i, dt in enumerate(centers[1:9]))
        frames.append((t, value))
    return frames


def quadrature(a, b) -> list[tuple[int, int]]:
    """首个有效 AB 对定为零。A 超前 B 为正，四个格雷码状态各计一步。"""
    a, b = _binary(a, 'A'), _binary(b, 'B')
    start = max(a[0][0], b[0][0])
    cycle = ((0, 0), (1, 0), (1, 1), (0, 1))
    phase = cycle.index((_at(a, start), _at(b, start)))
    positions = [(start, 0)]
    # 同刻两相跳变须合并判错，不能按通道遍历顺序虚构两个单步。
    for t in sorted({t for rows in (a, b) for t, _ in rows if t > start}):
        now = cycle.index((_at(a, t), _at(b, t)))
        step = (now - phase) % 4
        if step == 2:
            raise ValueError(f'AB 非法转换 {cycle[phase]} → {cycle[now]} @ {t} ps')
        positions.append((t, positions[-1][1] + (1 if step == 1 else -1)))
        phase = now
    return positions


_QUERY = re.compile(r'(RUN|MAX|MIN) POS (-?\d+) TURN (-?\d+) DEG (\d+) '
                    r'SET (-?\d+) PWM (-?\d+) ADC (\d+)')
_DIRECTION = {1: ('FWD', 'REV', 'MAX'), -1: ('REV', 'FWD', 'MIN')}


def _requests(rows):
    # 中断收完最后一字节后才能处理。Q 无需换行，角度须等到 CR 或 LF。
    pending = ''
    for start, byte in uart(rows):
        ch = chr(byte).upper()
        ready = start + _RX_STOP
        if ch == 'Q' and not pending:
            yield ready, 'Q'
        elif ch in '\r\n':
            if pending:
                if not re.fullmatch(r'[+-]?[0-9]+', pending) or abs(int(pending)) > 1080:
                    raise ValueError(f'RX 角度命令异常 {pending!r}')
                yield ready, int(pending)
                pending = ''
        else:
            pending += ch
    if pending:
        raise ValueError(f'RX 命令未结束 {pending!r}')


def _lines(rows):
    line = bytearray()
    for t, byte in uart(rows):
        if not line:
            start = t
        line.append(byte)
        if byte == 10:
            yield start, line.decode('ascii').rstrip('\r\n')
            line.clear()
    if line:
        raise ValueError('TX 应答未结束')


def _between(rows, start, end):
    return rows[bisect_right(rows, start, key=_TIME):bisect_right(rows, end, key=_TIME)]


def _held(rows, level, start, end):
    return _at(rows, start) == level and not _between(rows, start, end)


def _press(pins, name):
    edges = [t for t, v in pins[name][1:] if not v]
    if len(edges) != 1:
        raise ValueError(f'{name} 预期按下一次，实测 {len(edges)} 次')
    return edges[0]


def _brake(pins, name, at, drive):
    # SysTick 在按下后 1 ms 内清方向，PWM 还需等一次定时器更新。
    if not _at(pins[drive], at):
        raise ValueError(f'{name} 按下时 {drive} 未驱动')
    changes = _between(pins[drive], at, at + 12 * _MS // 10)
    if not changes or not _held(pins[name], 0, at, changes[0][0]):
        raise ValueError(f'{name} 未在按下后一个节拍制动')
    brake = changes[0][0]
    if (_at(pins['FWD'], brake) or _at(pins['REV'], brake)
            or not _at(pins['PWM'], brake + 11 * _MS // 10)):
        raise ValueError(f'{name} 制动时桥输入或使能异常')
    return brake


def _query(match, ready, t, position):
    state = match[1]
    pos, turn, deg, target, pwm, adc = map(int, match.groups()[1:])
    if (turn, deg) != divmod(pos, 360):
        raise ValueError(f'TX 圈数或余角错误 @ {t} ps，POS {pos} TURN {turn} DEG {deg}')
    # query() 先取 pos 再格式化。只接受发出首字节前短时间内实际出现过的位置。
    # 稳态没有边沿，区间自然收紧为完全相等，不给固定 ±1 的误差豁免。
    start = max(ready, t - 2 * _MS)
    values = [_at(position, start)] + [x for _, x in _between(position, start, t)]
    if pos not in values:
        raise ValueError(f'TX POS {pos} 与 AB {min(values)}…{max(values)} 不符 @ {t} ps')
    return dict(txPs=t, rxPs=ready, state=state, pos=pos, turn=turn, deg=deg, target=target,
                pwm=pwm, adc=adc, ab=values[-1], delta=pos - values[-1],
                sampleFromPs=start, moving=pwm != 0 or bool(_between(position, t - _PERIOD, t)))


def _dialogue(signals, position, zero, first_step=False):
    requests = iter(_requests(signals['RX']))
    queries, moves, limits = [], [], {}
    blocked = None
    target = 0
    for t, text in _lines(signals['TX']):
        if text in ('JOINT 9600  Q C R / ANGLE', 'NO VALID FRAME  SEEK HOME K1', 'HOME ZERO SAVED'):
            continue
        if text in ('MIN STOP', 'MAX STOP'):
            name = text[:3]
            if not moves or blocked or name in limits:
                raise ValueError(f'{text} 缺少对应运动')
            blocked = name
            limits[name] = dict(stopPs=t, retries=[])
            moves[-1]['limit'] = name
            continue
        ready, command = next(requests, (None, None))
        if ready is None or not zero < ready <= t:
            raise ValueError(f'TX 缺少先行 RX 命令 @ {t} ps，{text!r}')
        if text == 'LIMIT BLOCK':
            if not blocked or command == 'Q' or ready <= limits[blocked]['stopPs']:
                raise ValueError('LIMIT BLOCK 缺少先行限位和角度命令')
            sign = 1 if blocked == 'MAX' else -1
            x = _at(position, ready)
            if (command - x) * sign <= 0:
                raise ValueError(f'{blocked} 再给定 {command} 未指向受限方向，AB {x}')
            limits[blocked]['retries'].append(dict(rxPs=ready, target=command, ab=x, blockPs=t))
            continue
        match = _QUERY.fullmatch(text)
        if not match:
            raise ValueError(f'TX 应答异常 @ {t} ps，{text!r}')
        q = _query(match, ready, t, position)
        q['command'] = command
        queries.append(q)
        if command != 'Q':
            if blocked and (command - q['pos']) * (1 if blocked == 'MAX' else -1) >= 0:
                raise ValueError(f'{blocked} 同向再给定 {command} 未被拦截')
            blocked = None
            target = command
            moves.append(dict(rxPs=ready, target=target, start=q['pos']))
        if q['state'] != (blocked or 'RUN') or (not blocked and q['target'] != target):
            raise ValueError(f'TX 状态或 SET 与 RX 给定不符 @ {t} ps')
        if first_step and len(queries) == 2:
            return queries, moves, limits
    if next(requests, None) is not None:
        raise ValueError('RX 命令缺少 TX 应答')
    return queries, moves, limits


def _check_limit(pins, position, move, limit, end, queries):
    name = move['limit']
    drive, _, expected = _DIRECTION[move['direction']]
    press = _press(pins, name)
    if name != expected or not move['rxPs'] < press < limit['stopPs'] < end:
        raise ValueError(f'{name} 限位与运动或 STOP 时序不符')
    brake = _brake(pins, name, press, drive)
    if brake > limit['stopPs'] or not _held(pins[drive], 0, brake, end):
        raise ValueError(f'{name} 限位后仍向 {drive} 驱动')
    if not limit['retries']:
        raise ValueError(f'{name} 缺少同向再给定和 LIMIT BLOCK')
    x = _at(position, brake)
    limit.update(pressPs=press, brakePs=brake, ab=x)
    for q in queries:
        if q['state'] == name and (q['target'] != x or q['pwm'] * move['direction'] > 0):
            raise ValueError(f'{name} 限位后 SET 或 PWM 与制动位置 {x} 不符')
    return press


def _braked_since(pins, end):
    bridge = [_last(pins[n], end) for n in ('FWD', 'REV', 'PWM')]
    if [v for _, v in bridge] != [0, 0, 1]:
        return None
    return max(t for t, _ in bridge)


def _settled(pins, position, move, end, queries):
    target = move['target']
    brake = _braked_since(pins, end)
    if brake is None:
        raise ValueError(f'目标 {target} 未保持双低制动和 PWM 高使能')
    last_edge, pos = _last(position, end)
    stable = max(last_edge, brake)
    for q in queries:
        t = q['txPs']
        if not (move['rxPs'] < q['rxPs'] <= t < end and q['command'] == 'Q'
                and q['pwm'] == 0 and q['pos'] == pos and abs(pos - target) <= 1
                and not q['moving'] and stable + _PERIOD <= end):
            continue
        query_brake = _braked_since(pins, t)
        if query_brake is None or query_brake + _PERIOD > t:
            continue
        # 实采存在 Q 后惯性越出死区的情形。须看见反向纠偏、再次制动，
        # 并由下一给定的自动回显独立确认末位置，不能据首次 Q 推断已稳定。
        if stable > t:
            drift = _between(position, t, end)
            if (not drift or abs(drift[0][1] - target) <= 1
                    or not any(r['rxPs'] == end and r['pos'] == pos and not r['moving']
                               for r in queries)):
                continue
            drive, opposite, _ = _DIRECTION[1 if drift[0][1] < target else -1]
            changes = _between(pins[drive], t, end)
            if (not _held(pins[opposite], 0, t, end) or len(changes) != 2
                    or not drift[0][0] < changes[0][0] < last_edge):
                continue
            pulses, _ = _drive(pins, position, drift[0][0], end, 1 if drive == 'FWD' else -1)
            move.update(correction=dict(driftPs=drift[0][0], pos=drift[0][1], drive=drive,
                                        drivePs=changes[0][0], pulses=pulses))
        errors = ((x - target) * move['direction']
                  for _, x in _between(position, move['rxPs'], end))
        move.update(queryPs=t, brakePs=brake, settledPs=stable, pos=pos, error=pos - target,
                    overshoot=max(0, max(errors, default=0)), stableDurationPs=end - stable)
        return max(t, stable)
    raise ValueError(f'目标 {target} 未核实稳态 Q、±1° 到位和制动')


def _measurement(signals):
    names = ('PWM', 'FWD', 'REV', 'HOME', 'MIN', 'MAX')
    for name in (*names, 'A', 'B', 'TX', 'RX'):
        if not signals.get(name):
            raise ValueError(f'缺少 {name} 通道')
    pins = {n: _binary(signals[n], n) for n in names}
    raw = quadrature(signals['A'], signals['B'])
    if {x % 4 for _, x in raw} != {0, 1, 2, 3}:
        raise ValueError('AB 缺相或没有走完一个正交周期')
    zero = _brake(pins, 'HOME', _press(pins, 'HOME'), 'REV')
    origin = _at(raw, zero)
    position = [(t, x - origin) for t, x in raw]
    return pins, position, zero, origin


def _drive(pins, position, start, until, sign):
    drive, opposite, _ = _DIRECTION[sign]
    pulses = sum(v and _at(pins[drive], t) and not _at(pins[opposite], t)
                 for t, v in _between(pins['PWM'], start, until))
    delta = _at(position, until) - _at(position, start)
    if pulses < 2 or sign * delta <= 0:
        raise ValueError(f'{drive} 运动缺少 PWM 或 AB 方向错误 @ {start} ps')
    return pulses, delta


def review_motion(signals) -> dict:
    """核验一次 HOME、双向多圈到位及 MAX/MIN 同向再给定。失败抛 ValueError。"""
    pins, position, zero, origin = _measurement(signals)
    queries, moves, limits = _dialogue(signals, position, zero)
    if set(limits) != {'MAX', 'MIN'}:
        raise ValueError('缺少双向限位 STOP 应答')
    end_ps = max(rows[-1][0] for rows in signals.values() if rows)
    settled = []
    for i, move in enumerate(moves):
        start = move['rxPs']
        end = moves[i + 1]['rxPs'] if i + 1 < len(moves) else end_ps
        sign = 1 if move['target'] > move['start'] else -1
        move['direction'] = sign
        if 'limit' in move:
            until = _check_limit(pins, position, move, limits[move['limit']], end, queries)
        else:
            until = _settled(pins, position, move, end, queries)
            settled.append(move)
        pulses, delta = _drive(pins, position, start, until, sign)
        move.update(pulses=pulses, displacement=delta, untilPs=until)
    if {m['direction'] for m in settled} != {-1, 1}:
        raise ValueError('缺少正反向闭环到位证据')
    low, high = min(m['pos'] for m in settled), max(m['pos'] for m in settled)
    if not low < 0 < high or high - low < 720:
        raise ValueError('缺少跨零、双向多圈到位证据')
    return dict(function='pass', zeroPs=zero, zeroRaw=origin, edges=len(position) - 1,
                span=high - low, queries=queries, moves=moves, limits=limits)


def _step_input(signals):
    pins, position, zero, origin = _measurement(signals)
    queries, moves, limits = _dialogue(signals, position, zero, first_step=True)
    if (len(moves) != 1 or limits or len(queries) != 2 or queries[1]['command'] != 'Q'
            or queries[0]['command'] == 'Q'):
        raise ValueError('阶跃需要先给定角度，再以 Q 及其应答确认观察窗口')
    start = queries[0]['rxPs']
    end = queries[1]['rxPs'] - _RX_STOP
    if (not _at(pins['HOME'], start) or end - start < _QUIET or queries[0]['txPs'] >= end
            or not all(_held(pins[n], 1, zero, end) for n in ('MIN', 'MAX'))):
        raise ValueError('阶跃窗口不足、HOME 未释放或触发限位')
    return pins, position, dict(zeroPs=zero, zeroRaw=origin, homePs=_press(pins, 'HOME'),
                                releasePs=_last(pins['HOME'], start)[0], rxPs=start,
                                target=queries[0]['target'], qPs=end, queries=queries)


def _reversals(signs):
    last = changes = 0
    for sign in signs:
        if sign:
            if last and sign != last:
                changes += 1
            last = sign
    return changes


def _step_metrics(pins, position, result, end):
    start, target = result['rxPs'], result['target']
    initial = _at(position, start)
    if abs(target - initial) <= 1:
        raise ValueError('阶跃起点已在目标死区')
    direction = 1 if target > initial else -1
    pulses, delta = _drive(pins, position, start, end, direction)
    path = [(start, initial), *_between(position, start, end)]
    peak_at, peak = max(path, key=lambda row: direction * row[1])
    last, pos = path[-1]
    axes = ('FWD', 'REV')
    times = sorted({start, *(t for n in axes for t, _ in _between(pins[n], start, end))})
    drive = [_at(pins['FWD'], t) - _at(pins['REV'], t) for t in times]
    reversals = _reversals(b[1] - a[1] for a, b in zip(path, path[1:]))
    # 相同截止时刻向前看十个调节周期。末段不足时只能给出截尾观测。
    brake = _braked_since(pins, end)
    quiet = end - max(brake, last) if brake is not None else 0
    settled = abs(pos - target) <= 1 and quiet >= _QUIET
    result.update(start=initial, pos=pos, error=pos - target, displacement=delta, pulses=pulses,
                  peak=peak, peakPs=peak_at, overshoot=max(0, direction * (peak - target)),
                  reversals=reversals, driveReversals=_reversals(drive), brakePs=brake,
                  quietPs=quiet, settled=settled, settlingTimePs=end - quiet - start if settled else None)


def review_steps(baseline, no_i, constant) -> dict:
    """同一 HOME、给定和观察窗口内比较三条轨迹，未稳定的组仍保留实测值。

    起点为角度命令的停止位中心，截止于最早 Q 的起始沿。稳定要求末位置在
    ±1° 内、双低制动且 AB 静止至少 100 ms。可见差异按 10 ms 节拍及末值判读。
    """
    groups = {name: _step_input(s) for name, s in
              (('baseline', baseline), ('no_i', no_i), ('constant', constant))}
    base = groups['baseline'][2]
    start = base['rxPs']
    end = min(r['qPs'] for _, _, r in groups.values())
    samples = [*range(start, end, _PERIOD), end]
    differences = {}
    for name, (pins, position, result) in groups.items():
        if any(result[k] != base[k] for k in ('homePs', 'releasePs', 'rxPs', 'target')):
            raise ValueError(f'{name} 的 HOME、给定时间或角度与基线不符')
        _step_metrics(pins, position, result, end)
        if name == 'baseline':
            continue
        deltas = [abs(_at(position, t) - _at(groups['baseline'][1], t)) for t in samples]
        changed = [key for key in ('start', 'pos', 'overshoot', 'reversals', 'driveReversals', 'settled')
                   if result[key] != base[key]]
        if (result['settled'] and base['settled']
                and abs(result['settlingTimePs'] - base['settlingTimePs']) >= _PERIOD):
            changed.append('settlingTimePs')
        maximum = max(deltas)
        differences[name] = dict(visible=bool(maximum or changed), maxSampleDelta=maximum,
                                 maxDeltaPs=samples[deltas.index(maximum)] if maximum else None,
                                 initialDelta=result['start'] - base['start'], changed=changed)
    return dict(startPs=start, endPs=end, samplePeriodPs=_PERIOD, minQuietPs=_QUIET,
                groups={name: r for name, (_, _, r) in groups.items()}, differences=differences)
