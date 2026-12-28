"""以米和弧度描述的装配树、世界变换与带关节限位的工具逆解。"""

import math
import re

import numpy as np

_ID = re.compile(r'[A-Za-z][A-Za-z0-9_]{0,30}')
_TOL = 1e-9


class InterpolationError(ValueError):
    """The trajectory interval could not be resolved from its endpoints."""


def _fields(obj, path, required, optional=''):
    if not isinstance(obj, dict):
        raise ValueError(f'{path} 必须为对象')
    keys = required.split()
    for key in keys:
        if key not in obj:
            raise ValueError(f'{path} 缺少字段 {key}')
    allowed = set(keys + optional.split())
    for key in obj:
        if key not in allowed:
            raise ValueError(f'{path} 存在多余字段 {key}')


def _number(value, path):
    if isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool):
        try:
            value = float(value)
        except (OverflowError, TypeError):
            pass
        else:
            if math.isfinite(value):
                return value
    raise ValueError(f'{path} 必须为有限数')


def _vector(value, size, path):
    if not isinstance(value, list) or len(value) != size:
        raise ValueError(f'{path} 必须为 {size} 个数的数组')
    return [_number(x, path) for x in value]


def _values(value):
    # Python 运算接口也接受元组和实数数组。装配文件只接受 JSON 数组。
    if isinstance(value, np.ndarray) and value.dtype.kind in 'iuf':
        return value.tolist()
    return list(value) if isinstance(value, tuple) else value


def matrix(pose):
    """[x, y, z, rx, ry, rz] 到齐次变换，旋转顺序为 Rz @ Ry @ Rx。"""
    x, y, z, rx, ry, rz = _vector(_values(pose), 6, 'pose')
    sx, sy, sz = math.sin(rx), math.sin(ry), math.sin(rz)
    cx, cy, cz = math.cos(rx), math.cos(ry), math.cos(rz)
    return np.array(
        [
            [cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx, x],
            [sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx, y],
            [-sy, cy * sx, cy * cx, z],
            [0.0, 0.0, 0.0, 1.0],
        ]
    )


def pose(matrix):
    """从右手刚体变换取出位姿。俯仰为 ±π/2 时选用 rx=0 的等价表示。"""
    rows = _values(matrix)
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError('matrix 必须为 4×4 的齐次矩阵')
    m = np.array([_vector(_values(row), 4, 'matrix') for row in rows])
    r = m[:3, :3]
    if (
        np.max(abs(m[3] - [0, 0, 0, 1])) > _TOL
        or np.max(abs(r)) > 1 + _TOL
        or np.max(abs(r.T @ r - np.eye(3))) > _TOL
        or np.linalg.det(r) < 0
    ):
        raise ValueError('matrix 必须为右手刚体变换')
    cy = math.hypot(r[0, 0], r[1, 0])
    ry = math.atan2(-r[2, 0], cy)
    if cy < 1e-12:
        rx, rz = 0.0, math.atan2(-r[0, 1], r[1, 1])
    else:
        rz = math.atan2(r[1, 0], r[0, 0])
        # 消去偏航后用第二行恢复滚转角，避免在俯仰奇点附近除以 cos(ry)。
        s, c = math.sin(rz), math.cos(rz)
        rx = math.atan2(s * r[0, 2] - c * r[1, 2], c * r[1, 1] - s * r[0, 1])
    return [*m[:3, 3].tolist(), rx, ry, rz]


def validate_shape(obj):
    """检查中心位姿及实体全尺寸，返回与输入独立的 JSON 对象。"""
    _fields(obj, 'shape', 'kind pose size')
    kind = obj['kind']
    if not isinstance(kind, str) or kind not in ('box', 'cylinder'):
        raise ValueError('shape.kind 仅支持 box、cylinder')
    size = _vector(obj['size'], 3 if kind == 'box' else 2, 'shape.size')
    if min(size) <= 0:
        raise ValueError('shape.size 各维必须为正数')
    return dict(kind=kind, pose=_vector(obj['pose'], 6, 'shape.pose'), size=size)


def _identifier(value, path):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError(f'{path} 不是有效 ID')
    return value


