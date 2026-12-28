"""Port graph, fundamental cycles and differentiated world-space closure equations."""

import math
from dataclasses import dataclass

import numpy as np
from planning import require

from .assembly import Assembly, matrix, pose, validate_shape
from .behaviors import name, real

RANK_FLOOR = 1e-5


class Infeasible(ValueError):
    def __init__(self, code, reason, t=0.0):
        self.failure = dict(code=code, reason=reason, t=round(float(t), 12))
        super().__init__(reason)


def fields(item, required, optional='', label='topology'):
    keys = set(required.split())
    require(isinstance(item, dict) and keys <= item.keys() <= keys | set(optional.split()),
            f'{label} 必填 {required}，可选 {optional or "无"}')


def vector(data, n, label):
    require(isinstance(data, list) and len(data) == n, f'{label} 需要 {n} 个数')
    return [float(real(v, label)) for v in data]


def unit(data, label):
    axis = np.array(vector(data, 3, label))
    length = math.hypot(*axis)
    require(abs(length - 1) <= 1e-6, f'{label} 必须为单位向量')
    return axis / length


def inverse(m):
    result = np.eye(4)
    result[:3, :3] = m[:3, :3].T
    result[:3, 3] = -m[:3, :3].T @ m[:3, 3]
    return result


@dataclass
class Port:
    body: str
    local: np.ndarray


class Edge:
    def __init__(self, data, port):
        common = 'id kind a b'
        fields(data, common, 'axis limits speed length', 'connection')
        self.id = name(data['id'], '连接 ID')
        self.a, self.b = port(data['a']), port(data['b'])
        require(self.a.body != self.b.body, f'{self.id} 两端不能是同一刚体')
        self.kind = data['kind']
        self.index = None
        self.active = self.kind in ('revolute', 'prismatic')
        self.treeable = self.active or self.kind == 'fixed'
        if self.active:
            fields(data, common + ' axis limits speed', label=self.id)
            self.limits = vector(data['limits'], 2, self.id + '.limits')
            require(self.limits[0] < self.limits[1], f'{self.id} 限位必须递增')
            self.speed = real(data['speed'], self.id + '.speed', 1e-9)
            self.axis = unit(data['axis'], self.id + '.axis')
            x, y, z = self.axis
            self.skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
            self.square = self.skew @ self.skew
        elif self.kind == 'distance':
            fields(data, common + ' length', label=self.id)
            self.length = real(data['length'], self.id + '.length', 1e-8)
        else:
            require(self.kind in ('fixed', 'point'), f'{self.id} 未知连接类型')
            fields(data, common, label=self.id)

    def motion(self, value):
        transform, derivative = np.eye(4), np.zeros((4, 4))
        if self.kind == 'prismatic':
            transform[:3, 3] = value * self.axis
            derivative[:3, 3] = self.axis
        else:
            s, c = math.sin(value), math.cos(value)
            transform[:3, :3] += s * self.skew + (1 - c) * self.square
            derivative[:3, :3] = c * self.skew + s * self.square
        return transform, derivative


def spanning(edges, bodies, priority):
    """Root an undirected spanning tree. Every chord has a unique return path in the tree."""
    parent = {v: v for v in bodies}
    adjacent = {v: [] for v in bodies}

    def root(v):
        while parent[v] != v:
            v = parent[v]
        return v

    cuts = []
    for edge in sorted(edges, key=lambda e: e.id not in priority):
        a, b = edge.a, edge.b
        u, v = root(a.body), root(b.body)
        if not edge.treeable or u == v:
            cuts.append(edge)
        else:
            parent[u] = v
            adjacent[a.body].append((edge, 1, a, b))
            adjacent[b.body].append((edge, -1, b, a))
    tree = []
    paths = {'base': []}
    queue = ['base']
    for body in queue:
        for edge, sign, a, b in adjacent[body]:
            if b.body in paths:
                continue
            tree.append((edge, sign, a, b))
            paths[b.body] = paths[body] + [(edge.id, sign)]
            queue.append(b.body)
    require(len(paths) == len(bodies), '固定、转动和移动连接未将所有刚体连到 base')
    cycles = []
    for edge in cuts:
        left, right = paths[edge.a.body], paths[edge.b.body]
        k = 0
        while k < min(len(left), len(right)) and left[k] == right[k]:
            k += 1
        steps = [(j, -s) for j, s in reversed(left[k:])] + right[k:] + [(edge.id, -1)]
        cycles.append(dict(cut=edge.id, path=[dict(edge=j, sign=s) for j, s in steps]))
    return tree, cuts, cycles


