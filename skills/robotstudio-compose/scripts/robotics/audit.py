"""Read-only evidence checks. No calls to the executor, path generator, or controller."""

import math
from collections import Counter, defaultdict, deque

from . import coordination
from .catalog import PASS
from .geometry import angle, collision, depth, forward, offset


class Invalid(Exception):
    def __init__(self, code, detail, **context):
        self.issue = dict(code=code, detail=detail, **context)


def check(test, code, detail, **context):
    if not test:
        raise Invalid(code, detail, **context)


def near(a, b):
    return len(a) == len(b) and math.dist(a, b) < 1e-6


def check_curve(points, cmd, require, dt):
    """Check measured points by geometric invariants, independently of interpolation."""
    start = points[0]
    if cmd['op'] == 'arc':
        via, end = cmd['via'], cmd['to']
        require(any(near(via, x) for x in points[1:-1]), '未经过指定圆弧中间点')

        def sub(a, b):
            return [x - y for x, y in zip(a, b)]

        def dot(a, b):
            return sum(x * y for x, y in zip(a, b))

        def cross(a, b):
            return [a[i - 2] * b[i - 1] - a[i - 1] * b[i - 2] for i in range(3)]

        a, b = sub(via, start), sub(end, start)
        normal = cross(a, b)
        area = math.hypot(*normal)
        require(area > 0, '圆弧三点共线')
        normal = [x / area for x in normal]
        # Intersect the two perpendicular bisectors in the chord's local frame.
        length = math.hypot(*a)
        u = [x / length for x in a]
        v = cross(normal, u)
        y = dot(b, sub(b, a)) / (2 * dot(b, v))
        center = [x + s / 2 + y * t for x, s, t in zip(start, a, v)]
        radius = math.hypot(length / 2, y)
        total = 0.0
        prev = None
        for pt in points:
            require(
                abs(math.dist(pt, center) - radius) < 1e-6 and abs(dot(normal, sub(pt, start))) < 1e-6,
                '轨迹偏离空间圆弧',
            )
            current = sub(pt, center)
            if prev is not None:
                theta = math.atan2(dot(normal, cross(prev, current)), dot(prev, current))
                if abs(theta + math.pi) < 1e-12:
                    theta = math.pi
                total += theta
                require(theta > 0 and total <= math.tau + 1e-9, '圆弧反向、停滞或重复绕行')
                require(
                    2 * radius * math.sin(theta / 4) ** 2 <= 0.0005 + 1e-9, '相邻圆弧帧弓高超过 0.5 mm'
                )
                require(theta * radius <= cmd['speed'] * dt + 1e-7, '圆弧运动速度超限')
            prev = current
        return
    i = 0
    for end in cmd['points'] if cmd['op'] == 'path' else [cmd['to']]:
        length = math.dist(start, end)
        previous = 0
        while not near(points[i], end):
            i += 1
            require(i < len(points), '途经点缺失')
            s = math.dist(points[i], start)
            require(
                previous <= s + 1e-8 and abs(s + math.dist(points[i], end) - length) < 1e-7,
                '直线段偏离或反向',
            )
            previous = s
        start = end
    require(all(near(x, start) for x in points[i:]), '到达终点后额外移动')


def intervals(p, tr, unfinished=None):
    events = {}
    dt = p['dt']
    for e in tr['events']:
        k = (e['step'], e['kind'])
        check(k not in events, 'events', '事件重复', step=k[0])
        events[k] = e
    table = {}
    for name, task in p['tasks'].items():
        boundary = math.ceil(task['start'] / dt - 1e-9)
        for n, cmd in enumerate(task['steps'], 1):
            if unfinished is not None and boundary >= len(tr['frames']) - 1:
                break
            sid = f'{name}/{n}'
            for kind in ('start', 'finish'):
                e = events.pop((sid, kind), {})
                if unfinished is not None and kind == 'finish' and not e:
                    unfinished.add(sid)
                    table[sid] = (boundary, len(tr['frames']) - 1, name, task.get('robot'), cmd)
                    boundary = len(tr['frames']) - 1
                    break
                check(
                    e and e['op'] == cmd['op'] and e['task'] == name and e['robot'] == task.get('robot'),
                    'events',
                    f'{kind} 事件缺失或执行对象不符',
                    step=sid,
                )
                tick = round(e['t'] / dt)
                check(abs(e['t'] - tick * dt) < 1e-7, 'clock', '事件偏离时钟', step=sid)
                if kind == 'start':
                    check(tick == boundary, 'order', '启动时间或先后顺序不符', step=sid)
                else:
                    check(boundary < tick < len(tr['frames']), 'duration', '动作时长非法', step=sid)
                    table[sid] = (boundary, tick, name, task.get('robot'), cmd)
                    boundary = tick
    check(
        not events and max(v[1] for v in table.values()) + 1 == len(tr['frames']),
        'events',
        '存在额外动作或尾帧',
    )
    return table


