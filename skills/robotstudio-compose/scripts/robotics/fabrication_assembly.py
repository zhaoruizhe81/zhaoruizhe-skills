"""固定轴装配定位、配合对象和关节线性插补段的保守扫掠。"""

import math
from dataclasses import dataclass
from itertools import combinations, product

import numpy as np
from planning import require

from .assembly import matrix
from .fabrication_geometry import Mesh, polar, xy


def _dot(a, b):
    return a.real * b.real + a.imag * b.imag


def _point_segment(z, a, b):
    d = b - a
    u = max(0., min(1., _dot(z - a, d) / _dot(d, d))) if d else 0.
    return abs(z - (a + d * u))


def segment_gap(a, b, c, d):
    """两条有限线段距离，含相交、平行和退化为点。"""
    x, y = b - a, d - c
    det = _dot(x * 1j, y)
    if det:
        t, u = _dot((c - a) * 1j, y) / det, _dot((c - a) * 1j, x) / det
        if 0 <= t <= 1 and 0 <= u <= 1:
            return 0.
    return min(_point_segment(a, c, d), _point_segment(b, c, d),
               _point_segment(c, a, b), _point_segment(d, a, b))


@dataclass
class Envelope:
    key: str
    a: complex
    b: complex
    radius: float
    lo: float
    hi: float
    slide: str = ''
    rotation: str = ''

    def record(self):
        return dict(id=self.key, segment_mm=[xy(self.a), xy(self.b)], radius_mm=self.radius,
                    z_mm=[self.lo, self.hi], slide=self.slide, rotation=self.rotation)

    def sweep(self, layout, left, right):
        if self.slide:
            l, r = (layout.value(row, self.slide) * 1000 for row in (left, right))
            return self.a, self.b, self.radius, self.lo + min(l, r), self.hi + max(l, r)
        if self.rotation:
            z = layout.centers[self.rotation]
            v = self.a - z
            q0 = layout.value(layout.frames[0], self.rotation)
            l, r = (layout.value(row, self.rotation) - q0 for row in (left, right))
            # 圆弧与弦的距离不超过 max|p''|/8。大转角仍可用整个直径兜底。
            pad = abs(v) * min(2., (l - r) ** 2 / 8)
            return z + v * polar(l), z + v * polar(r), self.radius + pad, self.lo, self.hi
        return self.a, self.b, self.radius, self.lo, self.hi


