"""三维轨迹插补、平面往返扫描与基于实测时序的喷涂复算。"""

import math
from bisect import bisect_left, bisect_right
from itertools import pairwise

from .geometry import center, rotate

_MAX_FRAMES = 200_000
_MAX_CELLS = 1_000_000
_MAX_VISITS = 50_000_000
_MAX_HOLES = 256
_MAX_SAGITTA = 0.0005
_EPS = 1e-9


def _number(x, name, positive=False):
    if (
        isinstance(x, bool)
        or not isinstance(x, (float, int))
        or not -1e9 <= x <= 1e9
        or (positive and x <= 0)
    ):
        raise ValueError(f'{name} 须为有限{"正" if positive else ""}数，绝对值不超过 1e9')
    return float(x)


def _vector(x, name, length=3):
    if not isinstance(x, (list, tuple)) or len(x) != length:
        raise ValueError(f'{name} 须为 {length} 维向量')
    return tuple(_number(a, name) for a in x)


def _sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _cross(a, b):
    x, y, z = a
    i, j, k = b
    return y * k - z * j, z * i - x * k, x * j - y * i


def _unit(a):
    length = math.hypot(*a)
    return tuple(x / length for x in a)


def _count(distance, step, limit, name):
    if step <= 0 or distance > step * limit or limit < 1:
        raise ValueError(f'{name} 展开数量超限')
    return max(1, math.ceil(distance / step - 1e-10))


def _step(speed, dt):
    return _number(speed, 'speed', True) * _number(dt, 'dt', True)


def _line(a, b, step, limit):
    n = _count(math.dist(a, b), step, limit, 'speed * dt')
    for i in range(1, n):
        yield [x + (y - x) * (i / n) for x, y in zip(a, b)]
    yield list(b)


def polyline(start, points, speed, dt):
    """每段等距插补，逐一抵达折点，跳过零长段。"""
    a = _vector(start, 'start')
    step = _step(speed, dt)
    if not isinstance(points, (list, tuple)) or len(points) > _MAX_FRAMES:
        raise ValueError(f'points 须为长度不超过 {_MAX_FRAMES} 的点列')
    out = []
    for i, point in enumerate(points):
        b = _vector(point, f'points[{i}]')
        if a != b:
            out.extend(_line(a, b, step, _MAX_FRAMES - len(out)))
        a = b
    return out


def arc(start, via, end, speed, dt):
    """按点序确定法向，分别插补到经由点和终点，支持优弧。"""
    p = _vector(start, 'start')
    q = _vector(via, 'via')
    r = _vector(end, 'end')
    step = _step(speed, dt)
    a, b, c = _sub(q, p), _sub(r, p), _sub(r, q)
    cross = _cross(a, b)
    area2 = math.hypot(*cross)
    if area2 <= _EPS * max(math.hypot(*x) for x in (a, b, c)) ** 2:
        raise ValueError('arc 的 start、via、end 重合或近共线')
    normal = _unit(cross)
    side = _cross(normal, _unit(a))
    # 圆心相对起点位于弦 a 的垂直平分线上，且到 b 的两个端点等距。
    offset = math.hypot(*a) * (_dot(b, c) / area2) / 2
    radius_vec = tuple(-x / 2 - offset * y for x, y in zip(a, side))
    tangent = _cross(normal, radius_vec)
    radius = math.hypot(*radius_vec)
    # 弓高为 2R sin²(角步长 / 4)。大半径时直接算 acos(1 - 弓高/R) 会丢失精度。
    max_angle = 4 * math.asin(math.sqrt(min(0.5, _MAX_SAGITTA / (2 * radius))))
    angle_step = min(max_angle, step / radius)
    # 圆心角等于对侧圆周角的两倍。先校验两段总帧数，再分配轨迹。
    first = 2 * math.atan2(area2, _dot(b, c))
    second = 2 * math.atan2(area2, _dot(a, b))
    if angle_step <= 0 or first + second > angle_step * _MAX_FRAMES:
        raise ValueError('arc speed * dt / 弓高展开数量超限')
    n1, n2 = math.ceil(first / angle_step), math.ceil(second / angle_step)
    if n1 + n2 > _MAX_FRAMES:
        raise ValueError('arc 两段合计展开数量超限')
    out = []
    angle = 0.0
    for target, sweep, n in ((q, first, n1), (r, second, n2)):
        for i in range(1, n):
            t = angle + sweep * (i / n)
            dx, dy = -2 * math.sin(t / 2) ** 2, math.sin(t)
            out.append([x + dx * u + dy * v for x, u, v in zip(p, radius_vec, tangent)])
        out.append(list(target))
        angle += sweep
    return out