def verify_actions(p, tr, table, result, unfinished=()):
    frames = tr['frames']
    activations = defaultdict(list)
    busy = defaultdict(set)
    nav = {n['step']: n for n in tr['navigation']}
    process = {s['step']: s for s in tr['processes']}
    readings = {s['step']: s for s in tr['samples']}
    for rows, index in [(tr['navigation'], nav), (tr['processes'], process), (tr['samples'], readings)]:
        check(len(rows) == len(index), 'duplicates', '传感或工艺记录重复')
    for sid, (a, b, task, rid, cmd) in table.items():
        op = cmd['op']

        def require(test, text, *, step=sid, end=b):
            check(test, 'action', text, step=step, t=frames[end]['t'])

        if rid:
            for i in range(a + 1, b + 1):
                state = frames[i]['robots'][rid]
                require(state['step'] == sid and state['op'] == op, '帧与动作不匹配')
            state = frames[b]['robots'][rid]
        if sid in unfinished:
            # Other tasks may still be moving when a coordination fault stops the clock.
            require(op not in ('set', 'sample'), '写信号或采样动作未完成')
            if op == 'delay':
                require((b - a) * p['dt'] + 1e-10 < cmd['seconds'], '延时应已完成')
            if op == 'scan':
                process.pop(sid)
            if op == 'navigate':
                nav.pop(sid)
            continue
        if op not in ('wait', 'acquire', 'delay'):
            busy[task].update(range(a + 1, b + 1))
        if op == 'delay':
            require(b - a == math.ceil(cmd['seconds'] / p['dt'] - 1e-9), '延时与规划不符')
        elif op == 'wait':
            require(
                frames[b - 1]['signals'][cmd['signal']] == cmd['value']
                and (b - a - 1) * p['dt'] < cmd['timeout'],
                '等待未满足或超时',
            )
        elif op in ('set', 'sample', 'free', 'acquire', 'grip', 'release'):
            if op != 'acquire':
                require(b - a == 1, '瞬时动作时长不符')
            else:
                require((b - a - 1) * p['dt'] < cmd.get('timeout', p['timeout']), '资源等待超时')
            change = dict(cmd)
            if op == 'sample':
                reading = readings.pop(sid)
                d = depth(p, rid, frames[a])
                hit = d < p['robots'][rid]['sensors']['range']
                change['value'] = hit and d <= cmd.get('distance', 0.5)
                require(
                    reading['t'] == frames[a]['t']
                    and abs(reading['depth'] - d) < 1e-6
                    and reading['hit'] == hit
                    and reading['switch'] == change['value']
                    and reading['robot'] == rid
                    and near(reading['encoders'], state['wheels'])
                    and reading['yaw'] == state['pose'][2],
                    '传感器读数不符',
                )
            activations[b].append((task, rid, change))
        elif op in ('move', 'path', 'arc'):
            target = cmd['points'][-1] if op == 'path' else cmd['to']
            require(near(state['tcp'], target), '未到达目标点')
            check_curve(
                [frames[i]['robots'][rid]['tcp'] for i in range(a, b + 1)], cmd, require, p['dt']
            )
        elif op == 'scan':
            from .geometry import refine_arm
            from .surface import assess, occlusion, raster

            entry = process.pop(sid)
            settings = {k: cmd[k] for k in PASS}
            require(
                entry['settings'] == settings
                and entry['robot'] == rid
                and entry['surface'] == cmd['surface']
                and entry['start'] == frames[a]['t']
                and entry['end'] == frames[b]['t'],
                '加工区间或参数不符',
            )
            samples = [dict(f['robots'][rid], t=f['t']) for f in frames[a : b + 1]]
            permits = [cmd['permit']] if 'permit' in cmd else []
            if 'SupplyEnabled' in p['signals'] and 'SupplyEnabled' not in permits:
                permits.append('SupplyEnabled')
            if permits:
                # Rebuild the request independently of the reported output. Erasing a
                # denied interval must not make it look like an intentional dry move.
                initial = samples[0]
                path = raster(p['surfaces'][cmd['surface']], initial['tcp'], settings, p['dt'])
                arm = p['robots'][rid]
                if arm['kind'] == 'arm':
                    path = refine_arm(arm, initial['pose'], initial['tcp'], path, b - a)
                require(len(path) == b - a, '许可加工的指令区间不符')
            denied, requested, active = [], 0, 0
            for j, sample in enumerate(samples[1:], a + 1):
                request = sample.get('requested', sample['tool'])
                require(type(request) is bool and type(sample['tool']) is bool, '加工状态类型不符')
                missing = [s for s in permits if not frames[j - 1]['signals'][s]]
                if permits:
                    require(request is path[j - a - 1]['tool'], '原始工艺请求被修改或丢失')
                if 'permit' in cmd:
                    require('requested' in sample, '缺少显式许可工艺请求')
                requested += int(request)
                if request and missing:
                    denied.append((sample['t'], missing))
                # Never credit a recorded high output during a missing permit, even in old traces.
                if not missing:
                    require(sample['tool'] == request, '实测工具和许可下的输出不符')
                sample['tool'] = sample['tool'] and request and not missing
                active += int(sample['tool'])
            blocked = occlusion(p['scene'], p['surfaces'][cmd['surface']], samples, settings)
            if blocked:
                raise Invalid('occlusion', '加工射线与场景实体相交', step=sid, **blocked)
            stats = assess(p['surfaces'][cmd['surface']], samples, settings)
            result['surfaces'][sid] = dict(stats, surface=cmd['surface'])
            if 'permit' in cmd or denied:
                result['surfaces'][sid].update(
                    permits=permits,
                    requested_frames=requested,
                    active_frames=active,
                    denied_frames=len(denied),
                )
            if denied:
                result['issues'].append(
                    dict(
                        code='process_interlock',
                        step=sid,
                        t=denied[0][0],
                        signals=denied[0][1],
                        detail='加工请求缺少许可，相关区间不计有效剂量',
                        denied_frames=len(denied),
                        coverage=stats['coverage'],
                    )
                )
                continue
            require(
                stats['outside'] == 0 and stats['coverage'] > 0 and not state['tool'],
                '加工越界、喷头朝向错误、无有效覆盖或工具未关闭',
            )
        elif op == 'navigate':
            from .laser import Mapper

            entry = nav.pop(sid)
            dest = cmd['goal']
            require(
                math.dist(state['pose'][:2], dest[:2]) < 1e-5
                and abs(angle(state['pose'][2] - dest[2])) < 1e-5,
                '导航未到达指定姿态',
            )
            cfg = p['robots'][rid]['sensors']
            scans = entry['scans']
            require(entry['robot'] == rid and len(scans) == b - a + 1 and entry['map'], '导航观测缺失')
            mapper = Mapper(
                p['scene']['size'],
                cmd['resolution'],
                frames[a]['robots'][rid]['pose'],
                p['robots'][rid],
                p['dt'],
            )
            errors = []
            last = -1
            for scan in scans:
                i = round(scan['t'] / p['dt'])
                require(
                    a <= i <= b
                    and last < i
                    and abs(scan['t'] - frames[i]['t']) < 1e-6
                    and len(scan['ranges']) == cfg['beams']
                    and all(0 <= x <= cfg['range'] + 1e-6 for x in scan['ranges']),
                    '激光采样时刻、数量或量程不合法',
                )
                observed = mapper.update(
                    scan['t'], scan['ranges'], scan['encoders'], scan['imu']['yaw_rate']
                )
                require(
                    all(scan.get(k) == v for k, v in observed.items()),
                    '里程计、陀螺仪和激光扫描复算不符',
                )
                errors.append(math.dist(scan['pose'][:2], frames[i]['robots'][rid]['pose'][:2]))
                last = i
            require(mapper.export() == entry['map'], '激光观测重建的地图不一致')
            dist = sum(
                math.dist(frames[j]['robots'][rid]['pose'][:2], frames[j + 1]['robots'][rid]['pose'][:2])
                for j in range(a, b)
            )
            result['navigation'][sid] = dict(
                robot=rid, max_error=max(errors), distance=dist, scans=len(scans)
            )
    check(not (nav or readings or process), 'extra', '轨迹含未编排的操作记录')
    return activations, busy


