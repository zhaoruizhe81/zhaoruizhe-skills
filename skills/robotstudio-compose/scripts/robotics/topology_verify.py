"""Independent port measurements on v3 replay and bounds for the actual joint chords."""

import math
from dataclasses import dataclass

import numpy as np
from planning import require

from . import assembly_audit, controller
from .assembly import matrix, pose
from .topology_model import RANK_FLOOR, Infeasible


class Refine(Infeasible):
    """A shorter control period can improve the piecewise linear approximation."""


def _move(m, edge, q):
    if not edge.active:
        return m
    moved = m.copy()
    value, axis = q[edge.index], m[:3, :3] @ edge.axis
    if edge.kind == 'prismatic':
        moved[:3, 3] += value * axis
    else:
        # Rotate the three world basis vectors about the observed joint axis.
        c, s = math.cos(value), math.sin(value)
        basis = m[:3, :3].T
        moved[:3, :3] = (c * basis + s * np.cross(axis, basis) +
                         (1 - c) * np.outer(basis @ axis, axis)).T
    return moved


def _sample(model, assembly, q, t, *, knot):
    links, tools = assembly.fk([q[model.axes[k].index] for k in assembly.names])
    world = {key: links[k] @ local for key, (k, local) in model.mapping.items()}

    def port(p):
        return world[p.body] @ p.local

    for edge, *_ in model.tree:
        require(np.max(abs(_move(port(edge.a), edge, q) - port(edge.b))) < 1e-8,
                f'{edge.id} v3 树的端口变换与原图不符')
    gaps, closures = [], {}
    for edge in model.cuts:
        a, b = _move(port(edge.a), edge, q), port(edge.b)
        delta = a[:3, 3] - b[:3, 3]
        err = abs(math.hypot(*delta) - getattr(edge, 'length', 0))
        angle = controller.rotation_error(a[:3, :3], b[:3, :3]) if edge.treeable else 0.0
        if max(err, angle) > (1e-8 if knot else model.tol):
            kind = Infeasible if knot else Refine
            raise kind('closure' if knot else 'interpolation',
                       f'{edge.id} 重放闭合误差 {err:.9g} m，{angle:.9g} rad', t)
        gaps.append((delta, err, angle))
        if knot:
            closures[edge.id] = dict(a=a[:3, 3].tolist(), b=b[:3, 3].tolist(), meters=err, radians=angle)
    signs = []
    for a, b, c, normal in model.branches:
        origin = port(a)
        u, v = port(b)[:3, 3] - origin[:3, 3], port(c)[:3, 3] - origin[:3, 3]
        area = float(np.cross(u, v) @ (origin[:3, :3] @ normal))
        if area <= 1e-12:
            raise Infeasible('branch', '分支有向面积为零或符号不符', t)
        signs.append((area, math.hypot(*u), math.hypot(*v)))
    sigma = None
    if model.cuts:
        z = np.array([q[model.axes[k].index] for k in model.roots])
        _, jac, spans = model.system(z, t)
        sigma = model.rank(jac, spans, t, on_curve=knot)
    observed = None
    if knot:
        if t == 0:
            for edge, _, _, b in model.tree:
                row = next(row for row in assembly.spec['links'] if row['id'] == edge.id)
                require(len(row['shapes']) == len(model.bodies[b.body]), '刚体实体数量变化')
                for shape, local in zip(row['shapes'], model.bodies[b.body]):
                    actual = links[edge.id] @ matrix(shape['pose'])
                    expected = world[b.body] @ matrix(local['pose'])
                    require(shape['kind'] == local['kind'] and shape['size'] == local['size'] and
                            np.max(abs(actual - expected)) < 1e-8, f'{b.body} 实体与原图不符')
        for key, p in model.tools.items():
            require(np.max(abs(tools[key] - port(p))) < 1e-8, f'工具 {key} 与刚体挂点不符')
        observed = dict(t=round(t, 12), q=q.tolist(), closures=closures, sigma_min=sigma,
                        branch_areas=[s[0] for s in signs], bodies={k: pose(m) for k, m in world.items()},
                        tools={k: pose(m) for k, m in tools.items()})
    return (gaps, signs, sigma), observed


