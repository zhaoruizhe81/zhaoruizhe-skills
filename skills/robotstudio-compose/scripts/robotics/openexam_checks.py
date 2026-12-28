"""Issuer's physical process requirements, evaluated independently of the submitted checks."""

import math
from decimal import Decimal
from types import SimpleNamespace

from planning import require

from . import coupled_checks, process_window, trials_checks
from .behaviors import exact, real, value
from .controller import difference
from .limits import delta, within


EXTRA = {
    'start': 'tool target tolerance', 'load_start': 'load target tolerance',
    'axis_start': 'joint value tolerance', 'stroke': 'joint minimum',
    'hold': 'tool target tolerance seconds', 'load_hold': 'load target tolerance seconds',
    'axis_hold': 'joint value tolerance seconds', 'axis_visits': 'joint values tolerance',
    'contact': 'a b minimum seconds', 'axis_interlock': 'joint value tolerance signal high',
}


def _roles(c):
    for field in ('axis', 'joint', 'tool', 'signal', 'load', 'a', 'b'):
        if field in c:
            yield field, c[field]


def validate(checks, port):
    """Type-check a public interface without supplying any mechanism or program."""
    roles = {k: set() for k in ('axis', 'joint', 'tool', 'signal', 'load', 'a', 'b')}
    for c in checks:
        require(isinstance(c, dict) and isinstance(c.get('kind'), str), '判据须为含 kind 的对象')
        for field, key in _roles(c):
            port(key, body=field in ('a', 'b'))
            roles[field].add(key)
    axes = roles['axis'] | roles['joint']
    interface = SimpleNamespace(names=axes, spec={'tools': roles['tool']})
    for c in checks:
        kind = c['kind']
        if kind == 'window':
            process_window.validate(c)
            if c['metric'] in ('normal', 'speed', 'tracking'):
                require(c['maximum'] >= 0, '非负观测量上界不得为负')
        elif kind in EXTRA:
            exact(c, 'kind ' + EXTRA[kind], kind)
            for field in ('seconds', 'tolerance', 'minimum'):
                if field in c:
                    value('positive', c[field])
            if 'value' in c:
                real(c['value'], kind)
            if 'target' in c:
                value('pose', c['target'])
            if kind == 'axis_visits':
                values = c['values']
                require(isinstance(values, list) and 1 <= len(values) <= 1024, '轴经过点须为 1~1024 个数')
                for x in values:
                    real(x, kind)
            if kind == 'contact':
                require(c['a'] != c['b'], '接触对象须不同')
            if kind == 'axis_interlock':
                value('bool', c['high'])
        else:
            coupled_checks.validate([c], interface, {'signals': roles['signal']}, {'loads': roles['load']})
    _objective(checks)
    return roles


def _distance(a, b):
    if isinstance(a, list):
        return difference(a, b) if len(a) == len(b) else difference(a[:3], b[:3])
    return abs(float(delta(a, b)))


def _objective(checks):
    # A single terminal point can be met by assembling the device at its goal.
    points = {}
    levels = {}
    counts = {}
    physical = False
    for c in checks:
        kind = c['kind']
        if kind in ('contact', 'stroke') or (kind == 'force' and abs(c['value']) > c['tolerance']):
            physical = True
        if kind == 'window':
            if c['metric'] in ('normal', 'force'):
                physical |= c['minimum'] > 0 or c['maximum'] < 0
            if c['metric'] == 'position':
                points.setdefault(('joint', c['axis']), {}).setdefault('windows', []).append(c)
        if kind in ('signal', 'pulse'):
            level = c.get('value', False)
            require(levels.setdefault(c['signal'], level) == level, '输出末态与其他要求冲突')
            if kind == 'pulse':
                require(counts.setdefault(c['signal'], c['count']) == c['count'],
                        f'{c["signal"]} 的完整脉冲次数冲突')
        if kind not in ('axis_start', 'start', 'load_start', 'axis', 'at', 'load', 'axis_hold',
                        'hold', 'load_hold', 'axis_visits', 'visits'):
            continue
        key = next(_roles(c))
        record = points.setdefault(key, {})
        if kind in ('visits', 'axis_visits'):
            goals = c.get('values', c.get('targets'))
            record.setdefault('visits', []).extend((x, c['tolerance']) for x in goals)
        else:
            stage = 'start' if kind.endswith('start') else 'finish'
            point = c.get('value', c.get('target'))
            group = record.setdefault(stage, [])
            for other, tolerance in group:
                require(_distance(point, other) <= tolerance + c['tolerance'], f'{key[1]} 同一时刻的目标冲突')
            group.append((point, c['tolerance']))
    for row in points.values():
        for origin, tol in row.get('start', []):
            for target, radius in row.get('finish', []) + row.get('visits', []):
                physical |= _distance(origin, target) > tol + radius
            for w in row.get('windows', []):
                physical |= origin + tol < w['minimum'] or origin - tol > w['maximum']
    require(physical, '须给同一对象分离的起点与目标、非零行程或非零接触力要求')