def transmission(data, axes):
    keys = 'kind input output'
    fields(data, keys, 'offset teeth internal radii crossed lead left_hand', 'transmission')
    src, dst = name(data['input']), name(data['output'])
    require(src in axes and dst in axes and src != dst, '传动需要两个不同的活动轴')
    kind = data['kind']
    require(axes[src].kind == 'revolute', f'{src} 传动输入须为转轴')
    if kind == 'gear':
        fields(data, keys + ' teeth', 'internal offset', 'gear')
        teeth = data['teeth']
        require(isinstance(teeth, list) and len(teeth) == 2 and
                all(type(n) is int and 1 <= n <= 1_000_000 for n in teeth), '齿数需要两个正整数')
        flag = data.get('internal', False)
        ratio = (1 if flag else -1) * teeth[0] / teeth[1]
    elif kind == 'belt':
        fields(data, keys + ' radii', 'crossed offset', 'belt')
        a, b = vector(data['radii'], 2, 'radii')
        require(min(a, b) >= 1e-9, '带轮节圆半径必须为正')
        flag = data.get('crossed', False)
        ratio = (-1 if flag else 1) * a / b
    else:
        require(kind == 'screw', '仅支持 gear、belt 和 screw 传动')
        fields(data, keys + ' lead', 'left_hand offset', 'screw')
        flag = data.get('left_hand', False)
        ratio = (-1 if flag else 1) * real(data['lead'], 'lead', 1e-9) / math.tau
    require(type(flag) is bool, '传动换向标记必须为布尔值')
    require(axes[dst].kind == ('prismatic' if kind == 'screw' else 'revolute'),
            f'{dst} 输出轴类型与 {kind} 不匹配')
    return dict(kind=kind, input=src, output=dst, ratio=ratio, offset=real(data.get('offset', 0), 'offset'))


