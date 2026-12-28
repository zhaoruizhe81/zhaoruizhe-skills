"""差速底盘的静态路径搜索、在线局部避障与独立的连续碰撞检查。"""

import bisect
import heapq
import math
from collections import deque
from dataclasses import dataclass


def _disc(ax, ay, bx, by, radius):
    """相对运动线段到原点的最近距离。"""
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    u = min(1.0, max(0.0, -(ax * dx + ay * dy) / d2)) if d2 else 0.0
    return (ax + u * dx) ** 2 + (ay + u * dy) ** 2 < radius**2


@dataclass
class _Body:
    name: str
    x: float
    y: float
    hx: float
    hy: float
    circle: bool = False
    yaw: float = 0.0
    visible: bool = True
    motion: tuple = ()

    def __post_init__(self):
        self.times = tuple(row[0] for row in self.motion)
        self.c, self.s = math.cos(self.yaw), math.sin(self.yaw)
        self.ex = self.hx if self.circle else abs(self.c) * self.hx + abs(self.s) * self.hy
        self.ey = self.hx if self.circle else abs(self.s) * self.hx + abs(self.c) * self.hy
        self.bound = self.hx if self.circle else math.hypot(self.hx, self.hy)

    def center(self, t):
        if not self.motion:
            return self.x, self.y
        i = bisect.bisect_right(self.times, t)
        if i == 0 or i == len(self.motion):
            return self.motion[0 if i == 0 else -1][1:]
        a, x, y = self.motion[i - 1]
        b, u, v = self.motion[i]
        f = (t - a) / (b - a)
        return x + f * (u - x), y + f * (v - y)

    def hit(self, a, b, pad):
        return self._relative(a[0] - self.x, a[1] - self.y, b[0] - self.x, b[1] - self.y, pad)

    def _relative(self, ax, ay, bx, by, pad):
        # 在物体局部系中检测圆盘扫掠，矩形的膨胀角为圆弧。
        pad = max(0.0, pad - 1e-10)
        rx, ry = self.ex + pad, self.ey + pad
        if (
            ax >= rx
            and bx >= rx
            or ax <= -rx
            and bx <= -rx
            or ay >= ry
            and by >= ry
            or ay <= -ry
            and by <= -ry
        ):
            return False
        if self.circle:
            return _disc(ax, ay, bx, by, rx)
        if self.yaw:
            ax, ay = self.c * ax + self.s * ay, self.c * ay - self.s * ax
            bx, by = self.c * bx + self.s * by, self.c * by - self.s * bx
        dx, dy = bx - ax, by - ay
        cross = abs(ax * dy - ay * dx)
        for w, h in ((self.hx + pad, self.hy), (self.hx, self.hy + pad)):
            if (
                min(ax, bx) <= w
                and max(ax, bx) >= -w
                and min(ay, by) <= h
                and max(ay, by) >= -h
                and cross <= w * abs(dy) + h * abs(dx)
            ):
                return True
        return any(
            _disc(ax - x, ay - y, bx - x, by - y, pad)
            for x in (-self.hx, self.hx)
            for y in (-self.hy, self.hy)
        )

    def swept(self, a, b, start, end, pad):
        """在帧内每个运动折点切分。各段在相对坐标下都是直线。"""
        cx, cy = self.center(start)
        ax, ay = a[0] - cx, a[1] - cy
        i = bisect.bisect_right(self.times, start)
        j = bisect.bisect_left(self.times, end)
        for t in (*self.times[i:j], end):
            u = (t - start) / (end - start) if end > start else 0.0
            cx, cy = self.center(t)
            bx = a[0] + (b[0] - a[0]) * u - cx
            by = a[1] + (b[1] - a[1]) * u - cy
            if self._relative(ax, ay, bx, by, pad):
                return True
            ax, ay = bx, by
        return False


def _bodies(p, height):
    for name, obj in p['scene']['objects'].items():
        if not obj['solid'] or obj['kind'] == 'item':
            continue
        x, y, z, yaw = obj['pose']
        w, d, h = obj['size']
        if z - h / 2 >= height or z + h / 2 <= 0:
            continue
        yield _Body(
            name,
            x,
            y,
            w / 2,
            d / 2,
            obj['kind'] == 'cylinder',
            yaw,
            abs(height / 2 - z) <= h / 2,
            tuple(obj.get('motion', ())),
        )
    for name, robot in p['robots'].items():
        if robot['kind'] != 'mobile':
            r = robot['radius']
            yield _Body(name, *robot['pose'][:2], r, r, True, visible=robot['height'] >= height / 2)