class _Plane:
    def __init__(self, surface):
        if not isinstance(surface, dict):
            raise ValueError('surface 须为对象')
        self.origin = _vector(surface.get('origin'), 'surface.origin')
        u = _vector(surface.get('u'), 'surface.u')
        v = _vector(surface.get('v'), 'surface.v')
        if max(abs(math.hypot(*u) - 1), abs(math.hypot(*v) - 1), abs(_dot(u, v))) > 1e-6:
            raise ValueError('surface.u、surface.v 须为正交单位向量')
        self.u = _unit(u)
        self.normal = _unit(_cross(u, v))
        self.v = _cross(self.normal, self.u)
        self.axis = tuple(-x for x in self.normal)
        w, h = self.size = _vector(surface.get('size'), 'surface.size', 2)
        if min(w, h) <= _EPS:
            raise ValueError('surface.size 两边须大于 1e-9 m')
        holes = surface.get('holes', [])
        if not isinstance(holes, (list, tuple)) or len(holes) > _MAX_HOLES:
            raise ValueError(f'surface.holes 须为长度不超过 {_MAX_HOLES} 的矩形列表')
        self.holes = []
        for i, hole in enumerate(holes):
            name = f'surface.holes[{i}]'
            x, y, dx, dy = _vector(hole, name, 4)
            if (
                min(x, y) < 0
                or min(dx, dy) <= _EPS
                or x >= w
                or y >= h
                or x + dx > w + 1e-8
                or y + dy > h + 1e-8
            ):
                raise ValueError(f'{name} 尺寸无效或超出 surface.size')
            self.holes.append((x, y, min(w, x + dx), min(h, y + dy)))

    def world(self, x, y, gap):
        return tuple(
            o + a * x + b * y + n * gap for o, a, b, n in zip(self.origin, self.u, self.v, self.normal)
        )

    def local(self, tcp):
        delta = _sub(tcp, self.origin)
        return _dot(delta, self.u), _dot(delta, self.v), _dot(delta, self.normal)


def _settings(settings):
    if not isinstance(settings, dict):
        raise ValueError('settings 须为对象')
    s = {k: _number(settings.get(k), f'settings.{k}', True) for k in ('speed', 'gap', 'width', 'cell')}
    s['overlap'] = _number(settings.get('overlap'), 'settings.overlap')
    if not 0 <= s['overlap'] < 1:
        raise ValueError('settings.overlap 须在 [0,1) 内')
    s['direction'] = settings.get('direction')
    if s['direction'] not in ('u', 'v'):
        raise ValueError('settings.direction 须为 u 或 v')
    return s


def _strokes(plane, s):
    # 每个横带内开口截面恒定，窄边条也能获得独立的扫描线。
    along_u = s['direction'] == 'u'
    length, span = plane.size if along_u else plane.size[::-1]
    holes = plane.holes if along_u else [(y, x, t, r) for x, y, r, t in plane.holes]
    pitch = s['width'] * (1 - s['overlap'])
    edges = sorted({0.0, span, *(y for _, b, _, t in holes for y in (b, t))})
    reverse = False
    for low, high in pairwise(edges):
        if high - low <= _EPS:
            continue
        blocked = sorted((x, r) for x, y, r, t in holes if y < high and t > low)
        intervals = []
        left = 0.0
        for right, stop in [*blocked, (length, length)]:
            # 与开口闭边界留出舍入余量。游标取最大值，合并重叠开口。
            if right - left > 4 * _EPS:
                intervals.append(
                    (left + (2 * _EPS if left else 0), right - (2 * _EPS if right < length else 0))
                )
            left = max(left, stop)
        if not intervals:
            continue
        n = _count(high - low, pitch, _MAX_FRAMES, 'settings.width/overlap')
        for j in range(n):
            y = low + (j + 0.5) * (high - low) / n
            for a, b in reversed(intervals) if reverse else intervals:
                if reverse:
                    a, b = b, a
                yield ((a, y), (b, y)) if along_u else ((y, a), (y, b))
            reverse = not reverse


