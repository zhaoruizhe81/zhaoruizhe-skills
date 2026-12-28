"""从同步工具目标逐个生长安装树和传动树。几何拟合只用于剪枝。"""

import cmath
import math
from copy import deepcopy
from dataclasses import dataclass
from itertools import pairwise

from planning import require

from .assembly import validate_shape
from .behaviors import name, real
from .topology_model import Law, fields, vector


def _array(items, label, maximum):
    require(isinstance(items, list) and len(items) <= maximum, f'{label} 需要至多 {maximum} 项的数组')
    return items


def _integer(value, label, maximum):
    require(type(value) is int and 1 <= value <= maximum, f'{label} 需要 1~{maximum} 的整数')
    return value


def _xyz(point):
    xyz = vector(point, 3, '坐标')
    require(max(map(abs, xyz)) <= 100, '坐标上限为 ±100 m')
    return xyz


def _parts(catalog):
    fields(catalog, '', 'gears belts screws', 'catalog')
    for key in ('gears', 'belts', 'screws'):
        seen = set()
        for part in _array(catalog.get(key, []), key, 8):
            if key == 'screws':
                ratio = real(part, key, 0.0001, 1) / math.tau
                item, reverse = {'kind': 'screw', 'lead': part}, 'left_hand'
                signature = part
            else:
                a, b = vector(part, 2, key)
                signature = (a, b)
                if key == 'gears':
                    for n in part:
                        _integer(n, '齿数', 1000000)
                    item, reverse = {'kind': 'gear', 'teeth': part}, 'internal'
                else:
                    require(min(a, b) >= 1e-6, '带轮半径过小')
                    item, reverse = {'kind': 'belt', 'radii': part}, 'crossed'
                ratio = a / b
                require(0.1 <= ratio <= 10, '单级转动传动比绝对值应在 0.1~10')
            require(signature not in seen, f'{key} 部件重复')
            seen.add(signature)
            if key == 'gears':
                ratio = -ratio
            yield item, ratio
            yield {**item, reverse: True}, -ratio