@dataclass
class _Bound:
    # Norm bounds in normalized segment time: angular rate, speed, acceleration,
    # angular and position derivatives by passive coordinates, then the mixed derivative.
    omega: float
    speed: float
    accel: float
    turn: np.ndarray
    reach: np.ndarray
    mixed: np.ndarray

    def shift(self, radius, travel=0.0, slide=0.0):
        return _Bound(
            self.omega, self.speed + self.omega * radius + travel,
            self.accel + self.omega ** 2 * radius + 2 * self.omega * travel,
            self.turn, self.reach + self.turn * radius + slide,
            self.mixed + self.turn * (self.omega * radius + travel) + self.omega * slide,
        )

    def advance(self, port, edge, model, q0, q1):
        b = self.shift(math.hypot(*port.local[:3, 3]))
        if edge is not None and edge.active:
            j = edge.index
            delta = abs(q1[j] - q0[j])
            weights = abs(model.coef[j, model.nd:])
            if edge.kind == 'revolute':
                b.omega += delta
                b.turn = b.turn + weights
            else:
                b = b.shift(max(abs(q0[j]), abs(q1[j])), delta, weights)
        return b


def _bounds(model, q0, q1):
    zero = np.zeros(len(model.roots) - model.nd)
    bodies = {'base': _Bound(0., 0., 0., zero, zero, zero)}

    def end(p, edge=None):
        return bodies[p.body].advance(p, edge, model, q0, q1)

    for edge, _, a, b in model.tree:
        bodies[b.body] = end(a, edge).shift(math.hypot(*b.local[:3, 3]))
    return ([(end(e.a, e), end(e.b)) for e in model.cuts],
            [(end(a), end(b), end(c)) for a, b, c, _ in model.branches])


def _enclose(model, bounds, left, right, width):
    """Linear interpolation error <= sup ||p''|| h²/8. Also bound passive rank loss."""
    meters, radians, variation = 0., 0., 0.
    for edge, (a, b), start, end in zip(model.cuts, bounds[0], left[0], right[0]):
        error = max(start[1], end[1])
        if edge.kind == 'distance':
            # A chord can be shorter than both endpoint radii, even for two pure slides.
            v = end[0] - start[0]
            u = min(1., max(0., -(start[0] @ v) / (v @ v))) if v @ v else 0.
            error = max(error, edge.length - math.hypot(*(start[0] + u * v)))
        error += (a.accel + b.accel) * width ** 2 / 8
        meters = max(meters, float(error))
        mixed = a.mixed + b.mixed
        if edge.kind == 'distance':
            if error >= edge.length:
                return None
            mixed += (a.reach + b.reach) * (a.speed + b.speed) / (edge.length - error)
        variation += mixed @ mixed
        if edge.treeable:
            # ||Ra - Rb||_F / sqrt(2) = 2 sin(angle/2).
            chord = 2 * math.sin(max(start[2], end[2]) / 2)
            chord += (a.omega ** 2 + b.omega ** 2) * width ** 2 / 8
            radians = max(radians, 2 * math.asin(min(1., chord / 2)))
            angular = a.turn * a.omega + b.turn * b.omega
            variation += angular @ angular
    margin = None
    if model.cuts:
        # The nearest endpoint is at most half a subinterval away (singular value perturbation).
        margin = min(left[2], right[2]) - math.sqrt(variation) * width / 2
        if margin <= RANK_FLOOR:
            return None
    for (a, b, c), start, end in zip(bounds[1], left[1], right[1]):
        du, dv = a.speed + b.speed, a.speed + c.speed
        u, v = max(start[1], end[1]) + du * width / 2, max(start[2], end[2]) + dv * width / 2
        if min(start[0], end[0]) <= (du * v + dv * u + a.omega * u * v) * width / 2 + 1e-12:
            return None
    if max(meters, radians) > model.tol:
        return None
    return meters, radians, margin