def raster(surface_dict, start, settings, dt):
    """生成逐帧 TCP、工具开关与轴向。每帧开关作用于刚走过的区间。"""
    plane = _Plane(surface_dict)
    s = _settings(settings)
    step = _step(s['speed'], dt)
    current = _vector(start, 'start')
    frames = []
    for a, b in _strokes(plane, s):
        for pos, tool in ((a, False), (b, True)):
            target = plane.world(*pos, s['gap'])
            for point in _line(current, target, step, _MAX_FRAMES - len(frames) - 1):
                frames.append(dict(tcp=point, tool=tool, axis=list(plane.axis)))
            current = target
    if not frames:
        raise ValueError('surface 扣除开口后没有可喷涂区域')
    frames.append(dict(tcp=list(current), tool=False, axis=list(plane.axis)))
    return frames


def _crosses_hole(a, b, holes):
    # 对实测线段做参数裁剪，连两帧之间比步长更窄的孔也要检测。
    for x, y, r, t in holes:
        enter, leave = 0.0, 1.0
        for start, end, lo, hi in ((a[0], b[0], x, r), (a[1], b[1], y, t)):
            lo, hi = lo - _EPS, hi + _EPS
            if max(start, end) < lo or min(start, end) > hi:
                break
            if start != end:
                p, q = (lo - start) / (end - start), (hi - start) / (end - start)
                enter, leave = max(enter, min(p, q)), min(leave, max(p, q))
                if enter > leave:
                    break
        else:
            return True
    return False


class _Dose:
    def __init__(self, plane, cell):
        import numpy as np

        w, h = plane.size
        nu, nv = (_count(x, cell, _MAX_CELLS, 'settings.cell') for x in (w, h))
        if nu * nv > _MAX_CELLS:
            raise ValueError('settings.cell 网格数量超限')

        # 在开口边界切分网格，面积权重覆盖全部有效区域，包括不足一格的狭缝。
        def edges(extent, count, axis):
            cuts = [hole[k] for hole in plane.holes for k in (axis, axis + 2)]
            base = np.linspace(0.0, extent, count + 1)
            if not cuts:
                return base
            # 合并网格线与孔边在浮点舍入后产生的重影，保留外轮廓尺寸。
            lines = np.unique(np.concatenate((base, cuts)))
            distinct = np.diff(lines) > 8 * math.ulp(extent)
            lines = lines[np.concatenate(([True], distinct))]
            lines[-1] = extent
            return lines

        self.u = edges(w, nu, 0)
        self.v = edges(h, nv, 1)
        if (len(self.u) - 1) * (len(self.v) - 1) > _MAX_CELLS:
            raise ValueError('settings.cell 与 surface.holes 切分后网格数量超限')
        self.x = (self.u[:-1] + self.u[1:]) / 2
        self.y = (self.v[:-1] + self.v[1:]) / 2
        self.weight = np.diff(self.v)[:, None] * np.diff(self.u)[None, :]
        for x, y, r, t in plane.holes:
            self.weight[
                bisect_left(self.y, y) : bisect_left(self.y, t),
                bisect_left(self.x, x) : bisect_left(self.x, r),
            ] = 0.0
        self.area = float(self.weight.sum())
        if self.area <= 0:
            raise ValueError('surface 扣除开口后没有可喷涂区域')
        self.dose = np.zeros_like(self.weight)
        self.visits = 0

    def add(self, a, b, radius, seconds):
        import numpy as np

        x, y = a[:2]
        u, v = b[:2]
        i, j = bisect_left(self.x, min(x, u) - radius), bisect_right(self.x, max(x, u) + radius)
        top, bottom = bisect_left(self.y, min(y, v) - radius), bisect_right(self.y, max(y, v) + radius)
        self.visits += (j - i) * (bottom - top)
        if self.visits > _MAX_VISITS:
            raise ValueError('samples 与 settings.width/cell 剂量运算数量超限')
        dx, dy = self.x[None, i:j] - x, self.y[top:bottom, None] - y
        length = math.hypot(u - x, v - y)
        if length <= _EPS:
            self.dose[top:bottom, i:j] += seconds * (dx**2 + dy**2 <= radius**2)
            return
        # 以喷幅为圆盘。网格中心在盘内的时长等于轨迹与圆盘相交的弦长除以速度。
        ex, ey = (u - x) / length, (v - y) / length
        along, across = dx * ex + dy * ey, dy * ex - dx * ey
        half = np.sqrt(np.maximum(0.0, radius**2 - across**2))
        chord = np.minimum(length, along + half) - np.maximum(0.0, along - half)
        self.dose[top:bottom, i:j] += seconds * np.clip(chord / length, 0.0, 1.0)

    def result(self):
        missed = float(self.weight[self.dose == 0].sum())
        mean = float((self.dose * self.weight).sum()) / self.area
        mean_sq = float((self.dose**2 * self.weight).sum()) / self.area
        self.dose[self.weight == 0] = -1.0
        return dict(
            area=self.area,
            missed_area=missed,
            coverage=max(0.0, 1 - missed / self.area),
            uniformity=min(1.0, mean**2 / mean_sq) if mean_sq else 0.0,
            mean_dose=mean,
            grid=self.dose.tolist(),
            u_edges=self.u.tolist(),
            v_edges=self.v.tolist(),
        )


