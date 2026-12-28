"""原生站的布局和世界系平移扫掠。接口收毫米，几何与场景快照用米、弧度。"""

import math
from copy import deepcopy
from itertools import chain, combinations, pairwise

from compile_plan import poses, size

from .geometry import rotate, transform
from .surface import _clip

_EPS = 1e-9  # m，排除旋转、单位换算和相切时的浮点误差。
_GUIDE = 'Equipment/Conveyor Guide 400'


def _metres(xyz):
    if (
        not isinstance(xyz, (list, tuple))
        or len(xyz) != 3
        or not all(type(v) in (int, float) and math.isfinite(v) for v in xyz)
    ):
        raise ValueError('需要三个有限的世界坐标分量（mm）')
    return [v / 1000 for v in xyz]


class _Box:
    def __init__(self, name, role, top, dims, yaw=0.0, approximate=False):
        x, y, z = top
        hx, hy, hz = (v / 2 for v in dims)
        self.data = dict(
            name=name,
            role=role,
            kind='box',
            pose=[x, y, z - hz, yaw],
            size=dims,
            solid=True,
            motion=[],
            approximate=approximate,
        )
        # 分离轴为公共 Z、移动箱世界 X/Y、固定箱局部 X/Y。每行末项为固定箱投影半径。
        c, s = rotate(1, 0, yaw)
        self.xy = ((c, s, hx), (-s, c, hy))
        self.top = z
        self.bottom = z - dims[2]
        self.axes = [
            (0, 0, 1, hz),
            (1, 0, 0, abs(c) * hx + abs(s) * hy),
            (0, 1, 0, abs(s) * hx + abs(c) * hy),
        ]
        if c and s:
            self.axes.extend((u, v, 0, r) for u, v, r in self.xy)

    def footprint(self):
        w, d, _ = self.data['size']
        return [
            transform(self.data['pose'], [u * w / 2, v * d / 2, 0])[:2]
            for u, v in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]

    def planes(self):
        """水平投影四条边界，内侧满足 a*x + b*y + c <= 0。"""
        x, y = self.data['pose'][:2]
        for u, v, r in self.xy:
            center = u * x + v * y
            yield u, v, -center - r
            yield -u, -v, center - r

    def entry(self, start, delta, half):
        """求所有轴同时严格重叠的时间区间，返回未经容差缩进的入界比例。"""
        ox, oy, oz, _ = self.data['pose']
        x, y, z = start[0] - ox, start[1] - oy, start[2] - oz
        dx, dy, dz = delta
        hx, hy, hz = half
        first = lo = 0.0
        hi = 1.0
        for u, v, w, extent in self.axes:
            radius = extent + abs(u) * hx + abs(v) * hy + abs(w) * hz
            pos = u * x + v * y + w * z
            step = u * dx + v * dy + w * dz
            if step < 0:
                pos, step = -pos, -step
            limit = radius - _EPS
            if pos >= limit or pos + step <= -limit:
                return None
            if step:
                first = max(first, (-radius - pos) / step)
                lo = max(lo, (-limit - pos) / step)
                hi = min(hi, (limit - pos) / step)
                if lo >= hi:
                    return None
        return first


def _area(poly):
    """以首顶点为原点计算凸片面积，排除浮点误差形成的细边。"""
    if len(poly) < 3:
        return 0.0
    x, y = poly[0]
    twice = math.fsum(
        (u - x) * (t - y) - (v - y) * (s - x) for (u, v), (s, t) in pairwise(poly)
    )
    area = abs(twice) / 2
    span = max(max(axis) - min(axis) for axis in zip(*poly))
    return area if area > _EPS * span else 0.0


def _interior(poly):
    # 凸多边形的顶点均值位于内部，也适用于狭长交叠和偏心交叠。
    return [math.fsum(axis) / len(poly) for axis in zip(*poly)]


def _mm(value):
    return round(value * 1000, 9)


def _subtract(poly, box):
    """逐边分离外侧凸片，剩下的内侧交集由该台面承托。"""
    inside, outside = poly, []
    for u, v, c in box.planes():
        part = _clip(inside, -u, -v, -c)
        inside = _clip(inside, u, v, c)
        if not _area(inside):
            return [poly]
        if _area(part):
            outside.append(part)
    return outside


