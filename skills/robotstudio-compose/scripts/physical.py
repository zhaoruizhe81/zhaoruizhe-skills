"""从世界位姿、仿真时钟和信号边沿独立复判输送、喷涂、取放与末态堆叠。"""
import math

from actions import expand
from compile_plan import size
from planning import require


GREY = '#D3D3D3'
CONTACT_MM = .01  # 6.08 实测落位舍入约 0.002 mm，与规划的落位容差分开。
STEP_MS = 25
SKEW_MS = 3 * STEP_MS  # 组件、视图和信号边沿可能分别相差一个仿真步。
MAX_SAMPLE_MS = 500


def _xyz(pose):
    v = pose['xyz']
    require(len(v) == 3 and all(type(x) in (int, float) and math.isfinite(x) for x in v), '无效位置 xyz')
    return v


def _unit(q):
    norm = math.hypot(*q)
    require(len(q) == 4 and abs(norm-1) < 1e-5, '无效姿态四元数')
    return tuple(x/norm for x in q)


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _delta(a, b):
    return tuple(x-y for x, y in zip(a, b))


def _axes(pose):
    # 局部 X、Y、Z 三根单位轴在世界系中的方向。记录中的四元数按 wxyz 排列。
    w, x, y, z = _unit(pose['quat'])
    return ((1-2*(y*y+z*z), 2*(x*y+w*z), 2*(x*z-w*y)),
            (2*(x*y-w*z), 1-2*(x*x+z*z), 2*(y*z+w*x)),
            (2*(x*z+w*y), 2*(y*z-w*x), 1-2*(x*x+y*y)))


def _horizontal(yaw):
    a = math.radians(yaw)
    c, s = math.cos(a), math.sin(a)
    return ((c, s, 0), (-s, c, 0))


def rotation_gap(a, b):
    return 2*math.degrees(math.acos(min(1, abs(_dot(_unit(a), _unit(b))))))


def slot_error(p, world, tray, n, pose):
    delta = _delta(_xyz(pose), world[tray][:3])
    actual = [_dot(delta, axis) for axis in _horizontal(world[tray][3])] + [delta[2]]
    t = p['layout'][tray]
    nx, ny, _ = t['grid']
    level, rem = divmod(n, nx*ny)
    row, col = divmod(rem, nx)
    target = [(2*col+1-nx)*t['pitch'][0]/2, (2*row+1-ny)*t['pitch'][1]/2,
              (level+1)*size(p, 'piece')[2]]
    return dict(tray=tray, layer=level+1, row=row+1, col=col+1, expected_mm=target,
                actual_mm=actual, error_mm=math.dist(actual, target),
                error_deg=rotation_gap(pose['quat'], (1, 0, 0, 0)))


def _footprint(key, pose, dims):
    u, v, normal = _axes(pose)
    w, d, h = dims
    # 必须能平放才能按水平矩形做分离轴检查。倾斜导致的角点高差及上下表面错位也计入。
    require(normal[2] > 0 and w*abs(u[2])+d*abs(v[2])+h*math.hypot(*normal[:2]) <= CONTACT_MM,
            f'{key} 支撑面倾斜，工件未平放')
    return _xyz(pose), _horizontal(math.degrees(math.atan2(u[1], u[0]))), dims


def _surface(p, world, name):
    return world[name][:3], _horizontal(world[name][3]), size(p, name)


def _radius(box, axis):
    return sum(abs(_dot(a, axis))*span/2 for a, span in zip(box[1], box[2]))


def _margin(base, box):
    delta = _delta(box[0], base[0])
    return min(span/2 - abs(_dot(delta, axis)) - _radius(box, axis)
               for axis, span in zip(base[1], base[2]))


def _overlap(a, b):
    delta = _delta(a[0], b[0])
    dz = a[2][2] - abs(delta[2])  # 全部工件共用同一组尺寸。
    return min(dz, *(_radius(a, axis)+_radius(b, axis)-abs(_dot(delta, axis))
                     for axis in a[1]+b[1]))