def _intervals(samples):
    """复算和遮挡共用执行后快照。起始帧只用于校验，不产生持续时间。"""
    if not isinstance(samples, (list, tuple)) or not 1 <= len(samples) <= _MAX_FRAMES + 1:
        raise ValueError(f'samples 须含起始帧，总长度不超过 {_MAX_FRAMES + 1}')
    times = []
    for i, frame in enumerate(samples):
        if not isinstance(frame, dict):
            raise ValueError(f'samples[{i}] 须为对象')
        t = _number(frame.get('t'), f'samples[{i}].t')
        if times and t <= times[-1]:
            raise ValueError(f'samples[{i}].t 须严格递增')
        times.append(t)
    cadence = min((b - a for a, b in pairwise(times)), default=0.0)
    prev_tcp = None
    for i, frame in enumerate(samples):
        key = f'samples[{i}]'
        tcp = _vector(frame.get('tcp'), f'{key}.tcp')
        tool = frame.get('tool')
        if not isinstance(tool, bool):
            raise ValueError(f'{key}.tool 须为布尔值')
        axis = frame.get('axis')
        if tool or axis is not None:
            axis = _vector(axis, f'{key}.axis')
        begin = times[i - 1] if i else times[0]
        gap = times[i] - begin > cadence + max(1e-8, cadence * 1e-5)
        yield i, begin, times[i], prev_tcp if i else tcp, tcp, axis if tool else None, gap
        prev_tcp = tcp


def assess(surface_dict, samples, settings):
    """只依据原始帧复算，缺帧或非法喷涂的区间不计剂量。"""
    plane = _Plane(surface_dict)
    s = _settings(settings)
    dose = _Dose(plane, s['cell'])
    path = 0.0
    outside = gaps = 0
    for i, begin, end, prev_tcp, tcp, axis, gap in _intervals(samples):
        point = plane.local(tcp)
        if i == 0:
            prev = point
        duration = end - begin
        length = math.dist(tcp, prev_tcp)
        path += length
        if gap:
            gaps += 1
            outside += 1
        elif axis is not None:
            invalid = (
                math.dist(axis, plane.axis) > 1e-5
                or length > s['speed'] * duration * (1 + 1e-5) + 1e-8
                or any(
                    abs(p[2] - s['gap']) > 1e-6
                    or not -_EPS <= p[0] <= plane.size[0] + _EPS
                    or not -_EPS <= p[1] <= plane.size[1] + _EPS
                    for p in (prev, point)
                )
                or _crosses_hole(prev, point, plane.holes)
            )
            if invalid:
                outside += 1
            elif i:
                dose.add(prev, point, s['width'] / 2, duration)
        prev = point
    return dict(**dose.result(), outside=outside, gaps=gaps, path_m=path)