def _axis(length, res, pad, a, b, bounds):
    low, high = pad, length - pad
    values = {low, high, a, b}
    values.update(i * res for i in range(math.ceil(low / res), math.floor(high / res) + 1))
    # 狭缝中心可能落在两条网格线之间，插入膨胀后相邻边界间的中心线。
    ends = sorted([low, *(v + pad for _, v in bounds)])
    for edge in [high, *(u - pad for u, _ in bounds)]:
        k = bisect.bisect_right(ends, edge + 1e-10)
        if k and low <= edge <= high and 0 <= edge - ends[k - 1] + 1e-10 < 2 * res:
            values.add((edge + ends[k - 1]) / 2)
    return sorted(values)


class _Planner:
    def __init__(self, size, static, res, pad, planner):
        self.size, self.static, self.res, self.pad = size, static, res, pad
        self.planner, self.expanded, self.tests, self.attempts = planner, 0, 0, 0

    def check(self, point, label):
        if any(x < self.pad - 1e-10 or x > d - self.pad + 1e-10 for x, d in zip(point, self.size)):
            raise ValueError(f'{label} {list(point[:2])} 与场地边界净距不足 {self.pad:g} m')
        for body in self.static:
            if body.hit(point, point, self.pad):
                raise ValueError(f'{label} {list(point[:2])} 与静态障碍 {body.name} 的间距不足')

    def replan(self, t, pose, goal, extra=()):
        self.attempts += 1
        if self.attempts > 64:
            raise ValueError(f'{t:g} s 局部避障重规划超过 64 次预算')
        return self.solve(tuple(pose[:2]), goal, extra)

    def solve(self, start, goal, extra=()):
        bodies = self.static + tuple(extra)

        def clear(a, b):
            self.tests += len(bodies)
            if self.tests > 25_000_000:
                raise ValueError('路径搜索超过 2500 万次障碍检测预算，请增大 resolution')
            return not any(o.hit(a, b, self.pad) for o in bodies)

        if clear(start, goal):
            return [start, goal] if start != goal else [start]
        if not clear(start, start) or not clear(goal, goal):
            return None
        xs = _axis(
            self.size[0],
            self.res,
            self.pad,
            start[0],
            goal[0],
            [(o.x - o.ex, o.x + o.ex) for o in bodies],
        )
        ys = _axis(
            self.size[1],
            self.res,
            self.pad,
            start[1],
            goal[1],
            [(o.y - o.ey, o.y + o.ey) for o in bodies],
        )
        if len(xs) * len(ys) > 1_600_000:
            raise ValueError('路径搜索网格超过 160 万节点，请增大 resolution')
        source = (xs.index(start[0]), ys.index(start[1]))
        target = (xs.index(goal[0]), ys.index(goal[1]))
        queue = [(0.0, 0.0, source)]
        cost, parent = {source: 0.0}, {source: None}
        while queue:
            _, g, cell = heapq.heappop(queue)
            if g != cost[cell]:
                continue
            if cell == target:
                chain = []
                while cell is not None:
                    chain.append((xs[cell[0]], ys[cell[1]]))
                    cell = parent[cell]
                # 视线简化只跳过扫掠检查确实可达的节点。
                waypoints = [start]
                for k in range(len(chain) - 3, -1, -1):
                    if not clear(waypoints[-1], chain[k]):
                        waypoints.append(chain[k + 1])
                return waypoints + [goal]
            self.expanded += 1
            if self.expanded > 300_000:
                raise ValueError('路径搜索累计展开超过 30 万节点，请增大 resolution')
            i, j = cell
            a = xs[i], ys[j]
            for u in range(max(0, i - 1), min(i + 2, len(xs))):
                for v in range(max(0, j - 1), min(j + 2, len(ys))):
                    b, key = (xs[u], ys[v]), (u, v)
                    candidate = g + math.dist(a, b)
                    if candidate >= cost.get(key, math.inf) or not clear(a, b):
                        continue
                    cost[key], parent[key] = candidate, cell
                    h = math.dist(b, goal) if self.planner == 'astar' else 0.0
                    heapq.heappush(queue, (candidate + h, candidate, key))
        return None