def check_stack(p, world, panels):
    """同列要求整面支撑，跨托盘也在世界系逐对检查。输入工件原点在顶面中心。"""
    dims = size(p, 'piece')
    boxes, columns, supports = {}, {}, {}
    for batch in p['process']['batches']:
        tray = batch['tray']
        nx, ny, _ = p['layout'][tray]['grid']
        placed = columns.setdefault(tray, [])
        for _ in range(batch['count']):
            key = f'Panel_{len(boxes)+1}'
            require(key in panels, f'缺少 {key} 末态')
            try:
                boxes[key] = _footprint(key, panels[key]['pose'], dims)
            except (ValueError, KeyError, TypeError, OverflowError) as exc:
                raise ValueError(f'{key} 末态位姿错误 {exc}') from exc
            supports[key] = (tray, placed[-nx*ny] if len(placed) >= nx*ny else None)
            placed.append(key)
    require(boxes and boxes.keys() == panels.keys(), '工件末态与批次不符')

    keys = list(boxes)
    for i, key in enumerate(keys):
        for other in keys[:i]:
            depth = _overlap(boxes[key], boxes[other])
            require(depth <= CONTACT_MM, f'{other} 与 {key} 实体重叠 {depth:.4f} mm')

    contacts = []
    for key, box in boxes.items():
        tray, below = supports[key]
        deck = _surface(p, world, tray)
        edge = _margin(deck, box)
        require(edge >= -CONTACT_MM, f'{key} 在托盘 {tray} 越界 {-edge:.4f} mm')
        base = boxes[below] if below else deck
        gap = box[0][2] - dims[2] - base[0][2]
        label = f'{below} 与 {key} 层间' if below else f'托盘 {tray} 与 {key} 底面'
        require(abs(gap) <= CONTACT_MM, f'{label} 间距 {gap:.4f} mm，支撑异常')
        margin = _margin(base, box)
        require(margin >= -CONTACT_MM, f'{label} 支撑不足，悬出 {-margin:.4f} mm')
        contacts.append(dict(piece=key, support=below or tray, gap_mm=gap, margin_mm=margin, edge_mm=edge))
    return dict(parts=len(keys), pairs=len(keys)*(len(keys)-1)//2, contacts=contacts,
                max_gap_mm=max(abs(c['gap_mm']) for c in contacts), epsilon_mm=CONTACT_MM)


def _windows(samples, key):
    intervals = []
    start = None
    for i, f in enumerate(samples):
        on = f['signals'][key]
        if on and start is None:
            start = i
        elif not on and start is not None:
            intervals.append((start, i))
            start = None
    require(start is None, key+' 未复位')
    require(intervals, '缺少 '+key+' 上升沿')
    return intervals


def window(samples, key):
    intervals = _windows(samples, key)
    require(len(intervals) == 1, key+' 重复')
    return intervals[0]


def _batch(p, key):
    number = int(key.removeprefix('Panel_'))
    require(number > 0 and key == f'Panel_{number}', '无效工件编号 '+key)
    last = 0
    for batch in p['process']['batches']:
        last += batch['count']
        if number <= last:
            return number, batch.get('spray', 'spray' in p['controllers'])
    raise ValueError(key+' 不在规划批次中')


def _check_task(frames, controller, active):
    task = controller['name']+'/'+controller['task']
    done = active.removesuffix('Ready')+'Done'
    for f in frames:
        if (f['signals'][active] or f['signals'][done]) and f['tasks'].get(task) != 'Started':
            edge = active if f['signals'][active] else done+' 复位'
            raise ValueError(f"{task} 在 {f['ms']} ms 等待 {edge} 应答时状态为 {f['tasks'].get(task, '缺失')}")


def _task_timing(controller, sprayed):
    # 只取声明的开枪速度和应答保持时间。轨迹、目标与信号顺序仍独立复算。
    if 'actions' not in controller:
        return .15, 250
    painting = done = False
    speeds, hold = [], 0
    for _, action in expand(controller['actions'], sprayed):
        if action.get('signal') == 'doDone':
            done = action['value']
        elif action.get('signal') == 'doSpray':
            painting = action['value']
        elif done and action['op'] == 'delay':
            hold += action['ms']
        elif painting and action['op'] in ('linear', 'joint'):
            speeds.append(action['speed'])
    return max(speeds, default=150)/1000, hold


def _check_reset(frames, key, done, off, reset, hold):
    require(frames[off]['ms']-frames[done]['ms'] <= MAX_SAMPLE_MS, key+' 应答后 Ready 延迟复位')
    require(frames[reset]['ms']-frames[done]['ms'] >= hold-SKEW_MS, key+' 应答保持过短，提前复位')
    deadline = max(frames[done]['ms']+hold, frames[off]['ms']) + MAX_SAMPLE_MS
    require(frames[reset]['ms'] <= deadline, key+' 延迟复位')


