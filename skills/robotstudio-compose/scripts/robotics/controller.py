"""Synchronous motion and logic for arbitrary assemblies. Inputs are latched once per tick."""

import math
from collections import deque
from copy import deepcopy

import numpy as np
from planning import require

from .assembly import Assembly, matrix, pose, validate_shape
from .behaviors import CHECKS, exact, expand, name, real, value
from .limits import delta, within


def fields(check, a):
    kind = check.get('kind') if isinstance(check, dict) else None
    require(isinstance(kind, str) and kind in CHECKS, f'未知判据 {kind}')
    exact(check, 'kind ' + CHECKS[kind], kind)
    if 'tool' in check:
        require(name(check['tool']) in a.spec['tools'], '判据工具不存在')
    if 'joint' in check:
        require(name(check['joint']) in a.names, '判据关节不存在')
        real(check['value'], '关节位置')
    if 'signal' in check:
        name(check['signal'])
    if kind == 'signal':
        value('bool', check['value'])
    if kind == 'pulse':
        value('count', check['count'])
    if 'target' in check:
        value('pose', check['target'])
    if kind == 'visits':
        targets = check['targets']
        require(isinstance(targets, list) and 0 < len(targets) <= 1024, 'visits.targets 超限')
        for point in targets:
            value('pose', point)
    for k in ('tolerance', 'maximum', 'minimum'):
        if k in check:
            value('positive', check[k])


def prepare(raw, exports):
    keys = {'version', 'name', 'assembly', 'program', 'checks'}
    require(
        isinstance(raw, dict)
        and keys
        <= raw.keys()
        <= keys | {'dt', 'timeout', 'obstacles', 'modules', 'inputs', 'native_choice'},
        'v3 规划字段不完整或含未知字段',
    )
    require(type(raw['version']) is int and raw['version'] == 3, '需要 version=3')
    name(raw['name'])
    a = Assembly(raw['assembly'])
    dt = real(raw.get('dt', 0.02), 'dt', 0.001, 0.25)
    timeout = real(raw.get('timeout', 60), 'timeout', dt, 3600)
    require(timeout / dt <= 100000, '时钟超过 100000 帧')
    obstacles = raw.get('obstacles', [])
    require(isinstance(obstacles, list) and len(obstacles) <= 128, 'obstacles 需为至多 128 个形体的列表')
    program = expand(raw['program'], exports)
    require(len({k.lower() for k in program}) == len(program), '任务名大小写冲突')
    checks = raw['checks']
    require(isinstance(checks, list) and 0 < len(checks) <= 256, '需要 1~256 项判据')
    owners, signals, reads = {}, set(), set()
    inputs = raw.get('inputs', {})
    require(isinstance(inputs, dict) and len(inputs) <= 64, 'inputs 需为最多 64 路的映射')
    for key, spec in inputs.items():
        name(key)
        require(isinstance(spec, dict), '传感器声明应为对象')
        source = spec.get('source')
        if source in ('digital', 'analog'):
            fields_ = 'source initial max_age' + (' threshold' if source == 'analog' else '')
            exact(spec, fields_, key)
            if source == 'digital':
                value('bool', spec['initial'])
            else:
                real(spec['initial'], key)
                real(spec['threshold'], key)
            real(spec['max_age'], key, 0, 3600)
        elif source == 'joint':
            exact(spec, 'source joint value tolerance', key)
            require(name(spec['joint']) in a.names, '位置开关的轴不存在')
            real(spec['value'], key)
            value('positive', spec['tolerance'])
        elif source == 'tool':
            exact(spec, 'source tool target tolerance', key)
            require(name(spec['tool']) in a.spec['tools'], '位置开关的工具不存在')
            value('pose', spec['target'])
            value('positive', spec['tolerance'])
        else:
            raise ValueError(f'未知传感器 {source}')
    if 'native_choice' in raw:
        choice = raw['native_choice']
        exact(choice, 'input tick', 'native_choice')
        require(
            list(inputs) == [choice['input']] and inputs[choice['input']]['source'] == 'digital',
            '原生选择限一个数字输入',
        )
        require(type(choice['tick']) is int and 3 <= choice['tick'] <= 11999, '原生选择帧须在 3~11999')

    def claims(task, key):
        require(owners.setdefault(key, task) == task, f'{key} 不允许多任务同时写入')

    def check(c):
        fields(c, a)
        if 'signal' in c:
            reads.add(c['signal'])

    def visit(task, steps):
        for s in steps:
            op = s['op']
            if op in ('move', 'line'):
                tool = name(s['tool'])
                require(tool in a.spec['tools'], f'未知工具 {tool}')
                value('pose', s['target'])
                real(s['speed'], 'speed', 1e-6, 100)
                for i in a.indices(tool):
                    claims(task, 'joint.' + a.names[i])
            if op == 'joint':
                require(isinstance(s['to'], dict) and s['to'], 'joint.to 必须明确目标轴')
                for joint, q in s['to'].items():
                    require(joint in a.names, f'未知关节 {joint}')
                    real(q, 'joint.to')
                    claims(task, 'joint.' + joint)
            if op == 'guard':
                require(name(s['joint']) in a.names, 'guard 关节不存在')
                real(s['value'], 'guard.value')
                value('positive', s['tolerance'])
            if op in ('set', 'wait', 'if'):
                sig = name(s['signal'])
                value('bool', s['value'])
                if op == 'set':
                    claims(task, 'signal.' + sig)
                    signals.add(sig)
                else:
                    reads.add(sig)
            if op == 'if':
                for k in ('then', 'else'):
                    visit(task, s[k])
            if op in ('delay', 'wait'):
                real(s['timeout' if op == 'wait' else 'seconds'], op, 1e-6, 3600)
            if op == 'leave':
                for c in s['checks']:
                    check(c)

    for c in checks:
        check(c)
    for task, data in program.items():
        visit(task, data)
    require(not signals.intersection(inputs), '传感输入只读，不得由程序写入')
    signals.update(inputs)
    require(reads <= signals, f'信号缺少写入方 {sorted(reads - signals)}')
    require('rsq_hold' not in {s.lower() for s in signals}, 'RSQ_Hold 是原生暂停输入，不能用于任务信号')
    require(
        len(signals) <= 64 and len({k.lower() for k in signals}) == len(signals), '信号过多或大小写冲突'
    )
    return a, dict(
        name=raw['name'],
        dt=dt,
        timeout=timeout,
        assembly=a.spec,
        program=program,
        signals=sorted(signals),
        checks=checks,
        obstacles=[validate_shape(x) for x in obstacles],
        **{k: raw[k] for k in ('inputs', 'native_choice') if k in raw},
    )


