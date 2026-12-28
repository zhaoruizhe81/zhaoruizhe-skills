"""Recompute actuator, tool, and local behavior contracts from sampled state."""

import math

from planning import require

from .assembly import InterpolationError, pose
from .controller import difference
from .limits import within


def measure(a, frames, check, *, measured=False):
    kind = check['kind']
    last = frames[-1]
    signal = check.get('signal')
    tool = check.get('tool')
    tol = check.get('tolerance')
    if kind == 'at':
        actual = difference(last['tools'][tool], check['target'])
        ok = actual <= tol
    elif kind == 'visits':
        actual = []
        for row in frames:
            goal = check['targets'][len(actual)]
            if difference(row['tools'][tool], goal) <= tol:
                actual.append(row['t'])
                if len(actual) == len(check['targets']):
                    break
        ok = len(actual) == len(check['targets'])
    elif kind == 'duration':
        actual = last['t'] - frames[0]['t']
        ok = actual <= check['maximum'] + 1e-9
    elif kind == 'axis':
        actual = last['q'][a.names.index(check['joint'])]
        ok = within(actual, check['value'], tol)
    elif kind == 'signal':
        actual = last['signals'][signal]
        ok = actual is check['value']
    elif kind == 'pulse':
        actual = []
        opened = None
        for left, right in zip(frames, frames[1:]):
            if left['signals'][signal] != right['signals'][signal]:
                if right['signals'][signal]:
                    opened = right['t']
                elif opened is not None:
                    actual.append(right['t'] - opened)
                    opened = None
        ok = (
            not frames[0]['signals'][signal]
            and opened is None
            and len(actual) == check['count']
            and min(actual) >= check['minimum'] - 1e-9
        )
    elif kind == 'interlock':
        # A falling edge only ends the hold at the right boundary of the interval.
        actual = None
        worst = None
        for i, row in enumerate(frames):
            if not row['signals'][signal]:
                continue
            error = difference(row['tools'][tool], check['target'])
            if actual is None or error > actual:
                actual, worst = error, row['t']
            if i + 1 == len(frames) or row['q'] == frames[i + 1]['q']:
                continue
            right = frames[i + 1]
            dt = right['t'] - row['t']
            try:
                for f, world, _ in a.segment(tool, row['q'], right['q'], dt, measured=measured):
                    error = difference(pose(world), check['target'])
                    if error > actual:
                        actual, worst = error, row['t'] + f * dt
            except InterpolationError as exc:
                if not measured:
                    raise
                # A physical stop still needs its original fault and all measured steps.
                return dict(ok=False, check=check, actual=None, status='unresolved',
                            interval=[row['t'], right['t']], detail=str(exc))
        ok = actual is not None and actual <= tol
        return dict(ok=ok, check=check, actual=actual, worst_at=worst)
    else:
        raise ValueError(f'未知验收项 {kind}')
    return dict(ok=bool(ok), check=check, actual=actual)


def inspect(a, p, tr):
    frames = tr['frames']
    dt = p['dt']
    require(frames and tr['dt'] == dt and frames[0]['q'] == a.home, '缺少初始关节或时钟不符')
    peak = [0.0] * len(a.names)
    for i, row in enumerate(frames):
        require(abs(row['t'] - i * dt) < 1e-9 and row['t'] <= p['timeout'] + 1e-9, f'第 {i} 帧时钟异常')
        q = row['q']
        require(
            len(q) == len(a.names) and all(type(v) in (int, float) and math.isfinite(v) for v in q),
            '关节记录缺失',
        )
        for j, (lo, hi) in enumerate(a.limits):
            require(lo - 1e-9 <= q[j] <= hi + 1e-9, f'第 {i} 帧 {a.names[j]} 关节越界')
            if i:
                rate = abs(q[j] - frames[i - 1]['q'][j]) / dt
                require(rate <= a.speeds[j] * (1 + 1e-6) + 1e-9, f'第 {i} 帧 {a.names[j]} 关节超速')
                peak[j] = max(peak[j], rate)
        require(
            sorted(row['signals']) == p['signals']
            and all(type(v) is bool for v in row['signals'].values()),
            '信号采样缺失',
        )
        for g in row['guards']:
            require(within(q[g['joint']], g['value'], g['tolerance']), '关节联锁未满足')
        tools = a.fk(q)[1]
        require(row['tools'].keys() == tools.keys(), '工具集合不符')
        for tool, world in tools.items():
            require(
                difference(row['tools'][tool], pose(world)) < 1e-8, f'第 {i} 帧 {tool} 位姿与正解不符'
            )
    checks = []
    for call in tr['calls']:
        local = frames[call['start'] : call['end'] + 1]
        for c in call['checks']:
            checks.append(
                dict(
                    measure(a, local, c),
                    module=call['name'],
                    task=call['task'],
                    start=call['start'],
                    end=call['end'],
                    **({'site': call['site']} if 'site' in call else {}),
                )
            )
    for c in p['checks']:
        checks.append(measure(a, frames, c))
    tool_peaks = {}
    for event in tr['events']:
        require(0 <= event['start'] <= event['end'] < len(frames), '事件引用未提交帧')
        if event['op'] not in ('line', 'move'):
            continue
        s = event['action']
        tool = s['tool']
        rows = frames[event['start'] : event['end'] + 1]
        start = rows[0]['tools'][tool]
        goal = s['target']
        require(difference(rows[-1]['tools'][tool], goal) <= 1e-4, f'{tool} 末点误差超限')
        for i, (left, right) in enumerate(zip(rows, rows[1:])):
            for fraction, world, speed in a.segment(tool, left['q'], right['q'], dt):
                at = left['t'] + fraction * dt
                tool_peaks[tool] = max(tool_peaks.get(tool, 0), speed)
                require(
                    speed <= s['speed'] * (1 + 1e-6) + 1e-9,
                    f'{tool} 在 {at:.6f}s 末端超速 {speed:.8g} m/s',
                )
                if s['op'] == 'line':
                    center = [
                        x + (y - x) * ((i + fraction) / (len(rows) - 1)) for x, y in zip(start, goal[:3])
                    ]
                    if len(goal) == 6:
                        center.extend(start[3:])
                    require(
                        difference(pose(world), center) <= 0.0005 + 2e-9, f'{tool} 在 {at:.6f}s 偏离直线'
                    )
    failure = tr['first_unmet']
    if not failure:
        bad = next((c for c in checks if not c['ok']), None)
        if bad:
            failure = dict(bad, reason='任务或能力包的实测判据未通过')
    return dict(
        ok=tr['ok'] and failure is None,
        first_unmet=failure,
        checks=checks,
        duration=frames[-1]['t'],
        frames=len(frames),
        max_rates=dict(zip(a.names, peak)),
        max_tcp_speeds=tool_peaks,
    )