def _pick_wait(pro, frames, ready, grip, mm):
    require(ready < grip, '取件前 Vacuum 已开启')
    for f in frames[ready:grip+1]:
        require(math.dist(_xyz(f['part']), pro['pick']) <= min(1, mm),
                f"取件等待区间偏移，{f['ms']} ms 未停在取件点")


def _pauses(pro, sprayed):
    pauses, delay = {}, 0
    for _, action in expand(pro.get('actions', []), sprayed):
        if action['op'] == 'delay':
            delay += action['ms']
        else:
            pauses[action.get('task') or action.get('segment')] = delay
            delay = 0
    return pauses


def _transport(pro, frames, ready, mm, station=None, legacy=False):
    """按每段实测 X 位移反算行程时间，保留首帧前已输送的一小段。"""
    feed, paint, pick = (pro[k][0] for k in ('feed', 'paint', 'pick'))
    tin, tout = pro['travel_ms']
    vin, vout = (feed-paint)/tin, (paint-pick)/tout
    samples = frames[:ready+1]
    times = [f['ms'] for f in samples]
    xyz = [_xyz(f['part']) for f in samples]
    xs = [v[0] for v in xyz]
    first_ms = (feed-xs[0])/vin
    period = max((b-a for a, b in zip(times, times[1:])), default=0)
    require(-CONTACT_MM <= feed-xs[0] and first_ms <= min(times[0], period)+SKEW_MS and xs[0] > paint,
            f'进料起点缺失，首帧相距 {first_ms:.1f} ms 行程')
    require(all(abs(v[k]-pro['pick'][k]) <= 1 for v in xyz for k in (1, 2)), '输送高度或中心线偏移')
    require(all(b <= a+1 for a, b in zip(xs, xs[1:])), '输送方向反转')
    pauses = _pauses(pro, station is not None)
    begin = times[0]-first_ms
    if 'dispatch' in pro:
        # The first asynchronous VC query may span several Ticks. The exact
        # start is checked on the Tick stream against the previous count edge.
        start, end = window(samples, 'PickPrep')
        require(start<=1 and end<ready and
                all(abs(x-feed) <= CONTACT_MM for x in xs[:end]), '准备期进料提前或延迟')
        begin = times[end]
    if pauses.get('feed') and abs(xs[0]-feed) <= CONTACT_MM:
        moved = next((i for i, x in enumerate(xs) if x < feed-CONTACT_MM), None)
        require(moved is not None, '进料缺少移动证据')
        begin = times[moved]-(feed-xs[moved])/vin
        require(abs(begin-times[0]-pauses['feed']) <= period+SKEW_MS, '进料前等待时长异常')
    finish = times[-1]-pauses.get('pick', 0)
    dwell = pauses.get('transfer', 0)
    if station:
        start, stop, reset = station
        require(all(math.dist(v, pro['paint']) <= mm for v in xyz[start:stop]), '输送交接未停在喷涂位')
        # 由候选包内组件确定握手协议。旧站在 Ready 下降沿启动滚筒。
        anchor = stop if legacy else reset
        require(all(abs(x-paint)<=min(1,mm) for x in xs[stop:anchor]), 'SprayDone 复位前提前出料')
        enter, leave = times[start]-pauses.get('spray', 0), times[anchor]+dwell
    else:
        # 跳喷时没有握手边沿。用交接两侧的独立采样估计到达和离开时刻。
        before = max(i for i, x in enumerate(xs) if x > paint)
        after = next((i for i, x in enumerate(xs) if x < paint), None)
        require(after is not None and before < after, '缺少输送交接证据')
        enter = times[before]+(xs[before]-paint)/vin
        leave = times[after]-(paint-xs[after])/vout
        require(abs(leave-enter-dwell) <= SKEW_MS, '输送交接速度异常')
    measured = [enter-begin, finish-leave]
    for stage, elapsed, target in zip(('进料', '出料'), measured, (tin, tout)):
        require(abs(elapsed-target) <= SKEW_MS, f'{stage} travel_ms 异常，实测 {elapsed:.1f}，预期 {target}')
    for i, (t, x) in enumerate(zip(times, xs)):
        if t < begin:
            require(abs(x-feed) <= 1, '进料前工件移动')
        elif t < enter:
            require(abs(t-begin-(feed-x)/vin) <= SKEW_MS, f'进料速度异常，{t} ms')
        elif t < leave:
            require(abs(x-paint) <= mm, f'输送交接未停在喷涂位，{t} ms')
        elif t <= finish:
            require(abs(t-leave-(paint-x)/vout) <= SKEW_MS, f'出料速度异常，{t} ms')
        else:
            require(abs(x-pick) <= 1, '取件等待区间偏移')
        if i:
            dt = times[i]-times[i-1]
            if begin <= times[i-1] and t <= enter:
                require(abs((xs[i-1]-x)/vin-dt) <= SKEW_MS, f'进料相邻采样速度异常，{t} ms')
            if leave <= times[i-1] and t <= finish:
                require(abs((xs[i-1]-x)/vout-dt) <= SKEW_MS, f'出料相邻采样速度异常，{t} ms')
    return measured


