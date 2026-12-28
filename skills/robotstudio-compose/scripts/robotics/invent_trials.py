"""在新建的刚体模型上执行符号控制器和配对干预，逐步保留施力与测量。"""

import math

import numpy as np
from planning import require

from .assembly import Assembly, validate_shape
from .behaviors import real
from .invent_program import command, value
from .limits import delta, within
from .project import encode, put, sha
from .rigid import Plant
from .rigid_sweep import Sweep
from .skillshelf_plan import fields


def _structure(links, parent='base'):
    # 忽略名称、兄弟顺序和固定垫块，保留运动副类型与串并联关系。
    children = []
    for link in links:
        if link['parent'] == parent:
            subtree = _structure(links, link['id'])
            if link['joint'] == 'fixed':
                children.extend(subtree)
            else:
                children.append((link['joint'], subtree))
    return tuple(sorted(children))


def _ease(i, n):
    u = min(n, max(0, i)) / n
    return u**3 * (10 + u * (-15 + 6 * u))


class Case:
    def __init__(self, raw):
        fields(raw, 'assembly physics steps hold goals checks', 'obstacles', '跟踪任务')
        a = self.a = Assembly(raw['assembly'])
        require(len(a.names) <= 4 and sum(len(x['shapes']) for x in a.spec['links']) <= 12,
                '跟踪任务至多 4 个驱动轴、12 个连杆实体')
        self.structure = _structure(a.spec['links'])
        self.physics = raw['physics']
        fields(self.physics, 'dt motors', 'gravity links', 'physics')
        self.dt = real(self.physics['dt'], 'dt', 1e-4, 0.01)
        self.n, self.hold = raw['steps'], raw['hold']
        require(type(self.n) is int and 24 <= self.n <= 128 and type(self.hold) is int
                and 4 <= self.hold <= self.n, 'steps 需为 24~128，hold 需为 4~steps 的整数')
        self.duration = self.dt * self.n
        obstacles = raw.get('obstacles', [])
        require(isinstance(obstacles, list) and len(obstacles) <= 8, '至多 8 个障碍物')
        self.obstacles = [validate_shape(s) for s in obstacles]
        self.checks, self.goals = raw['checks'], raw['goals']
        require(isinstance(self.goals, list) and 1 <= len(self.goals) <= 4, 'goals 需要 1~4 个目标')
        for row in (self.checks, *self.goals):
            require(isinstance(row, dict) and row.keys() == set(a.names), '目标和判据须逐一覆盖驱动轴')
        self.speed = dict(zip(a.names, a.speeds))
        self.home = dict(zip(a.names, a.home))
        moves = []
        for k, (lo, hi) in zip(a.names, a.limits):
            c = self.checks[k]
            fields(c, 'tracking settled velocity', label=k)
            track = real(c['tracking'], 'tracking', 1e-10)
            real(c['settled'], 'settled', 1e-10, track)
            real(self.speed[k], 'speed', 1e-5, 100)
            real(c['velocity'], 'velocity', 1e-10, self.speed[k] / 5)
            start, motion = self.home[k], []
            for goal in self.goals:
                end = real(goal[k], k, lo, hi)
                move = delta(end, start)
                require(abs(move) > max(4 * delta(track, 0), delta(1e-6, 0)),
                        f'{k} 目标行程须超过跟踪容差的四倍且大于 1e-6')
                motion.append(move)
                start = end
            moves.append(tuple(motion))
        self.identity = (self.structure, tuple(sorted(moves)))
        plant = self.build()
        self.xml = plant.xml.encode()
        self.limits = {k: self.physics['motors'][k]['limit'] for k in a.names}

    def build(self):
        return Plant(self.a, self.obstacles, self.physics)

    def reference(self, tick):
        index, i = divmod(tick, self.n + self.hold)
        start = self.goals[index - 1] if index else self.home
        goal = self.goals[index]
        before, now, after = [_ease(j, self.n) for j in (i - 1, i, i + 1)]
        result = {}
        for key in self.a.names:
            change = goal[key] - start[key]
            result[key] = dict(q=start[key] + now * change, next=goal[key] if i + 1 >= self.n else
                               start[key] + after * change, v=(now - before) * change / self.dt,
                               a=(after - 2 * now + before) * change / self.dt**2)
        return result, i >= self.n + self.hold // 2


def _measure(peaks, case, tick, state, reference, settling):
    first = None
    for key, c in case.checks.items():
        for metric in ('tracking', 'settled', 'velocity') if settling else ('tracking',):
            actual, target = ((state['v'][key], 0) if metric == 'velocity' else
                              (state['q'][key], reference[key]['next']))
            error = float(abs(delta(actual, target)))
            previous = peaks[key].get(metric)
            if previous is None or error > previous['error'] or (
                    error == previous['error'] and previous['ok'] and not within(actual, target, c[metric])):
                row = dict(axis=key, tick=tick, kind=metric, actual=actual, target=target,
                           error=error, limit=c[metric], ratio=error / c[metric],
                           ok=within(actual, target, c[metric]))
                peaks[key][metric] = row
                if not row['ok']:
                    first = first or dict(row, code='check', reason=f'{key} 实测 {metric} 超差')
    return first


