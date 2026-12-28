"""在原积分点之间检查装配的匀速关节运动。只用分离证明排除区间。"""

import math

import numpy as np

_MAX_DEPTH = 24
_MAX_NODES = 100_000


def _axes(a, b):
    # 盒体的 6 个面法向和 9 个棱叉积。圆柱也可在这些方向上做分离证明。
    cross = np.cross(a.T[:, None], b.T).reshape(-1, 3)
    lengths = np.linalg.norm(cross, axis=1)
    keep = lengths > 1e-14
    return np.vstack((a.T, b.T, cross[keep] / lengths[keep, None]))


def _radius(size, rotation, axes):
    local = np.abs(axes @ rotation)
    if size[2]:
        return local @ size
    # MJCF 圆柱 size 为半径、半高、0。直接投影圆盘与轴段。
    return size[0] * np.hypot(local[:, 0], local[:, 1]) + size[1] * local[:, 2]


def _directions(sizes, pose):
    delta, a, b = pose
    axes = _axes(a, b)
    if sizes[0][2] and sizes[1][2]:
        return axes
    extra = [delta]
    for size, r in zip(sizes, (a, b)):
        if size[2]:
            extra.append(delta - r @ np.clip(r.T @ delta, -size, size))
        else:
            z = r[:, 2]
            extra.append(delta - z * (z @ delta))
    norms = np.linalg.norm(extra, axis=1)
    keep = norms > 1e-14
    return np.vstack((axes, np.asarray(extra)[keep] / norms[keep, None]))


def _project(sizes, pose, axes):
    delta, a, b = pose
    width = _radius(sizes[0], a, axes) + _radius(sizes[1], b, axes)
    center = axes @ delta
    return np.concatenate((width - center, width + center))


def _window(start, end, limit):
    """求所有有向轴的投影穿深上界都严格大于 limit 的公共时间段。"""
    if np.any(np.maximum(start, end) <= limit):
        return None
    entering, leaving = start <= limit, end <= limit
    slope = end - start
    low = np.max((limit - start[entering]) / slope[entering], initial=0.0)
    high = np.min((limit - start[leaving]) / slope[leaving], initial=1.0)
    if low < high:
        return float(low), float(high)
    return None


def _pose(data, i, j):
    r = data.geom_xmat.reshape(-1, 3, 3)
    return data.geom_xpos[j] - data.geom_xpos[i], r[i].copy(), r[j].copy()


def _aligned(sizes, pose):
    """平行圆柱或轴向箱柱配合，避免 libccd 轴向滑动时的深度跳变。"""
    delta, a, b = pose
    first, second = sizes
    if first[2]:
        a, b = b, a
        first, second = second, first
    axis = b.T @ a[:, 2]
    k = int(np.argmax(np.abs(axis))) if second[2] else 2
    u, v = (k + 1) % 3, (k + 2) % 3
    if math.hypot(axis[u], axis[v]) > 1e-12:
        return None
    offset = np.abs(b.T @ delta)
    r, h = first[:2]
    if not second[2]:
        radial = r + second[0] - math.hypot(offset[u], offset[v])
        axial = h + second[1] - offset[k]
        return float(min(radial, axial)), 'parallel_cylinders'
    # 圆心到矩形的有符号距离。圆心在矩形内时使用最近边的负距离。
    x, y = offset[u] - second[u], offset[v] - second[v]
    radial = r - math.hypot(max(x, 0), max(y, 0)) - min(max(x, y), 0)
    axial = h + second[k] - offset[k]
    return float(min(radial, axial)), 'aligned_box_cylinder'


def _depth(sizes, pose):
    if sizes[0][2] and sizes[1][2]:
        return float(_project(sizes, pose, _axes(*pose[1:])).min())
    result = _aligned(sizes, pose)
    return result[0] if result else None