class Layout:
    def __init__(self, model, trace, shafts):
        self.model, self.frames = model, trace['frames']
        self.indices = {key: i for i, key in enumerate(trace['axes'])}
        self.centers, self.heights, self.bodies = {}, {}, {}
        self.parts, self.mates, self.seats, self.nuts = {}, {}, {}, {}
        self.shafts = shafts
        self.origin = model.base[:3, 3] * 1000
        self.basis = None
        require(not model.cuts, '装配扫掠仅支持地架固定轴，暂不支持回路切边')
        for edge, sign, a, b in model.tree:
            require(a.body == 'base', f'{edge.id} 须直接安装在地架')
            self.bodies[b.body] = edge
            if not edge.active:
                continue
            port = model.base @ a.local
            axis = sign * (port[:3, :3] @ edge.axis)
            if self.basis is None:
                x = model.base[:3, 0]
                if abs(x @ axis) > .95:
                    x = model.base[:3, 1]
                x = x - (x @ axis) * axis
                x /= math.hypot(*x)
                self.basis = np.array([x, np.cross(axis, x), axis]).T
            require(math.dist(axis, self.basis[:, 2]) < 1e-10, f'{edge.id} 轴线须平行且正向一致')
            self.centers[edge.id], self.heights[edge.id] = self.project(port)
        self.mesh = Mesh(self.basis, self.origin)
        self.max_port_error = self._check_ports()

    def value(self, row, key):
        return row['q'][self.indices[key]]

    def project(self, transform):
        x, y, z = self.basis.T @ (transform[:3, 3] * 1000 - self.origin)
        return complex(x, y), float(z)

    def _check_ports(self):
        peak = 0.
        for edge, _, _, end in self.model.tree:
            if not edge.active:
                continue
            for frame in self.frames:
                p, z = self.project(matrix(frame['bodies'][end.body]) @ end.local)
                travel = 1000 * self.value(frame, edge.id) if edge.kind == 'prismatic' else 0.
                peak = max(peak, math.hypot(abs(p - self.centers[edge.id]),
                                            z - self.heights[edge.id] - travel))
        require(peak < 1e-6, '安装位置与控制重放端口不符')
        return peak

    def add(self, key, center, radius, lo, hi, *, end=None, slide='', rotation=''):
        require(key not in self.parts and hi > lo and radius > 0, f'{key} 零件命名或尺寸无效')
        self.parts[key] = Envelope(key, center, center if end is None else end, radius,
                                   lo, hi, slide, rotation)

    def mate(self, a, b, reason):
        self.mates[tuple(sorted((a, b)))] = reason

    def wheel(self, key, axis, pitch, radius, z, width, contour):
        c, hole = self.centers[axis], self.shafts[axis]['diameter_mm'] / 2
        lo, hi = z - width / 2, z + width / 2
        self.add(key, c, radius, lo, hi)
        self.mate(key, axis + '.shaft', 'keyed_bore')
        self.seats[key] = (axis, pitch, z, width)
        if min(map(abs, contour)) > hole:
            self.mesh.extrude(key, c, lo, hi, contour, hole)

    def _native(self):
        # 仅等节圆、等宽、等位姿的占位圆柱允许由轮齿或带轮替代。
        used, replaced = set(), {}
        for body, edge in self.bodies.items():
            siblings = []
            for i, shape in enumerate(self.model.bodies[body]):
                key = f'body.{body}.{i}'
                transform = matrix(self.frames[0]['bodies'][body]) @ matrix(shape['pose'])
                p, z = self.project(transform)
                rot = self.basis.T @ transform[:3, :3]
                size = [x * 1000 for x in shape['size']]
                if shape['kind'] == 'cylinder':
                    r, width = size
                    cos = abs(float(rot[2, 2]))
                    sin = math.hypot(*rot[:2, 2])
                    radius = r + width / 2 * sin
                    height = r * sin + width / 2 * cos
                    thickness = r if sin < 1e-9 else 0.
                    seat = next((k for k, (axis, pitch, level, face) in self.seats.items()
                                 if k not in used and axis == edge.id and sin < 1e-9 and
                                 max(abs(p - self.centers[axis]), abs(z - level),
                                     abs(width - face), abs(r - pitch)) < 1e-6), None)
                    if seat:
                        replaced[key] = seat
                        used.add(seat)
                        continue
                else:
                    corners = [rot @ v for v in product(*[(-x / 2, x / 2) for x in size])]
                    radius = max(math.hypot(*v[:2]) for v in corners)
                    height = max(abs(float(v[2])) for v in corners)
                    thickness = min(size[:2]) / 2 if math.hypot(*rot[:2, 2]) < 1e-9 else 0.
                slide = edge.id if edge.kind == 'prismatic' else ''
                rotation = edge.id if edge.kind == 'revolute' else ''
                if slide:
                    z -= self.value(self.frames[0], slide) * 1000
                self.add(key, p, radius, z - height, z + height, slide=slide, rotation=rotation)
                for sibling in siblings:
                    self.mate(key, sibling, 'same_rigid_body')
                siblings.append(key)
                if rotation in self.shafts:
                    self.mate(key, rotation + '.shaft', 'integral_rotor')
                if slide in self.nuts:
                    shaft, nut, outside, length = self.nuts[slide]
                    if (abs(p - self.centers[slide]) < 1e-6 and thickness >= outside + 3 and
                            abs(z - self.heights[slide]) + height <= length / 2 + 1e-8):
                        self.mate(key, nut, 'nut_housing_bore')
                        self.mate(key, slide + '.thread', 'nut_housing_bore')
                        self.mate(key, shaft + '.shaft', 'nut_housing_bore')
        return replaced

    def inspect(self, clearance):
        replaced = self._native()
        pairs = list(combinations(sorted(self.parts), 2))
        require(self.mates.keys() <= set(pairs), '配合对象缺失')
        free = [p for p in pairs if p not in self.mates]
        require(len(free) * len(self.frames) <= 4000000, '扫掠对象对或插补段过多')
        worst = {}
        for left, right in zip(self.frames, self.frames[1:]):
            spans = {k: part.sweep(self, left, right) for k, part in self.parts.items()}
            for pair in free:
                a, b, r, lo, hi = spans[pair[0]]
                c, d, s, bottom, top = spans[pair[1]]
                gap = max(bottom - hi, lo - top, segment_gap(a, b, c, d) - r - s)
                if pair not in worst or gap < worst[pair]['gap_mm']:
                    worst[pair] = dict(pair=list(pair), gap_mm=gap, interval_s=[left['t'], right['t']])
        active = [row for row in worst.values() if row['gap_mm'] < clearance]
        return dict(frame='base_origin_parallel_axes_mm', origin_world_mm=self.origin.tolist(),
                    basis_columns_world=self.basis.tolist(), max_port_error_mm=self.max_port_error,
                    mounts_mm={k: xy(p) + [self.heights[k]] for k, p in self.centers.items()},
                    replaced=replaced, envelopes=[part.record() for part in self.parts.values()],
                    mates=[dict(pair=list(k), reason=v) for k, v in sorted(self.mates.items())],
                    pairs=len(pairs), intervals=len(self.frames) - 1, minimum_mm=clearance,
                    bounds=list(worst.values()), conflicts=active)