def _gun_tip(gun):
    # 两份 6.08 历史包的 ECCO_70AS__03 工具帧均为 (59,0,204) mm、绕 Y 正转 60°。
    u, _, w = _axes(gun)
    point = [x+59*a+204*b for x, a, b in zip(_xyz(gun), u, w)]
    axis = [(math.sqrt(3)*a+b)/2 for a, b in zip(u, w)]
    return point, axis


def _sweep(p, frames, paint, end, release, speed):
    legacy = not any('nozzle' in f for f in frames)
    calibrated = size(p, p['controllers']['spray']['tool']) == 'Tools/ECCO_70AS__03'
    require(not legacy or calibrated, '缺少 nozzle，未知喷枪原点到 TCP 的偏移')
    pro = p['process']
    half, mm = pro['stroke']/2, release['mm']
    points, local = [], []
    for f in frames[paint:end]:
        if legacy:
            point, axis = _gun_tip(f['gun'])
        else:
            require(f.get('nozzle'), f"{f['ms']} ms 缺少喷嘴 TCP nozzle")
            point, axis = _xyz(f['nozzle']), _axes(f['nozzle'])[2]
            if calibrated and f.get('gun'):
                tip, normal = _gun_tip(f['gun'])
                require(math.dist(point, tip) <= 1 and _dot(axis, normal) >= math.cos(math.radians(1)),
                        f"{f['ms']} ms 喷枪原点与喷嘴 TCP 不符")
        axes = _axes(f['part'])
        require(_dot(axis, axes[2]) <= -math.cos(math.radians(release['deg'])), '喷嘴朝向与工件法向不符')
        points.append(point)
        offset = _delta(point, _xyz(f['part']))
        local.append([_dot(offset, a) for a in axes])
    xs = [v[0] for v in local]
    coverage = xs[0]-xs[-1]
    require(coverage > 0 and all(b <= a+CONTACT_MM for a, b in zip(xs, xs[1:])), '喷嘴扫过方向错误')
    require(any(xs[-1] < x < xs[0] for x in xs[1:-1]), '喷嘴缺少途中采样')
    # 末个开枪采样可能早于终点。按规划速度和到关枪边沿的间隔限制未见的尾段。
    tail = speed*(frames[end]['ms']-frames[end-1]['ms']) + mm
    require(coverage > .75*pro['stroke'] and abs(xs[0]-half) <= mm and abs(xs[-1]+half) <= tail,
            f'喷嘴覆盖窗口错误，实测 {xs[0]:.2f} → {xs[-1]:.2f} mm')
    for i, (x, y, z) in enumerate(local, paint):
        t = frames[i]['ms']
        require(abs(x) <= half+mm and abs(y) <= mm, f'喷嘴偏离喷涂窗口，{t} ms')
        require(abs(z-pro['gap']) <= mm, f'喷嘴 gap 错误，{t} ms 实测 {z:.2f} mm')
        if i > paint:
            dx = xs[i-paint-1]-x
            require(dx <= speed*(t-frames[i-1]['ms']+SKEW_MS), f'喷嘴扫过速度异常，{t} ms')
    travel = math.dist(points[0], points[-1])
    if frames[paint].get('gun') and frames[end-1].get('gun'):
        travel = math.dist(_xyz(frames[paint]['gun']), _xyz(frames[end-1]['gun']))
    return dict(gun_travel_mm=travel, coverage_mm=coverage, nozzle_measured=not legacy,
                max_gap_error_mm=max(abs(v[2]-pro['gap']) for v in local),
                pending=['缺少实测喷嘴 TCP nozzle，仅按历史喷枪模型原点复核'] if legacy else [])