def ticks(seconds, dt):
    return max(1, math.ceil(seconds / dt - 1e-10))


def rotation_error(r, s):
    return math.atan2(
        float(np.linalg.norm(r.T @ s - s.T @ r)) / (2 * math.sqrt(2)), (float(np.trace(r.T @ s)) - 1) / 2
    )


def difference(actual, target):
    d = math.hypot(*(float(delta(x, y)) for x, y in zip(actual[:3], target[:3])))
    if len(target) == 6:
        angles = [float(delta(x, y)) for x, y in zip(actual[3:], target[3:]) if x != y]
        # A single Euler factor changes the relative rotation by exactly its wrapped angle.
        if len(angles) <= 1 and len(actual) == 6:
            angle = abs(math.remainder(angles[0], math.tau)) if angles else 0.0
        else:
            angle = rotation_error(matrix(actual)[:3, :3], matrix(target)[:3, :3])
        d = max(d, angle)
    return d


def _range(a, q):
    for j, (x, (lo, hi)) in enumerate(zip(q, a.limits)):
        require(lo - 1e-10 <= x <= hi + 1e-10, f'{a.names[j]} 关节目标 {x} 越界 [{lo},{hi}]')


def _motion(a, q, s, dt, budget):
    initial = np.asarray(q, dtype=float)
    linear = s['op'] == 'line'
    tool = s.get('tool')
    if tool:
        indices = a.indices(tool)
        start = pose(a.fk(q)[1][tool])
        target = s['target']
        span = math.dist(start[:3], target[:3])
        duration = span / s['speed']
        finish = np.asarray(a.ik(tool, target, list(q)))
    else:
        indices = [a.names.index(k) for k in s['to']]
        duration = 0
        finish = initial.copy()
        for i in indices:
            finish[i] = s['to'][a.names[i]]
    _range(a, finish)
    n = ticks(max(duration, max(abs((finish - initial) / a.speeds))), dt)
    if linear:
        n = max(n, math.ceil(span / 0.02))
        if len(target) == 6:
            require(
                difference(start, [*start[:3], *target[3:]]) < 1e-5,
                'line 必须保持初始姿态；旋转请用 move',
            )
            # Equivalent Euler representations must not introduce an unintended spin.
            target = [*target[:3], *start[3:]]

    # A joint-space chord may exceed the requested TCP speed or leave a Cartesian line.
    for _ in range(10):
        require(n <= budget, f'运动至少需要 {n} 帧，剩余 {budget} 帧，超过时限')
        result = []
        prev = initial
        prev_tcp = start if tool else None
        factor = 1.0
        for i in range(1, n + 1):
            point = finish.copy() if i == n else initial + (finish - initial) * (i / n)
            if linear:
                goal = [x + (y - x) * (i / n) for x, y in zip(start, target)]
                point = np.asarray(a.ik(tool, goal, prev.tolist()))
                _range(a, point)
            factor = max(factor, max(abs((point - prev) / a.speeds)) / dt)
            if tool:
                for fraction, world, speed in a.segment(tool, prev, point, dt):
                    factor = max(factor, speed / s['speed'])
                    if linear:
                        center = [x + (y - x) * ((i - 1 + fraction) / n) for x, y in zip(start, target)]
                        factor = max(factor, math.sqrt(difference(pose(world), center) / 0.0005))
                now = pose(world)
                if linear:
                    require(difference(now, goal) < 0.0001, '直线插补逆解超差')
                prev_tcp = now
            result.append({j: float(point[j]) for j in indices})
            prev = point
        if factor <= 1 + 1e-6:
            if tool:
                require(difference(prev_tcp, s['target']) < 0.0001, '插补末点与工具目标不符')
            return result
        n = max(n + 1, math.ceil(n * factor))
    raise ValueError('速度或直线精度约束下插补未收敛')


