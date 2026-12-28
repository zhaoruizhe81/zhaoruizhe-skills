"""以毫米为单位的齿廓、平带公切线、梯形螺纹和装配网格。"""

import math
from dataclasses import dataclass

import numpy as np
from planning import require

PI, TAU = math.pi, math.tau
ALPHA = math.radians(20)
FLANK = math.radians(15)


def polar(a, r=1.):
    return complex(math.cos(a), math.sin(a)) * r


def xy(z):
    return [z.real, z.imag]


def involute(a):
    return math.tan(a) - a


@dataclass
class Wheel:
    teeth: int
    module: float
    backlash: float

    def __post_init__(self):
        self.pitch = self.module * self.teeth / 2
        self.base = self.pitch * math.cos(ALPHA)
        self.tip = self.pitch + self.module
        self.root = self.pitch - 1.25 * self.module
        self.half = PI / (2 * self.teeth) - self.backlash / (4 * self.pitch) + involute(ALPHA)
        self.roll = math.sqrt(self.tip ** 2 - self.base ** 2)
        self.start = math.sqrt(max(0., self.root ** 2 - self.base ** 2))
        self.top_land = 2 * self.tip * (self.half - involute(math.acos(self.base / self.tip)))

    def tooth(self):
        """单齿两侧沿基圆展开。基圆以内用短直线过渡，不外推渐开线。"""
        flank = []
        for i in range(13):
            t = (self.start + (self.roll - self.start) * i / 12) / self.base
            flank.append(polar(t - math.atan(t) - self.half, self.base * math.hypot(1., t)))
        if self.root < self.base:
            flank.insert(0, polar(-self.half - 0.05 / self.teeth, self.root))
        lower = math.atan2(flank[0].imag, flank[0].real)
        gap = PI / self.teeth
        return ([polar(-gap, self.root), polar((lower - gap) / 2, self.root)] + flank +
                [complex(self.tip)] + [z.conjugate() for z in reversed(flank)] +
                [polar((gap - lower) / 2, self.root)])

    def outline(self, phase):
        tooth = self.tooth()
        return [z * polar(phase + TAU * k / self.teeth) for k in range(self.teeth) for z in tooth]

    def dimensions(self):
        return dict(teeth=self.teeth, pitch_radius_mm=self.pitch, base_radius_mm=self.base,
                    tip_radius_mm=self.tip, root_radius_mm=self.root, tip_land_mm=self.top_land,
                    tooth_mm=[xy(z) for z in self.tooth()])


def profile_overlap(pair, distance, clock):
    """各滚过一个齿距，双向把齿顶与齿面采样点投到对侧解析齿槽。"""
    deepest, where = 0., None
    clock = math.remainder(clock, TAU / pair[1].teeth)
    for i, (a, b) in enumerate((pair, pair[::-1])):
        # 只需检测靠近对轮的齿。含两侧相邻齿，防止索引在分度点突变。
        if distance <= 0:
            return a.tip + b.tip, None
        cosine = (distance ** 2 + a.tip ** 2 - b.tip ** 2) / (2 * distance * a.tip)
        reach = math.ceil(math.acos(max(-1., min(1., cosine))) * a.teeth / TAU) + 2
        samples = np.array([p * polar(k * TAU / a.teeth) for k in range(-reach, reach + 1)
                            for p in a.tooth()])
        for tick in range(48):
            u = TAU * tick / 48
            p, q = u / pair[0].teeth, (PI - u) / pair[1].teeth + clock
            if i:
                p, q = q, p
            local = (distance - samples * polar(p)) * polar(-q)
            near = local[abs(local) < b.tip]
            if not len(near):
                continue
            r = abs(near)
            t = np.sqrt(np.maximum(0., (r / b.base) ** 2 - 1))
            half = b.half - (t - np.arctan(t))
            angle = abs((np.angle(near) + PI / b.teeth) % (TAU / b.teeth) - PI / b.teeth)
            depth = np.minimum(b.tip - r, np.maximum(b.root - r, (half - angle) * r))
            if float(depth.max()) > deepest:
                deepest = float(depth.max())
                where = dict(wheel=i, pitch_fraction=tick / 48)
    return deepest, where


def belt_path(a, b, radii, crossed):
    """公切点使用节圆而非轮外径。交叉带两段取内公切线。"""
    r, s = radii
    sign = -1 if crossed else 1
    c = abs(b - a)
    delta = r - sign * s
    if c <= abs(delta):
        return None
    beta = math.asin(delta / c)
    normal = math.atan2((b - a).imag, (b - a).real)
    points = []
    for angle in (normal + PI / 2 - beta, normal - PI / 2 + beta):
        n = polar(angle)
        points.append((a + r * n, b + sign * s * n))
    wraps = [PI + 2 * beta, PI - sign * 2 * beta]
    straight = math.sqrt(c * c - delta * delta)
    return dict(tangents_mm=[[xy(x), xy(y)] for x, y in points], wrap_rad=wraps,
                straight_mm=straight, length_mm=2 * straight + r * wraps[0] + s * wraps[1])


def circle(radius, n=72):
    return [polar(TAU * i / n, radius) for i in range(n)]


def thread_radius(major, minor, pitch, starts, left_hand, phase, z, angle):
    turn = (angle - phase) * starts / TAU * (-1 if left_hand else 1)
    x = abs((z / pitch - turn + .5) % 1 - .5) * pitch
    r = major / 2 - pitch / 4 + (pitch / 4 - x) / math.tan(FLANK)
    return max(minor / 2, min(major / 2, r))