def _last_sample(c, step):
    if step is None:
        return None
    # A decimal boundary may be one ULP either side of its physical timestamp.
    i = int(c['end'] / step)
    for j in (i + 1, i, i - 1):
        if process_window.includes(c, j * step):
            return j * step
    raise ValueError('窗口内没有完整物理步')


def _conflict(left, right):
    if left['metric'] == right['metric']:
        if max(left['minimum'], right['minimum']) > min(left['maximum'], right['maximum']):
            return f'{left["metric"]} 工艺窗口上下界冲突'
    elif {left['metric'], right['metric']} == {'normal', 'gap'}:
        if left['minimum'] > 0 and right['minimum'] > 0:
            return '分离窗口与正法向力窗口冲突'
    return None


def check_windows(checks, step, duration, admission, physics):
    """Reject conflicting readings only where both constraints must apply."""
    windows, caps, holds = {}, {}, {}
    unresolved = []
    for index, c in enumerate(checks):
        kind = c['kind']
        if kind in ('speed', 'effort', 'tracking'):
            key = (c['axis'], kind)
            caps[key] = min(caps.get(key, math.inf), c['maximum'])
        elif kind in ('axis_hold', 'axis', 'force'):
            key = (c['axis'], 'force') if kind == 'force' else (c['joint'], 'position')
            holds.setdefault(key, []).append(c)
        elif kind == 'window':
            owner = c['axis'] if 'axis' in c else frozenset((c['a'], c['b']))
            windows.setdefault(owner, []).append((index, c, _last_sample(c, step)))

    for owner, group in windows.items():
        for i, (index, c, last) in enumerate(group):
            metric = c['metric']
            lo, hi = c['minimum'], c['maximum']
            cap = caps.get((owner, metric), math.inf)
            if metric == 'effort':
                motor = physics.get('motors', {}).get(owner, {})
                cap = min(cap, admission.get('max_effort', math.inf), motor.get('limit', math.inf))
            require(lo <= cap and hi >= -cap, f'{owner} 的 {metric} 窗口与全程上限冲突')
            for hold in holds.get((owner, metric), []):
                # Even the latest possible finish must include this sample in its final hold.
                if last is not None and last >= duration - hold.get('seconds', 0) - 1e-12:
                    closest = min(max(hold['value'], lo), hi)
                    require(within(closest, hold['value'], hold['tolerance']),
                            f'{owner} 的 {metric} 窗口与末段目标冲突')
            for previous, other, other_last in group[:i]:
                conflict = _conflict(c, other)
                if not conflict:
                    continue
                if step is not None:
                    # The earlier last sample belongs to both iff the sampled intervals overlap.
                    t = min(last, other_last)
                    require(not (process_window.includes(c, t) and process_window.includes(other, t)),
                            f'判据 {previous} 和 {index} 在 {t:g} 秒的 {conflict}')
                    continue
                start, end = max(c['start'], other['start']), min(c['end'], other['end'])
                if start >= end:
                    continue
                # Every passing window must contain a sample. A short partial
                # overlap can fall entirely between two unknown integration steps.
                contained = any((start, end) == (w['start'], w['end']) for w in (c, other))
                require(not contained and delta(end, start) < delta(0.01, 0),
                        f'判据 {previous} 和 {index} 在 ({start:g}, {end:g}] 秒必有共同采样，{conflict}')
                unresolved.append(dict(requirements=[previous, index], start=start, end=end))
    return unresolved