def snapshot(a, t, q, signals):
    tools = a.fk(q)[1]
    return dict(
        t=t, q=list(q), signals=dict(signals), tools={k: pose(m) for k, m in tools.items()}, guards=[]
    )


def execute(a, p, block=None, *, sample=None):
    """Run to completion, optionally reading one fresh sensor packet at every boundary."""
    gen = cycles(a, p, block)
    try:
        state = next(gen)
        while True:
            state = gen.send(sample(state) if sample else None)
    except StopIteration as done:
        return done.value


def commands(trace, p):
    return [
        dict(
            t=f['t'],
            q=f['q'],
            guards=f['guards'],
            signals={k: v for k, v in f['signals'].items() if k not in p.get('inputs', {})},
        )
        for f in trace['frames']
    ]


def choice_arms(a, p, block=None):
    """Use the same two DI trials for station staging and offline acceptance."""
    spec = p['native_choice']
    port, tick = spec['input'], spec['tick']

    def uses(rows):
        for s in rows:
            if s.get('signal') == port:
                yield s['op']
            if s['op'] == 'if':
                yield from uses(s['then'])
                yield from uses(s['else'])

    require(
        [op for steps in p['program'].values() for op in uses(steps)] == ['if'],
        '原生数字输入恰好用于一次 if，其他读取请用在线控制器',
    )
    traces = []
    for high in (False, True):

        def sample(row, *, selected=high):
            i = round(row['t'] / p['dt'])
            level = i > 0 and (selected or i < tick - 1)
            return [dict(signal=port, seq=i, t=row['t'], value=level)]

        tr = execute(a, p, block, sample=sample)
        decisions = [e for e in tr['events'] if e.get('signal') == port]
        if tr['ok'] or decisions:
            require(
                len(decisions) == 1
                and decisions[0]['start'] == tick
                and decisions[0]['observed'] is (high and block != port),
                f'选择必须发生在第 {tick} 帧，实测 {decisions}',
            )
        traces.append(tr)
    if block is None and all(t['ok'] for t in traces):
        low, high = (commands(t, p) for t in traces)
        require(
            low[:tick] == high[:tick] and all(low[tick][k] == high[tick][k] for k in ('q', 'signals')),
            '选择前两分支状态已分离',
        )
        require(low != high, '原生选择必须产生可观测的不同控制行为')
    return traces


