"""Realize non-tree joints in MuJoCo and measure their two ports after integration."""

import math
from xml.etree import ElementTree as ET

import numpy as np
from planning import require

from .assembly import pose
from .assembly_mj import _add
from .controller import rotation_error
from .topology_model import Infeasible


class Closure:
    def __init__(self, model, initial, dt):
        require(type(dt) in (float, int) and 1e-6 <= dt <= 0.01, '物理步长无效')
        self.model = model
        self.previous = {k: initial[e.index] for k, e in model.axes.items()}
        self.dt = dt
        self.peaks = {'meters': 0.0, 'radians': 0.0}
        self.minimum_area = None
        self.targets = None
        paths = {'base': set()}
        for edge, _, a, b in model.tree:
            paths[b.body] = paths[a.body] | ({edge.id} if edge.kind == 'revolute' else set())
        self.turns = {e.id: sorted(paths[e.a.body] ^ paths[e.b.body]) for e in model.cuts if e.active}
        for edge in model.cuts:
            require(edge.kind != 'prismatic', f'{edge.id} 移动副须放在生成树中，不能切开')
            require(not edge.active or dt * edge.speed < math.pi,
                    f'{edge.id} 物理步过长，无法判别转动方向')
        if hasattr(model, 'demand'):
            from .morphology_search import Request

            req = self.demand = Request(model.demand)
            self.ticks = {}
            for i, t in enumerate(req.times):
                tick = round(t / dt)
                require(abs(tick * dt - t) < 1e-9 and tick not in self.ticks, '机构目标时刻与物理时钟不符')
                self.ticks[tick] = i
            self.targets = dict(tolerance=req.tol, yaw_tolerance=req.yaw_tol,
                                expected=len(req.targets) * len(req.times), checked=0,
                                peak_position=0., peak_yaw=0., minimum_sigma=None, samples=[])
            self.paths = {'base': []}
            for e, sign, a, b in model.tree:
                self.paths[b.body] = self.paths[a.body] + ([(e.id, sign)] if e.active else [])

    def transform(self, xml):
        root = ET.fromstring(xml)
        bodies = {node.get('name'): node for node in root.iter('body')}
        equality = root.find('equality')
        tendon = None
        params = dict(solref=[2 * self.dt, 1], solimp=[0.999, 0.9999, 0.0001])
        for e in self.model.cuts:
            def sites(offset=None):
                pair = {}
                for i, port in enumerate((e.a, e.b), 1):
                    key, frame = self.model.mapping[port.body]
                    p = frame @ port.local
                    if offset is not None:
                        p[:3, 3] += p[:3, :3] @ offset
                    site = f'closure/{e.id}/{int(offset is not None)}/{i}'
                    _add(bodies[f'link/{key}'], 'site', name=site, pos=p[:3, 3].tolist(),
                         euler=pose(p)[3:], size=0.0001, rgba=[0, 0, 0, 0])
                    pair[f'site{i}'] = site
                return pair

            pair = sites()
            if e.kind == 'distance':
                if tendon is None:
                    tendon = _add(root, 'tendon')
                cord = _add(tendon, 'spatial', name=e.id, width=0.0001)
                for site in pair.values():
                    _add(cord, 'site', site=site)
                # The topology solver already placed both ports at the specified rest length.
                _add(equality, 'tendon', tendon1=e.id, name=e.id, **params)
            elif e.kind == 'fixed':
                _add(equality, 'weld', name=e.id, **pair, **params)
            else:
                _add(equality, 'connect', name=e.id, **pair, **params)
                if e.kind == 'revolute':
                    # Two distinct collinear pins leave only the axial rotation free.
                    _add(equality, 'connect', name=e.id + '/axis', **sites(0.1 * e.axis), **params)
        ET.indent(root)
        return ET.tostring(root, encoding='unicode') + '\n'

    def _relative(self, edge, q, fraction):
        # Use unwrapped tree coordinates to disambiguate turns between equal endpoint poses.
        rotations = {'base': self.model.base[:3, :3]}
        for joint, sign, a, b in self.model.tree:
            r = rotations[a.body] @ a.local[:3, :3]
            if joint.kind == 'revolute':
                old = self.previous[joint.id]
                r = r @ joint.motion(sign * (old + fraction * (q[joint.id] - old)))[0][:3, :3]
            rotations[b.body] = r @ b.local[:3, :3].T
        left, right = (rotations[p.body] @ p.local[:3, :3] for p in (edge.a, edge.b))
        return left.T @ right

    def _hinge(self, edge, state, rotation, item):
        t, q = state['t'], state['q']
        turn = math.fsum(abs(q[k] - self.previous[k]) for k in self.turns[edge.id])
        count = max(1, math.ceil(turn / (math.pi / 2)))
        if count > 256:
            return dict(code='closure_unresolved', t=t, reason=f'{edge.id} 单步转角超出复核预算')
        start = old = self.previous[edge.id]
        for i in range(1, count + 1):
            r = rotation if i == count else self._relative(edge, q, i / count)
            skew = r - r.T
            sin = edge.axis @ skew[[2, 0, 1], [1, 2, 0]]
            angle = math.atan2(sin, np.trace(r) - 1)
            actual = old + math.remainder(angle - old, math.tau)
            speed = (actual - old) * count / self.dt if t else 0.0
            at = t - (count - i) * self.dt / count
            item.update(q=actual, v=speed)
            if not edge.limits[0] - 1e-8 <= actual <= edge.limits[1] + 1e-8:
                return dict(code='limit', t=at, reason=f'{edge.id} 闭合转轴超限', actual=actual)
            if abs(speed) > edge.speed * (1 + 1e-6) + 1e-9:
                return dict(code='speed', t=at, reason=f'{edge.id} 闭合转轴超速', actual=speed)
            old = actual
        item['v'] = (old - start) / self.dt if t else 0.0
        self.previous[edge.id] = old

    def _inspect_demand(self, state):
        report, model, t = self.targets, self.model, state['t']
        if model.cuts:
            # previous now contains the measured tree coordinates and unwrapped hinge cuts.
            # Soft constraints do not put the physical state exactly on the ideal manifold.
            z = np.array([self.previous[k] for k in model.roots])
            try:
                _, jac, spans = model.system(z, t)
                sigma = model.rank(jac, spans, t, on_curve=False)
            except Infeasible as exc:
                return exc.failure
            state['closure_sigma_min'] = sigma
            report['minimum_sigma'] = min(report['minimum_sigma'] or sigma, sigma)
        i = self.ticks.get(round(t / self.dt))
        if i is None:
            return None
        samples = state['target_samples'] = []
        first = None
        for goal in self.demand.targets:
            name, target = goal['tool'], goal['poses'][i]
            observed = state['tools'][name]
            xyz = observed[:3]
            distance = math.dist(xyz, target[:3])
            angle = None
            if len(target) == 4:
                path = self.paths[model.tools[name].body]
                reference = goal['poses'][0][3] + math.fsum(sign * state['q'][key] for key, sign in path)
                yaw = observed[5] + math.tau * round((reference - observed[5]) / math.tau)
                xyz.append(yaw)
                angle = abs(yaw - target[3])
                report['peak_yaw'] = max(report['peak_yaw'], angle)
            report['peak_position'] = max(report['peak_position'], distance)
            report['checked'] += 1
            ok = distance <= self.demand.tol and (angle is None or angle <= self.demand.yaw_tol)
            sample = dict(t=t, tool=name, target=target, actual=xyz, position_error=distance, yaw_error=angle, ok=ok)
            samples.append(sample)
            report['samples'].append(sample)
            if not ok and first is None:
                first = dict(code='target', reason=f'{name} 实测偏离机构需求关键点',
                             tolerance=self.demand.tol, yaw_tolerance=self.demand.yaw_tol, **sample)
        return first

    def observe(self, plant, state):
        model = self.model
        t = state['t']
        world = {}
        for key, (link, local) in model.mapping.items():
            body = plant.data.body('link/' + link)
            m = np.eye(4)
            m[:3, :3], m[:3, 3] = body.xmat.reshape(3, 3), body.xpos
            world[key] = m @ local

        def port(p):
            return world[p.body] @ p.local

        cuts = state['closures'] = {}
        for e in model.cuts:
            left, right = port(e.a), port(e.b)
            item = cuts[e.id] = {}
            if e.active:
                failure = self._hinge(e, state, left[:3, :3].T @ right[:3, :3], item)
                if failure:
                    return failure
                left = left @ e.motion(item['q'])[0]
            item['meters'] = abs(math.dist(left[:3, 3], right[:3, 3]) - getattr(e, 'length', 0))
            item['radians'] = rotation_error(left[:3, :3], right[:3, :3]) if e.treeable else 0.0
            for key in self.peaks:
                self.peaks[key] = max(self.peaks[key], item[key])
                if not item[key] <= model.tol:
                    return dict(code='closure', t=t, reason=f'{e.id} 闭合偏差超限',
                                unit=key, actual=item[key], tolerance=model.tol)
        self.previous.update(state['q'])
        areas = state['branch_areas'] = []
        for a, b, c, normal in model.branches:
            origin = port(a)
            u, v = (port(p)[:3, 3] - origin[:3, 3] for p in (b, c))
            area = float(np.cross(u, v) @ (origin[:3, :3] @ normal))
            areas.append(area)
            self.minimum_area = min(area, self.minimum_area) if self.minimum_area is not None else area
            if not area > 1e-12:
                return dict(code='branch', t=t, reason='机构分支回翻或退化', area=area)
        if self.targets is not None:
            return self._inspect_demand(state)
        return None