def verify_frames(p, frames, table, activations, *, blocked=None):
    locks, signals, items = {}, dict(p['signals']), dict(p['items'])
    if blocked is not None:
        check(blocked in signals, 'frame', '未知屏蔽信号')
        signals[blocked] = False
    holders = {rid: None for rid in p['robots']}
    for i, f in enumerate(frames):
        prev = frames[max(0, i - 1)]

        def require(test, text, rid=None, *, frame=f):
            check(test, 'frame', text, t=frame['t'], robot=rid)

        require(abs(f['t'] - p['dt'] * i) < 1e-7 and f['t'] <= p['timeout'] + 1e-7, '时钟不连续或超时')
        require(f['robots'].keys() == holders.keys(), '设备集合改变')
        for name, rid, cmd in activations[i]:
            op = cmd['op']
            if op == 'acquire':
                res = cmd['resource']
                require(res not in locks and res not in prev['locks'], '重复占用资源')
                locks[res] = name
            elif op == 'free':
                require(locks.pop(cmd['resource']) == name, '跨任务解锁')
            elif op == 'grip':
                item = cmd['item']
                require(
                    not holders[rid]
                    and item not in holders.values()
                    and all(s['held'] != item for s in prev['robots'].values())
                    and math.dist(prev['robots'][rid]['tcp'], items[item]) <= 0.001,
                    '夹持条件不满足',
                    rid,
                )
                holders[rid] = item
            elif op == 'release':
                require(holders[rid] == cmd['item'], '物料身份不符', rid)
                holders[rid] = None
            elif 'signal' in cmd and cmd['signal'] != blocked:
                signals[cmd['signal']] = cmd['value']
        require(f['signals'] == signals and f['locks'] == locks, '信号或互斥锁变化不符合任务')
        for rid, r in p['robots'].items():
            s = f['robots'][rid]
            o = prev['robots'][rid]
            pose, tcp = s['pose'], s['tcp']
            if not i:
                require(
                    near(tcp, r['tcp']) and near(pose, r['pose']) and near(s['wheels'], [0, 0]),
                    '初态不符',
                    rid,
                )
            require(
                near(tcp, forward(r, pose, s['q']))
                and math.dist(tcp[:2], pose[:2]) <= r['reach'] + 1e-6
                and r['z_range'][0] - 1e-6 <= tcp[2] <= r['z_range'][1] + 1e-6,
                '关节正解、行程与末端不符',
                rid,
            )
            require(not s['tool'] or s['op'] == 'scan', '在非加工阶段开启工具', rid)
            require(s['held'] == holders[rid], '持有物料状态不符', rid)
            if s['held']:
                items[s['held']] = tcp
            if s['op'] == 'navigate':
                dl, dr = [(w - v) * r['wheel_radius'] for v, w in zip(o['wheels'], s['wheels'])]
                da = (dr - dl) / r['wheelbase']
                ds = (dl + dr) / 2
                theta = o['pose'][2] + da / 2
                d = ds * math.sin(da / 2) / (da / 2) if da else ds
                xy = [o['pose'][0] + d * math.cos(theta), o['pose'][1] + d * math.sin(theta)]
                require(
                    abs(da) <= r['turn_rate'] * p['dt'] + 1e-6
                    and abs(ds) <= r['speed'] * p['dt'] + 1e-6
                    and near(xy, pose[:2])
                    and abs(angle(pose[2] - theta - da / 2)) < 1e-6
                    and near(offset(o['pose'], o['tcp']), offset(pose, tcp)),
                    '轮速、底盘轨迹或随动偏移不符',
                    rid,
                )
            else:
                require(
                    near(o['pose'], pose) and near(o['wheels'], s['wheels']), '非导航动作移动底盘', rid
                )
                limit = table[s['step']][4].get('speed', 0) if s['step'] else 0
                require(
                    math.dist(o['tcp'], tcp) <= limit * p['dt'] + 1e-6, '末端速度超限或静止时移动', rid
                )
        require(
            items.keys() == f['items'].keys()
            and all(near(pt, f['items'][k]) for k, pt in items.items()),
            '物料随动或静止位置不符',
        )
        hit = collision(p, prev, f)
        check(not hit, 'collision', f'相邻帧之间检测到接触 {hit}', t=f['t'], objects=hit)