def _support_issue(pick, piece, boxes):
    part = _Box('piece', 'pick', _metres(pick), piece['size'])
    if abs(part.bottom) <= _EPS:
        return None
    uncovered = [part.footprint()]
    supports = []
    for box in boxes:
        if box.data['approximate'] or abs(box.top - part.bottom) > _EPS:
            continue
        rest = [fragment for poly in uncovered for fragment in _subtract(poly, box)]
        if not rest:
            return None
        if rest != uncovered:
            supports.append(box.data['name'])
        uncovered = rest

    x, y = _interior(max(uncovered, key=_area))
    below = [(0.0, 'ground')] if part.bottom > 0 else []
    for box in boxes:
        if not box.data['approximate'] and box.top < part.bottom - _EPS:
            if all(u * x + v * y + c <= _EPS for u, v, c in box.planes()):
                below.append((box.top, box.data['name']))
    height, name = max(below, default=(None, None))
    gap = _mm(part.bottom - height) if height is not None else None
    area = math.fsum(_area(poly) for poly in uncovered) * 1e6
    # STEP 的真实接触区可能小于外框。完全没有同高支承时，外框内也无处接触。
    approximate = piece['approximate'] and bool(supports)
    label = 'STEP 工件包围盒' if piece['approximate'] else '工件'
    reason = f'取件点{label}底面缺少完整支承，未覆盖面积 {area:.8g} mm²'
    if gap is not None:
        reason += f'，缺口内一点距下方 {name} 表面 {gap:.8g} mm'
    return dict(
        code='unsupported_pick',
        reason=reason,
        suggestion='核对世界取件点和工件高度，将支承面顶高对齐工件底面并补齐悬空区域',
        at_mm=list(pick),
        bottom_z_mm=_mm(part.bottom),
        uncovered_mm2=area,
        uncovered_at_mm=[_mm(x), _mm(y), _mm(part.bottom)],
        obstacle=name,
        gap_mm=gap,
        objects=['piece', *supports],
        approximate=approximate,
    )


def _static_overlap(a, b):
    """检查两组局部轴及公共 Z，返回最小分离位移和相交区域内的一点。"""
    ax, ay, az, _ = a.data['pose']
    bx, by, bz, _ = b.data['pose']
    depth = (a.data['size'][2] + b.data['size'][2]) / 2 - abs(bz - az)
    if depth <= _EPS:
        return None
    for own, other in ((a, b), (b, a)):
        for u, v, radius in own.xy:
            extent = sum(abs(u * x + v * y) * r for x, y, r in other.xy)
            depth = min(depth, radius + extent - abs((bx - ax) * u + (by - ay) * v))
            if depth <= _EPS:
                return None
    intersection = a.footprint()
    for plane in b.planes():
        intersection = _clip(intersection, *plane)
    z = (max(a.bottom, b.bottom) + min(a.top, b.top)) / 2
    x, y = _interior(intersection)
    return _mm(depth), [_mm(x), _mm(y), _mm(z)]


def _guide(name, pose, surface):
    # 6.08 样例外框 3033 × 590 × 945 mm。把 400 mm 走料带上方留空。
    x, y, top, yaw = pose
    height = surface - (top - 0.945)
    yield _Box(name, 'rollers', [x, y, surface], [3.033, 0.4, height], yaw, True)
    for side, offset in (('side-y', -0.2475), ('side+y', 0.2475)):
        center = transform(pose, [0, offset, 0])
        yield _Box(name, side, center, [3.033, 0.095, 0.945], yaw, True)