def _link(obj, path):
    common = 'id parent joint origin shapes'
    kind = obj.get('joint') if isinstance(obj, dict) else None
    if not isinstance(kind, str) or kind not in ('fixed', 'prismatic', 'revolute'):
        raise ValueError(f'{path}.joint 缺少或未知连接类型')
    fixed = kind == 'fixed'
    _fields(obj, path, common if fixed else common + ' axis limits speed', '' if fixed else 'home')
    name = _identifier(obj['id'], f'{path}.id')
    parent = _identifier(obj['parent'], f'{name}.parent')
    shapes = obj['shapes']
    if not isinstance(shapes, list) or not 1 <= len(shapes) <= 16:
        raise ValueError(f'{name}.shapes 应有 1 至 16 个实体')
    try:
        shapes = [validate_shape(s) for s in shapes]
    except ValueError as exc:
        raise ValueError(f'{name}.shapes {exc}') from exc
    link = dict(
        id=name,
        parent=parent,
        joint=kind,
        origin=_vector(obj['origin'], 6, f'{name}.origin'),
        shapes=shapes,
    )
    if not fixed:
        axis = _vector(obj['axis'], 3, f'{name}.axis')
        length = math.hypot(*axis)
        if abs(length - 1) > 1e-6:
            raise ValueError(f'{name}.axis 必须为单位向量')
        if abs(length - 1) > 1e-15:
            axis = [x / length for x in axis]
        low, high = _vector(obj['limits'], 2, f'{name}.limits')
        speed = _number(obj['speed'], f'{name}.speed')
        home = _number(obj.get('home', 0), f'{name}.home')
        if low >= high or not low <= home <= high:
            raise ValueError(f'{name}.limits 必须递增且包含 home')
        if speed <= 0:
            raise ValueError(f'{name}.speed 必须为正数')
        link.update(axis=axis, limits=[low, high], speed=speed, home=home)
    return link


def _normalize(spec):
    _fields(spec, 'assembly', 'links tools', 'base')
    base = _vector(spec.get('base', [0] * 6), 6, 'assembly.base')
    if not isinstance(spec['links'], list) or not 1 <= len(spec['links']) <= 44:
        raise ValueError('assembly.links 应有 1 至 44 个连杆')
    if not isinstance(spec['tools'], dict) or not 1 <= len(spec['tools']) <= 12:
        raise ValueError('assembly.tools 应有 1 至 12 个工具')
    seen = {'base'}
    pending = {}
    for i, obj in enumerate(spec['links']):
        link = _link(obj, f'links[{i}]')
        name = link['id']
        if name.lower() in seen:
            raise ValueError(f'连杆 ID 重名或保留 {name}')
        seen.add(name.lower())
        pending[name] = link
    fixed = sum(row['joint'] == 'fixed' for row in pending.values())
    if fixed > 32 or not 1 <= len(pending) - fixed <= 12:
        raise ValueError('装配需要 1 至 12 个活动关节，最多 32 个固定连接')
    for name, row in pending.items():
        if row['parent'] != 'base' and row['parent'] not in pending:
            raise ValueError(f'{name}.parent 未定义 {row["parent"]}')
    links = []
    placed = {'base'}
    while pending:
        name = next((k for k, v in pending.items() if v['parent'] in placed), None)
        if name is None:
            raise ValueError(f'连杆父子关系成环 {list(pending)}')
        placed.add(name)
        links.append(pending.pop(name))
    tools = {}
    for name, obj in spec['tools'].items():
        _identifier(name, '工具')
        if name.lower() in seen:
            raise ValueError(f'工具 ID 重名或保留 {name}')
        seen.add(name.lower())
        _fields(obj, name, 'link pose')
        parent = _identifier(obj['link'], f'{name}.link')
        if parent not in placed:
            raise ValueError(f'{name}.link 未定义 {parent}')
        tools[name] = dict(link=parent, pose=_vector(obj['pose'], 6, f'{name}.pose'))
    return dict(base=base, links=links, tools=tools)


def _skew(v):
    x, y, z = v
    return np.array([[0.0, -z, y], [z, 0.0, -x], [-y, x, 0.0]])


class _Link:
    def __init__(self, row, index):
        self.name, self.parent = row['id'], row['parent']
        self.origin = matrix(row['origin'])
        self.index = index
        self.turn = row['joint'] == 'revolute'
        if index is not None:
            self.axis = np.array(row['axis'])
        if self.turn:
            self.skew = _skew(self.axis)
            self.square = self.skew @ self.skew

    def world(self, parent, q):
        transform = parent @ self.origin
        if self.index is not None:
            value = q[self.index]
            rotation = transform[:3, :3]
            if self.turn:
                local = np.eye(3) + math.sin(value) * self.skew + (1 - math.cos(value)) * self.square
                transform[:3, :3] = rotation @ local
            else:
                transform[:3, 3] += value * (rotation @ self.axis)
        return transform