class Law:
    # Peak slope and absolute curvature on the unit interval.
    bounds = {'linear': (1, 0), 'smooth': (1.5, 6), 'quintic': (1.875, 10 / math.sqrt(3)),
              'cosine': (math.pi / 2, math.pi ** 2 / 2)}

    def __init__(self, data, dt):
        fields(data, 'law points', label='drive')
        self.law = data['law']
        require(isinstance(self.law, str) and self.law in self.bounds, '未知驱动时间律')
        points = data['points']
        require(isinstance(points, list) and 2 <= len(points) <= 4097, '驱动需 2~4097 个关键点')
        self.points = [vector(p, 2, 'drive.points') for p in points]
        self.steps = round(self.points[-1][0] / dt)
        require(self.points[0][0] == 0 and 1 <= self.steps <= 4096, '驱动须从零时刻开始，最多 4096 周期')
        self.parts = []
        for (t0, v0), (t1, v1) in zip(self.points, self.points[1:]):
            i, j = round(t0 / dt), round(t1 / dt)
            require(i < j <= self.steps and abs(j * dt - t1) < 1e-10, '驱动时间必须递增并对齐 dt')
            self.parts.extend([(i, j, v0, v1)] * (j - i))

    def sample(self, tick, factor):
        if tick == self.steps * factor:
            return self.points[-1][1]
        i, j, a, b = self.parts[tick // factor]
        u = (tick - factor * i) / (factor * (j - i))
        if self.law == 'smooth':
            u = u * u * (3 - 2 * u)
        elif self.law == 'quintic':
            u = u ** 3 * (10 + u * (6 * u - 15))
        elif self.law == 'cosine':
            u = (1 - math.cos(math.pi * u)) / 2
        return a + (b - a) * u


class Model:
    def __init__(self, spec):
        fields(spec, 'version name bodies connections tools drives dt',
               'base transmissions seed branches tolerance refinements')
        require(type(spec['version']) is int and spec['version'] == 1, '拓扑规格需要 version=1')
        self.name = name(spec['name'])
        self.dt = real(spec['dt'], 'dt', 0.001, 0.25)
        self.tol = real(spec.get('tolerance', 1e-4), 'tolerance', 1e-8, 0.01)
        self.refinements = spec.get('refinements', 5)
        require(type(self.refinements) is int and 0 <= self.refinements <= 8, 'refinements 应为 0~8')
        self.base = matrix(vector(spec.get('base', [0] * 6), 6, 'base'))
        bodies = spec['bodies']
        require(isinstance(bodies, dict) and 1 <= len(bodies) <= 44, '需要 1~44 个刚体')
        self.bodies = {'base': []}
        for key, shapes in bodies.items():
            require(name(key).lower() not in {k.lower() for k in self.bodies}, f'刚体重名 {key}')
            require(isinstance(shapes, list) and 1 <= len(shapes) <= 16, f'{key} 需要 1~16 个实体')
            self.bodies[key] = [validate_shape(s) for s in shapes]
        tools = spec['tools']
        require(isinstance(tools, dict) and 1 <= len(tools) <= 12, '需要 1~12 个工具')
        self.tools = {}
        for key, item in tools.items():
            fields(item, 'link pose', label=key)
            self.tools[name(key)] = self.port(dict(body=item['link'], pose=item['pose']))
        edges = spec['connections']
        require(isinstance(edges, list) and 1 <= len(edges) <= 56, '需要 1~56 个连接')
        edges = [Edge(e, self.port) for e in edges]
        ids = ['base', *self.tools, *(e.id for e in edges)]
        require(len({k.lower() for k in ids}) == len(ids), '连接、工具或 base 重名')
        self.axes = {e.id: e for e in edges if e.active}
        require(1 <= len(self.axes) <= 12, '需要 1~12 个活动轴，含切开的关节')
        self.names = list(self.axes)
        for i, edge in enumerate(self.axes.values()):
            edge.index = i
        self._coordinates(spec)
        priority = set(self.drives) | {r[k] for r in self.ratios for k in ('input', 'output')}
        self.tree, self.cuts, cycles = spanning(edges, self.bodies, priority)
        require(any(e.active for e, *_ in self.tree), '生成树缺少活动轴')
        self.branches = []
        branches = spec.get('branches', [])
        require(isinstance(branches, list) and len(branches) <= 12, '至多 12 个分支条件')
        for row in branches:
            fields(row, 'a b c normal side', label='branch')
            require(type(row['side']) is int and row['side'] in (-1, 1), 'side 应为 1 或 -1')
            self.branches.append((self.port(row['a']), self.port(row['b']), self.port(row['c']),
                                  row['side'] * unit(row['normal'], 'normal')))
        self.mapping = {'base': ('base', np.eye(4))}
        for edge, _, _, b in self.tree:
            self.mapping[b.body] = edge.id, inverse(b.local)
        self.graph = dict(
            tree=[dict(edge=e.id, parent=a.body, child=b.body, sign=s) for e, s, a, b in self.tree],
            cycles=cycles, cycle_rank=len(cycles), axes=self.names, inputs=list(self.drives),
            passive=self.roots[self.nd:], transmissions=self.ratios,
            bodies={k: dict(link=link, pose=pose(m)) for k, (link, m) in self.mapping.items()},
        )

    def port(self, data):
        fields(data, 'body', 'pose', 'port')
        require(name(data['body']) in self.bodies, f'未知刚体 {data["body"]}')
        return Port(data['body'], matrix(vector(data.get('pose', [0] * 6), 6, 'port.pose')))

    def _coordinates(self, spec):
        rows = spec.get('transmissions', [])
        require(isinstance(rows, list) and len(rows) <= 12, '传动需为至多 12 项的列表')
        self.ratios = [transmission(row, self.axes) for row in rows]
        parent = {r['output']: r for r in self.ratios}
        require(len(parent) == len(rows), '同一输出存在多组传动')
        drives = spec['drives']
        require(isinstance(drives, dict) and drives and drives.keys() <= self.axes.keys() - parent.keys(),
                '需要独立驱动，传动输出或未知关节不能作为驱动')
        self.drives = {k: Law(v, self.dt) for k, v in drives.items()}
        self.steps = next(iter(self.drives.values())).steps
        require(all(law.steps == self.steps for law in self.drives.values()), '各驱动总时长不一致')
        self.nd = len(drives)
        passive = [k for k in self.axes if k not in parent and k not in drives]
        self.roots = list(drives) + passive
        seed = spec.get('seed', {})
        require(isinstance(seed, dict) and seed.keys() <= set(passive), 'seed 只可设置独立被动轴')
        self.coef = np.zeros((len(self.axes), len(self.roots)))
        self.bias = np.zeros(len(self.axes))
        bounds = [self.axes[k].limits for k in self.roots]
        self.low, self.high = np.array(bounds).T
        for key, edge in self.axes.items():
            seen, r, b = set(), 1.0, 0.0
            while key in parent:
                require(key not in seen, '传动关系成环')
                seen.add(key)
                relation = parent[key]
                key = relation['input']
                b += r * relation['offset']
                r *= relation['ratio']
            require(1e-12 <= abs(r) <= 1e12 and math.isfinite(b), '合成传动比超出数值范围')
            i = self.roots.index(key)
            self.coef[edge.index, i], self.bias[edge.index] = r, b
            lo, hi = sorted((v - b) / r for v in edge.limits)
            self.low[i] = max(self.low[i], lo)
            self.high[i] = min(self.high[i], hi)
            require(self.low[i] <= self.high[i], f'{key} 与 {edge.id} 传动限位冲突')
        self.seed = np.array([real(seed[k], k, self.low[i], self.high[i]) if k in seed else
                              min(self.high[i], max(0, self.low[i]))
                              for i, k in enumerate(self.roots)], dtype=float)

    def expand(self, z):
        return self.coef @ z + self.bias

    def rank(self, jac, spans, t, *, on_curve=True):
        n = len(self.roots) - self.nd
        if not self.cuts and not n:
            return None
        free = jac[:, self.nd:]
        singular = np.linalg.svd(free, compute_uv=False)
        if not n or len(singular) < n or singular[-1] <= RANK_FLOOR:
            raise Infeasible('singular', '闭环被动轴欠约束或雅可比退化，请检查初值和死点', t)
        if on_curve:
            if np.linalg.matrix_rank(jac, tol=1e-7) > n:
                raise Infeasible('conflict', '独立驱动与闭合约束冲突', t)
            if t == 0:
                for edge, span in zip(self.cuts, spans):
                    remaining = np.delete(free, span, axis=0)
                    if len(remaining) and np.linalg.matrix_rank(remaining, tol=1e-7) == n:
                        raise Infeasible('redundant', f'{edge.id} 没有提供独立约束', t)
        return float(singular[-1])

    def assembly(self, home):
        # The v3 link frame is the moving joint port. Fold the other port into all attachments.
        links = []
        for edge, sign, a, b in self.tree:
            parent, offset = self.mapping[a.body]
            local = self.mapping[b.body][1]
            shapes = [dict(s, pose=pose(local @ matrix(s['pose']))) for s in self.bodies[b.body]]
            row = dict(id=edge.id, parent=parent, joint=edge.kind, origin=pose(offset @ a.local), shapes=shapes)
            if edge.active:
                row.update(axis=(sign * edge.axis).tolist(), limits=edge.limits, speed=edge.speed,
                           home=float(home[edge.index]))
            links.append(row)
        tools = {}
        for key, port in self.tools.items():
            parent, local = self.mapping[port.body]
            tools[key] = dict(link=parent, pose=pose(local @ port.local))
        return Assembly(dict(base=pose(self.base), links=links, tools=tools))

    def system(self, z, t):
        """Differentiate products along each branch, including motion on cut edges."""
        q = self.expand(z)
        n = len(z)
        world = {'base': (self.base, np.zeros((n, 4, 4)))}

        def end(port, edge=None, sign=1):
            m, dm = world[port.body]
            m, dm = m @ port.local, dm @ port.local
            if edge and edge.active:
                j = edge.index
                motion, derivative = edge.motion(sign * q[j])
                dm = dm @ motion + (sign * self.coef[j, :, None, None]) * (m @ derivative)
                m = m @ motion
            return m, dm

        for edge, sign, a, b in self.tree:
            m, dm = end(a, edge, sign)
            offset = self.mapping[b.body][1]
            world[b.body] = m @ offset, dm @ offset
        values, rows, spans = [], [], []
        for edge in self.cuts:
            left, dl = end(edge.a, edge)
            right, dr = end(edge.b)
            delta, derivative = left - right, dl - dr
            p, dp = delta[:3, 3], derivative[:, :3, 3]
            first = len(values)
            if edge.kind == 'distance':
                length = math.hypot(*p)
                if length < 1e-12:
                    raise Infeasible('singular', f'{edge.id} 距离约束两点重合，请更换初值', t)
                values.append(length - edge.length)
                rows.append(dp @ (p / length))
            else:
                values.extend(p)
                rows.extend(dp.T)
                if edge.treeable:
                    values.extend(delta[:3, :3].ravel() / math.sqrt(2))
                    rows.extend(derivative[:, :3, :3].reshape(n, 9).T / math.sqrt(2))
            spans.append(slice(first, len(values)))
        return np.array(values), np.array(rows).reshape(-1, n), spans