def _advance(pose, target, goal, step, turn):
    x, y, yaw = pose
    if target is None:
        direction = goal[2]
    else:
        direction = math.atan2(target[1] - y, target[0] - x)
    da = math.remainder(direction - yaw, math.tau)
    if abs(da) > turn + 1e-12:
        da = math.copysign(turn, da)
        return [x, y, math.remainder(yaw + da, math.tau)], 0.0, da
    if target is None or abs(da) > 1e-10:
        return [x, y, direction], 0.0, da
    dist = math.dist((x, y), target)
    if dist <= step + 1e-12:
        return [*target, direction], dist, 0.0
    return [x + step * math.cos(direction), y + step * math.sin(direction), direction], step, 0.0


def _local(scan, ranges, sensors, static, target, look, pad, res, tracks):
    """激光短回波分簇，仅将前方通道上的异常回波临时加入搜索。"""
    pose = scan['pose']
    dx, dy = target[0] - pose[0], target[1] - pose[1]
    fraction = min(1.0, look / (math.hypot(dx, dy) or 1.0))
    dx, dy = dx * fraction, dy * fraction

    def ahead(x, y):
        return dx * x + dy * y > 0 and _disc(x, y, x - dx, y - dy, pad)

    groups = []
    for i, x, y in sensors.unexpected(static, pose, ranges, max(0.03, 0.35 * res)):
        # 保留同一轮廓在制动距离之外的端点，否则长障碍会被误判为可以绕行。
        if (
            not groups
            or i != groups[-1][-1][0] + 1
            or math.dist((x, y), groups[-1][-1][1:]) > max(0.25, 2 * math.tau * ranges[i] / len(ranges))
        ):
            groups.append([])
        groups[-1].append((i, x, y))
    if len(groups) > 1 and groups[0][0][0] == 0 and groups[-1][-1][0] == len(ranges) - 1:
        groups[0].extend(groups.pop())
    blocks, current = [], []
    for group in groups:
        indices, xs, ys = zip(*group)
        cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
        vx = vy = 0.0
        moving = False
        if tracks:
            x, y, u, v = min(tracks, key=lambda q: math.hypot(cx - q[0], cy - q[1]))
            if math.hypot(cx - x, cy - y) < max(0.3, 3 * sensors.dt):
                vx = 0.5 * (u + (cx - x) / sensors.dt)
                vy = 0.5 * (v + (cy - y) / sensors.dt)
                moving = vx * u + vy * v > max(0.15, sensors.sigma * 3 / sensors.dt) ** 2
        current.append((cx, cy, vx, vy))
        # 从相邻扫描的回波簇中心差预测横穿，避免停车点也在来车轨迹上。
        # 贴近物体时轮廓随视角变化过快，只使用当前回波。
        moving = (
            moving
            and min(ranges[i] for i in indices) > 2 * pad
            and (cx - pose[0]) * dx + (cy - pose[1]) * dy > 0
        )
        horizon = (0.0, 0.5, 1.0, 1.5) if moving else (0.0,)
        lead = next(
            (
                s
                for s in horizon
                if any(ahead(x - pose[0] + vx * s, y - pose[1] + vy * s) for _, x, y in group)
            ),
            None,
        )
        if lead is None:
            continue
        scan.setdefault('obstacle_beams', []).extend(indices)
        if moving:
            scan['prediction_s'] = lead
        # 只由观测点包围盒和保守余量产生临时障碍。下一次阻塞重新观测。
        cx, cy = cx + vx * lead, cy + vy * lead
        hx, hy = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
        gap = math.hypot(max(0, abs(cx - pose[0]) - hx), max(0, abs(cy - pose[1]) - hy)) - pad
        extra = min(max(0.08, min(0.25, pad * 0.6), sensors.sigma * 3), max(0.0, gap / 2))
        blocks.append(_Body('激光回波', cx, cy, hx + extra, hy + extra))
    tracks[:] = current
    return blocks


def _number(value, field, *, positive=False):
    if (
        type(value) not in (int, float)
        or not math.isfinite(value)
        or value < 0
        or (positive and value == 0)
    ):
        raise ValueError(f'{field} 需要有限的' + ('正数' if positive else '非负数'))
    return float(value)