class Assembly:
    """规范化装配。关节向量的下标始终对应 names，包括分叉机构。"""

    def __init__(self, spec):
        self.spec = _normalize(spec)
        active = [row for row in self.spec['links'] if row['joint'] != 'fixed']
        self.names = [row['id'] for row in active]
        self.home = [row['home'] for row in active]
        self.speeds = [row['speed'] for row in active]
        self.limits = [row['limits'][:] for row in active]
        self._base = matrix(self.spec['base'])
        indices = {name: i for i, name in enumerate(self.names)}
        self._links = [_Link(row, indices.get(row['id'])) for row in self.spec['links']]
        paths = {'base': ()}
        for link in self._links:
            paths[link.name] = (*paths[link.parent], link)
        self._paths = {k: paths[t['link']] for k, t in self.spec['tools'].items()}
        self._tools = {k: (t['link'], matrix(t['pose'])) for k, t in self.spec['tools'].items()}

    def indices(self, tool) -> list[int]:
        """工具从根到末端依赖的活动关节在 names 中的全局下标。"""
        if not isinstance(tool, str) or tool not in self._paths:
            raise ValueError(f'未知工具 {tool}')
        return [link.index for link in self._paths[tool] if link.index is not None]

    def _check_q(self, q, path):
        values = _vector(_values(q), len(self.names), path)
        for name, x, (lo, hi) in zip(self.names, values, self.limits):
            if not lo <= x <= hi:
                raise ValueError(f'{path} 关节 {name} 超出限位 [{lo}, {hi}]')
        return values

    def _forward(self, q, path):
        frames = {'base': self._base.copy()}
        for link in path:
            frames[link.name] = link.world(frames[link.parent], q)
        return frames

    def fk(self, q):
        """返回所有连杆（含 base）和工具的世界变换。"""
        q = self._check_q(q, 'q')
        try:
            with np.errstate(over='raise', invalid='raise'):
                links = self._forward(q, self._links)
                tools = {k: links[parent] @ offset for k, (parent, offset) in self._tools.items()}
                # 部分 BLAS 矩阵乘法在溢出时只返回 inf，不触发 errstate。
                if not np.isfinite([*links.values(), *tools.values()]).all():
                    raise ValueError('装配的世界变换超出数值范围')
                return links, tools
        except FloatingPointError as exc:
            raise ValueError('装配的世界变换超出数值范围') from exc

    def segment(self, tool, start, finish, dt, *, measured=False):
        """Yield time fraction, world TCP transform and instantaneous linear speed along one tick."""
        path = self._paths[tool]
        parent, offset = self._tools[tool]
        # A measured failure prefix may end outside the travel limits. Keep its real endpoint.
        def endpoint(q, label):
            if measured:
                return np.asarray(_vector(_values(q), len(self.names), label))
            return np.asarray(self._check_q(q, label))

        q0 = endpoint(start, 'start')
        q1 = endpoint(finish, 'finish')
        delta = q1 - q0
        active = [link for link in path if link.index is not None and delta[link.index] != 0]
        # Translations alone are affine. Otherwise include the midpoint and limit both
        # the per-joint step and the total angle, even when a wrist turns multiple times.
        turn = sum(abs(delta[link.index]) for link in active if link.turn)
        n = 1
        if turn:
            slide = max((abs(delta[link.index]) for link in active if not link.turn), default=0)
            ratio = max(turn / 0.02, slide / 0.005, dt / 0.01)
            if not math.isfinite(ratio) or ratio > 200_000:
                raise InterpolationError('单周期工具轨迹超出子步预算')
            n = 2 * max(1, math.ceil(ratio / 2 - 1e-12))
        for step in range(n + 1):
            fraction = step / n
            q = q1 if step == n else q0 + fraction * delta
            links = self._forward(q, path)
            tcp = links[parent] @ offset
            velocity = np.zeros(3)
            for link in active:
                frame = links[link.name]
                axis = frame[:3, :3] @ link.axis
                if link.turn:
                    axis = _skew(axis) @ (tcp[:3, 3] - frame[:3, 3])
                velocity += axis * (delta[link.index] / dt)
            speed = float(np.linalg.norm(velocity))
            if not math.isfinite(speed) or not np.isfinite(tcp).all():
                raise InterpolationError(f'{tool} 工具插值超出数值范围')
            yield fraction, tcp, speed

    def ik(self, tool, target, seed=None):
        """以全局 seed（默认 home）求解世界 xyz 或 xyz + RzRyRx 位姿。"""
        ids = self.indices(tool)
        target = _values(target)
        if not isinstance(target, list) or len(target) not in (3, 6):
            raise ValueError('target 应为三维位置或六维位姿')
        goal = _vector(target, len(target), 'target')
        q = self._check_q(self.home if seed is None else seed, 'seed')
        try:
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                return _Solver(self, tool, ids, q, goal).solve()
        except (FloatingPointError, np.linalg.LinAlgError, OverflowError) as exc:
            raise ValueError(f'{tool} 逆解数值异常') from exc


