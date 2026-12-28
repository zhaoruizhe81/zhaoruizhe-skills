"""二维测距、编码器和陀螺仪仿真，以及只接收观测的在线建图器。"""

import math

import numpy as np


def _axis(origin, direction, half):
    parallel = np.abs(direction) < 1e-12
    d = np.where(parallel, 1, direction)
    a, b = (-half - origin) / d, (half - origin) / d
    lo = np.where(parallel, -np.inf if abs(origin) <= half else np.inf, np.minimum(a, b))
    return lo, np.where(parallel, np.inf, np.maximum(a, b))


def _ranges(size, bodies, t, pose, angles, limit):
    x, y, yaw = pose
    dx, dy = np.cos(angles + yaw), np.sin(angles + yaw)
    w, h = size
    _, tx = _axis(x - w / 2, dx, w / 2)
    _, ty = _axis(y - h / 2, dy, h / 2)
    ranges = np.minimum(limit, np.minimum(tx, ty))
    for b in bodies:
        if not b.visible:
            continue
        cx, cy = b.center(t)
        ox, oy = x - cx, y - cy
        if math.hypot(ox, oy) > limit + b.bound:
            continue
        if b.circle:
            proj = -(ox * dx + oy * dy)
            disc = b.hx**2 - (ox * dy - oy * dx) ** 2
            root = np.sqrt(np.maximum(0, disc))
            near, far = np.where(disc >= 0, proj - root, np.inf), proj + root
        else:
            lx, hx = _axis(b.c * ox + b.s * oy, b.c * dx + b.s * dy, b.hx)
            ly, hy = _axis(b.c * oy - b.s * ox, b.c * dy - b.s * dx, b.hy)
            near, far = np.maximum(lx, ly), np.minimum(hx, hy)
        near = np.maximum(near, 0)
        ranges = np.where((near <= far) & (near < ranges), near, ranges)
    return np.maximum(ranges, 0)


class Sensors:
    """真值只用于合成传感器数据。静态预测单独用于局部避障。"""

    def __init__(self, size, robot, seed, dt):
        cfg = robot['sensors']
        self.size, self.dt = size, dt
        self.angles = np.arange(cfg['beams']) * (math.tau / cfg['beams'])
        self.limit, self.sigma = cfg['range'], cfg['noise']
        self.base, self.radius = robot['wheelbase'], robot['wheel_radius']
        self.rng = np.random.default_rng(seed)
        self.scale = self.rng.normal(1, self.sigma, 2)
        self.bias = self.rng.normal(0, self.sigma * 0.1)

    def read(self, bodies, t, truth, delta):
        ranges = _ranges(self.size, bodies, t, truth, self.angles, self.limit)
        hits = ranges < self.limit
        ranges[hits] += self.rng.normal(0, self.sigma, hits.sum())
        ranges = np.clip(ranges, 0, self.limit)
        if delta is None:
            return ranges, [0.0, 0.0], 0.0
        enc = delta * self.scale + self.rng.normal(0, self.sigma, 2) * np.abs(delta)
        yaw_rate = (delta[1] - delta[0]) * self.radius / (self.base * self.dt)
        return ranges, enc.tolist(), float(yaw_rate + self.bias + self.rng.normal(0, self.sigma))

    def unexpected(self, static, pose, ranges, threshold):
        expected = _ranges(self.size, static, 0, pose, self.angles, self.limit)
        indices = np.flatnonzero(ranges + max(threshold, 4 * self.sigma) < expected)
        angles = self.angles[indices] + pose[2]
        xs = pose[0] + ranges[indices] * np.cos(angles)
        ys = pose[1] + ranges[indices] * np.sin(angles)
        return list(zip(indices.tolist(), xs.tolist(), ys.tolist()))


def _integrate(pose, ds, da):
    x, y, yaw = pose
    d = ds * math.sin(da / 2) / (da / 2) if da else ds
    return [
        x + d * math.cos(yaw + da / 2),
        y + d * math.sin(yaw + da / 2),
        math.remainder(yaw + da, math.tau),
    ]