def _inputs(p, rid, start, goal, t0, options):
    robot = p['robots'].get(rid)
    if not robot or robot['kind'] != 'mobile':
        raise ValueError(f'设备 {rid} 不存在或不属于 mobile 底盘')
    for label, point in [('起点 start', start), ('终点 goal', goal)]:
        if (
            not isinstance(point, (list, tuple))
            or len(point) != 3
            or not all(type(x) in (float, int) and math.isfinite(x) for x in point)
        ):
            raise ValueError(f'{label} 需要有限的 [x, y, yaw]')
    _number(t0, 't0')
    _number(p['dt'], 'dt', positive=True)
    _number(p['timeout'], 'timeout', positive=True)
    for key in ('radius', 'height', 'speed', 'turn_rate', 'wheelbase', 'wheel_radius'):
        _number(robot[key], key, positive=True)
    sensor = robot['sensors']
    _number(sensor['range'], 'sensors.range', positive=True)
    _number(sensor['noise'], 'sensors.noise')
    if type(sensor['beams']) is not int or not 1 <= sensor['beams'] <= 720:
        raise ValueError('sensors.beams 必须为 1 到 720 之间的整数')
    defaults = dict(resolution=0.1, margin=0.05, planner='astar', max_wait=6.0)
    if not isinstance(options, dict):
        raise ValueError('options 须为导航选项字典')
    unknown = options.keys() - defaults.keys()
    if unknown:
        raise ValueError(f'未知导航选项 {sorted(unknown)}')
    cfg = {**defaults, **options}
    if cfg['planner'] not in ('astar', 'dijkstra'):
        raise ValueError('planner 仅支持 astar 和 dijkstra')
    for field in ('resolution', 'margin', 'max_wait'):
        _number(cfg[field], field, positive=field == 'resolution')
    dims = [v / cfg['resolution'] for v in p['scene']['size']]
    if max(dims) > 1_600_000 or math.prod(math.ceil(v) for v in dims) > 1_600_000:
        raise ValueError('导航地图超过 160 万格，请增大 resolution')
    return robot, cfg


def route(p, rid, start, goal, t0, options):
    """返回一次动作的逐帧真值、累计轮角、扫描估计和激光占用图。"""
    try:
        robot, cfg = _inputs(p, rid, start, goal, t0, options)
        return _run(p, rid, robot, list(start), list(goal), t0, cfg)
    except ValueError as exc:
        raise ValueError(f'导航 {rid}：{exc}') from exc
    except ImportError as exc:
        raise ValueError(f'导航 {rid} 加载传感器失败，请检查 NumPy：{exc}') from exc


