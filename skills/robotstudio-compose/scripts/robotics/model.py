"""Resolve local coordinate systems, type references, and compile bounded tasks."""

import math
from copy import deepcopy

from .catalog import CATALOG, schema
from .geometry import joints, rotate, transform


def need(ok, text):
    if not ok:
        raise ValueError(text)


def expand(rows, dest, level=0):
    need(level <= 5, 'repeat 嵌套超过 5 层')
    for row in rows:
        if CATALOG[row['op']].handler == 'expand':
            for _ in range(int(row['count'])):
                expand(row['steps'], dest, level + 1)
        else:
            dest.append(deepcopy(row))
            need(len(dest) <= 4096, '动作展开超过 4096 步')


def resolve(frames):
    world = {'world': [0, 0, 0, 0]}
    need('world' not in frames, 'world 为内置坐标系')

    def visit(k, seen):
        if k in world:
            return world[k]
        need(k in frames and k not in seen, f'坐标系缺失或成环 {k}')
        u = frames[k]
        f = visit(u.get('parent', 'world'), seen | {k})
        v = u['pose']
        world[k] = [*transform(f, v), v[3] + f[3]]
        return world[k]

    for name in frames:
        visit(name, set())
    return world


def _frame(p, row):
    name = row.pop('frame', 'world')
    need(name in p['frames'], f'未定义坐标系 {name}')
    return p['frames'][name]


def _scene(p):
    sc = p['scene']
    sc.setdefault('height', 4.0)
    sc.setdefault('objects', {})
    p['items'] = {}
    for key, o in sc['objects'].items():
        a = _frame(p, o)
        o['pose'] = [*transform(a, o['pose']), a[3] + o['pose'][3]]
        is_item = o['kind'] == 'item'
        o.setdefault('solid', not is_item)
        o.setdefault('color', '#e79431' if is_item else '#738595')
        o.setdefault('motion', [])
        need(key not in p['robots'], f'对象和机器人重名 {key}')
        if o['kind'] == 'cylinder':
            need(o['size'][0] == o['size'][1], f'{key} 圆柱直径不一致')
        if is_item:
            need(not o['solid'] and not o['motion'], f'物料 {key} 由夹持动作驱动，不能另设碰撞或运动')
            p['items'][key] = o['pose'][:3]
        if o['motion']:
            need(
                o['motion'][0][0] == 0
                and all(y[0] > x[0] for x, y in zip(o['motion'], o['motion'][1:])),
                f'{key} 运动时刻必须从 0 递增',
            )
            o['motion'] = [[t, *transform(a, [x, y, 0])[:2]] for t, x, y in o['motion']]
            need(math.dist(o['motion'][0][1:], o['pose'][:2]) < 1e-7, f'{key} 运动起点与 pose 不一致')
    for key, s in p['surfaces'].items():
        a = _frame(p, s)
        s['origin'] = transform(a, s['origin'])
        for v in ('u', 'v'):
            s[v] = [*rotate(*s[v][:2], a[3]), s[v][2]]
            need(abs(math.hypot(*s[v]) - 1) < 1e-7, f'{key}.{v} 必须是单位向量')
        need(abs(sum(x * y for x, y in zip(s['u'], s['v']))) < 1e-7, f'{key} 两轴不正交')
        for x, y, w, h in s.setdefault('holes', []):
            need(
                w * h > 0 and x + w <= s['size'][0] + 1e-8 and y + h <= s['size'][1] + 1e-8,
                f'{key} 孔洞越界',
            )
    for rid, r in p['robots'].items():
        a = _frame(p, r)
        need(abs(a[2]) < 1e-8, f'{rid} 底座应在地面坐标系')
        r['pose'] = [*transform(a, r['pose'])[:2], a[3] + r['pose'][2]]
        if 'tcp' in r:
            r['tcp'] = transform(a, r['tcp'])
        need('links' not in r or r['kind'] == 'arm', f'{rid} 只有 arm 支持 links')
        r.setdefault('reach', sum(r.get('links', [1.5])))
        r.setdefault('links', [r['reach'] / 2] * 2)
        need(abs(sum(r['links']) - r['reach']) < 1e-7, f'{rid} 连杆总长与 reach 不一致')
        for k, val in dict(
            height=0.55,
            radius=0.25,
            speed=0.5,
            turn_rate=1.2,
            wheelbase=0.38,
            wheel_radius=0.075,
            z_range=[0.02, sc['height']],
        ).items():
            r.setdefault(k, val)
        lo, hi = r['z_range']
        need(lo < hi <= sc['height'] and r['height'] <= sc['height'], f'{rid} 高度范围错误')
        if 'tcp' not in r:
            x, y, yaw = r['pose']
            extent = r['reach'] * 0.99 if r['kind'] == 'arm' else 0
            r['tcp'] = [
                x + extent * math.cos(yaw),
                y + extent * math.sin(yaw),
                min(hi, max(lo, r['height'])),
            ]
        r['sensors'] = {'beams': 90, 'range': 8.0, 'noise': 0.001, **r.get('sensors', {})}
        r['sensors']['beams'] = int(r['sensors']['beams'])
        joints(r, r['pose'], r['tcp'])


