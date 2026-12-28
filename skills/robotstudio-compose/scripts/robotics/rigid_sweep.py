"""在 Plant 相邻两次实际积分的构型之间复核刚体接触。"""

import math
from copy import deepcopy

import numpy as np

from . import continuous

_MAX_DEPTH = 24
_MAX_NODES = 8192


def _tree(m, box):
    paths = np.zeros((m.nbody, m.njnt))
    reach = np.zeros(m.nbody)
    for k, body in enumerate(m.jnt_bodyid):
        paths[body, k] = 1
        reach[body] += 2 * np.linalg.norm(m.jnt_pos[k])
    for body in range(1, m.nbody):
        parent = m.body_parentid[body]
        paths[body] += paths[parent]
        if parent:
            reach[body] += reach[parent] + np.linalg.norm(m.body_pos[body])
    radius = np.linalg.norm(m.geom_pos, axis=1) + np.linalg.norm(box, axis=1)
    return paths[m.geom_bodyid], reach[m.geom_bodyid] + radius


def _pose(frame, i, j):
    pos, rot = frame[:2]
    return pos[j] - pos[i], rot[i], rot[j]


def _separated(sizes, left, right, axis, bound):
    direction = axis[None, :]
    start = continuous._project(sizes, left, direction)
    end = continuous._project(sizes, right, direction)
    return continuous._window(start, end, bound) is None


