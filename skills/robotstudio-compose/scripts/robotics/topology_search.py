"""Planar pin graphs. Solve the inverse problem in absolute bar angles, independently of v3."""

import math
from itertools import combinations, count, product

import numpy as np

from .topology_model import Infeasible, Model, RANK_FLOOR


def stock(req):
    """All permissible pairs at assembly zero. No connections are supplied in the request."""
    return [(i, j) for i, j in combinations(range(len(req.points)), 2)
            if j >= req.ground and any(abs(math.dist(req.points[i], req.points[j]) - length) <= 1e-9
                                       for length in req.lengths)]


def _margin(matrix):
    if matrix.shape[0] < matrix.shape[1]:
        return 0.0
    return float(np.linalg.svd(matrix, compute_uv=False)[-1])


def _port(body, x, y, z):
    return dict(body=body, pose=[x, y, z, 0, 0, 0])


class Linkage:
    """A selected bar gives one body. A k-way floating pin gives k-1 relative revolutes."""

    def __init__(self, req, bars):
        self.req, self.bars = req, bars
        self.n = len(bars)
        self.incident = [[] for p in req.points]
        self.vectors = []
        for k, (a, b) in enumerate(bars):
            self.incident[a].append(k)
            self.incident[b].append(k)
            self.vectors.append([y - x for x, y in zip(req.points[a], req.points[b])])
        self.vectors = np.array(self.vectors)
        self.lengths = [math.hypot(*v) for v in self.vectors]
        self.scale = max(self.lengths)
        self.units = np.eye(self.n)
        self.joints = []
        for pin, rods in enumerate(self.incident):
            if pin < req.ground:
                self.joints.extend((pin, None, r) for r in rods)
            elif rods:
                self.joints.extend((pin, rods[0], r) for r in rods[1:])
        self.relative = np.array([self.units[b] - (self.units[a] if a is not None else 0)
                                  for _, a, b in self.joints])
        self.metrics = dict(joints=len(self.joints), bars=self.n, cycles=len(self.joints) - self.n,
                            reach=self.scale, volume=math.fsum(self.lengths) * req.width ** 2)
        self.metrics['drives'] = self.n - 2 * self.metrics['cycles']

    def prepare(self):
        req = self.req
        for k in ('cycles', 'drives'):
            lo, hi = req.limits[k]
            if not lo <= self.metrics[k] <= hi:
                return dict(code='mobility', key=k, actual=self.metrics[k], bounds=[lo, hi])
        for k in ('joints', 'reach', 'volume'):
            if self.metrics[k] > req.limits[k]:
                return dict(code='resource', key=k, actual=self.metrics[k], maximum=req.limits[k])
        for i in range(req.ground, len(req.points)):
            if not self.incident[i] and i in req.tips:
                return dict(code='missing_tool', pin=i)
            if len(self.incident[i]) == 1 and i not in req.tips:
                return dict(code='unused_leaf', pin=i)

        # A pin route is the signed sum of bar vectors from any ground pivot. Every
        # remaining bar supplies two scalar loop equations, including across roots.
        queue = list(range(req.ground))
        self.routes = {i: np.zeros(self.n) for i in queue}
        tree = set()
        for i in queue:
            for k in self.incident[i]:
                a, b = self.bars[k]
                j, sign = (b, 1) if i == a else (a, -1)
                if j not in self.routes:
                    self.routes[j] = self.routes[i] + sign * self.units[k]
                    tree.add(k)
                    queue.append(j)
        for a, b in self.bars:
            if a not in self.routes:
                return dict(code='disconnected', bar=[a, b])
        self.loops, self.branches = [], []
        for k, (a, b) in enumerate(self.bars):
            if k in tree:
                continue
            row = self.routes[b] - self.routes[a] - self.units[k]
            self.loops.append(row)
            elbow = self._elbow(k, row)
            if elbow is not None:
                self.branches.append(elbow)
        self.loops = np.array(self.loops).reshape(-1, self.n)
        if len(self.loops):
            _, jac = self.motion(np.zeros(self.n), self.loops)
            self.metrics['closure_margin'] = _margin(jac.T)
            if self.metrics['closure_margin'] <= RANK_FLOOR:
                return dict(code='singular', reason='装配零位回路约束不独立', t=0)
        return self._workspace()

    def _workspace(self):
        # Each path from a fixed pivot bounds reach, including paths outside the traversal tree.
        req = self.req
        for anchor in range(req.ground):
            distances = {anchor: 0.}
            paths = {anchor: []}
            pending = {anchor}
            while pending:
                i = min(pending, key=lambda p: (distances[p], p))
                pending.remove(i)
                for k in self.incident[i]:
                    a, b = self.bars[k]
                    j = b if i == a else a
                    d = distances[i] + self.lengths[k]
                    if d < distances.get(j, math.inf):
                        distances[j] = d
                        paths[j] = paths[i] + [k]
                        pending.add(j)
            for goal, tip in zip(req.targets, req.tips):
                if tip not in paths:
                    continue
                for t, target in zip(req.times, goal['poses']):
                    distance = math.dist(req.points[anchor], target[:2])
                    if distance > distances[tip] + req.tol + 1e-10:
                        return dict(code='workspace', t=t, tool=goal['tool'], target=target, anchor=anchor,
                                    path=[f'Bar{k + 1}' for k in paths[tip]], distance=distance,
                                    maximum=distances[tip], tolerance=req.tol)
        return None

    def _elbow(self, chord, row):
        """Choose the best separated pair of adjacent bars in this fundamental circuit."""
        choices = []
        for a in self.bars[chord]:
            b = next(i for i in self.bars[chord] if i != a)
            for other in self.incident[a]:
                if other == chord or not row[other]:
                    continue
                c = next(i for i in self.bars[other] if i != a)
                x, y = self.req.points[a]
                u, v = self.req.points[b], self.req.points[c]
                area = (u[0] - x) * (v[1] - y) - (u[1] - y) * (v[0] - x)
                if abs(area) > 1e-12:
                    choices.append((abs(area), a, b, c, other, 1 if area > 0 else -1))
        if not choices:
            return None
        _, a, b, c, other, side = max(choices)
        return dict(a=self.port(chord, a), b=self.port(chord, b), c=self.port(other, c),
                    normal=[0, 0, 1], side=side)

    def mounts(self):
        return product(*(self.incident[i] for i in self.req.tips))

    def motion(self, angles, rows):
        # d R(theta)v / d theta = (-y, x). Normalise distances before comparing ranks.
        vectors = np.array([(x * math.cos(t) - y * math.sin(t), x * math.sin(t) + y * math.cos(t))
                            for t, (x, y) in zip(angles, self.vectors)])
        jac = np.zeros((2 * len(rows), self.n))
        jac[0::2] = -rows * vectors[:, 1]
        jac[1::2] = rows * vectors[:, 0]
        return rows @ (vectors - self.vectors), jac / self.scale

    def inverse(self, mounts):
        """Infer poses before choosing motors. The forward solver never receives passive poses."""
        req = self.req
        rows = np.array([*self.loops, *(self.routes[i] for i in req.tips)])
        yaw = [i for i, g in enumerate(req.targets) if len(g['poses'][0]) == 4]
        angular = self.units[[mounts[i] for i in yaw]]
        state = np.zeros(self.n)
        angles, constraint_jacobians = [], []
        for tick, time in enumerate(req.times):
            target = np.zeros((len(rows), 2))
            for i, g in enumerate(req.targets):
                first, now = g['poses'][0], g['poses'][tick]
                if abs(now[2] - first[2]) > req.tol:
                    raise Infeasible('plane', f'{g["tool"]} 目标沿法向越出工作平面', time)
                target[len(self.loops) + i] = [now[0] - first[0], now[1] - first[1]]
            turn = np.array([req.targets[i]['poses'][tick][3] - req.targets[i]['poses'][0][3] for i in yaw])

            def equations(x):
                moved, jac = self.motion(x, rows)
                gap = (moved - target).ravel() / self.scale
                return np.concatenate((gap, angular @ x - turn)), np.vstack((jac, angular))

            residual, jac = equations(state)
            for _ in range(32):
                error = math.hypot(*residual)
                if error <= 1e-12:
                    break
                step = np.linalg.lstsq(jac, -residual, rcond=1e-10)[0]
                if max(abs(step)) < 1e-12:
                    break
                for k in range(10):
                    proposal = state + step * (0.5 ** k)
                    new, derivative = equations(proposal)
                    if math.hypot(*new) < error:
                        state, residual, jac = proposal, new, derivative
                        break
                else:
                    break
            if _margin(jac) <= RANK_FLOOR:
                raise Infeasible('unobservable', '工具目标不足以确定各杆姿态或机构处于死点', time)
            if (max(abs(residual[:2 * len(rows)])) * self.scale > req.tol
                    or max(abs(residual[2 * len(rows):]), default=0) > req.yaw_tol):
                raise Infeasible('inverse', '在装配分支内未找到满足杆长和工具目标的构型', time)
            if angles and max(abs(state - angles[-1])) >= math.pi:
                raise Infeasible('winding', '相邻关键点杆件转角过大，需要中间目标判别绕向', time)
            angles.append(state)
            constraint_jacobians.append(jac[:2 * len(self.loops)])
        q = np.array(angles) @ self.relative.T
        # Snap round-off at dwells, or tiny spurious moves would split controller groups.
        for j, values in enumerate(q.T):
            for i in range(1, len(values)):
                if abs(values[i] - values[i - 1]) < 1e-11:
                    values[i] = values[i - 1]
            if max(values) - min(values) < 1e-6:
                raise Infeasible('idle_joint', f'J{j + 1} 在所有目标处静止，机构含未使用的关节')
        return q, constraint_jacobians

    def port(self, bar, pin):
        x, y = self.req.points[pin]
        if bar is None:
            return _port('base', x, y, 0)
        a, b = self.req.points[self.bars[bar][0]]
        return _port(f'Bar{bar + 1}', x - a, y - b, 0)

    def specification(self, mounts, q, motors):
        req = self.req
        spec = dict(version=1, name=req.name, dt=req.dt, tolerance=req.closure_tol, refinements=3,
                    bodies={}, connections=[], drives={}, tools={}, branches=self.branches, transmissions=[])
        for k, ((x, y), length) in enumerate(zip(self.vectors, self.lengths)):
            # Separate planar bars by one section of clearance at common pivots.
            spec['bodies'][f'Bar{k + 1}'] = [dict(kind='box', size=[length, req.width, req.width],
                                                 pose=[x / 2, y / 2, (2 * k + 1) * req.width,
                                                       0, 0, math.atan2(y, x)])]
        for i, (pin, a, b) in enumerate(self.joints):
            key = f'J{i + 1}'
            pad = req.margin.get('angular', 0)
            values = q[:, i].tolist()
            spec['connections'].append(dict(id=key, kind='revolute', axis=[0, 0, 1],
                                            a=self.port(a, pin), b=self.port(b, pin),
                                            limits=[min(values) - pad, max(values) + pad],
                                            speed=req.limits['angular']))
            if i in motors:
                spec['drives'][key] = dict(law=req.profile, points=[[t, v] for t, v in zip(req.times, values)])
        if req.obstacles:
            spec['bodies']['Fixtures'] = req.obstacles
            spec['connections'].append(dict(id='Fixtures', kind='fixed', a=dict(body='base'),
                                            b=dict(body='Fixtures')))
        for goal, pin, bar in zip(req.targets, req.tips, mounts):
            p = self.port(bar, pin)
            first = goal['poses'][0]
            p['pose'][2] = first[2]
            p['pose'][5] = first[3] if len(first) == 4 else 0
            spec['tools'][goal['tool']] = dict(link=p['body'], pose=p['pose'])
        return spec

    def actuate(self, mounts, q, jacobians, motors, metrics):
        moving = sum(self.joints[i][1] is not None for i in motors)
        metrics['moving_drives'] = moving
        if moving > self.req.limits['moving_drives']:
            return None, dict(code='resource', key='moving_drives', actual=moving,
                              maximum=self.req.limits['moving_drives'])
        selection = self.relative[list(motors)]
        margins = [_margin(np.vstack((jac, selection))) for jac in jacobians]
        metrics['actuation_margin'] = min(margins)
        if min(margins) <= RANK_FLOOR:
            return None, dict(code='dependent_drives', t=self.req.times[margins.index(min(margins))],
                              reason='所选驱动不能独立确定剩余自由度')
        spec = self.specification(mounts, q, motors)
        model = Model(spec)
        graph = model.graph
        paths = {'base': []}
        for e in graph['tree']:
            paths[e['child']] = paths[e['parent']] + [e['edge']]
        cyclic = {s['edge'] for cycle in graph['cycles'] for s in cycle['path']}
        serial = {}
        for name, p in spec['tools'].items():
            path = paths[p['link']]
            serial[name] = [j for j in path if j not in cyclic] if set(path) & cyclic else []
        metrics.update(serial=max(map(len, serial.values())), serial_paths=serial, loop_joints=sorted(cyclic))
        if not model.drives.keys() <= {r['edge'] for r in graph['tree']}:
            return None, dict(code='cut_drive', reason='所选驱动包含无法在生成树实现的切口')
        if metrics['serial'] < self.req.limits['serial']:
            return None, dict(code='serial', actual=metrics['serial'], minimum=self.req.limits['serial'])
        return spec, None