def _spray(p, frames, color, release, sprayed, legacy=False):
    pro, mm = p['process'], release['mm']
    if sprayed:
        controller = p['controllers']['spray']
        _check_task(frames, controller, 'SprayReady')
        for key in ('SprayReady', 'SprayOn', 'SprayDone'):
            require(any(f['signals'][key] for f in frames), '缺少 '+key+' 上升沿')
        start, stop = window(frames, 'SprayReady')
        paint, end = window(frames, 'SprayOn')
        done, reset = window(frames, 'SprayDone')
    ready, _ = window(frames, 'PickReady')
    grip = next((i for i, f in enumerate(frames) if f['signals']['Vacuum']), len(frames))
    _pick_wait(pro, frames, ready, grip, mm)
    result = dict(pick_ms=frames[ready]['ms'], elapsed_ms=frames[ready]['ms']-frames[0]['ms'],
                  color=color, sprayed=sprayed, pending=[])
    if not sprayed:
        for key in ('SprayReady', 'SprayOn', 'SprayDone'):
            require(not any(f['signals'][key] for f in frames), '跳喷工件出现 '+key)
        require(color == GREY and all(f['color'] == GREY for f in frames), '跳喷工件未保持灰色')
        return dict(result, travel_ms=_transport(pro, frames, ready, mm))

    require(start < paint < end <= done <= stop <= reset <= ready and frames[paint]['ms'] < frames[end]['ms'],
            '喷涂握手顺序错误')
    speed, hold = _task_timing(controller, True)
    travel = _transport(pro, frames, ready, mm, (start, stop, reset), legacy)
    _check_reset(frames, 'SprayDone', done, stop, reset, hold)
    change = next((i for i, f in enumerate(frames) if f['color'] != GREY), len(frames))
    require(paint <= change < end and all(f['color'] == color for f in frames[change:]),
            '喷涂颜色变化缺失或时机错误')
    result.update(_sweep(p, frames, paint, end, release, speed))
    return dict(result, ready_ms=frames[start]['ms'], paint_ms=frames[paint]['ms'],
                done_ms=frames[done]['ms'], travel_ms=travel)


def _motion(frames, key):
    # v500 加 2% 离散误差。对任意连续区间只给一次采样余量，避免逐帧累积放宽速度上限。
    speed = .51
    excess = 0
    for a, b in zip(frames, frames[1:]):
        length = math.dist(_xyz(a[key]), _xyz(b[key]))
        dt = b['ms']-a['ms']
        turn = rotation_gap(a[key]['quat'], b[key]['quat'])
        require(turn <= .5*(dt+SKEW_MS), f"{key} 路径姿态跳变，{b['ms']} ms 转动 {turn:.2f}°")
        excess = max(0, excess+length-speed*dt)
        require(excess <= speed*SKEW_MS,
                f"{key} 路径速度异常，{a['ms']} → {b['ms']} ms 位移 {length:.2f} mm")


def _carried(p, world, frames, grip, drop, target, release, label):
    held = frames[grip:drop]
    require(len(held) >= 3 and frames[grip]['ms'] < frames[drop]['ms'], label+' Vacuum 吸附区间证据不足')
    require(math.dist(_xyz(held[0]['tool']), _xyz(held[0]['part'])) <= release['mm'], label+' 吸附位置错误')
    gap = max(math.dist(_xyz(f['part']), _xyz(f['tool'])) for f in held)
    turn = max(rotation_gap(f['part']['quat'], f['tool']['quat']) for f in held)
    require(gap <= 30, f'{label} 吸附随动异常，最大偏移 {gap:.3f} mm')
    require(turn <= release['deg'], f'{label} 吸附姿态偏离夹具 {turn:.3f}°')
    require(math.dist(_xyz(frames[drop]['tool']), _xyz(frames[drop]['part'])) <= 30,
            label+' 释放时夹具未到达工件位置')

    clear = p['process']['clear']
    start = _xyz(held[0]['part'])
    base = world[p['controllers']['pick']['robot']][:3]
    # 关节转移可能向外拱起。以两端上方较远的撤离点到基座的距离再加一件高度作粗检。
    radius = max(math.dist(base, [*point[:2], clear]) for point in (start, target)) + size(p, 'piece')[2]
    for f in held:
        point = _xyz(f['part'])
        require(math.dist(point, base) <= radius and point[2] >= min(start[2], target[2])-release['mm'],
                f"{label} 路径越界，{f['ms']} ms 工件位置 {point}")
    require(max(f['part']['xyz'][2] for f in held) >= clear-release['mm'], label+' 抬升证据不足')
    return gap, turn