class Mesh:
    """局部装配坐标下的独立封闭壳，按世界坐标毫米写入 OBJ。"""

    def __init__(self, basis, origin):
        self.basis, self.origin = basis, origin
        self.lines = ['# world coordinates in mm, first control frame']
        self.count = 0
        self.objects = {}

    def _begin(self, key):
        require(key not in self.objects, f'重复网格 {key}')
        self.lines.append('o ' + key)
        self.objects[key] = self.count + 1

    def _ring(self, center, z, contour):
        first = self.count + 1
        points = np.array([[center.real + v.real, center.imag + v.imag, z] for v in contour])
        for x, y, h in points @ self.basis.T + self.origin:
            self.lines.append(f'v {x:.9f} {y:.9f} {h:.9f}')
        self.count += len(points)
        require(self.count <= 400000, '装配网格超过 40 万顶点，请缩短丝杠或拆分传动')
        return list(range(first, self.count + 1))

    def _join(self, a, b):
        for j in range(len(a)):
            self.lines.append(f'f {a[j-1]} {a[j]} {b[j]} {b[j-1]}')

    def _cap(self, ring, center, z, top):
        axis = self._ring(center, z, [0j])[0]
        if not top:
            ring = ring[::-1]
        for j in range(len(ring)):
            self.lines.append(f'f {axis} {ring[j-1]} {ring[j]}')

    def extrude(self, key, center, lo, hi, contour, bore=0.):
        self._begin(key)
        bottom = self._ring(center, lo, contour)
        top = self._ring(center, hi, contour)
        self._join(bottom, top)
        if bore:
            hole = [v / abs(v) * bore for v in contour]
            low, high = [self._ring(center, z, hole) for z in (lo, hi)]
            self._join(high, low)
            self._join(low, bottom)
            self._join(top, high)
        else:
            self._cap(bottom, center, lo, False)
            self._cap(top, center, hi, True)

    def thread(self, key, center, lo, hi, major, minor, pitch, starts, left_hand, phase):
        self._begin(key)
        segments = math.ceil((hi - lo) * 20 / pitch)
        n = max(64, starts * 24)
        require(segments * n <= 200000, '单根丝杠网格超过 20 万顶点')
        previous = None
        for k in range(segments + 1):
            z = lo + k * (hi - lo) / segments
            ring = []
            for j in range(n):
                angle = TAU * j / n
                r = thread_radius(major, minor, pitch, starts, left_hand, phase, z - lo, angle)
                ring.append(polar(angle, r))
            current = self._ring(center, z, ring)
            if previous:
                self._join(previous, current)
            else:
                self._cap(current, center, lo, False)
            previous = current
        self._cap(previous, center, hi, True)

    def belt(self, key, path, centers, radii, crossed, z, width, thickness):
        # 两个包角和两段切线共用端点。路径沿第一只轮逆时针绕行。
        tangent = path['tangents_mm']
        sides = [[], []]
        for i, (center, radius, wrap) in enumerate(zip(centers, radii, path['wrap_rad'])):
            point = complex(*tangent[i][i]) - center
            start = math.atan2(point.imag, point.real)
            sign = -1 if i and crossed else 1
            for j in range(65):
                ray = polar(start + sign * wrap * j / 64)
                for flank, offset in zip(sides, (thickness / 2, -thickness / 2)):
                    flank.append(center + (radius + sign * offset) * ray)
        self._begin(key)
        outer, inner = [[self._ring(0j, z + dz, side) for dz in (-width / 2, width / 2)]
                        for side in sides]
        self._join(*outer)
        self._join(*inner[::-1])
        self._join(inner[0], outer[0])
        self._join(outer[1], inner[1])

    def export(self):
        return ('\n'.join(self.lines) + '\n').encode('ascii')


def drawing(stages):
    """按级投影，保留首帧装齿相位、孔和公切线。"""
    height = 76 + 328 * len(stages)
    rows = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {height}" width="960" height="{height}">',
            '<rect width="100%" height="100%" fill="#f7f8f5"/>',
            '<g font-family="sans-serif" fill="#172f40"><text x="30" y="45" font-size="23">传动装配 · 首帧   /   mm</text>']
    for k, (key, stage) in enumerate(stages.items()):
        y = 70 + k * 328
        rows += [f'<rect x="22" y="{y}" width="916" height="310" rx="8" fill="white" stroke="#cdd9db"/>',
                 f'<text x="48" y="{y+42}" font-size="20">{stage["input"]} → {key}</text>']
        notes = stage['notes']
        for i, text in enumerate(notes):
            rows.append(f'<text x="48" y="{y+88+33*i}" font-size="15">{text}</text>')
        if not stage.get('drawing'):
            continue
        curves = stage['drawing']
        points = [p for curve, _, _ in curves for p in curve]
        xmin, xmax = min(p.real for p in points), max(p.real for p in points)
        ymin, ymax = min(p.imag for p in points), max(p.imag for p in points)
        s = min(554 / (xmax - xmin), 264 / (ymax - ymin))
        for path, fill, ink in curves:
            coords = ' '.join(f'{628 + s*(v.real-(xmin+xmax)/2):.3f},{y+155-s*(v.imag-(ymin+ymax)/2):.3f}'
                              for v in path)
            rows.append(f'<polyline points="{coords}" fill="{fill}" stroke="{ink}" stroke-width="1.15"/>')
    return ('\n'.join(rows + ['</g></svg>']) + '\n').encode()