def _contact(data, i, j):
    points = (c for c in data.contact if (c.geom1, c.geom2) in ((i, j), (j, i)))
    contact = min(points, key=lambda c: c.dist, default=None)
    if contact is None:
        return None, None
    if not math.isfinite(contact.dist) or not np.isfinite(contact.pos).all():
        raise ValueError('连续碰撞探测点异常')
    return float(contact.dist), contact.pos.tolist()


def _spin_radius(size, rotation, axis):
    """绕唯一转轴时，形体在任一固定方向上投影半径的变化率上界（每弧度）。"""
    local = rotation.T @ axis
    if not size[2]:
        # 圆柱绕自身轴旋转不改变实体。
        return math.hypot(*size[:2]) * math.hypot(*local[:2])
    # 取八个顶点到过中心的平行轴的最大距离。
    vertices = size * [[1, 1, 1], [1, 1, -1], [1, -1, 1], [1, -1, -1]]
    return float(np.linalg.norm(np.cross(vertices, local), axis=1).max())


class Sweep:
    """一轮重放共享碰撞候选、运动界与独立的中间姿态工作区。"""

    def __init__(self, mj, model, cylinder, weld, tolerance, geoms):
        self.mj, self.m = mj, model
        self.tol, self.geoms = tolerance, geoms
        self.size = model.geom_size.copy()
        self.size[cylinder, 2] = 0
        self.box = self.size.copy()
        self.box[cylinder] = self.size[cylinder][:, [0, 0, 1]]
        self.hinge = model.jnt_type == mj.mjtJoint.mjJNT_HINGE
        paths = np.zeros((model.nbody, model.njnt))
        reach = np.zeros(model.nbody)
        for k, b in enumerate(model.jnt_bodyid):
            paths[b, k] = 1
        # 固定件也继承所有活动祖先。各关节是一维，列按编译后的关节顺序排列。
        for b in range(1, model.nbody):
            p = model.body_parentid[b]
            paths[b] += paths[p]
            if p:
                reach[b] = reach[p] + np.linalg.norm(model.body_pos[b])
        self.paths = paths[model.geom_bodyid]
        mask = (self.paths @ (1 << np.arange(model.njnt))).astype(int)
        self.radius = np.linalg.norm(self.box, axis=1)
        self.reach = reach[model.geom_bodyid] + np.linalg.norm(model.geom_pos, axis=1) + self.radius
        i, j = np.triu_indices(model.ngeom, 1)
        moving = weld[i] != weld[j]
        self.i, self.j = i[moving], j[moving]
        self.relative = mask[self.i] ^ mask[self.j]
        self.budget = min(_MAX_NODES, 8_000_000 // model.ngeom)
        self.scratch = None
        self.exhausted = False

    def names(self, i, j):
        return tuple(sorted((self.geoms[i], self.geoms[j])))

    def adjacent_depth(self, d, i, j, distance):
        if not self.size[i, 2] or not self.size[j, 2]:
            aligned = _aligned((self.size[i], self.size[j]), _pose(d, i, j))
            if aligned:
                return aligned
        return -distance, 'mujoco'

    def begin(self, d, delta, steps, fits):
        """按一个控制帧的位移做宽相筛选，共同祖先的运动不改变相对位置。"""
        self.windows = {}
        self.curves = []
        if self.exhausted or not np.any(delta) or not len(self.i):
            return
        moving = sum(1 << int(k) for k in np.flatnonzero(delta))
        turns = sum(1 << int(k) for k in np.flatnonzero(self.hinge & (delta != 0)))
        axis = d.xaxis[turns.bit_length() - 1] if turns.bit_count() == 1 else None
        offsets = d.qpos - self.m.qpos0
        extension = np.maximum(np.abs(offsets), np.abs(offsets + delta)) * ~self.hinge
        radius = self.reach + self.paths @ extension
        angle = self.paths @ (np.abs(delta) * self.hinge)
        slide = self.paths @ (np.abs(delta) * ~self.hinge)
        # 以帧内比例为自变量。旋转向量二阶导数界含两次角速度和两项转动/平移交叉项。
        travel = radius * angle + slide
        curvature = angle * (radius * angle + 2 * slide)
        if not np.isfinite(curvature).all() or not np.isfinite(travel).all():
            raise ValueError('连续碰撞运动界超出数值范围')
        extent = np.einsum('ijk,ik->ij', np.abs(d.geom_xmat.reshape(-1, 3, 3)), self.box)
        extent += travel[:, None]
        lower, upper = d.geom_xpos - extent, d.geom_xpos + extent
        i, j = self.i, self.j
        near = (self.relative & moving) != 0
        for k in range(3):
            near &= (upper[i, k] >= lower[j, k]) & (upper[j, k] >= lower[i, k])
        for idx in np.flatnonzero(near):
            i, j = int(self.i[idx]), int(self.j[idx])
            sizes = self.size[i], self.size[j]
            pose = _pose(d, i, j)
            relative_turn = self.relative[idx] & turns
            slide_diff = (self.paths[j] - self.paths[i]) * delta * ~self.hinge
            move = slide_diff @ d.xaxis
            if relative_turn and axis is not None:
                # 唯一活动转轴方向上的所有投影仍为匀速，能直接证明轴肩贴合全程无穿入。
                start = _project(sizes, pose, axis[None, :])
                shift = float(axis @ move)
                if np.any(np.maximum(start, start + [-shift, shift]) <= self.tol):
                    continue
            if not relative_turn:
                # 在随共同祖先运动的坐标系内，中心差为仿射函数，两个朝向均恒定。
                if not np.any(move):
                    continue
                axes = _directions(sizes, pose)
                start = _project(sizes, pose, axes)
                shift = axes @ move
                end = start + np.concatenate((-shift, shift))
                allowance = fits.get(self.names(i, j), {}).get('initial_depth', 0.0)
                span = _window(start, end, allowance + self.tol)
                if span is None:
                    continue
                if sizes[0][2] and sizes[1][2]:
                    # 匀速直线与凸集合最多相交一段。首个候选子步若已有实测触点，沿用原记录。
                    lo, hi = span[0] * steps, span[1] * steps
                    step = min(steps, math.floor(lo) + 1)
                    self.windows.setdefault(step, []).append(
                        (i, j, lo - step + 1, min(1.0, hi - step + 1))
                    )
                    continue
            error = (curvature[i] + curvature[j]) / (8 * steps**2)
            drift = None
            if relative_turn and self.names(i, j) in fits:
                ri, rj = self.radius[i], self.radius[j]
                if axis is not None:
                    ri = _spin_radius(sizes[0], pose[1], axis)
                    rj = _spin_radius(sizes[1], pose[2], axis)
                drift = float(ri * angle[i] + rj * angle[j]) / steps
            self.curves.append((i, j, float(error), drift))
        if self.curves or self.windows:
            self._remember(d)

    def _remember(self, d):
        self.q = d.qpos.copy()
        if self.curves:
            # 一个形体可能参与多对碰撞，只保存一份子步起始姿态。
            self.previous_pos = d.geom_xpos.copy()
            self.previous_rot = d.geom_xmat.reshape(-1, 3, 3).copy()

    def _sample(self, d, u):
        if self.scratch is None:
            self.scratch = self.mj.MjData(self.m)
        s = self.scratch
        s.qpos[:] = self.q + u * (d.qpos - self.q)
        self.mj.mj_fwdPosition(self.m, s)
        if (
            any(s.warning.number)
            or not np.isfinite(s.geom_xpos).all()
            or not np.isfinite(s.geom_xmat).all()
        ):
            raise ValueError('连续碰撞中间姿态异常')
        return s

    def _search(self, d, pair, left, right, allowance, lo, hi, level=0):
        i, j, error, drift = pair
        if self.budget <= 0:
            self.exhausted = True
            return {'interval': [lo, hi], 'reason': '连续碰撞复核预算耗尽'}
        self.budget -= 1
        sizes = self.size[i], self.size[j]
        limit = allowance + self.tol
        linear = left is None
        if not linear:
            axes = _directions(sizes, left)
            # 每个实体点到两端对应点连线的偏差至多为 max|p″| Δu² / 8。
            pad = error * (hi - lo) ** 2
            start, end = _project(sizes, left, axes), _project(sizes, right, axes)
            if _window(start, end, limit - pad) is None:
                if not allowance or drift is None or _window(start, end, self.tol - pad) is None:
                    return None
                # 若某轴从左端降至阈值，中心沿该轴的平均速度至少是初始余深减投影半径变化率。
                # 再扣去加速度界后仍快于半径变化，就只可能退出一次，不会重新穿入。
                initial = _depth(sizes, left)
                if initial is not None and initial - self.tol > 2 * drift * (hi - lo) + 8 * pad:
                    return None
        mid = (lo + hi) / 2
        sample = self._sample(d, mid)
        center = _pose(sample, i, j)
        raw, point = _contact(sample, i, j)
        exact = _depth(sizes, center)
        depth = exact if exact is not None else -(raw or 0.0)
        if depth > limit and (
            exact is not None or _project(sizes, center, _directions(sizes, center)).min() > limit
        ):
            return {
                'interval': [lo, hi],
                'u': mid,
                'depth': depth,
                'point': point,
                'raw_distance': raw,
                'method': 'continuous_sat' if linear else 'adaptive',
            }
        if not linear and (not sizes[0][2] or not sizes[1][2]):
            # 距离求解器只建议方向，重新用实体支撑函数验证整段分离。
            segment = np.zeros(6)
            self.mj.mj_geomDistance(self.m, sample, i, j, 1e6, segment)
            axis = segment[3:] - segment[:3]
            length = np.linalg.norm(axis)
            if length > 1e-14:
                direction = (axis / length)[None, :]
                a, b = _project(sizes, left, direction), _project(sizes, right, direction)
                if _window(a, b, self.tol - pad) is None:
                    return None
        released = allowance and drift is not None and exact is not None and exact <= self.tol
        if released and self.names(i, j) in self.measured:
            # 本子步右端已有实测穿入，先解除配合，再由原采样记录这个触点。
            return {'interval': [mid, 1.0], 'released': mid}
        if linear or level >= _MAX_DEPTH:
            return {'interval': [lo, hi], 'reason': '区间内未能证明分离或配合持续有效'}
        first = self._search(d, pair, left, center, allowance, lo, mid, level + 1)
        if first and (not released or 'reason' not in first or self.exhausted):
            return first
        last = self._search(d, pair, center, right, 0.0 if released else allowance, mid, hi, level + 1)
        if last and 'reason' not in last:
            if released:
                last['released'] = mid
            return last
        return first or last

    def between(self, d, step, fits, observed, measured):
        if self.exhausted or (not self.curves and not self.windows):
            return []
        self.measured = measured
        hits = []
        for i, j, lo, hi in self.windows.get(step, ()):
            key = self.names(i, j)
            if key not in observed:
                allowance = fits.get(key, {}).get('initial_depth', 0.0)
                hit = self._search(d, (i, j, 0, 0), None, None, allowance, lo, hi)
                hits.append((hit, i, j, allowance))
                if self.exhausted:
                    break
        for pair in self.curves:
            if self.exhausted:
                break
            i, j = pair[:2]
            key = self.names(i, j)
            if key not in observed:
                left = (
                    self.previous_pos[j] - self.previous_pos[i],
                    self.previous_rot[i],
                    self.previous_rot[j],
                )
                allowance = fits.get(key, {}).get('initial_depth', 0.0)
                hit = self._search(d, pair, left, _pose(d, i, j), allowance, 0.0, 1.0)
                if hit:
                    hits.append((hit, i, j, allowance))
        self._remember(d)
        return sorted(hits, key=lambda row: row[0].get('u', row[0]['interval'][0]))