def _wait_ring(edges):
    # Repeatedly remove nodes without an incoming edge. With one successor per
    # blocked task, only closed rings survive, even when other tasks queue behind them.
    if not edges:
        return []
    incoming = Counter(e['owner'] for e in edges.values())
    todo = [k for k in edges if not incoming[k]]
    while todo:
        owner = edges[todo.pop()]['owner']
        incoming[owner] -= 1
        if owner in edges and not incoming[owner]:
            todo.append(owner)
    first = min((k for k in edges if incoming[k]), default=None)
    if first is None:
        return []
    ring = [edges[first]]
    while ring[-1]['owner'] != first:
        ring.append(edges[ring[-1]['owner']])
    return ring


def _writes(p, table, blocked):
    writes = defaultdict(deque)
    for name, task in p['tasks'].items():
        for n, cmd in enumerate(task['steps'], 1):
            if cmd['op'] not in ('set', 'sample') or cmd.get('signal') in (None, blocked):
                continue
            sid = f'{name}/{n}'
            end = table[sid][1] if sid in table else math.inf
            for value in (True, False):
                if cmd.get('value', value) == value:
                    writes[cmd['signal'], value].append((end, sid))
    return writes


def _rejection(p, sid, cmd, prev, t, grips, acquired):
    name = sid.split('/')[0]
    if cmd['op'] == 'free':
        res = cmd['resource']
        check(prev['locks'].get(res) != name, 'coordination', '有效解锁未完成', step=sid, t=t)
        row = coordination.dependency(p, sid, cmd, acquired.get(res), prev['t'], t)
        return coordination.failure('lock', row)
    item = cmd['item']
    state = prev['robots'][p['tasks'][name]['robot']]
    current, tcp, pos = state['held'], state['tcp'], prev['items'][item]
    if cmd['op'] == 'release':
        check(current != item, 'coordination', '有效释放未完成', step=sid, t=t)
        code = 'release_empty'
    elif current or item in grips:
        code = 'occupied'
    else:
        check(math.dist(tcp, pos) > 0.001, 'coordination', '有效夹持未完成', step=sid, t=t)
        code = 'grip_miss'
    owner = grips.get(item, grips.get(current))
    row = coordination.dependency(p, sid, cmd, owner, prev['t'], t)
    return coordination.failure(code, row, held=current, tcp=tcp, position=pos)


