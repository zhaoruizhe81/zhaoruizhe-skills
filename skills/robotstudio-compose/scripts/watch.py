"""Recheck Simulator.Tick samples and delegate optional interpolated full-cell checks."""
from bisect import bisect_left, bisect_right
import math

# Both readers convert identical SDK joint units. Allow roundoff, not a whole motion step.
_ANGLE_EPS_DEG = 1e-6


def _require(ok, reason):
    if not ok:
        raise ValueError('watch ' + reason)


def _number(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def validate_watch(p):
    _require(isinstance(p, dict), '规划格式错误')
    if 'watch' not in p:
        return
    spec = p['watch']
    _require(isinstance(spec, dict) and set(spec)-{'full_cell','continuous'} == {'pairs', 'max_step_deg', 'max_gap_ms'}
             and spec.get('full_cell', True) is True, '需 pairs、max_step_deg、max_gap_ms，可选 full_cell=true')
    if 'continuous' in spec:
        _require(spec['continuous'] is True and spec.get('full_cell') is True, 'continuous 需要 full_cell=true')
    step, gap = spec['max_step_deg'], spec['max_gap_ms']
    _require(_number(step) and 0 < step <= 180, 'max_step_deg 须大于 0 且不超过 180°')
    _require(_number(gap) and 1 <= gap <= 500 and gap == int(gap), 'max_gap_ms 须为 1 到 500 的整数')
    pairs, layout = spec['pairs'], p.get('layout')
    _require(isinstance(pairs, list) and 1 <= len(pairs) <= 32, 'pairs 需 1 到 32 对对象')
    _require(isinstance(layout, dict), '缺少 layout')
    seen = set()
    for i, pair in enumerate(pairs):
        where = f'pairs[{i}]'
        _require(isinstance(pair, list) and len(pair) == 2, where + ' 需两个布局名')
        for name in pair:
            _require(isinstance(name, str) and name and name != 'piece' and name in layout,
                     f'{where} 需存在的非 piece 布局名，收到 {name!r}')
        key = frozenset(pair)
        _require(len(key) == 2 and key not in seen, where + ' 对象相同或对象对重复')
        seen.add(key)
    if spec.get('full_cell'):
        from cell_watch import inventory
        inventory(p)


def _check_pairs(w, pairs):
    _require(w.get('source') == 'Simulator.Tick' and _number(w.get('near_miss')) and w['near_miss'] == 0,
             '采样来源或近失距不符')
    _require(w.get('pairs') == pairs, 'pairs 与规划不符')
    for key in ('checks', 'hits', 'collisions'):
        _require(isinstance(w.get(key), list) and len(w[key]) == len(pairs), key + ' 对象对记录缺失')
    failures = []
    for (a, b), hits, times in zip(pairs, w['hits'], w['collisions']):
        _require(type(hits) is int and hits >= 0 and isinstance(times, list), f'{a}/{b} 碰撞记录无效')
        if times:
            failures.append(f'{a}/{b} 在 {times[0]} ms 首次采样碰撞，共 {hits} 次')
        elif hits:
            failures.append(f'{a}/{b} 有 {hits} 次碰撞但缺少时间')
    _require('overflow_ms' in w, '缺少超限标记')
    if w['overflow_ms'] is not None:
        failures.append(f"JSON 采样超限，时刻 {w['overflow_ms']} ms")
    _require(isinstance(w.get('errors'), list), '缺少 errors 采样异常记录')
    if w['errors']:
        err = w['errors'][0]
        _require(isinstance(err, dict), '采样异常记录无效')
        failures.append(f"{err.get('source')} 在 {err.get('ms')} ms 采样异常 {err.get('message')}")
    if failures:
        raise ValueError('watch ' + '。'.join(failures))


def _clock(w, history, gap_limit):
    times, ticks = w.get('ms'), w.get('ticks')
    # Start and Stop bracket the actual Tick sequence, including equal-time observations.
    _require(type(ticks) is int and ticks > 0 and isinstance(times, list) and len(times) == ticks + 2,
             'Tick 数量与起止采样不符')
    _require(all(_number(t) and t >= 0 for t in times), '采样时间无效')
    _require(_number(w.get('start_ms')) and _number(w.get('end_ms')) and
             w['start_ms'] == times[0] < times[-1] == w['end_ms'], '起止时间与采样不符')
    peak = 0
    for i in range(1, len(times)):
        gap = times[i] - times[i-1]
        _require(0 <= gap <= gap_limit, f'{times[i]} ms 采样间隔 {gap} ms，限制 {gap_limit} ms')
        peak = max(peak, gap)
    _require(isinstance(history, list) and history, '缺少 history')
    previous = times[0]
    for i, frame in enumerate(history):
        _require(isinstance(frame, dict) and _number(frame.get('ms')) and previous <= frame['ms'] <= times[-1],
                 f'未覆盖 history[{i}] 或其时序错误')
        previous = frame['ms']
    return peak


def _angles(q):
    return isinstance(q, list) and len(q) == 6 and all(map(_number, q))


def _joints(name, samples, times, limit, history):
    _require(isinstance(samples, list) and len(samples) == len(times), name + ' 关节采样数量不符')
    peak = 0
    previous = None
    poses = []
    for ms, q in zip(times, samples):
        if q == '=' and previous is not None:
            poses.append(previous)
            continue
        _require(_angles(q), f'{name} 在 {ms} ms 六轴角度无效')
        if previous is not None:
            # Joint positions are absolute. A full turn must not disappear modulo 360.
            for axis, (a, b) in enumerate(zip(previous, q), 1):
                step = abs(b - a)
                if step > limit:
                    raise ValueError(f'watch {name} J{axis} 在 {ms} ms 关节跳变 {step}°，限制 {limit}°')
                peak = max(peak, step)
        previous = q
        poses.append(q)
    _match_history(name, times, poses, history)
    return peak


def _match_history(name, times, poses, history):
    index = 0
    for i, frame in enumerate(history):
        ms = frame['ms']
        q = frame['joints_deg'][name]
        where = f'history[{i}] {name} 在 {ms} ms'
        _require(_angles(q), where + ' 六轴角度无效')
        # The two callbacks may read on opposite sides of a simulator update.
        # Keep all coincident rows and just the immediately bracketing reads, in order.
        index = max(index, bisect_left(times, ms) - 1)
        stop = min(len(times), bisect_right(times, ms) + 1)
        best = (math.inf, 0)
        while index < stop:
            error, axis = max((abs(a - b), j) for j, (a, b) in enumerate(zip(q, poses[index]), 1))
            if error <= _ANGLE_EPS_DEG:
                break
            best = min(best, (error, axis))
            index += 1
        else:
            raise ValueError(f'watch {where} 与 Tick 关节角不符，最接近的采样 J{best[1]} 相差 {best[0]:.8g}°')


def check_watch(p, data, *, catalog=None):
    """Check the full trace against the optional plan, returning measured sample limits."""
    validate_watch(p)
    if 'watch' not in p:
        return None
    spec = p['watch']
    _require(isinstance(data, dict) and isinstance(data.get('watch'), dict), '缺少逐步采样证据')
    w = data['watch']
    _check_pairs(w, spec['pairs'])
    gap = _clock(w, data.get('history'), spec['max_gap_ms'])
    times = w['ms']
    for pair, count in zip(spec['pairs'], w['checks']):
        _require(type(count) is int and count == len(times), '/'.join(pair) + ' 碰撞检查次数不符')
    tasks = p.get('tasks', p.get('controllers'))
    _require(isinstance(tasks, dict) and tasks and all(isinstance(c, dict) and isinstance(c.get('robot'), str)
                                                     for c in tasks.values()), '缺少任务与机器人绑定')
    robots = {c['robot'] for c in tasks.values()}
    joints = w.get('joints_deg')
    _require(isinstance(joints, dict) and set(joints) == robots, '机器人关节列表与规划不符')
    for i, frame in enumerate(data['history']):
        _require(isinstance(frame.get('joints_deg'), dict) and set(frame['joints_deg']) == robots,
                 f'history[{i}] 机器人关节列表与规划不符')
    peaks = {r: _joints(r, joints[r], times, spec['max_step_deg'], data['history']) for r in sorted(robots)}
    result = dict(scope='sampled', source=w['source'], pairs=spec['pairs'], checks=sum(w['checks']), collisions=0,
                  ticks=w['ticks'], samples=len(times), start_ms=times[0], end_ms=times[-1], max_gap_ms=gap,
                  peak_joint_step_deg=peaks)
    if spec.get('full_cell'):
        from cell_watch import audit
        result['full_cell']=audit(p,data,catalog)
    return result