def normalize(raw, strategy=0):
    from jsonschema import Draft202012Validator

    errors = Draft202012Validator(schema()).iter_errors(raw)
    err = next(errors, None)
    if err:
        raise ValueError(f'{err.json_path} {err.message[:450]}')
    p = deepcopy(raw)
    for key, val in dict(
        dt=0.1,
        timeout=180,
        seed=42,
        signals={},
        resources=[],
        surfaces={},
        assumptions=[],
        strategies=[],
        notes=[],
    ).items():
        p.setdefault(key, val)
    p['seed'] = int(p['seed'])
    need(0 <= strategy <= len(p['strategies']), '未声明的重规划方案')
    budgets = p['timeout'] / p['dt']
    need(1 <= budgets <= 100000 and budgets * len(p['robots']) <= 250000, '仿真步数或设备采样预算超限')
    p['frames'] = resolve(p.get('frames', {}))
    _scene(p)
    alternatives = p['strategies']
    for alt in alternatives:
        need(set(alt.get('starts', {})) <= p['tasks'].keys(), '重规划引用了不存在的任务')
    override = alternatives[strategy - 1] if strategy else {}
    writers = {}
    owners = set()
    step_ids = set()
    for name, task in sorted(p['tasks'].items()):
        rid = task.get('robot')
        need(
            rid is None or (rid in p['robots'] and rid not in owners),
            f'{name} 的设备 {rid} 缺失或已分配',
        )
        if rid:
            owners.add(rid)
        task['start'] = override.get('starts', {}).get(name, task.get('start', 0))
        steps = []
        expand(task['steps'], steps)
        task['steps'] = steps
        locks = set()
        for i, step in enumerate(steps, 1):
            sid = f'{name}/{i}'
            step_ids.add(sid)
            cap = CATALOG[step['op']]
            if cap.robots:
                need(rid and p['robots'][rid]['kind'] in cap.robots, f'{sid} 设备不支持 {cap.name}')
            for field, collection in cap.uses:
                need(field not in step or step[field] in p[collection], f'{sid} {field} 引用不存在')
            op = cap.name
            if op == 'acquire':
                need(step['resource'] not in locks, f'{sid} 重复加锁')
                locks.add(step['resource'])
            if op == 'free':
                need(step['resource'] in locks, f'{sid} 释放未持有的资源')
                locks.remove(step['resource'])
            if op in ('set', 'sample') and 'signal' in step:
                need(writers.setdefault(step['signal'], name) == name, f'{sid} 信号有多个生产任务')
            if op == 'navigate':
                step.update(override.get('navigation', {}))
                for k, val in dict(planner='astar', resolution=0.1, margin=0.05, max_wait=6.0).items():
                    step.setdefault(k, val)
                need(
                    math.prod(p['scene']['size']) / step['resolution'] ** 2 <= 1500000,
                    f'{sid} 导航栅格超限',
                )
            elif cap.handler == 'trajectory':
                step.setdefault('speed', p['robots'][rid]['speed'])
                if op == 'scan':
                    step.update(override.get('process', {}))
                    for k, val in dict(
                        gap=0.25, width=0.2, overlap=0.3, direction='u', cell=0.03
                    ).items():
                        step.setdefault(k, val)
                else:
                    a = _frame(p, step)
                    for k in ['to', 'via']:
                        if k in step:
                            step[k] = transform(a, step[k])
                    if 'points' in step:
                        step['points'] = [transform(a, x) for x in step['points']]
        need(not locks, f'{name} 未释放资源 {sorted(locks)}')
    seen = set()
    for case in p['checks']:
        cid = case['id']
        need(cid not in seen, f'判据重名 {cid}')
        seen.add(cid)
        for k in ['robot', 'signal', 'item', 'surface']:
            need(k not in case or case[k] in p[k + 's'], f'{cid} {k} 未定义')
        if 'tasks' in case:
            need(
                len(set(case['tasks'])) == 2 and set(case['tasks']) <= p['tasks'].keys(),
                f'{cid} 并行任务引用错误',
            )
        if 'before' in case:
            need({case['before'], case['after']} <= step_ids, f'{cid} 顺序判据引用了不存在的步骤')
    return p
