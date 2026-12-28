"""二维、三维滑台的滚动速度搜索。每个候选包含匀速段和到点后的保持段。"""

import math

import numpy as np


def _directions(n):
    if n == 2:
        angles = [i * math.tau / 48 for i in range(48)]
        return np.array([(math.cos(a), math.sin(a)) for a in angles])
    # 等面积纬带各取一个方位，补齐沿轴和沿面的方向，兼顾狭窄行程。
    rows = []
    for i in range(96):
        z = (i + 0.5) / 48 - 1
        r, a = math.sqrt(1 - z * z), i * math.pi * (3 - math.sqrt(5))
        rows.append([r * math.cos(a), r * math.sin(a), z])
    for normal in range(3):
        for i in range(16):
            a = i * math.tau / 16
            row = [math.cos(a), math.sin(a)]
            row.insert(normal, 0.0)
            rows.append(row)
    return np.array(rows)


def _closest(relative, rate, duration):
    # 相对运动二次距离的驻点，截到区间两端。相对静止时取区间起点。
    t = -(relative * rate).sum(axis=1) / np.maximum((rate * rate).sum(axis=1), 1e-30)
    t = np.clip(t, 0, duration)
    delta = relative + t[:, None] * rate
    return np.linalg.norm(delta, axis=1), t


def _clearance(start, velocity, time, horizon, obstacles):
    margin = np.full(len(time), math.inf)
    nearest = np.zeros(len(time), dtype=int)
    when = np.zeros(len(time))
    for i, (_, center, speed, radius) in enumerate(obstacles):
        relative, rate = start - center, velocity - speed
        moving, t1 = _closest(relative, rate, time)
        waiting, t2 = _closest(relative + rate * time[:, None], -speed[None, :], horizon - time)
        gap = np.minimum(moving, waiting) - radius
        mask = gap < margin
        nearest[mask] = i
        when[mask] = np.where(moving <= waiting, t1, time + t2)[mask]
        margin[mask] = gap[mask]

    def evidence(index):
        if not obstacles:
            return None
        return dict(obstacle=obstacles[nearest[index]][0], at=float(when[index]),
                    margin=float(margin[index]))

    return margin, evidence


class Window:
    def __init__(self, dt, bounds, speed, horizon):
        self.dt, self.speed, self.horizon = dt, speed, horizon
        self.low, self.high = np.array(bounds).T
        headings = _directions(len(bounds))
        self.velocities = np.vstack((headings, headings / 2)) * speed

    def route(self, start, previous, goal, obstacles):
        """优先试直达，受阻后搜索可达速度。只提交当前物理步，下一步重新评估。"""
        dt, horizon = self.dt, self.horizon
        delta = goal - start
        distance = float(np.linalg.norm(delta))
        arrival = max(dt, distance / self.speed)
        direct = delta / arrival
        time = min(horizon, arrival)
        gap, evidence = _clearance(start, direct[None, :], np.array([time]), horizon, obstacles)
        result = dict(direct=evidence(0), candidates=1, horizon=horizon)
        if gap[0] >= 0:
            chosen, kind = direct, 'direct'
        else:
            velocities = self.velocities
            # 先按关节行程缩短匀速段，再检查余下时间内移动障碍能否扫过停点。
            travel = np.where(velocities < 0, start - self.low, self.high - start)
            room = np.full_like(velocities, horizon)
            np.divide(travel, abs(velocities), out=room, where=abs(velocities) > 1e-15)
            times = np.minimum(horizon, np.min(room, axis=1))
            times = np.maximum(0, times)
            gap, evidence = _clearance(start, velocities, times, horizon, obstacles)
            advance = velocities * times[:, None]
            feasible = (times >= dt) & (gap >= 0)
            if distance > self.speed * dt:
                # 正对障碍时可能需要先横移，不能强制每一步都缩短到目标的距离。
                feasible &= (advance @ delta) >= -0.35 * distance * np.linalg.norm(advance, axis=1)
            result.update(candidates=len(times) + 1, feasible=int(feasible.sum()))
            if not feasible.any():
                return None, result
            # 在剩余路程、转向代价和裕量间折中，避免每拍在障碍两侧跳变。
            scale = self.speed * horizon
            cost = (np.linalg.norm(delta - advance, axis=1)
                    + 0.12 * horizon * np.linalg.norm(velocities - previous, axis=1)
                    + np.maximum(0, 0.08 * scale - gap))
            cost[~feasible] = math.inf
            best = int(np.argmin(cost))
            chosen, time, kind = velocities[best], float(times[best]), 'detour'
            result['selected'] = evidence(best)
        result.update(kind=kind, velocity=chosen.tolist(), travel=time,
                      endpoint=(start + chosen * time).tolist())
        return np.clip(start + chosen * dt, self.low, self.high), result