def _interval(model, assembly, q0, q1, left, right, tick, factor):
    dt = model.dt / factor
    # Each key lies on a tick. The maximum curvature of that single law piece suffices.
    drift = 0.
    for law in model.drives.values():
        i, j, v0, v1 = law.parts[tick // factor]
        drift = max(drift, law.bounds[law.law][1] * abs(v1 - v0) / (8 * ((j - i) * factor) ** 2))
    if drift > model.tol:
        raise Refine('drive', f'时间律帧间误差上界 {drift:.8g} 超限', tick * dt)
    bounds = _bounds(model, q0, q1)
    summary = dict(meters=0., radians=0., drive=drift, rank_margin=None, substeps=0,
                   measured_m=0., measured_rad=0.)

    def split(start, end, i, width, depth):
        check = _enclose(model, bounds, start, end, width) if depth else None
        if check is not None:
            m, angle, margin = check
            summary['meters'] = max(summary['meters'], m)
            summary['radians'] = max(summary['radians'], angle)
            for _, err, rotation in start[0] + end[0]:
                summary['measured_m'] = max(summary['measured_m'], err)
                summary['measured_rad'] = max(summary['measured_rad'], rotation)
            summary['substeps'] += 1
            if margin is not None:
                summary['rank_margin'] = min(summary['rank_margin'] or margin, margin)
            return
        if depth >= 8:
            raise Refine('unproven', '帧间闭合、分支或秩下界未获证实', (tick + i) * dt)
        mid = i + width / 2
        q = (1 - mid) * q0 + mid * q1
        sample, _ = _sample(model, assembly, q, (tick + mid) * dt, knot=False)
        split(start, sample, i, width / 2, depth + 1)
        split(sample, end, mid, width / 2, depth + 1)

    if model.cuts or model.branches:
        split(left, right, 0., 1., 0)
    return summary


def verify(model, plan, joints, factor):
    """Read the joints back from the legacy controller, including its frame timing."""
    a, prepared = controller.prepare(plan, {})
    trace = controller.execute(a, prepared)
    verdict = assembly_audit.inspect(a, prepared, trace)
    require(verdict['ok'] and len(trace['frames']) == len(joints), 'v3 同步轨迹的执行或周期数不符')
    indices = [model.axes[k].index for k in a.names]
    dt = model.dt / factor
    frames, intervals = [], []
    peak = np.zeros(len(model.names))
    ratio_error = 0.
    previous = None
    for i, (row, target) in enumerate(zip(trace['frames'], joints)):
        t = i * dt
        require(abs(row['t'] - t) < 1e-9 and row['q'] == target[indices].tolist(),
                f'第 {i} 帧控制时刻或关节不符')
        q = target.copy()
        q[indices] = row['q']
        for edge in model.axes.values():
            require(edge.limits[0] <= q[edge.index] <= edge.limits[1], f'{edge.id} 重放超限')
        for key, law in model.drives.items():
            require(abs(q[model.axes[key].index] - law.sample(i, factor)) < 1e-10, f'{key} 驱动偏差')
        for r in model.ratios:
            x, y = (q[model.axes[r[k]].index] for k in ('input', 'output'))
            ratio_error = max(ratio_error, float(abs(y - (r['offset'] + x * r['ratio']))))
        require(ratio_error < 1e-10, '传动关系偏差')
        current, item = _sample(model, a, q, t, knot=True)
        if previous is not None:
            prev, last = previous
            peak = np.maximum(peak, abs(q - prev) / dt)
            intervals.append(_interval(model, a, prev, q, last, current, i - 1, factor))
        frames.append(item)
        previous = q, current
    for key, rate in zip(model.names, peak):
        require(rate <= model.axes[key].speed * (1 + 1e-10), f'{key} 重放超速')
    data = dict(dt=dt, axes=model.names, v3_axes=a.names, frames=frames, intervals=intervals)
    metrics = dict(
        frames=len(frames), duration=frames[-1]['t'], rates=dict(zip(model.names, peak.tolist())),
        max_closure_m=max(s['meters'] for s in intervals), max_closure_rad=max(s['radians'] for s in intervals),
        max_sampled_m=max(s['measured_m'] for s in intervals),
        max_sampled_rad=max(s['measured_rad'] for s in intervals),
        max_drive_error=max(s['drive'] for s in intervals), max_transmission_error=ratio_error,
        min_rank_margin=min(s['rank_margin'] for s in intervals) if model.cuts else None,
        substeps=sum(s['substeps'] for s in intervals), v3_replayed=True,
    )
    return data, metrics