class Scene:
    """只管理固定布局及调用方显式放下的工件，运动轨迹与抓取时序由调用方提供。"""

    def __init__(self, p):
        layout, ctrl = p['layout'], p['controllers']
        self._pick = None if 'spray' in ctrl else list(p['process']['pick'])
        self._fixed = []
        self._placed = {}
        self._robots = {}
        self._movers = {}
        self._pending = []
        self._simplifications = [
            '每段仅平移，工件和吸具保持世界零偏航且水平。',
            '连杆只检查给定中心线，未覆盖机器人实体、自碰撞及机器人间干涉。',
        ]
        for kind, name, anchor in (('piece', 'piece', 'top'), ('tool', ctrl['pick']['tool'], 'bottom')):
            step = isinstance(p['assets'][layout[name]['asset']], dict)
            self._movers[kind] = dict(
                name=name, anchor=anchor, size=_metres(size(p, name)), approximate=step
            )
            if step:
                self._simplifications.append(f'{name} 仅用 STEP 声明包围盒，未读实体。')
        self._movers['link'] = dict(anchor='line', size=[0, 0, 0], approximate=True)
        self._movers['nozzle'] = dict(anchor='point', size=[0, 0, 0], approximate=False)
        if 'spray' in ctrl:
            self._movers['nozzle']['name'] = ctrl['spray']['tool']
            self._simplifications.append('喷嘴只检查 TCP 点，未覆盖喷枪实体。')

        robots = {c['robot'] for c in ctrl.values()}
        via = {name for case in p['cases'] for name in case.get('via', [])}
        for name, world in poses(p).items():
            item = layout[name]
            asset = p['assets'][item['asset']]
            top, yaw = _metres(world[:3]), math.radians(world[3])
            if name in robots:
                self._robots[name] = dict(asset=asset, pose=[*top, yaw])
                if top[2] > 0:
                    # Runtime.Make 将支座单独定位，支座不随机器人偏航。
                    self._fixed.append(_Box(name + '_stand', 'stand', top, [0.55, 0.55, top[2]]))
            elif isinstance(asset, list):
                role = 'tray' if 'grid' in item else 'buffer' if name in via else 'fixture'
                self._fixed.append(_Box(name, role, top, _metres(asset), yaw))
            elif asset == _GUIDE and 'surface' in item:
                self._fixed.extend(_guide(name, [*top, yaw], item['surface'] / 1000))
                self._simplifications.append(f'{name} 仅用 Guide 400 滚筒面以下和两侧的包络。')
            else:
                self._pending.append(f'{name} 未建模库件 {asset}，未参与扫掠。')

    def _boxes(self):
        return chain(self._fixed, self._placed.values())

    def layout_issues(self):
        """检查固定布局和单机初始取件支承。已放件仅供运动检查使用。"""
        issues = []
        if self._pick is not None:
            issue = _support_issue(self._pick, self._movers['piece'], self._fixed)
            if issue:
                issues.append(issue)
        reported = set()
        for a, b in combinations(self._fixed, 2):
            names = a.data['name'], b.data['name']
            if names[0] == names[1] or names in reported:
                continue
            overlap = _static_overlap(a, b)
            if overlap is None:
                continue
            reported.add(names)
            depth, at = overlap
            approximate = a.data['approximate'] or b.data['approximate']
            what = '包络重叠' if approximate else '实体穿插'
            issues.append(
                dict(
                    code='static_overlap',
                    reason=f'{names[0]} 与 {names[1]} 的{what}，最小分离位移 {depth:.8g} mm',
                    suggestion='检查固定设备的尺寸、顶面中心和偏航，调整位置使实体分离或仅接触',
                    objects=list(names),
                    obstacle=names[1],
                    at_mm=at,
                    depth_mm=depth,
                    approximate=approximate,
                )
            )
        return sorted(issues, key=lambda issue: issue['approximate'])

    def describe(self):
        """返回可独立序列化的当前快照，pose 原点为箱体中心或机器人基座。"""
        return deepcopy(
            dict(
                frame='world',
                units=dict(length='m', angle='rad'),
                objects=[box.data for box in self._boxes()],
                robots=self._robots,
                movers=self._movers,
                simplifications=self._simplifications,
                pending=self._pending,
            )
        )

    def place(self, name, xyz):
        """按工件顶面中心（mm）新增或更新同名静止件。"""
        piece = self._movers['piece']
        self._placed[name] = _Box(
            name, 'placed', _metres(xyz), piece['size'], approximate=piece['approximate']
        )

    def remove(self, name):
        self._placed.pop(name, None)

    def relative(self, kind, a, b, start, end):
        """在工件随动坐标系内连续扫掠，四个端点按同一个时间区间给出。"""
        piece = self._movers['piece']
        mover = self._movers[kind]
        pos = [x - y for x, y in zip(_metres(a), _metres(start))]
        delta = [x - y - z for x, y, z in zip(_metres(b), _metres(end), pos)]
        half = [s / 2 for s in mover['size']]
        pos[2] += half[2]
        box = _Box('piece', 'moving', [0, 0, 0], piece['size'])
        t = box.entry(pos, delta, half)
        if t is None:
            return None
        return dict(
            fraction=t,
            approximate=mover['approximate'] or piece['approximate'],
            at_mm=[x + (y - x) * t for x, y in zip(a, b)],
            part_mm=[x + (y - x) * t for x, y in zip(start, end)],
        )

    def sweep(self, kind, a, b, *, certain_only=False):
        """沿 a→b 求首个穿插。certain_only 为真时跳过近似移动体和近似障碍。"""
        if kind not in self._movers:
            raise ValueError(f'未知扫掠类型 {kind}')
        mover = self._movers[kind]
        start, end = _metres(a), _metres(b)
        if certain_only and mover['approximate']:
            return None
        delta = [y - x for x, y in zip(start, end)]
        half = [v / 2 for v in mover['size']]
        start[2] += -half[2] if kind == 'piece' else half[2]
        best = None
        for box in self._boxes():
            obj = box.data
            if certain_only and obj['approximate']:
                continue
            t = box.entry(start, delta, half)
            if t is None:
                continue
            key = (t, mover['approximate'] or obj['approximate'], obj['name'], obj['role'])
            if best is None or key < best:
                best = key
        if best is None:
            return None
        t, approximate, obstacle, role = best
        return dict(
            obstacle=obstacle,
            role=role,
            at_mm=[x + (y - x) * t for x, y in zip(a, b)],
            fraction=t,
            approximate=approximate,
        )