class Request:
    def __init__(self, data):
        self.version = data.get('version') if isinstance(data, dict) else None
        require(type(self.version) is int and self.version in (1, 2), '机构需求需要 version=1 或 2')
        if self.version == 2:
            self._linkage(data)
            return
        fields(
            data,
            'version name motor dt drive targets catalog resources',
            'budget section tolerance yaw_tolerance bearings obstacles margin',
            '机构需求',
        )
        self.name = name(data['name'])
        self.motor = _xyz(data['motor'])
        self.dt = real(data['dt'], 'dt', 0.001, 0.25)
        self.drive = data['drive']
        self.law = Law(self.drive, self.dt)
        self.times, self.q = zip(*self.law.points)
        require(self.q[0] == 0 and max(map(abs, self.q)) >= 1e-6, '输入轴须从零位实际运动')
        require(
            len(self.times) <= 33 and self.times[-1] <= 4 and self.law.steps <= 128,
            '至多 33 个关键点、4 秒及 128 个原始周期',
        )
        self.peak = self.law.bounds[self.law.law][0] * max(
            abs(y - x) / (t - s) for (s, x), (t, y) in pairwise(self.law.points)
        )
        self._common(data)
        self.parts = list(_parts(data['catalog']))
        self.bearings = [_xyz(v) for v in _array(data.get('bearings', []), 'bearings', 4)]
        require(len(set(map(tuple, self.bearings))) == len(self.bearings), '中间轴安装点重复')
        limits = data['resources']
        fields(limits, 'joints angular linear', 'depth children sweep stroke reach volume', 'resources')
        self.limits = {'reach': 100, **limits}
        for k in ('joints', 'depth', 'children'):
            if k in limits:
                _integer(limits[k], k, 9)
        for k in ('angular', 'linear'):
            real(limits[k], k, 1e-6, 100)
        for k in ('stroke', 'sweep', 'volume', 'reach'):
            if k in limits:
                real(limits[k], k, 0, 100 if k == 'reach' else 1e6)

    def _linkage(self, data):
        fields(data, 'version name dt times anchors targets catalog resources',
               'sites budget law section tolerance yaw_tolerance obstacles margin closure_tolerance', '平面机构需求')
        self.name = name(data['name'])
        self.dt = real(data['dt'], 'dt', 0.001, 0.25)
        self.times = _array(data['times'], 'times', 33)
        self.profile = data.get('law', 'smooth')
        clock = Law(dict(law=self.profile, points=[[t, 0] for t in self.times]), self.dt)
        require(self.times[-1] <= 4 and clock.steps <= 256, '至多 4 秒及 256 个原始周期')
        self.closure_tol = real(data.get('closure_tolerance', 0.0005), 'closure_tolerance', 1e-8, 0.01)
        self._common(data)
        fields(data['catalog'], 'lengths', 'intersections', label='catalog')
        self.lengths = [real(v, '杆长', 0.001, 100) for v in _array(data['catalog']['lengths'], 'lengths', 24)]
        require(self.lengths and len(self.lengths) == len(set(self.lengths)), '需要非空且不重复的杆长')
        self.ground = len(_array(data['anchors'], 'anchors', 6))
        require(self.ground, '需要至少一个机架铰点')
        sites = _array(data.get('sites', []), 'sites', 10)
        self.points = [vector(p, 2, '铰点') for p in data['anchors'] + sites]
        require(all(max(map(abs, p)) <= 100 for p in self.points), '铰点坐标上限为 ±100 m')
        require(len(set(map(tuple, self.points))) == len(self.points), '机架与活动铰点不能重合或重复')
        self.tips = []
        for goal in self.targets:
            p = goal['poses'][0][:2]
            if p not in self.points:
                self.points.append(p)
            i = self.points.index(p)
            require(i >= self.ground, '输出挂点需要可动')
            self.tips.append(i)
        self.intersections = []
        for radii in _array(data['catalog'].get('intersections', []), 'intersections', 4):
            pair = vector(radii, 2, '交圆半径')
            require(all(v in self.lengths for v in pair) and pair not in self.intersections,
                    '交圆半径应取自杆长目录，且半径对不得重复')
            self.intersections.append(pair)
        self.constructions = self._intersections()
        limits = data['resources']
        fields(limits, 'joints drives cycles angular', 'moving_drives serial reach sweep volume', 'resources')
        self.limits = dict(moving_drives=4, serial=0, reach=100, sweep=100, volume=1e6)
        self.limits.update(limits)
        _integer(limits['joints'], 'joints', 12)
        real(limits['angular'], 'angular', 1e-6, 100)
        for k, low, high in (('drives', 1, 4), ('cycles', 0, 3)):
            bounds = _array(limits[k], k, 2)
            require(len(bounds) == 2 and all(type(i) is int for i in bounds)
                    and low <= bounds[0] <= bounds[1] <= high, f'{k} 需要 {low}~{high} 内的整数上下界')
        for k in ('moving_drives', 'serial'):
            require(type(self.limits[k]) is int and 0 <= self.limits[k] <= 4, f'{k} 需要 0~4 的整数')
        for k in ('reach', 'sweep', 'volume'):
            real(self.limits[k], k, 0, 100 if k == 'reach' else 1e6)

    def _intersections(self):
        generated = []
        for i in range(self.ground):
            x, y = self.points[i]
            for j in sorted(set(self.tips)):
                dx, dy = self.points[j][0] - x, self.points[j][1] - y
                distance = math.hypot(dx, dy)
                if distance < 1e-9:
                    continue
                u, v = dx / distance, dy / distance
                for r, s in self.intersections:
                    if not abs(r - s) <= distance <= r + s:
                        continue
                    along = (distance ** 2 + (r - s) * (r + s)) / (2 * distance)
                    normal = math.sqrt(max(0, r ** 2 - along ** 2))
                    for h in (normal, -normal):
                        p = [x + along * u - h * v, y + along * v + h * u]
                        if max(map(abs, p)) > 100 or any(math.dist(p, q) <= 1e-9 for q in self.points):
                            continue
                        generated.append(dict(pin=len(self.points), anchor=i, tip=j, radii=[r, s]))
                        self.points.append(p)
        return generated

    def _common(self, data):
        planar = self.version == 2
        self.budget = _integer(data.get('budget', 256 if planar else 128), 'budget', 2048 if planar else 512)
        self.width = real(data.get('section', 0.008), 'section', 0.001, 0.2)
        self.margin = data.get('margin', {'angular': 0.05} if planar else {})
        fields(self.margin, '', 'angular' if planar else 'angular linear', 'margin')
        for key, value in self.margin.items():
            real(value, 'margin.' + key, 0, 100)
        self.tol = real(data.get('tolerance', 0.0001), 'tolerance', 1e-8, 0.1)
        self.yaw_tol = real(data.get('yaw_tolerance', 0.001), 'yaw_tolerance', 1e-8, 0.5)
        self.obstacles = [validate_shape(v) for v in _array(data.get('obstacles', []), 'obstacles', 16)]
        for v in self.obstacles:
            require(min(v['size']) >= 1e-6 and max(v['size']) <= 100, '障碍尺寸超限')
            vector(v['pose'], 6, 'obstacles.pose')
        self.targets = _array(data['targets'], 'targets', 4)
        require(self.targets, '至少需要一个输出目标')
        used = {'base', 'motor', 'fixtures', *(f'j{i}' for i in range(1, 13 if planar else 9))}
        for goal in self.targets:
            fields(goal, 'tool poses', label='target')
            key = name(goal['tool']).lower()
            require(key not in used, '工具名重复或占用保留 ID')
            used.add(key)
            poses = _array(goal['poses'], 'poses', 33)
            require(len(poses) == len(self.times), '每个输入关键点都需一个世界目标')
            n = 3 if planar and isinstance(poses[0], list) and len(poses[0]) == 3 else 4
            for point in poses:
                vector(point, n, 'poses 中的世界目标')
                _xyz(point[:3])
            require(
                any(
                    math.dist(p[:3], poses[0][:3]) > 2 * self.tol
                    or (n == 4 and abs(p[3] - poses[0][3]) > 2 * self.yaw_tol)
                    for p in poses[1:]
                ),
                '每个输出至少需要两组可区分的目标',
            )