def trial(case, policy, *, pulse=None, replay=None, blocked=None):
    plant = case.build()
    import mujoco as mj

    model, names = plant.model, case.a.names
    dof = {k: int(model.jnt_dofadr[model.joint(k).id]) for k in names}
    acceleration, inertia = np.zeros(model.nv), np.empty(model.nv)
    sweep = Sweep(plant, case.physics)
    state = initial = plant.state()
    failure = state['failure'] or sweep.summary()['first_unmet']
    rows, first, peaks = [], None, {k: {} for k in names}
    integral = dict.fromkeys(names, 0.0)
    count = (case.n + case.hold) * len(case.goals)
    for tick in range(count):
        if failure:
            break
        ref, settling = case.reference(tick)
        axes = {}
        for k in names:
            speed = case.speed[k]
            e = (ref[k]['q'] - state['q'][k]) / (speed * case.duration)
            integral[k] += e / case.n
            sample = dict(error=e, rate_error=(ref[k]['v'] - state['v'][k]) / speed,
                          velocity=state['v'][k] / speed, flow=ref[k]['v'] / speed,
                          acceleration=ref[k]['a'] * case.duration / speed, integral=integral[k])
            u = command(policy, sample)
            acceleration[dof[k]] = u * speed / case.duration
            axes[k] = dict(sample=sample, command=u)
        # 加速度映射沿用全部驱动的惯量耦合。每步唯一写入口是 Plant.step 的限幅力。
        mj.mj_mulM(model, plant.data, inertia, acceleration)
        requested, effort, saturated = {}, {}, False
        for k in names:
            limit = case.limits[k]
            nominal = state['bias'][k] + float(inertia[dof[k]])
            requested[k] = nominal if replay is None else replay[tick]['requested'][k]
            force = requested[k] + (pulse['force'] if pulse and tick == pulse['tick'] and k == pulse['axis'] else 0)
            saturated |= abs(force) > limit
            effort[k] = 0.0 if k == blocked else min(limit, max(-limit, force))
        previous = state
        state = plant.step(effort)
        failure = state['failure'] or sweep.advance()
        for k in names:
            axes[k]['measured'] = (state['v'][k] - previous['v'][k]) * case.n / case.speed[k]
        check = _measure(peaks, case, tick, state, ref, settling)
        first = first or check
        rows.append(dict(tick=tick, reference=ref, axes=axes, requested=requested, saturated=saturated,
                         applied=effort, state=state, failure=failure))
    worst = max((m['ratio'] for values in peaks.values() for m in values.values()), default=0.0)
    result = dict(ok=not (first or failure), steps=len(rows), expected=count, peaks=peaks, worst=worst,
                  sweep=sweep.summary(), first_unmet=first or failure, physical_failure=failure,
                  pulse=pulse, blocked=blocked, open_loop=replay is not None, policy=sha(encode(policy)))
    return dict(initial=initial, rows=rows, result=result)


def archive(folder, episode):
    folder.mkdir(parents=True)
    data = b''.join(encode(row) + b'\n' for row in [dict(state=episode['initial']), *episode['rows']])
    put(folder / 'steps.jsonl', data)
    result = dict(episode['result'], trace=sha(data))
    put(folder / 'result.json', result)
    return result


def challenge(folder, case, policy, positive, axis):
    # 临时抵消首段运动。在同一扰动下将原控制力回放至另一台从初态重建的机构。
    tick, limit = case.n // 3, case.limits[axis]
    pulse = dict(axis=axis, tick=tick, force=math.copysign(limit / 10, case.home[axis] - case.goals[0][axis]))
    base = positive['rows']
    disturbed = trial(case, policy, pulse=pulse)
    replay = trial(case, policy, pulse=pulse, replay=base)
    blocked = trial(case, policy, blocked=axis)
    for name, episode in (('closed', disturbed), ('replay', replay), ('blocked', blocked)):
        archive(folder / name, episode)
    closed, opened = disturbed['rows'], replay['rows']
    result = dict(axis=axis, pulse=pulse, recovered=disturbed['result']['ok'],
                  replay_failure=replay['result']['first_unmet'], block_failure=blocked['result']['first_unmet'])
    blocked_rows = blocked['rows']
    witness = result['block_failure'] or {}
    result['block_detected'] = (
        witness.get('axis') == axis and witness.get('kind') == 'tracking'
        and all(row['applied'][axis] == row['state']['effort'][axis] == 0 for row in blocked_rows)
        and any(abs(b['state']['effort'][axis]) > limit * 1e-9 and
                b['state']['q'][axis] != f['state']['q'][axis]
                for b, f in zip(base, blocked_rows[:witness['tick'] + 1])))
    response = tick + 1
    if len(closed) > response and len(opened) > response:
        prefix = base[:tick] == closed[:tick] == opened[:tick] and closed[tick] == opened[tick]
        injected = closed[tick]['state']['effort'][axis] - base[tick]['state']['effort'][axis]
        effect = closed[tick]['state']['v'][axis] - base[tick]['state']['v'][axis]
        change = closed[response]['applied'][axis] - opened[response]['applied'][axis]
        samples = [rows[response]['axes'][axis]['sample'] for rows in (base, closed)]
        changed = [i for i, term in enumerate(policy['terms']) if isinstance(term['expr'], dict) and
                   abs(term['gain'] * (value(term['expr'], samples[1]) - value(term['expr'], samples[0]))) > 1e-9]
        failure = result['replay_failure'] or {}
        result.update(prefix=prefix, injected=injected, delta_velocity=effect, delta_effort=change,
                      changed_terms=changed, response_tick=response,
                      causal=(prefix and math.isclose(injected, pulse['force'], rel_tol=1e-8)
                              and effect * injected > 0 and effect * change < 0 and bool(changed)
                              and failure.get('axis') == axis and failure.get('kind') == 'tracking'
                              and failure['tick'] >= response))
    result['ok'] = result['recovered'] and result['block_detected'] and result.get('causal', False)
    put(folder / 'witness.json', result)
    return result
