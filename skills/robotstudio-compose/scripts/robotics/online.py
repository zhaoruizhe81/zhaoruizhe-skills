"""根据本拍收到的标量和本体位置跟随目标、预测避障并诊断异常。"""

from collections import deque

import numpy as np
from planning import require

from .assembly import _fields, _vector
from .behaviors import name, real
from .online_path import Window
from .perception import VisionPoint, _count


def _frame(plant, tool, keys):
    """用装配树与当前标定姿态求固定正交滑台的世界变换，不读取场景物体位姿。"""
    import mujoco as mj

    m, d = plant.model, plant.data
    try:
        site = m.site(tool).id
    except KeyError as exc:
        raise ValueError(f'online 未知工具 {tool}') from exc
    bodies = set()
    body = m.site_bodyid[site]
    while body:
        bodies.add(body)
        body = m.body_parentid[body]
    joints = [m.joint(k).id for k in keys]
    require(set(joints) == {i for i, b in enumerate(m.jnt_bodyid) if b in bodies}
            and all(m.jnt_type[j] == mj.mjtJoint.mjJNT_SLIDE for j in joints),
            'online.axes 需要覆盖工具链全部关节，且均为移动轴')
    basis = d.xaxis[joints].copy()
    require(abs(basis @ basis.T - np.eye(len(keys))).max() < 1e-8, 'online.axes 需要相互正交')
    return basis, d.site_xpos[site] - d.qpos[m.jnt_qposadr[joints]] @ basis


class _Track:
    def __init__(self, key, spec, bank, innovation):
        _fields(spec, key, 'channels max_speed ' + ('offset' if key == 'target' else 'clearance'))
        self.camera = VisionPoint(spec['channels'], bank)
        self.speed = real(spec['max_speed'], key + '.max_speed', 0)
        if key == 'target':
            self.offset = np.array(_vector(spec['offset'], 3, key + '.offset'))
        else:
            self.clearance = real(spec['clearance'], key + '.clearance', 1e-9)
        self.innovation = innovation
        self.history = deque(maxlen=12)
        self.velocity = np.zeros(3)

    def observe(self, now, samples):
        first = samples[self.camera.channels[0]]
        t = first['t']
        record = dict(seq=first['seq'], t=t)
        if any(not samples[k]['valid'] for k in self.camera.channels):
            return dict(record, status='missing')
        point = self.camera.point(samples)
        if point is None:
            return dict(record, status='vision_bounds')
        record['xyz'] = point.tolist()
        require(t <= now, '视觉采样时间超前')
        if self.history:
            last_t, last = self.history[-1]
            elapsed = t - last_t
            require(elapsed > 0, '视觉采样时序错误')
            residual = float(np.linalg.norm(point - last - elapsed * self.velocity))
            displacement = float(np.linalg.norm(point - last))
            bound = self.innovation + self.speed * elapsed
            record.update(innovation=residual, limit=self.innovation, displacement=displacement, bound=bound)
            if residual > self.innovation or displacement > bound:
                # 拒收点绝不刷新滤波历史。连续偏移不能靠重复出现变为可信测量。
                return dict(record, status='vision_jump')
            old_t, old = self.history[0]
            velocity = (point - old) / (t - old_t)
            norm = float(np.linalg.norm(velocity))
            self.velocity = velocity * (self.speed / norm) if norm > self.speed else velocity
        self.history.append((t, point))
        self.position = point + (now - t) * self.velocity
        return dict(record, status='ok', velocity=self.velocity.tolist(), now=self.position.tolist())