def _rotate(x, y, yaw):
    z = complex(x, y) * cmath.exp(1j * yaw)
    return z.real, z.imag


def _world(parent, local):
    x, y = _rotate(*local[:2], parent[3])
    return [x + parent[0], y + parent[1], local[2] + parent[2], local[3] + parent[3]]


def _local(parent, point):
    x, y = _rotate(point[0] - parent[0], point[1] - parent[1], -parent[3])
    return [x, y, point[2] - parent[2], point[3] - parent[3]]


def _fit(points, values, slide):
    """首点锁定安装位。其余点在父体坐标系中拟合滑轨方向或转轴中心。"""
    start = points[0][:3]
    if slide:
        v = [sum(q * (p[i] - start[i]) for q, p in zip(values, points)) for i in range(3)]
        length = math.hypot(*v)
        # 正轴的最大绝对分量取正，防止拟合时把左右旋的差别消除。
        signed = math.copysign(length, max(v, key=abs))
        return start, [x / signed for x in v] if length else [0, 0, 1]
    # p(t) - p(0) = (exp(i*q) - 1) * (p(0) - center)。
    u = [cmath.exp(1j * q) - 1 for q in values]
    norm = sum(abs(a) ** 2 for a in u)
    z = complex(*start[:2])
    if norm > 1e-14:
        z -= sum(a.conjugate() * (complex(*p[:2]) - z) for a, p in zip(u, points)) / norm
    return [z.real, z.imag, start[2]], [0, 0, 1]


def _arm(shapes, offset, width, clearance=0):
    x, y, z = offset
    length = math.hypot(x, y, z)
    span = length - clearance
    if span <= width / 2:
        return
    center = [v * span / (2 * length) for v in offset]
    angles = [0, -math.atan2(z, math.hypot(x, y)), math.atan2(y, x)]
    shapes.append({'kind': 'box', 'size': [span + width, width, width], 'pose': center + angles})