class Sweep:
    """构造时检查初态，之后每次 step 对应一次 advance。首个失败锁存。"""

    def __init__(self, plant, physics_spec):
        import mujoco as mj

        m = plant.model
        self.mj, self.m, self.data = mj, m, plant.data
        self.dt = plant.dt
        self.origin = self.start = float(self.data.time) if math.isfinite(self.data.time) else 0.0
        allowed = set(map(frozenset, physics_spec.get('allow', [])))
        self.limit = float(physics_spec.get('max_penetration', 0.001))
        self.names = [m.geom(i).name for i in range(m.ngeom)]
        obstacles = np.array([name.startswith('obstacle/') for name in self.names])
        self.owners = [name if obs else name.split('/')[1] for name, obs in zip(self.names, obstacles)]
        # 障碍和固定机架的 weldid 都是 0，但二者之间必须检查。
        weld = m.body_weldid[m.geom_bodyid]
        weld[obstacles] = -1
        i, j = np.triu_indices(m.ngeom, 1)
        keep = weld[i] != weld[j]
        self.i, self.j = i[keep], j[keep]
        # 仅许可对沿用 Plant 的穿深舍入。对禁触对留反向余量，连相切都需复核。
        self.bounds = np.full(len(self.i), -1e-12)
        if allowed:
            permitted = np.fromiter((frozenset((self.owners[a], self.owners[b])) in allowed
                                     for a, b in zip(self.i, self.j)), dtype=bool, count=len(self.i))
            self.bounds[permitted] = self.limit + 1e-12

        cylinder = m.geom_type == mj.mjtGeom.mjGEOM_CYLINDER
        if not (cylinder | (m.geom_type == mj.mjtGeom.mjGEOM_BOX)).all():
            raise ValueError('刚体扫掠仅支持箱体和圆柱')
        self.size = m.geom_size.copy()
        self.size[cylinder, 2] = 0
        self.box = self.size.copy()
        self.box[cylinder] = self.size[cylinder][:, [0, 0, 1]]
        self.paths, self.reach = _tree(m, self.box)
        self.slide = m.jnt_type == mj.mjtJoint.mjJNT_SLIDE
        self.hinge = m.jnt_type == mj.mjtJoint.mjJNT_HINGE
        self.free = m.jnt_type == mj.mjtJoint.mjJNT_FREE
        if not (self.slide | self.hinge | self.free).all():
            raise ValueError('刚体扫掠仅支持移动、转动和自由关节')
        self.rot = m.jnt_dofadr[self.free, None] + [3, 4, 5]
        self.quat = m.jnt_qposadr[self.free, None] + [3, 4, 5, 6]
        self.scratch = mj.MjData(m)
        self.q = self.data.qpos.copy()
        self.delta = np.empty(m.nv)
        self.steps = self.nodes = self.samples = self.narrow = 0
        self.failure = self._check(initial=True)

    def _motion(self):
        m, d = self.m, self.data
        self.mj.mj_differentiatePos(m, self.delta, 1.0, self.q, d.qpos)
        angles = np.abs(self.delta[m.jnt_dofadr]) * self.hinge
        if self.rot.size:
            # 四元数差只保留短弧。Euler 用步末角速度积分，过半圈时据此恢复圈数并回验端点。
            rotation = d.qvel[self.rot] * self.dt
            fast = np.linalg.norm(rotation, axis=1) >= math.pi - 1e-12
            if fast.any():
                self.delta[self.rot[fast]] = rotation[fast]
                end = self.q.copy()
                self.mj.mj_integratePos(m, end, self.delta, 1.0)
                a, b = end[self.quat[fast]], d.qpos[self.quat[fast]]
                if np.any(np.minimum(np.linalg.norm(a - b, axis=1), np.linalg.norm(a + b, axis=1)) > 1e-10):
                    raise ValueError('自由负载的大角度积分与端点不符')
            angles[self.free] = np.linalg.norm(self.delta[self.rot], axis=1)
        # 自由关节的世界平移为仿射项，只有随祖先转动的滑轴需要计入交叉项。
        pos = m.jnt_qposadr
        extension = np.maximum(abs(self.q[pos] - m.qpos0[pos]), abs(d.qpos[pos] - m.qpos0[pos]))
        radius = self.reach + self.paths @ (extension * self.slide)
        turn = self.paths @ angles
        slide = self.paths @ (np.abs(self.delta[m.jnt_dofadr]) * self.slide)
        pad = turn * (radius * turn + 2 * slide) / 8
        if not np.isfinite(pad).all() or not np.isfinite(self.delta).all():
            raise ValueError('刚体运动界非有限')
        self.turning = angles > 0
        return pad

    def _axis(self, i, j):
        # 仅一根转轴运动时，实体各点沿该轴的投影仍为仿射函数。
        turns = np.flatnonzero(self.turning & ((self.paths[i] + self.paths[j]) > 0))
        if len(turns) != 1:
            return None
        k = turns[0]
        if self.hinge[k]:
            return self.data.xaxis[k]
        adr = self.m.jnt_dofadr[k] + 3
        local = self.delta[adr : adr + 3]
        rotation = self.data.xmat[self.m.jnt_bodyid[k]].reshape(3, 3)
        return rotation @ (local / np.linalg.norm(local))

    def _sample(self, q, u=None):
        s = self.scratch
        s.qpos[:] = q
        if u is not None:
            self.samples += 1
            self.mj.mj_integratePos(self.m, s.qpos, self.delta, u)
        self.mj.mj_fwdPosition(self.m, s)
        if any(s.warning.number) or not np.isfinite(s.geom_xpos).all() or not np.isfinite(s.geom_xmat).all():
            raise ValueError('刚体扫掠姿态异常')
        return s

    def _frame(self):
        d = self._sample(self.data.qpos)
        pos, rot = d.geom_xpos.copy(), d.geom_xmat.reshape(-1, 3, 3).copy()
        half = np.einsum('ijk,ik->ij', np.abs(rot), self.box)
        return pos, rot, pos - half, pos + half

    def _scan(self, initial):
        pad = np.zeros(self.m.ngeom) if initial else self._motion()
        if not initial and not np.any(self.delta):
            return None
        current = self._frame()
        previous = current if initial else self.previous
        lower = np.minimum(previous[2], current[2]) - pad[:, None]
        upper = np.maximum(previous[3], current[3]) + pad[:, None]
        i, j = self.i, self.j
        near = np.ones(len(i), dtype=bool)
        for axis in range(3):
            near &= upper[i, axis] - lower[j, axis] > self.bounds
            near &= upper[j, axis] - lower[i, axis] > self.bounds
        self.budget = _MAX_NODES
        first = None
        for index in np.flatnonzero(near):
            a, b = int(i[index]), int(j[index])
            if not initial and not (self.paths[a].any() or self.paths[b].any()):
                continue
            self.narrow += 1
            owners = self.owners[a], self.owners[b]
            bound = float(self.bounds[index])
            allowed = bound >= 0
            limit = self.limit if allowed else 0.0
            pair = a, b, allowed, bound, float(pad[a] + pad[b])
            left, right = _pose(previous, a, b), _pose(current, a, b)
            hit = self._search(pair, left, right, 0.0, 0.0 if initial else 1.0, 0)
            if hit:
                hit.update(a=owners[0], b=owners[1], geoms=[self.names[a], self.names[b]],
                           allowed=allowed, limit=limit)
                hit['reason'] += f' {owners[0]} 与 {owners[1]}'
                if first is None or hit['t'] < first['t']:
                    first = hit
                if initial or self.budget <= 0:
                    break
        self.previous = current
        self.q[:] = self.data.qpos
        return first

    def _unresolved(self, lo, hi, reason):
        interval = [self.start + u * self.dt for u in (lo, hi)]
        return dict(code='ccd_unresolved', reason=reason, t=interval[0], interval=interval)

    def _search(self, pair, left, right, lo, hi, level):
        if self.budget <= 0:
            return self._unresolved(lo, hi, '刚体扫掠复核预算耗尽')
        self.nodes += 1
        self.budget -= 1
        i, j, allowed, bound, error = pair
        sizes = self.size[i], self.size[j]
        # 任意实体点偏离端点连线至多 K h² / 8。固定轴上的支撑函数也满足此上界。
        pad = error * (hi - lo) ** 2
        axes = continuous._directions(sizes, left)
        start = continuous._project(sizes, left, axes)
        end = continuous._project(sizes, right, axes)
        span = continuous._window(start, end, bound - pad)
        if span is None:
            return None
        if error and level == 0:
            axis = self._axis(i, j)
            if axis is not None and _separated(sizes, left, right, axis, bound):
                return None

        linear = not error and sizes[0][2] > 0 and sizes[1][2] > 0
        if linear:
            # 平移箱体的 SAT 时间窗可以窄到所有固定采样点都落在窗外。
            lo, hi = (lo + (hi - lo) * u for u in span)
        mid = (lo + hi) / 2
        sample = self._sample(self.q, mid) if hi else self.scratch
        center = continuous._pose(sample, i, j)
        depth = continuous._depth(sizes, center)
        if depth is None:
            segment = np.zeros(6)
            distance = self.mj.mj_geomDistance(self.m, sample, i, j, 1e6, segment)
            axis = segment[3:] - segment[:3]
            length = np.linalg.norm(axis)
            if not math.isfinite(distance) or not math.isfinite(length):
                raise ValueError('圆柱距离异常')
            if length > 1e-14 and _separated(sizes, left, right, axis / length, bound - pad):
                return None
            if distance < 0:
                depth = -float(distance)
        if linear and hi == 1 and not allowed and depth < 0:
            # 禁触的保守时间窗也可能只在最后一个端点相切。
            mid, depth = hi, continuous._depth(sizes, right)
        if depth is not None and (depth > bound if allowed else depth >= 0):
            return dict(code='penetration' if allowed else 'contact',
                        reason='扫掠穿入过深' if allowed else '扫掠检出禁止接触',
                        t=self.start + self.dt * mid, depth=depth,
                        method='initial' if not hi else 'continuous_sat' if linear else 'adaptive',
                        interval=[self.start + self.dt * u for u in (lo, hi)])
        if not hi or linear or level >= _MAX_DEPTH:
            return self._unresolved(lo, hi, '未能证明刚体区间满足接触限制')
        return (self._search(pair, left, center, lo, mid, level + 1)
                or self._search(pair, center, right, mid, hi, level + 1))

    def _check(self, initial):
        try:
            with np.errstate(over='raise', invalid='raise', divide='raise'):
                if not np.isfinite(self.data.qpos).all() or not np.isfinite(self.data.qvel).all():
                    raise ValueError('刚体构型或速度非有限')
                if self.quat.size:
                    lengths = np.linalg.norm(self.data.qpos[self.quat], axis=1)
                    if np.any(abs(lengths - 1) > 1e-8):
                        raise ValueError('自由负载四元数长度异常')
                if not math.isclose(self.data.time, self.origin + self.steps * self.dt, abs_tol=1e-10):
                    raise ValueError('刚体扫掠缺失物理步或重复调用')
                return self._scan(initial)
        except (self.mj.FatalError, ArithmeticError, ValueError) as exc:
            return self._unresolved(0.0, 0.0 if initial else 1.0, str(exc))

    def advance(self):
        if self.failure is None:
            self.start = self.origin + self.steps * self.dt
            self.steps += 1
            self.failure = self._check(initial=False)
        return deepcopy(self.failure)

    def summary(self):
        return dict(ok=self.failure is None, steps=self.steps, candidate_pairs=len(self.i),
                    narrow_pairs=self.narrow, nodes=self.nodes, samples=self.samples,
                    max_penetration=self.limit, first_unmet=deepcopy(self.failure))