def _deadline(p, table, unfinished, edges, t):
    waiting = []
    for name, task in sorted(p['tasks'].items()):
        for n in range(1, len(task['steps']) + 1):
            sid = f'{name}/{n}'
            if sid not in table or sid in unfinished:
                waiting.append(sid)
                break
    return {
        'code': 'deadline',
        'detail': '达到全局时限',
        't': t,
        'step': waiting[0],
        'waiting': waiting,
        'dependencies': list(edges.values()),
    }


def verify_coordination(p, tr, table, unfinished, report):
    """Infer the next possible writer, grants and hold spans from measured intervals."""
    frames = tr['frames']
    blocked = tr.get('blocked_signal')
    check(blocked is None or blocked in p['signals'], 'coordination', '阻断信号未声明')
    starts = defaultdict(list)
    for sid, (a, _, _, _, cmd) in table.items():
        if cmd['op'] in ('acquire', 'free', 'grip', 'release', 'wait'):
            starts[a + 1].append(sid)
    writes = _writes(p, table, blocked)

    records = coordination.Evidence()
    active, acquired, grips = {}, {}, {}
    fault = None
    peak = 0
    for i in range(1, len(frames)):
        prev, frame = frames[i - 1], frames[i]
        t = frame['t']
        held = {rid: state['held'] for rid, state in prev['robots'].items() if state['held']}
        records.holding(prev['t'], t, held)
        for sid in starts.get(i, ()):
            active[table[sid][2]] = sid
        contenders = defaultdict(list)
        order = sorted(active)
        for name in order:
            sid = active[name]
            cmd = table[sid][4]
            if cmd['op'] == 'acquire' and cmd['resource'] not in prev['locks']:
                contenders[cmd['resource']].append(sid)
        for res, requests in contenders.items():
            winner = min(requests, key=lambda k: table[k][2])
            check(
                frame['locks'].get(res) == table[winner][2],
                'coordination',
                '同刻仲裁错误',
                resource=res,
                step=winner,
                t=t,
            )
            acquired[res] = winner
            records.grant(t, res, requests)

        edges, conflicts, expired = {}, [], []
        for name in order:
            sid = active[name]
            a, b, _, _, cmd = table[sid]
            op = cmd['op']
            done = b == i and sid not in unfinished
            if b == i:
                del active[name]
            if op in ('acquire', 'wait'):
                if op == 'acquire':
                    res = cmd['resource']
                    owner = acquired[res]
                    ready = res not in prev['locks'] and frame['locks'].get(res) == name
                else:
                    key = cmd['signal'], cmd['value']
                    ready = prev['signals'][key[0]] == key[1]
                    future = writes[key]
                    while future and future[0][0] < i:
                        future.popleft()
                    owner = future[0][1] if future else None
                check(done == ready, 'coordination', '未在首次满足条件的周期完成等待', step=sid, t=t)
                if not ready:
                    edge = coordination.dependency(p, sid, cmd, owner, frames[a]['t'], t)
                    edges[name] = edge
                    records.wait(edge, prev['t'])
                    if (i - a) * p['dt'] + 1e-10 >= cmd.get('timeout', p['timeout']):
                        expired.append(edge)
                continue

            if done:
                if op == 'grip':
                    grips[cmd['item']] = sid
                continue
            check(a == i - 1, 'coordination', '瞬时动作跨越多个周期', step=sid, t=t)
            conflicts.append(_rejection(p, sid, cmd, prev, t, grips, acquired))
        # A release cannot enable a new grip in the same tick.
        grips = {r['held']: grips[r['held']] for r in frame['robots'].values() if r['held']}
        peak = max(peak, len(grips))
        ring = _wait_ring(edges)
        if conflicts:
            fault = conflicts[0]
        elif ring:
            fault = coordination.failure('deadlock', ring[0], cycle=ring)
        elif expired:
            fault = coordination.failure('wait_timeout', expired[0])
        elif (
            i == int(p['timeout'] / p['dt'] + 1e-8)
            and (edges or records.parallel or records.shared)
            and (unfinished or len(table) < sum(len(task['steps']) for task in p['tasks'].values()))
        ):
            fault = _deadline(p, table, unfinished, edges, t)
        check(not fault or i == len(frames) - 1, 'coordination', '首个协作故障后仍有执行帧', t=t)

    check(fault == tr.get('failure'), 'coordination', '协作首错、阻塞关系或时间不符')
    evidence = records.export(bool(fault))
    check(evidence == tr.get('coordination'), 'coordination', '并行持件、仲裁或等待证据不符')
    if evidence:
        report['coordination'] = evidence
        report['metrics'].update(
            peak_held=peak,
            parallel_seconds=round(sum(r['end'] - r['start'] for r in records.parallel), 9),
            contested_grants=sum(len(r['contenders']) > 1 for r in records.arbitration),
        )
    if not fault:
        last = frames[-1]
        for field, owners in [
            ('resource', {k: acquired[k] for k in last['locks']}),
            ('item', grips),
        ]:
            if owners:
                key = min(owners)
                sid = owners[key]
                _, _, task, rid, cmd = table[sid]
                raise Invalid(
                    'unfinished',
                    '结束仍持有资源或物料',
                    t=last['t'],
                    step=sid,
                    owner=task,
                    robot=rid,
                    op=cmd['op'],
                    target=key,
                    **{field: key},
                )