@dataclass
class State:
    spec: dict
    world: dict
    ratios: dict
    bearings: list

    @classmethod
    def initial(cls, req):
        spec = {
            'version': 1,
            'name': req.name,
            'dt': req.dt,
            'drives': {'Motor': req.drive},
            'bodies': {},
            'connections': [],
            'transmissions': [],
            'tools': {},
            'tolerance': 0.001,
            'refinements': 3,
        }
        if req.obstacles:
            spec['bodies']['Fixtures'] = req.obstacles
            spec['connections'].append(
                {'id': 'Fixtures', 'kind': 'fixed', 'a': {'body': 'base'}, 'b': {'body': 'Fixtures'}}
            )
        root = cls(spec, {'base': [[0] * 4] * len(req.q)}, {}, req.bearings)
        return root.add(req, 'base', None, {}, 1, anchor=req.motor)

    def add(self, req, parent, source, part, factor, *, anchor=None, goal=None):
        idx = len(self.ratios)
        joint = f'J{idx}' if idx else 'Motor'
        spec = deepcopy(self.spec)
        slide = part.get('kind') == 'screw'
        unit = 'linear' if slide else 'angular'
        pad = req.margin.get(unit, 0)
        values = [factor * q for q in req.q]
        limits = [min(values), max(values)]
        if pad:
            limits = [limits[0] - pad, limits[1] + pad]
        axis = [0, 0, 1]
        if goal:
            points = [_local(a, b) for a, b in zip(self.world[parent], goal['poses'])]
            anchor, axis = _fit(points, values, slide)
        spec['bodies'][joint] = [{'kind': 'box', 'size': [req.width] * 3, 'pose': [0] * 6}]
        if parent != 'base':
            _arm(spec['bodies'][parent], anchor, req.width, 2 * req.width)
        spec['connections'].append(
            {
                'id': joint,
                'kind': 'prismatic' if slide else 'revolute',
                'axis': axis,
                'a': {'body': parent, 'pose': anchor + [0] * 3},
                'b': {'body': joint},
                'limits': limits,
                'speed': req.limits[unit],
            }
        )
        if source:
            spec['transmissions'].append(dict(part, input=source, output=joint))
        poses = []
        for base, q in zip(self.world[parent], values):
            local = [v + q * d for v, d in zip(anchor, axis)] + [0] if slide else [*anchor, q]
            poses.append(_world(base, local))
        bearings = self.bearings
        if source and not goal:
            bearings = [p for p in bearings if p != anchor]
        state = State(spec, {**self.world, joint: poses}, {**self.ratios, joint: factor}, bearings)
        if goal:
            state.attach(req, joint, goal)
        return state

    def attach(self, req, joint, goal):
        local = _local(self.world[joint][0], goal['poses'][0])
        self.spec['tools'][goal['tool']] = {'link': joint, 'pose': [*local[:3], 0, 0, local[3]]}
        _arm(self.spec['bodies'][joint], local[:3], req.width)

    def extend(self, req):
        goal = req.targets[len(self.spec['tools'])]
        # 先尝试刚性共用已有轴，再增加从动轴，随后探索经中间轴的两级传动。
        for joint in self.ratios:
            shared = State(deepcopy(self.spec), self.world, self.ratios, self.bearings)
            shared.attach(req, joint, goal)
            yield shared
        sources = [e['id'] for e in self.spec['connections'] if e['kind'] == 'revolute']

        def stages():
            for source in sources:
                yield self, source
            if len(self.ratios) + 2 <= req.limits['joints']:
                for bearing in self.bearings:
                    for source in sources:
                        for part, ratio in req.parts:
                            if part['kind'] != 'screw':
                                relay = self.add(
                                    req, 'base', source, part, self.ratios[source] * ratio, anchor=bearing
                                )
                                yield relay, f'J{len(self.ratios)}'

        if len(self.ratios) < req.limits['joints']:
            for stage, source in stages():
                for part, ratio in req.parts:
                    for parent in stage.world:
                        yield stage.add(req, parent, source, part, stage.ratios[source] * ratio, goal=goal)

    def screen(self, req):
        depth, children = {'base': 0}, {}
        metrics = {
            'joints': len(self.ratios),
            'reach': 0.0,
            'sweep': 0.0,
            'stroke': 0.0,
            'angular': 0.0,
            'linear': 0.0,
        }
        for edge in self.spec['connections']:
            if edge['kind'] == 'fixed':
                continue
            k, parent = edge['id'], edge['a']['body']
            depth[k] = depth[parent] + 1
            children[parent] = children.get(parent, 0) + 1
            if parent != 'base':
                metrics['reach'] = max(metrics['reach'], math.hypot(*edge['a']['pose'][:3]))
            span, speed = ('sweep', 'angular') if edge['kind'] == 'revolute' else ('stroke', 'linear')
            metrics[span] = max(metrics[span], edge['limits'][1] - edge['limits'][0])
            metrics[speed] = max(metrics[speed], abs(self.ratios[k]) * req.peak)
        metrics.update(
            depth=max(depth.values()),
            children=max(children.values()),
            volume=sum(math.prod(s['size']) for k in self.ratios for s in self.spec['bodies'][k]),
        )
        for tool in self.spec['tools'].values():
            metrics['reach'] = max(metrics['reach'], math.hypot(*tool['pose'][:3]))
        for key, cap in req.limits.items():
            if metrics[key] > cap:
                return metrics, {'code': 'resource', 'key': key, 'actual': metrics[key], 'maximum': cap}
        goal = req.targets[len(self.spec['tools']) - 1]
        tool = self.spec['tools'][goal['tool']]
        local = [*tool['pose'][:3], tool['pose'][5]]
        for t, parent, target in zip(req.times, self.world[tool['link']], goal['poses']):
            actual = _world(parent, local)
            if math.dist(actual[:3], target[:3]) > req.tol or abs(actual[3] - target[3]) > req.yaw_tol:
                return metrics, {
                    'code': 'fit',
                    'tool': goal['tool'],
                    't': t,
                    'target': target,
                    'predicted': actual,
                }
        return metrics, None