class Online:
    def __init__(self, plant, spec, bank, axes, corrections):
        _fields(spec, 'online', 'tool axes speed horizon tracking tolerance innovation',
                'target obstacles confirm')
        keys = spec['axes']
        require(isinstance(keys, list) and len(keys) in (2, 3) and
                all(isinstance(k, str) and k in axes and axes[k].mode == 'pid'
                    and k not in corrections for k in keys) and len(set(keys)) == len(keys),
                'online.axes 需要 2 或 3 个不同的位置驱动轴，且不与 corrections 共用')
        self.keys = tuple(keys)
        self.basis, self.origin = _frame(plant, name(spec['tool'], 'online.tool'), keys)
        self.dt = plant.dt
        speed = real(spec['speed'], 'online.speed', 1e-9, min(axes[k].speed for k in keys))
        horizon = real(spec['horizon'], 'online.horizon', self.dt, 10)
        self.window = Window(self.dt, [(axes[k].low, axes[k].high) for k in keys], speed, horizon)
        self.tracking = real(spec['tracking'], 'online.tracking', 1e-9)
        self.tolerance = real(spec['tolerance'], 'online.tolerance', 1e-9)
        innovation = real(spec['innovation'], 'online.innovation', 1e-9)
        self.confirm = _count(spec.get('confirm', 3), 'online.confirm', 1, 1000)
        obstacles = spec.get('obstacles', {})
        require(isinstance(obstacles, dict) and 'target' not in obstacles and len(obstacles) <= 8
                and (obstacles or 'target' in spec), 'online 需要 target 或 1 至 8 个障碍，target 为保留名')
        self.tracks = {name(k): _Track(k, row, bank, innovation) for k, row in obstacles.items()}
        if 'target' in spec:
            self.tracks['target'] = _Track('target', spec['target'], bank, innovation)
        require(len({obj.camera.target for obj in self.tracks.values()}) == len(self.tracks),
                'online 每个几何体只能跟踪一次')
        self.reference = self.goal = self.anchor = None
        self.previous = np.zeros(len(keys))
        self.fault = self.mode = None
        self.healthy = 0

    def _point(self, row):
        return np.array([row[k] for k in self.keys], dtype=float)

    def _decision(self, cmd, measured, bad, warming, info):
        now = cmd['t']
        # 只把随包到达的读数送入估计器。理想投影和射线命中信息仅供事后复核。
        samples = {k: {f: p[f] for f in ('seq', 't', 'status', 'valid', 'value')}
                   for k, p in cmd['samples'].items()}
        tracks = info['tracks'] = {k: obj.observe(now, samples) for k, obj in self.tracks.items()}
        error = info['error'] = float(np.linalg.norm(measured - self.reference))
        if bad:
            status = {k: samples[k]['status'] for k in bad}
            return dict(code='sensor_' + status[bad[0]], channels=status)
        if warming:
            return None
        for key, track in tracks.items():
            if track['status'] != 'ok':
                return dict(code=track['status'], object=key, channels=list(self.tracks[key].camera.channels))
        limit = self.tracking / 2 if self.fault and self.fault['code'] == 'tracking_error' else self.tracking
        if error > limit:
            return dict(code='tracking_error', actual=error, limit=limit)
        target = self.tracks.get('target')
        if target is None:
            goal = self._point(cmd['targets'])
            self.off_plane = 0.0
        else:
            world = target.position + target.offset - self.origin
            goal = self.basis @ world
            off_plane = float(np.linalg.norm(world - goal @ self.basis))
            info['off_plane'] = off_plane
            if off_plane > self.tolerance or (goal < self.window.low).any() or (goal > self.window.high).any():
                return dict(code='unreachable', goal=goal.tolist(), off_plane=off_plane)
            self.off_plane = off_plane
        info['goal'] = goal.tolist()
        obstacles = [(k, self.basis @ (obj.position - self.origin), self.basis @ obj.velocity,
                      obj.clearance + self.tracking) for k, obj in self.tracks.items() if k != 'target']
        candidate, info['path'] = self.window.route(self.reference, self.previous, goal, obstacles)
        if candidate is None:
            return dict(code='blocked', **info['path']['direct'])
        if info['path']['kind'] == 'direct':
            self.anchor = None
        elif self.anchor is None:
            self.anchor = now, measured
        elif now - self.anchor[0] >= self.window.horizon:
            travel = float(np.linalg.norm(measured - self.anchor[1]))
            minimum = self.window.speed * self.window.horizon * 0.1
            if travel < minimum:
                return dict(code='no_progress', actual=travel, minimum=minimum)
            self.anchor = now, measured
        self.goal = goal
        self.candidate = candidate
        return None

    def step(self, cmd, q, bad, warming):
        measured = self._point(q)
        if self.reference is None:
            self.reference = measured.copy()
        info = cmd['online'] = dict(measured=measured.tolist(), start=self.reference.tolist())
        cause = self._decision(cmd, measured, bad, warming, info)
        if cause:
            if not self.fault or self.fault['code'] != cause['code']:
                cmd['events'].append(dict(t=cmd['t'], code='diagnosed', cause=cause))
            self.fault, self.healthy = cause, 0
        elif self.fault and not warming:
            self.healthy += 1
            info['healthy'] = self.healthy
            if self.healthy >= self.confirm:
                info['resolved'] = self.fault
                self.fault = None
        if self.fault or warming:
            self.previous.fill(0)
            info.update(mode='hold' if self.fault else 'warming', diagnosis=self.fault)
        else:
            self.previous = (self.candidate - self.reference) / self.dt
            self.reference = self.candidate
            info['mode'] = info['path']['kind']
            if self.mode != info['mode']:
                cmd['events'].append(dict(t=cmd['t'], code='online_path', mode=info['mode'],
                                          direct=info['path']['direct']))
        self.mode = info['mode']
        return self.fault

    def apply(self, corrected):
        corrected.update(zip(self.keys, self.reference.tolist()))

    def finish(self, state):
        if self.goal is None or self.mode in ('hold', 'warming'):
            return dict(code='online_incomplete', t=state['t'], reason='在线目标尚未确认')
        measured = self._point(state['q'])
        for code, expected, limit, normal in [('tracking_error', self.reference, self.tracking, 0),
                                             ('online_incomplete', self.goal, self.tolerance, self.off_plane)]:
            error = float(np.hypot(np.linalg.norm(measured - expected), normal))
            if error > limit:
                return dict(code=code, t=state['t'], reason='末步实测位置偏差超限',
                            actual=error, limit=limit, measured=measured.tolist(), goal=expected.tolist())