def cycles(a, p, block=None, *, bank=None, measured=None):
    from .sensors import Bank

    dt = p['dt']
    total = math.floor(p['timeout'] / dt + 1e-9)
    q = list(a.home)
    signals = dict.fromkeys(p['signals'], False)
    require(block is None or block in signals, f'未知屏蔽信号 {block}')
    frames = [snapshot(a, 0.0, q, signals)]
    events = []
    calls = []
    queues = {task: deque(items) for task, items in p['program'].items()}
    active = {}
    stacks = {task: [] for task in queues}
    trace = dict(dt=dt, frames=frames, events=events, calls=calls, ok=False, first_unmet=None)
    if bank is None:
        bank = Bank(a, p)
    task, s = 'input', None
    try:
        for tick in range(total + 1):
            task, s = 'input', None
            packet = yield deepcopy(frames[-1])
            observed = frames[-1] if measured is None else measured()
            if bank.specs:
                values, details = bank.read(tick, observed, packet)
                signals.update(values)
                if block in values:
                    signals[block] = False
                frames[-1].update(signals=signals.copy(), inputs=details)
            else:
                require(packet is None or packet == [], '规划未声明传感器')
            next_q, next_signals = q[:], signals.copy()
            # One task can still abort this scan after another reached its last sample.
            completed, returned, guards = [], [], []
            ran = False
            for task, queue in queues.items():
                if not queue:
                    continue
                while queue and queue[0]['op'] in ('enter', 'leave', 'if'):
                    s = queue.popleft()
                    if s['op'] == 'enter':
                        stacks[task].append(tick)
                    elif s['op'] == 'leave':
                        returned.append(
                            dict(
                                task=task,
                                name=s['name'],
                                start=stacks[task].pop(),
                                end=tick,
                                checks=s['checks'],
                                **({'site': s['site'], 'parent': s['parent']} if 'site' in s else {}),
                            )
                        )
                    else:
                        branch = 'then' if signals[s['signal']] == s['value'] else 'else'
                        completed.append(
                            dict(
                                task=task,
                                op='if',
                                start=tick,
                                end=tick,
                                branch=branch,
                                **(
                                    {'signal': s['signal'], 'observed': signals[s['signal']]}
                                    if bank.specs
                                    else {}
                                ),
                            )
                        )
                        queue.extendleft(reversed(s[branch]))
                if not queue:
                    continue
                s = queue[0]
                ran = True
                op = s['op']
                require(tick < total, '程序超出仿真时限')
                if task not in active:
                    row = dict(task=task, op=op, start=tick, action=s)
                    path = (
                        _motion(a, q, s, dt, total - tick) if op in ('joint', 'line', 'move') else None
                    )
                    active[task] = (row, path)
                row, path = active[task]
                i = tick - row['start']
                if path is not None:
                    for j, x in path[i].items():
                        next_q[j] = x
                    if i + 1 < len(path):
                        continue
                elif op == 'set':
                    if s['signal'] != block:
                        next_signals[s['signal']] = s['value']
                elif op == 'delay':
                    if i + 1 < ticks(s['seconds'], dt):
                        continue
                elif op == 'wait':
                    require(i * dt <= s['timeout'] + 1e-10, f'等待 {s["signal"]}={s["value"]} 超时')
                    if signals[s['signal']] != s['value']:
                        require(i * dt < s['timeout'] - 1e-10, f'等待 {s["signal"]}={s["value"]} 超时')
                        continue
                elif op == 'guard':
                    j = a.names.index(s['joint'])
                    require(within(observed['q'][j], s['value'], s['tolerance']),
                            f'{s["joint"]} 未到位，联锁停止')
                    guards.append(
                        dict(joint=j, value=s['value'], tolerance=s['tolerance'])
                    )
                row['end'] = tick + 1
                completed.append(row)
                del active[task]
                queue.popleft()
            if ran:
                following = snapshot(a, round((tick + 1) * dt, 12), next_q, next_signals)
            calls.extend(returned)
            events.extend(completed)
            frames[-1]['guards'].extend(guards)
            if not ran:
                break
            q, signals = next_q, next_signals
            frames.append(following)
        trace['ok'] = True
    except ValueError as exc:
        trace['first_unmet'] = dict(task=task, action=s, t=frames[-1]['t'], reason=str(exc))
    return trace