def _settled(p, world, frames, drop, until, name, final, release, label):
    mm, deg = release['mm'], release['deg']
    require(until > drop+1, label+' 释放后缺少撤离采样')
    stable = final if final is not None else frames[drop+1]['part']
    point = _xyz(stable)
    if final is None:
        dims = size(p, 'piece')
        x, y, z, _ = world[name]
        require(math.dist(point, (x, y, z+dims[2])) <= mm and abs(point[2]-z-dims[2]) <= CONTACT_MM,
                f'{label} 中转台落位错误，实测 {point}')
        require(rotation_gap(stable['quat'], (1, 0, 0, 0)) <= deg, label+' 中转台工件姿态错误')
        require(_margin(_surface(p, world, name), _footprint(label, stable, dims)) >= -CONTACT_MM,
                label+' 中转台越界')
    # 真空下降沿可能比竖直落位早一步。只放宽这一帧的高度，XY 仍须静止。
    for i in range(drop, until+1):
        f = frames[i]
        here = _xyz(f['part'])
        limit = min(mm, CONTACT_MM)
        height = min(mm, .15*STEP_MS) if i == drop else limit
        require(math.dist(here[:2], point[:2]) <= limit and abs(here[2]-point[2]) <= height,
                f"{label} 释放后工件移动，{f['ms']} ms")
        require(rotation_gap(f['part']['quat'], stable['quat']) <= (deg if i == drop else min(deg, .01)),
                f"{label} 释放后工件旋转，{f['ms']} ms")
    withdrawn = next((f for f in frames[drop+1:until+1]
                      if f['tcp']['xyz'][2] >= p['process']['clear']-mm
                      and math.dist(f['tcp']['xyz'][:2], point[:2]) <= mm), None)
    require(withdrawn is not None and withdrawn['ms'] > frames[drop]['ms'], label+' 释放后撤离未达 clear')
    if final is None:
        require(withdrawn['ms'] < frames[until]['ms'], label+' 再次吸附前未撤离')
    return withdrawn['ms']


def _grip_decision(p, world, slot, frames, number, panels, ready, off, grip, drop):
    """Rebuild the sensor reading from the observer's snapshot, before checking either DO."""
    pro = p['process']
    config = pro['grip_check']
    start, end = window(frames, 'GripReady')
    require(ready < start < grip and end == off, 'GripReady 需在请求后、取件前放行，随 PickReady 复位')
    elapsed = frames[start]['ms']-frames[ready]['ms']
    require(150-SKEW_MS <= elapsed <= config['timeout_ms']+SKEW_MS, 'GripReady 稳定时间不足或超时')
    require(math.dist(_xyz(frames[start]['part']), pro['pick']) <= 1, 'GripReady 放行时取件位缺件')
    require([i for i, f in enumerate(frames) if f.get('supports') is not None] == [start],
            'GripReady 上升沿需有独立的下层工件快照')
    prior = frames[start]['supports']
    require(isinstance(prior, dict) and set(prior) == {f'Panel_{i}' for i in range(1, number)},
            'GripReady 下层工件快照身份不符')
    deck = world[slot['tray']]
    u, v = _horizontal(deck[3])
    x, y, z = slot['expected_mm']
    below = [deck[i]+x*u[i]+y*v[i] for i in (0, 1)]+[deck[2]+z-size(p, 'piece')[2]]
    matches = []
    for key, sample in prior.items():
        xyz = _xyz(sample)
        require(sample['visible'] is True and math.dist(xyz, _xyz(panels[key]['pose'])) <= CONTACT_MM,
                key+' 放行快照与已落件末态不符')
        if math.dist(xyz, below) <= 1:
            matches.append(key)
    require(len(matches) == int(slot['layer'] > 1), '目标层缺少下层工件或支撑冲突')
    stacked = bool(matches)
    if stacked:
        asserted, reset = window(frames, 'Stacked')
        require(ready <= asserted < start and reset == off, 'Stacked 未在放行前锁定或未随请求复位')
    else:
        require(not any(f['signals']['Stacked'] for f in frames), '空托盘误报 Stacked')
    output, other = ('StackHold', 'DeckHold') if stacked else ('DeckHold', 'StackHold')
    require(not any(f['signals'][other] for f in frames), '握持分支错误或输出同时有效 '+other)
    on, reset = window(frames, output)
    require(grip <= on < reset < drop and frames[on]['ms']-frames[grip]['ms'] <= SKEW_MS,
            output+' 应在真空开启时启动且先于释放复位')
    hold = frames[reset]['ms']-frames[on]['ms']
    expected = config['stack_ms' if stacked else 'deck_ms']
    require(abs(hold-expected) <= SKEW_MS, f'{output} 握持时长异常，实测 {hold} ms，预期 {expected} ms')
    require(reset-on >= 2 and all(math.dist(_xyz(f[key]), pro['pick']) <= 1
                                  for f in frames[on:reset] for key in ('part', 'tcp')),
            output+' 握持期间缺少稳态证据或提前起升')
    return dict(input='Stacked', value=int(stacked), output=output, hold_ms=hold, expected_ms=expected,
                ready_ms=frames[start]['ms'], on_ms=frames[on]['ms'], off_ms=frames[reset]['ms'],
                support=matches[0] if stacked else slot['tray'], target_support_mm=below,
                observed_panel_mm=prior[matches[0]]['xyz'] if stacked else None)