def _rotation_vector(r):
    """SO(3) 对数。半周处反对称部分消失，从对称部分找转轴。"""
    v = np.array([r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1]]) * 0.5
    s, c = math.hypot(*v), (r.trace() - 1) * 0.5
    angle = math.atan2(s, c)
    if c < -0.999999:
        axis = (r + r.T - 2 * c * np.eye(3))[:, r.diagonal().argmax()]
        axis /= math.hypot(*axis)
        return (-angle if v @ axis < 0 else angle) * axis
    return v * (angle / s) if s else v


def _bounded_step(jac, error, low, high, damping):
    """求限位内的最小二乘增量。先固定沿途最早触限的轴，再重算自由轴。"""
    n = len(low)
    if not np.isfinite(jac).all():
        raise ValueError('逆解雅可比矩阵超出数值范围')
    if damping:
        jac = np.vstack((jac, damping * np.eye(n)))
        error = np.concatenate((error, np.zeros(n)))
    step = np.zeros(n)
    free = np.ones(n, dtype=bool)
    for _ in range(4 * n + 2):
        trial = step.copy()
        if free.all():
            trial = np.linalg.lstsq(jac, error, rcond=1e-12)[0]
        elif free.any():
            rhs = error - jac[:, ~free] @ step[~free]
            trial[free] = np.linalg.lstsq(jac[:, free], rhs, rcond=1e-12)[0]
        if not np.isfinite(trial).all():
            raise ValueError('关节增量超出数值范围')
        outside = np.flatnonzero((trial < low) | (trial > high))
        if len(outside):
            delta = trial - step
            bounds = np.where(trial < low, low, high)
            ratios = (bounds[outside] - step[outside]) / delta[outside]
            first = ratios.argmin()
            i = outside[first]
            step = np.clip(step + ratios[first] * delta, low, high)
            step[i] = bounds[i]
            free[i] = False
            continue
        step = trial
        if free.all():
            break
        # 其余关节移动后，原先触限的轴可能又能向行程内部移动。
        gradient = jac.T @ (error - jac @ step)
        inward = np.where(free, 0.0, np.where(step == low, gradient, -gradient))
        if inward.max() <= 1e-13:
            break
        free[inward.argmax()] = True
    return step


def _near(angle, seed, low, high):
    """选取靠近种子的等价整圈，未落入行程时返回最近的限位。"""
    q = seed + math.remainder(angle - seed, math.tau)
    if q < low - 1e-12 and q + math.tau <= high + 1e-12:
        q += math.tau
    elif q > high + 1e-12 and q - math.tau >= low - 1e-12:
        q -= math.tau
    return min(high, max(low, q))