class Mapper:
    """仅从初始位姿与传感器读数估计轨迹。没有场景几何或真值位姿输入。"""

    def __init__(self, size, res, start, robot, dt):
        cfg = robot['sensors']
        self.dt, self.base, self.radius = dt, robot['wheelbase'], robot['wheel_radius']
        self.limit, self.sigma = cfg['range'], cfg['noise']
        self.angles = np.arange(cfg['beams']) * (math.tau / cfg['beams'])
        self.pose, self.odom, self.imu_yaw = list(start), list(start), start[2]
        self.res = res
        self.w, self.h = (math.ceil(v / res) for v in size)
        self.score = np.zeros(self.w * self.h, dtype=np.int16)
        # 每个命中格保留一个由相邻回波拟合的表面点和法向，避免用格中心对齐产生偏移。
        self.lines = np.zeros((self.w * self.h, 4))
        self.offsets = np.array([(i, j) for i in (-1, 0, 1) for j in (-1, 0, 1)])
        self.samples = 0

    def _indices(self, x, y):
        ix = np.clip(np.floor(x / self.res).astype(int), 0, self.w - 1)
        iy = np.clip(np.floor(y / self.res).astype(int), 0, self.h - 1)
        return iy * self.w + ix

    def _match(self, pred, dx, dy):
        """单次稳健点到线 ICP，在写入本帧之前匹配历史占用格。"""
        if len(dx) < 4:
            return [0.0, 0.0, 0.0], 0
        x, y = pred[0] + dx, pred[1] + dy
        cells = self._indices(
            x[:, None] + self.offsets[:, 0] * self.res, y[:, None] + self.offsets[:, 1] * self.res
        )
        px, py, nx, ny = self.lines[cells].T
        d2 = (px - x) ** 2 + (py - y) ** 2
        d2[(self.score[cells].T <= 0) | (nx**2 + ny**2 < 0.5)] = np.inf
        cols = np.arange(len(x))
        rows = d2.argmin(axis=0)
        ok = d2[rows, cols] < (1.4 * self.res) ** 2
        count = int(ok.sum())
        if count < 4:
            return [0.0, 0.0, 0.0], count
        px, py, nx, ny = self.lines[cells[cols[ok], rows[ok]]].T
        residual = (px - x[ok]) * nx + (py - y[ok]) * ny
        jac = np.column_stack((nx, ny, ny * dx[ok] - nx * dy[ok]))
        weight = 1 / (1 + (residual / max(3 * self.sigma, 0.05 * self.res)) ** 2)
        jt = jac.T * weight
        step = np.linalg.solve(jt @ jac + np.diag([2.0, 2.0, 8.0]), jt @ residual)
        scale = max(1.0, math.hypot(*step[:2]) / (0.45 * self.res), abs(step[2]) / 0.03)
        return (step / scale).tolist(), count

    def _insert(self, ranges, hits):
        x, y, yaw = self.pose
        u, v = np.cos(self.angles + yaw), np.sin(self.angles + yaw)
        step = self.res / 2
        length = float(ranges.max())
        if length / step * len(ranges) > 2_000_000:
            raise ValueError('单帧激光建图超过 200 万采样点，请增大 resolution 或减少 beams')
        r = np.arange(0.0, length, step)
        self.samples += len(r) * len(ranges)
        if self.samples > 120_000_000:
            raise ValueError('激光建图累计超过 1.2 亿采样点，请增大 resolution 或减少 beams')
        beam, k = np.nonzero(r[None, :] < ranges[:, None])
        free = self._indices(x + u[beam] * r[k], y + v[beam] * r[k])
        # 同一帧每格至多投一次空闲票，命中票权重更高。
        self.score[free] = np.maximum(-8, self.score[free] - 1)
        ex, ey = x + u * ranges, y + v * ranges
        cells = self._indices(ex, ey)
        occupied = cells[hits]
        self.score[occupied] = np.minimum(8, self.score[occupied] + 4)
        tx, ty = np.roll(ex, -1) - np.roll(ex, 1), np.roll(ey, -1) - np.roll(ey, 1)
        norm = np.maximum(np.hypot(tx, ty), 1e-12)
        nx, ny = -ty / norm, tx / norm
        bend = abs(nx * (ex - np.roll(ex, 1)) + ny * (ey - np.roll(ey, 1)))
        flat = (
            hits & np.roll(hits, 1) & np.roll(hits, -1) & (bend < max(0.025 * self.res, 3 * self.sigma))
        )
        flat &= (np.hypot(*self.lines[cells, 2:].T) < 0.5) | (self.score[cells] <= 4)
        self.lines[cells[flat]] = np.column_stack((ex[flat], ey[flat], nx[flat], ny[flat]))

    def update(self, t, ranges, enc, gyro):
        ranges = np.asarray(ranges, dtype=float)
        ds = (enc[0] + enc[1]) * self.radius / 2
        da = (enc[1] - enc[0]) * self.radius / self.base
        self.odom = _integrate(self.odom, ds, da)
        self.imu_yaw = math.remainder(self.imu_yaw + gyro * self.dt, math.tau)
        pred = _integrate(self.pose, ds, 0.25 * da + 0.75 * gyro * self.dt)
        hits = ranges < self.limit
        angles = self.angles[hits] + pred[2]
        correction, count = self._match(
            pred, ranges[hits] * np.cos(angles), ranges[hits] * np.sin(angles)
        )
        self.pose = [a + b for a, b in zip(pred, correction)]
        self.pose[2] = math.remainder(self.pose[2], math.tau)
        self._insert(ranges, hits)
        return {
            't': t,
            'pose': self.pose,
            'angle_min': 0.0,
            'ranges': ranges.tolist(),
            'encoders': enc,
            'odom': self.odom,
            'imu': {'yaw_rate': gyro, 'yaw': self.imu_yaw},
            'predicted': pred,
            'correction': correction,
            'matches': count,
        }

    def export(self):
        data = np.where(self.score > 0, 100, np.where(self.score < 0, 0, -1))
        return {
            'source': 'laser',
            'origin': [0.0, 0.0],
            'resolution': self.res,
            'width': self.w,
            'height': self.h,
            'data': data.tolist(),
        }