def _coat_decision(p, frames, ready, off, grip, sprayed):
    pro=p['process']
    config=pro['coat_check']
    start,end=window(frames,'CoatReady')
    require(ready < start < grip and end==off,'CoatReady 放行或复位时序错误')
    elapsed=frames[start]['ms']-frames[ready]['ms']
    require(150-SKEW_MS <= elapsed <= config['timeout_ms']+SKEW_MS,'CoatReady 稳态时间不足或超时')
    require([i for i,f in enumerate(frames) if f.get('inspection') is not None]==[start],
            'CoatReady 上升沿需有唯一检色快照')
    snap=frames[start]['inspection']
    require(isinstance(snap,dict) and snap.get('id')==frames[start]['id'] and snap.get('visible') is True and
            math.dist(_xyz(snap),pro['pick'])<=1 and math.dist(_xyz(snap),_xyz(frames[start]['part']))<=CONTACT_MM,
            '检色快照身份、可见性或位置不符')
    require(type(snap.get('rgb')) is int and snap['rgb']==int(frames[start]['color'][1:],16),
            '检色快照与在位工件颜色不符')
    coated=snap['rgb']!=int(GREY[1:],16)
    require(coated==sprayed,'检色与喷涂状态冲突')
    if coated:
        asserted,reset=window(frames,'Coated')
        require(ready<=asserted<start and reset==off,'Coated 锁存或复位时序错误')
    else:
        require(not any(f['signals']['Coated'] for f in frames),'跳喷件误报 Coated')
    output,other=('Cure','Bypass') if coated else ('Bypass','Cure')
    require(not any(f['signals'][other] for f in frames),'检色分支冲突 '+other)
    on,reset=window(frames,output)
    require(start<=on<reset<grip and frames[on]['ms']-frames[start]['ms']<=SKEW_MS,
            output+' 须在检色放行时启动且在吸附前复位')
    hold=frames[reset]['ms']-frames[on]['ms']
    expected=config['coated_ms' if coated else 'bare_ms']
    require(abs(hold-expected)<=SKEW_MS and reset-on>=2, f'{output} 实测时长 {hold} ms 与 {expected} ms 不符')
    require(all(math.dist(_xyz(f['tcp']),_xyz(frames[ready]['tcp']))<=1 for f in frames[ready:reset]),
            output+' 结束前机器人提前接近')
    return dict(input='Coated',value=int(coated),output=output,hold_ms=hold,expected_ms=expected,
                ready_ms=frames[start]['ms'],on_ms=frames[on]['ms'],off_ms=frames[reset]['ms'],rgb=snap['rgb'])