class _Solver:
    def __init__(self, assembly, tool, ids, seed, goal):
        self.assembly, self.tool, self.ids = assembly, tool, ids
        self.path = assembly._paths[tool]
        self.parent, self.offset = assembly._tools[tool]
        self.active = [link for link in self.path if link.index is not None]
        self.turns = [i for i, link in enumerate(self.active) if link.turn]
        self.slides = [i for i, link in enumerate(self.active) if not link.turn]
        self.q = np.array(seed)
        self.start = self.q[ids]
        self.low, self.high = np.array(assembly.limits)[ids].T
        self.xyz = np.array(goal[:3])
        self.rotation = matrix(goal)[:3, :3] if len(goal) == 6 else None

    def _state(self, x):
        self.q[self.ids] = x
        frames = self.assembly._forward(self.q, self.path)
        tcp = frames[self.parent] @ self.offset
        if not np.isfinite(tcp).all():
            raise ValueError(f'{self.tool} 世界变换超出数值范围')
        error = self.xyz - tcp[:3, 3]
        if self.rotation is not None:
            angular = _rotation_vector(self.rotation @ tcp[:3, :3].T)
            error = np.concatenate((error, angular))
        return frames, tcp, error

    def _jacobian(self, frames, tcp, error):
        jac = np.zeros((len(error), len(self.active)))
        for i, link in enumerate(self.active):
            m = frames[link.name]
            axis = m[:3, :3] @ link.axis
            if link.turn:
                jac[:3, i] = _skew(axis) @ (tcp[:3, 3] - m[:3, 3])
                if self.rotation is not None:
                    jac[3:, i] = axis
            else:
                jac[:3, i] = axis
        return jac

    def _angle(self, frames, tcp, error):
        """单转轴的几何初值。零半径时用下游移动轴确定伸展方向。"""
        (i,) = self.turns
        link = self.active[i]
        m = frames[link.name]
        axis = m[:3, :3] @ link.axis
        if self.rotation is not None:
            angle = axis @ error[3:]
        else:
            direction = tcp[:3, 3] - m[:3, 3]
            direction -= (direction @ axis) * axis
            if math.hypot(*direction) < 1e-12:
                for j in range(i + 1, len(self.active)):
                    slide = self.active[j]
                    v = frames[slide.name][:3, :3] @ slide.axis
                    v -= (v @ axis) * axis
                    if math.hypot(*v) > 1e-12:
                        direction = v if self.high[j] > self.start[j] else -v
                        break
            target = self.xyz - m[:3, 3]
            target -= (target @ axis) * axis
            if min(math.hypot(*target), math.hypot(*direction)) < 1e-12:
                return 0.0
            angle = math.atan2(target @ (_skew(axis) @ direction), target @ direction)
        return angle

    def _translate(self, x, state):
        """固定转角时，工具位置是移动关节的仿射函数，一次有界最小二乘即可。"""
        if not self.slides or math.hypot(*state[2]) <= _TOL:
            return x
        idx = self.slides
        jac = self._jacobian(*state)[:3, idx]
        result = x.copy()
        result[idx] += _bounded_step(jac, state[2][:3], (self.low - x)[idx], (self.high - x)[idx], 0.0)
        return np.clip(result, self.low, self.high)

    def _candidates(self, initial):
        if not self.turns:
            yield self._translate(self.start, initial)
            return
        if len(self.turns) == 1:
            (i,) = self.turns
            angle = self._angle(*initial)
            choices = [angle]
            if self.slides and self.rotation is None:
                # 双向滑轨穿过轴心时，反向伸展可以避免回转半周。
                choices.append(angle + math.pi)
            angles = {
                _near(self.start[i] + v, self.start[i], self.low[i], self.high[i]) for v in choices
            }
            estimates = []
            for value in sorted(angles, key=lambda v: (abs(v - self.start[i]), v)):
                x = self.start.copy()
                x[i] = value
                state = initial if value == self.start[i] else self._state(x)
                estimate = self._translate(x, state)
                yield estimate
                estimates.append(estimate)
            if self.rotation is not None or not self.slides:
                return
            for x in estimates:
                yield self._iterate(x, self._state(x))
        yield self._iterate(self.start, initial)
        # 在一圈内确定性地分散重启位置，先保留滑轨值以扰动伸直的连杆。
        low, high = self.low.copy(), self.high.copy()
        for i in self.turns:
            low[i] = max(low[i], min(self.start[i] - math.pi, high[i] - math.tau))
            high[i] = min(high[i], low[i] + math.tau)
        direction = np.sqrt([2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37][: len(low)])
        for k in range(1, 13 if len(self.turns) == 1 else 17):
            weight = (k * direction) % 1
            if k <= 2:
                x = self.start.copy()
                x[self.turns] = np.clip(self.start + (weight - 0.5), low, high)[self.turns]
            else:
                x = (1 - weight) * low + weight * high
            yield self._iterate(x, self._state(x))

    def _iterate(self, x, state):
        damping = 1e-4
        for _ in range(64):
            frames, tcp, error = state
            norm = math.hypot(*error)
            if norm <= _TOL:
                return x
            jac = self._jacobian(frames, tcp, error)
            low, high = self.low - x, self.high - x
            low[self.turns] = np.maximum(low[self.turns], -1.2)
            high[self.turns] = np.minimum(high[self.turns], 1.2)
            for _ in range(8):
                step = _bounded_step(jac, error, low, high, damping)
                if np.max(abs(step)) < 1e-14:
                    return None
                trial = np.clip(x + step, self.low, self.high)
                candidate = self._state(trial)
                if math.hypot(*candidate[2]) < norm:
                    x, state = trial, candidate
                    damping = max(1e-8, damping * 0.25)
                    break
                damping *= 10
            else:
                return None
        return x if math.hypot(*state[2]) <= _TOL else None

    def solve(self):
        initial = self._state(self.start)
        if math.hypot(*initial[2]) <= _TOL:
            return self.q.tolist()
        if self.active:
            for solution in self._candidates(initial):
                if solution is None:
                    continue
                result = solution.copy()
                for i in self.turns:
                    result[i] = _near(result[i], self.start[i], self.low[i], self.high[i])
                if math.hypot(*self._state(result)[2]) <= _TOL:
                    return self.q.tolist()
        raise ValueError(f'{self.tool} 在关节限位内不可达或逆解未收敛')