def _run(p, rid, robot, start, goal, t0, cfg):
    from .laser import Mapper, Sensors

    dt, size = p['dt'], p['scene']['size']
    res, max_wait = cfg['resolution'], cfg['max_wait']
    pad = robot['radius'] + max(1e-8, cfg['margin'])
    step, turn = dt * robot['speed'], min(math.pi, dt * robot['turn_rate'])
    look = max(2 * step, 3 * pad, 2 * robot['speed'])
    bodies = tuple(_bodies(p, robot['height']))
    static = tuple(o for o in bodies if not o.motion)
    movers = tuple(o for o in bodies if o.motion)
    planner = _Planner(size, static, res, pad, cfg['planner'])
    planner.check(start, '起点')
    planner.check(goal, '终点')
    for mover in movers:
        if mover.swept(start, start, t0, t0, pad):
            raise ValueError(f'起点在 {t0:g} s 与动态障碍 {mover.name} 的间距不足')
    dest = tuple(goal[:2])
    prior = planner.solve(tuple(start[:2]), dest)
    if prior is None:
        raise ValueError(
            f'静态路径不可达，起点 {start[:2]} 到终点 {goal[:2]}，膨胀半径 {pad:g} m，resolution={res:g}'
        )
    seed = [p['seed'], round(t0 * 1e6), *rid.encode('utf-8')]
    sensors = Sensors(size, robot, seed, dt)
    mapper = Mapper(size, res, start, robot, dt)
    poses, wheels, scans, path = [], [], [], [start[:2]]
    tracks = []
    targets = deque(prior[1:])
    pose, delta, angles = start, None, [0.0, 0.0]
    waits = 0
    retry_at = None
    metrics = dict(
        distance=0.0,
        replans=0,
        wait_s=0.0,
        max_error=0.0,
        max_odom_error=0.0,
        max_yaw_error=0.0,
        matched_scans=0,
        scan_stops=0,
        sweep_stops=0,
    )
    while True:
        t = t0 + len(poses) * dt
        rays = (len(poses) + 1) * robot['sensors']['beams']
        if len(poses) > 30_000 or rays > 2_000_000:
            raise ValueError(f'{t:g} s 导航超过 3 万帧或 200 万束激光预算')
        if rays * len(bodies) > 60_000_000 or (len(poses) + 1) * len(bodies) > 600_000:
            raise ValueError(f'{t:g} s 场景激光求交预算超限，请减少障碍、beams 或采样帧数')
        ranges, enc, gyro = sensors.read(bodies, t, pose, delta)
        scan = mapper.update(t, ranges, enc, gyro)
        scans.append(scan)
        est = scan['pose']
        metrics['max_error'] = max(metrics['max_error'], math.dist(est[:2], pose[:2]))
        metrics['max_odom_error'] = max(metrics['max_odom_error'], math.dist(scan['odom'][:2], pose[:2]))
        metrics['max_yaw_error'] = max(
            metrics['max_yaw_error'], abs(math.remainder(est[2] - pose[2], math.tau))
        )
        metrics['matched_scans'] += int(scan['matches'] >= 4)
        if poses and pose == goal:
            break
        end = t0 + (len(poses) + 1) * dt
        if end > p['timeout'] + 1e-9:
            raise ValueError(f'至 {t:g} s 未到达 {goal}，下一帧超过 timeout={p["timeout"]:g} s')
        target = targets[0] if targets else None
        nxt, ds, da = _advance(pose, target, goal, step, turn)
        if ds and movers:
            blocks = _local(scan, ranges, sensors, static, target, look, pad, res, tracks)
        else:
            tracks.clear()
            blocks = []
        alarm = next((o for o in movers if o.swept(pose, nxt, t, end, pad)), None)
        if blocks or alarm:
            metrics['scan_stops'] += int(bool(blocks))
            metrics['sweep_stops'] += int(bool(alarm))
            if alarm:
                scan['sweep_blocker'] = alarm.name
                blocks.append(
                    _Body(alarm.name, *alarm.center(t), alarm.hx, alarm.hy, alarm.circle, alarm.yaw)
                )
            if retry_at is None or 'prediction_s' in scan:
                retry_at = t + min(0.4, max_wait - waits * dt)
            can_wait = (waits + 1) * dt <= max_wait + 1e-10
            detour = None
            if t + 1e-10 >= retry_at or not can_wait:
                detour = planner.replan(t, pose, dest, blocks)
                retry_at = t + max(0.8, max_wait / 55)
            if detour and len(detour) > 2:
                scan['reaction'] = 'detour'
                metrics['replans'] += 1
                targets = deque(detour[1:])
                if path[-1] != pose[:2]:
                    path.append(pose[:2])
                nxt, ds, da = _advance(pose, targets[0], goal, step, turn)
                retry_at = None
            else:
                if not can_wait:
                    reason = alarm.name if alarm else '激光回波占用前方通道'
                    raise ValueError(
                        f'{t:g} s 动态避障失败（{reason}），无可行绕行且等待将超过 max_wait={max_wait:g} s'
                    )
                scan['reaction'] = 'wait'
                waits += 1
                nxt, ds, da = pose[:], 0.0, 0.0
        elif retry_at is not None:
            # 通道重新开放，重算至下一路点的路径，保留先前的绕障路点。
            resumed = planner.replan(t, pose, target or dest)
            if resumed is None:
                raise ValueError(f'{t:g} s 停车点 {pose[:2]} 重新搜索静态路径失败')
            scan['reaction'] = 'resume'
            metrics['replans'] += 1
            targets = deque(resumed[1:] + list(targets)[1:])
            if path[-1] != pose[:2]:
                path.append(pose[:2])
            nxt, ds, da = _advance(pose, targets[0] if targets else None, goal, step, turn)
            retry_at = None
        if tuple(nxt[:2]) == dest and abs(math.remainder(nxt[2] - goal[2], math.tau)) < 1e-10:
            nxt = goal[:]
        for body in static:
            if body.hit(pose, nxt, pad):
                raise ValueError(f'{t:g}..{end:g} s 底盘扫掠与静态障碍 {body.name} 冲突')
        for body in movers:
            if body.swept(pose, nxt, t, end, pad):
                raise ValueError(f'{t:g}..{end:g} s 动态障碍 {body.name} 侵入底盘扫掠区，当前动作不安全')
        if targets and tuple(nxt[:2]) == targets[0]:
            path.append(list(targets.popleft()))
        half = da * robot['wheelbase'] / 2
        delta = [(ds - half) / robot['wheel_radius'], (ds + half) / robot['wheel_radius']]
        angles = [a + d for a, d in zip(angles, delta)]
        metrics['distance'] += ds
        pose = nxt
        poses.append(pose)
        wheels.append(angles)
    metrics.update(wait_s=waits * dt, expanded=planner.expanded, replan_attempts=planner.attempts)
    return {
        'poses': poses,
        'wheels': wheels,
        'path': path,
        'prior_path': [list(a) for a in prior],
        'scans': scans,
        'map': mapper.export(),
        'metrics': metrics,
    }