def _release(p, world, tray, n, color, part, frames, release, number, sprayed, panels):
    _check_task(frames, p['controllers']['pick'], 'PickReady')
    ready, off = window(frames, 'PickReady')
    done, reset = window(frames, 'PickDone')
    holds = _windows(frames, 'Vacuum')
    targets = [*release.get('via', []), tray]
    require(len(holds) == len(targets),
            f"Vacuum 取放次数错误，预期依次释放到 {' → '.join(targets)}，实测 {len(holds)} 次")
    require(ready < holds[0][0] and holds[-1][1] < done <= off <= reset, '搬运握手顺序错误')
    _, hold = _task_timing(p['controllers']['pick'], sprayed)
    for i, f in enumerate(frames):
        expected = number if i == len(frames)-1 else number-1
        require(f['signals']['CompletedCount'] == expected,
                f"{f['ms']} ms CompletedCount 错误，应在最终释放和 PickDone 复位后只完成一次")
        require(math.dist(_xyz(f['tool']), _xyz(f['tcp'])) <= 5, f"{f['ms']} ms 吸具偏离法兰 TCP")
    first = ready if 'spray' in p['controllers'] else 0
    _pick_wait(p['process'], frames, first, holds[0][0], release['mm'])
    require(part['visible'] is True and part['color'] == color and all(f['color'] == color for f in frames[first:]),
            '可见性或颜色错误')
    result = slot_error(p, world, tray, n, part['pose'])
    require(result['error_mm'] <= release['mm'] and result['error_deg'] <= release['deg'],
            '槽位或姿态错误 '+str(result))
    if 'grip_check' in p['process']:
        result['grip_branch'] = _grip_decision(p, world, result, frames, number, panels, ready, off, *holds[0])
    if 'coat_check' in p['process']:
        result['coat_branch'] = _coat_decision(p,frames,ready,off,holds[0][0],sprayed)

    transfers = []
    for i, ((grip, drop), name) in enumerate(zip(holds, targets)):
        label = f'第 {i+1} 次取放至 {name}'
        last = i == len(holds)-1
        until = len(frames)-1 if last else holds[i+1][0]
        final = part['pose'] if last else None
        target = _xyz(final) if last else world[name][:3]
        if not last:
            target = [*target[:2], target[2]+size(p, 'piece')[2]]
        gap, turn = _carried(p, world, frames, grip, drop, target, release, label)
        clear_ms = _settled(p, world, frames, drop, until, name, final, release, label)
        transfers.append(dict(to=name, actual_world_mm=_xyz(frames[drop+1]['part']),
                              grip_ms=frames[grip]['ms'], release_ms=frames[drop]['ms'],
                              clear_ms=clear_ms, max_follow_mm=gap, max_follow_deg=turn))
    require(frames[done]['tcp']['xyz'][2] >= p['process']['clear']-release['mm'], '最终撤离证据不足')
    for key in ('part', 'tool', 'tcp'):
        _motion(frames[ready:] if key == 'part' else frames, key)
    _check_reset(frames, 'PickDone', done, off, reset, hold)
    return dict(result, grip_ms=transfers[0]['grip_ms'], release_ms=transfers[-1]['release_ms'],
                elapsed_ms=frames[reset]['ms']-frames[ready]['ms'], color=color, transfers=transfers,
                release_count=len(transfers), completed_count=frames[-1]['signals']['CompletedCount'],
                max_follow_mm=max(t['max_follow_mm'] for t in transfers),
                max_follow_deg=max(t['max_follow_deg'] for t in transfers))


def check_piece(p, world, tray, n, color, part, frames, case, release, *, legacy=False, panels=None):
    key = part.get('id')
    require(isinstance(key, str), '缺少工件 id')
    try:
        number, sprayed = _batch(p, key)
        require(frames, '缺少采样')
        for i, f in enumerate(frames):
            require(f['id'] == key, f"{f['ms']} ms 工件替换为 {f['id']}")
            require(math.isfinite(f['ms']) and f['ms'] >= 0, '无效仿真时间')
            if i:
                require(0 <= f['ms']-frames[i-1]['ms'] <= MAX_SAMPLE_MS, '采样间隔超过 500 ms 或时间倒退')
        if case['expect'] == 'spray':
            return _spray(p, frames, color, release, sprayed, legacy)
        if 'spray' in p['controllers'] and not sprayed:
            _spray(p, frames, color, release, False)
        return _release(p, world, tray, n, color, part, frames, release, number, sprayed, panels)
    except (ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        raise ValueError(f'{key} {exc}') from exc