def _lerp(a, b, f):
    return tuple(x + (y - x) * f for x, y in zip(a, b))


def _clip(polygon, a, b, c):
    """在 (区间时间比例 t, 射线距离 d) 平面内保留 a*t+b*d+c <= 0 的部分。"""
    clipped = []
    start = polygon[-1]
    left = a * start[0] + b * start[1] + c
    for end in polygon:
        right = a * end[0] + b * end[1] + c
        if (left <= 0) != (right <= 0):
            clipped.append(_lerp(start, end, left / (left - right)))
        if right <= 0:
            clipped.append(end)
        start, left = end, right
    return clipped


def _circle_entry(p, q, radius):
    """二维线段第一次进入圆盘的比例，含切触。"""
    if math.hypot(*p) <= radius + 1e-12:
        return 0.0
    dx, dy = _sub(q, p)
    length = math.hypot(dx, dy)
    if not length:
        return None
    along = -(p[0] * dx + p[1] * dy) / length
    across = (p[0] * dy - p[1] * dx) / length
    if along < 0 or abs(across) > radius + 1e-12:
        return None
    entry = along - math.sqrt(max(0.0, radius**2 - across**2))
    return max(0.0, min(1.0, entry / length)) if entry <= length + 1e-12 else None


def _first_hit(hits):
    if not hits:
        return None
    # 同一接触时刻经不同方向的裁剪，浮点尾数可能相差几位。
    first = min(row[0] for row in hits)
    tolerance = 8 * math.ulp(max(1.0, abs(first)))
    return min((row for row in hits if row[0] <= first + tolerance), key=lambda row: row[1:])


def _beam_hit(p, q, axis, reach, half, cylinder):
    # 实体局部坐标中的束上点为 p + t*(q-p) + d*axis，时间和距离必须同时可行。
    polygon = [(0.0, 0.0), (1.0, 0.0), (1.0, reach[1]), (0.0, reach[0])]
    velocity = _sub(q, p)
    for x, y, v, w, h in zip(p, q, velocity, axis, half):
        corners = x, y, x + reach[0] * w, y + reach[1] * w
        near, far = min(corners), max(corners)
        if near > h + 1e-12 or far < -h - 1e-12:
            return None
        if -h - 1e-12 <= near and far <= h + 1e-12:
            continue
        for sign in (-1, 1):
            polygon = _clip(polygon, sign * v, sign * w, sign * x - h)
            if not polygon:
                return None
    if not cylinder:
        return _first_hit(polygon)

    # 圆柱最早接触发生在可行域边上，或射线与柱侧相切处。后者满足
    # dot(p_xy + t*v_xy + d*axis_xy, axis_xy) = 0，裁出这条线作为额外的边。
    def xy(t, d):
        return (p[0] + t * velocity[0] + d * axis[0], p[1] + t * velocity[1] + d * axis[1])

    direction = axis[:2]
    tangent = (
        _clip(polygon, _dot(velocity[:2], direction), _dot(direction, direction), _dot(p[:2], direction))
        if any(direction)
        else []
    )
    hits = []
    for vertices in (polygon, tangent):
        for a, b in pairwise(vertices + vertices[:1]):
            start, end = sorted((a, b))
            f = _circle_entry(xy(*start), xy(*end), half[0])
            if f is not None:
                hits.append(_lerp(start, end, f))
    return _first_hit(hits)