def predicate(c, frames, table, busy, report, dt):
    kind = c['kind']
    last = frames[-1]
    r = last['robots'].get(c.get('robot'))
    if kind in ('position', 'placed', 'base'):
        point = last['items'][c['item']] if kind == 'placed' else r['pose' if kind == 'base' else 'tcp']
        if kind == 'base':
            passed = (
                math.dist(point[:2], c['at'][:2]) <= c['tolerance']
                and abs(angle(point[2] - c['at'][2])) <= c['yaw_error']
            )
        else:
            passed = math.dist(point, c['at']) <= c['tolerance']
        return passed, point
    if kind == 'duration':
        return last['t'] <= c['maximum'], last['t']
    if kind == 'signal':
        val = last['signals'][c['signal']]
        return val == c['value'], val
    if kind == 'count':
        n = sum(s['op'] == c['op'] and c.get('robot', rid) == rid for _, _, _, rid, s in table.values())
        return n == c['exact'], n
    if kind == 'order':
        a, b = table[c['before']][1], table[c['after']][0]
        return a <= b, [frames[a]['t'], frames[b]['t']]
    if kind == 'overlap':
        a, b = c['tasks']
        seconds = len(busy[a] & busy[b]) * dt
        return seconds + 1e-8 >= c['minimum'], seconds
    if kind == 'coverage':
        rows = [r for r in report['surfaces'].values() if r['surface'] == c['surface']]
        if not rows:
            return False, None
        coverage = min(r['coverage'] for r in rows)
        uniformity = min(r['uniformity'] for r in rows)
        return (
            coverage >= c['minimum'] and uniformity >= c.get('uniformity', 0),
            dict(coverage=coverage, uniformity=uniformity),
        )
    if kind == 'navigation':
        rows = [r for r in report['navigation'].values() if r['robot'] == c['robot']]
        if not rows:
            return False, None
        error = max(r['max_error'] for r in rows)
        count = sum(r['scans'] for r in rows)
        length = sum(r['distance'] for r in rows)
        return (
            error <= c['max_error']
            and length <= c.get('max_distance', math.inf)
            and count >= c.get('min_scans', 1),
            dict(max_error=error, scans=count, distance=length),
        )
    raise Invalid('unknown', f'未注册的判据 {kind}')