def check_ports(checks, exp, external):
    a, p = exp.a, exp.p
    bodies = {x['id'] for x in a.spec['links']} | set(exp.physics.get('loads', {}))
    bodies.update(f'obstacle/{i}' for i in range(len(p['obstacles'])))
    available = dict(axis=a.names, joint=a.names, a=bodies, b=bodies, signal=p['signals'],
                     tool=a.spec['tools'], load=exp.physics.get('loads', {}))
    for c in checks:
        for field, key in _roles(c):
            require(key in available[field], f'交卷缺少题目指定的 {field} 端口 {key}')
        if 'signal' in c and c['signal'] in p.get('inputs', {}):
            require(c['signal'] in external and c['kind'] not in ('pulse', 'signal'),
                    f'{c["signal"]} 必须是程序输出，禁止用输入或位置开关代替')
        if c['kind'] == 'effort' or c.get('metric') == 'effort':
            require(c['axis'] in exp.drives, f'{c["axis"]} 不是可测驱动电机')


def _observe(row, state, signals, previous, complete, duration, step):
    c, t = row['check'], state['t']
    kind = c['kind']
    if kind.endswith('start') and t != 0:
        return
    if kind.endswith('hold') and t < duration - c['seconds'] - 1e-12:
        return
    if kind == 'axis_interlock':
        if signals[c['signal']] is not c['high'] and previous[c['signal']] is not c['high']:
            return
    if kind == 'contact':
        pair = {c['a'], c['b']}
        normal = math.fsum(point['normal'] for point in state['contacts'] if {point['a'], point['b']} == pair)
        if normal >= c['minimum']:
            first, start = row.setdefault('since', (step, t))
            # Count physical intervals, keeping the recorded timestamps only for display.
            if row['actual'] is None or step - first > row['actual']:
                row.update(actual=step - first, interval=[start, t])
        else:
            row.pop('since', None)
    elif kind == 'stroke':
        q = state['q'][c['joint']]
        row.update(low=min(q, row.get('low', q)), high=max(q, row.get('high', q)))
        row['actual'] = float(delta(row['high'], row['low']))
    elif kind == 'axis_visits':
        index = len(row['actual'])
        if complete and index < len(c['values']) and within(state['q'][c['joint']], c['values'][index], c['tolerance']):
            row['actual'].append(t)
    elif 'joint' in c:
        trials_checks._peak(row, state['q'][c['joint']], t, c['value'])
    else:
        field = 'tool' if 'tool' in c else 'load'
        trials_checks._peak(row, difference(state[field + 's'][c[field]], c['target']), t)


def _finish(row, duration, dt):
    c, x = row['check'], row['actual']
    row.pop('since', None)
    if c['kind'] == 'contact' and x is not None:
        span = x * Decimal(str(dt))
        ok = span >= Decimal(str(c['seconds']))
        row['actual'] = float(span)
    elif x is None or duration + 1e-12 < c.get('seconds', 0):
        ok = False
    elif c['kind'] == 'stroke':
        ok = x >= c['minimum']
    elif c['kind'] == 'axis_visits':
        ok = len(x) == len(c['values'])
    else:
        ok = within(x, c.get('value', 0), c['tolerance'])
    return dict(row, ok=ok)


def measure(requirements, plan, directory, proof):
    checks = [item['check'] for item in requirements]
    extra = {i: dict(check=c, actual=[] if c['kind'] == 'axis_visits' else None)
             for i, c in enumerate(checks) if c['kind'] in EXTRA}
    native = [c for i, c in enumerate(checks) if i not in extra]
    step = 0

    def observe(state, signals, previous, complete):
        nonlocal step
        for row in extra.values():
            _observe(row, state, signals, previous, complete, proof['duration'], step)
        step += 1

    measured = iter(trials_checks.measure(plan, directory, proof, checks=native, observe=observe))
    rows = []
    for i, item in enumerate(requirements):
        result = _finish(extra[i], proof['duration'], proof['dt']) if i in extra else next(measured)
        rows.append(dict(result, quote=item['quote'], requirement=i))
    return rows + list(measured)