def _row(stage, metrics, issue, *, parent=None, **details):
    prefix = issue is None and stage != 'actuation'
    return dict(parent=parent, stage=stage, metrics=metrics, first_unmet=issue,
                decision='prefix' if prefix else 'rejected', ok=None if prefix else False, **details)


def proposals(req, pairs):
    """Enumerate actual subsets, including failed graphs, mountings and drive sets, against one budget."""
    indices = count()
    d0, d1 = req.limits['drives']
    c0, c1 = req.limits['cycles']
    # B bars, C independent planar loops: D=B-2C and J=B+C, including cut hinges.
    sizes = sorted({d + 2 * c for c in range(c0, c1 + 1) for d in range(d0, d1 + 1)
                    if d + 3 * c <= req.limits['joints']})
    if not sizes:
        yield _row('bounds', {}, dict(code='resource', key='joints', minimum=d0 + 3 * c0,
                                      maximum=req.limits['joints']), index=next(indices))
        return
    if len(pairs) < sizes[0]:
        yield _row('bounds', {}, dict(code='stock', minimum=sizes[0], available=len(pairs)), index=next(indices))
        return
    for size in sizes:
        for bars in combinations(pairs, size):
            linkage = Linkage(req, bars)
            issue = linkage.prepare()
            graph = _row('graph', linkage.metrics, issue, index=next(indices), bars=bars, assigned=0)
            yield graph
            if issue:
                continue
            for mounts in linkage.mounts():
                metrics = dict(linkage.metrics)
                issue = None
                try:
                    q, jacobians = linkage.inverse(mounts)
                except Infeasible as exc:
                    issue = exc.failure
                if not issue:
                    metrics['sweep'] = float(max(max(v) - min(v) for v in q.T)) + 2 * req.margin.get('angular', 0)
                    if metrics['sweep'] > req.limits['sweep']:
                        issue = dict(code='resource', key='sweep', actual=metrics['sweep'],
                                     maximum=req.limits['sweep'])
                mounted = _row('mount', metrics, issue, index=next(indices), parent=graph['index'], assigned=len(mounts),
                               mounts=[f'Bar{k + 1}' for k in mounts])
                if not issue:
                    mounted.update(joint_samples=q.tolist(),
                                   joints=[dict(pin=pin, a='base' if a is None else f'Bar{a + 1}', b=f'Bar{b + 1}')
                                           for pin, a, b in linkage.joints])
                yield mounted
                if issue:
                    continue
                for motors in combinations(range(metrics['joints']), metrics['drives']):
                    measures = dict(metrics)
                    spec, fault = linkage.actuate(mounts, q, jacobians, motors, measures)
                    yield _row('actuation', measures, fault, index=next(indices), parent=mounted['index'],
                               assigned=len(mounts), motors=sorted(f'J{i + 1}' for i in motors), topology=spec)