def assess(p, tr):
    report = _assess(p, tr)
    try:
        if p['items'] and tr.get('frames'):
            from .payload import assess as payload_issues

            report['issues'].extend(payload_issues(p, tr))
            report['issues'].sort(key=lambda r: r.get('t', math.inf))
    except (IndexError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        report['issues'].append(dict(code='malformed', detail=f'物料证据字段错误 {exc}'))
    report['ok'] = not report['issues'] and report['ok']
    if tr.get('blocked_signal'):
        invalid = any(
            r['code'] in {'frame', 'events', 'malformed', 'clock', 'extra', 'action'}
            for r in report['issues']
        )
        status = 'invalid_evidence' if invalid else ('undetected' if report['ok'] else 'detected')
        report['injection'] = dict(signal=tr['blocked_signal'], status=status)
        if report['ok']:
            report['issues'].append(dict(code='fault_undetected', detail='屏蔽信号未被任何判据检出'))
        report['ok'] = False
    return report


def _assess(p, tr):
    report = dict(ok=False, metrics={}, checks=[], issues=[], navigation={}, surfaces={})
    try:
        frames = tr['frames']
        report['metrics'] = dict(duration=frames[-1]['t'], frames=len(frames), devices=len(p['robots']))
        partial = 'failure' in tr
        if (
            partial
            and tr['failure']['code'] not in coordination.FAILURES
            and not (tr['failure']['code'] == 'deadline' and 'dependencies' in tr['failure'])
        ):
            check('coordination' not in tr, 'coordination', '协作证据与故障类型不符')
            report['issues'].append(tr['failure'])
            return report
        unfinished = set()
        table = intervals(p, tr, unfinished if partial else None)
        changes, busy = verify_actions(p, tr, table, report, unfinished)
        verify_frames(p, frames, table, changes, blocked=tr.get('blocked_signal'))
        verify_coordination(p, tr, table, unfinished, report)
        if partial:
            report['issues'].append(tr['failure'])
            return report
        for c in p['checks']:
            passed, value = predicate(c, frames, table, busy, report, p['dt'])
            report['checks'].append(dict(id=c['id'], ok=passed, expected=c, actual=value))
            if not passed:
                report['issues'].append(
                    dict(code='predicate', detail=f'未满足 {c["id"]}', expected=c, actual=value)
                )
        report['ok'] = not report['issues']
    except Invalid as exc:
        report['issues'].append(exc.issue)
    except (IndexError, KeyError, TypeError, ValueError, ArithmeticError) as exc:
        report['issues'].append(dict(code='malformed', detail=f'证据字段错误 {exc}'))
    return report