def _solids(scene):
    objects = scene.get('objects', {}) if isinstance(scene, dict) else None
    if not isinstance(objects, dict) or len(objects) > 1024:
        raise ValueError('scene.objects 须为不超过 1024 个对象的字典')
    for name, obj in objects.items():
        key = f'scene.objects.{name}'
        if not isinstance(name, str) or not isinstance(obj, dict):
            raise ValueError(f'{key} 须为具名对象')
        solid = obj.get('solid', obj.get('kind') != 'item')
        if not isinstance(solid, bool):
            raise ValueError(f'{key}.solid 须为布尔值')
        if not solid:
            continue
        pose = _vector(obj.get('pose'), f'{key}.pose', 4)
        size = _vector(obj.get('size'), f'{key}.size')
        cylinder = obj.get('kind') == 'cylinder'
        if min(size) <= 0 or (cylinder and size[0] != size[1]):
            raise ValueError(f'{key}.size 实体尺寸无效')
        motion = obj.get('motion', [])
        if not isinstance(motion, (list, tuple)) or len(motion) > 256:
            raise ValueError(f'{key}.motion 须为长度不超过 256 的关键帧列表')
        motion = [_vector(row, f'{key}.motion[{i}]') for i, row in enumerate(motion)]
        if any(a[0] >= b[0] for a, b in pairwise(motion)):
            raise ValueError(f'{key}.motion 时刻须严格递增')
        yield name, dict(pose=pose, motion=motion, half=tuple(x / 2 for x in size), cylinder=cylinder)


def _object_hit(obj, begin, end, a, b, axis, reach):
    _, _, z, yaw = obj['pose']
    local_axis = (*rotate(*axis[:2], -yaw), axis[2])

    def local(t):
        f = (t - begin) / (end - begin)
        x, y, h = _lerp(a, b, f)
        cx, cy = center(obj, t)
        return (*rotate(x - cx, y - cy, -yaw), h - z), reach[0] + f * (reach[1] - reach[0])

    # 在物体折返或变速处切分，确保每个子区间内 TCP 与实体做相对直线运动。
    start = begin
    p, r = local(start)
    for stop in [t for t, _, _ in obj['motion'] if begin < t < end] + [end]:
        q, s = local(stop)
        hit = _beam_hit(p, q, local_axis, (r, s), obj['half'], obj['cylinder'])
        if hit is not None:
            return start + (stop - start) * hit[0], hit[1]
        start, p, r = stop, q, s
    return None


def occlusion(scene, surface_dict, samples, settings):
    """检查实测开枪区间的中心射线，返回最早的实体遮挡证据或 None。"""
    plane = _Plane(surface_dict)
    clearance = min(1e-8, _settings(settings)['gap'] / 2)
    solids = list(_solids(scene))
    if isinstance(samples, (list, tuple)) and len(samples) <= _MAX_FRAMES + 1:
        active = sum(
            i > 0 and isinstance(f, dict) and f.get('tool') is True for i, f in enumerate(samples)
        )
        if active * len(solids) > _MAX_VISITS:
            raise ValueError('samples 与 scene.objects 遮挡检查数量超限')
    for i, begin, end, a, b, axis, gap in _intervals(samples):
        if not i or gap or axis is None or math.dist(axis, plane.axis) > 1e-5:
            continue
        axis = _unit(axis)
        # 由两端实测 TCP 沿实测轴求交，剔除目标面本身，保留突到面前的墙体。
        cosine = _dot(axis, plane.axis)
        reach = tuple(_dot(_sub(p, plane.origin), plane.normal) / cosine - clearance for p in (a, b))
        if min(reach) <= 0:
            continue
        hits = []
        for name, obj in solids:
            hit = _object_hit(obj, begin, end, a, b, axis, reach)
            if hit is not None:
                hits.append((*hit, name))
        if hits:
            t, distance, name = _first_hit(hits)
            tcp = _lerp(a, b, (t - begin) / (end - begin))
            point = [x + distance * d for x, d in zip(tcp, axis)]
            return dict(
                t=t,
                object=name,
                sample=i,
                interval=[begin, end],
                tcp=list(tcp),
                distance=distance,
                point=point,
            )
    return None
