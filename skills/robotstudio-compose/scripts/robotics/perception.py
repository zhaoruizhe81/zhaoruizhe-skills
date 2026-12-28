"""闭环仿真的轴测量、单束测距与针孔相机。采样、故障和传输延迟共用物理时钟。"""

import math
import random
from collections import deque

import numpy as np
from planning import require

from .assembly import _fields, _vector, matrix
from .behaviors import name, real

_AXIS = {'position': 'q', 'velocity': 'v', 'effort': 'effort', 'torque': 'effort', 'force': 'force'}
_COMMON = 'required noise bias seed delay max_age faults'


def _count(n, field, lo=0, hi=1_000_000):
    require(type(n) is int and lo <= n <= hi, f'{field} 需要 {lo} 至 {hi} 的整数')
    return n


def _faults(rows, label):
    require(isinstance(rows, list) and len(rows) <= 64, f'{label}.faults 最多 64 段')
    pending = deque()
    for row in rows:
        offset = isinstance(row, dict) and row.get('kind') == 'offset'
        _fields(row, label + '.faults', 'kind start steps' + (' value' if offset else ''))
        require(row['kind'] in ('drop', 'stuck', 'offset'), f'{label} 未知故障')
        delta = real(row['value'], label + '.offset') if offset else 0
        require(not offset or delta != 0, f'{label}.offset 需要非零偏移')
        start = _count(row['start'], label + '.start')
        end = start + _count(row['steps'], label + '.steps', 1)
        require(not pending or start >= pending[-1][1], f'{label} 故障需按起点排序且互不重叠')
        pending.append((start, end, row['kind'], delta))
    return pending


class _Channel:
    def __init__(self, label, row, plant):
        _fields(row, label, 'kind', _COMMON + ' axis tool pose range target size fovy component')
        self.kind = row['kind']
        require(isinstance(self.kind, str), f'{label}.kind 需要字符串')
        self.required = row.get('required', True)
        require(type(self.required) is bool, f'{label}.required 需要布尔值')
        self.noise = real(row.get('noise', 0), label + '.noise', 0)
        self.bias = real(row.get('bias', 0), label + '.bias')
        seed = _count(row.get('seed', 0), label + '.seed', hi=2**32 - 1)
        self.random = random.Random(f'{label}/{seed}')
        self.delay = _count(row.get('delay', 0), label + '.delay', hi=10_000)
        self.max_age = real(row.get('max_age', self.delay * plant.dt), label + '.max_age', 0)
        self.faults = _faults(row.get('faults', []), label)
        self.queue = deque()
        self.last = None
        self.axis = None
        if self.kind in _AXIS:
            import mujoco as mj

            _fields(row, label, 'kind axis', _COMMON)
            self.axis = name(row['axis'], label + '.axis')
            model = plant.model
            try:
                joint = model.joint(self.axis).id
            except KeyError as exc:
                raise ValueError(f'{label} 未知轴 {self.axis}') from exc
            hinge = model.jnt_type[joint] == mj.mjtJoint.mjJNT_HINGE
            require(hinge or model.jnt_type[joint] == mj.mjtJoint.mjJNT_SLIDE, f'{label} 需要单轴关节')
            require(self.kind != 'torque' or hinge, f'{label} 力矩通道需要旋转轴')
            return
        require(self.kind in ('vision', 'distance'), f'{label} 未知传感器类型')
        vision = self.kind == 'vision'
        fields = _COMMON + ' tool pose range'
        if vision:
            _fields(row, label, 'kind target', fields + ' size fovy component')
        else:
            _fields(row, label, 'kind', fields + ' target')
        self.tool = row.get('tool')
        if 'tool' in row:
            name(self.tool, label + '.tool')
            try:
                plant.model.site(self.tool)
            except KeyError as exc:
                raise ValueError(f'{label} 未知工具 {self.tool}') from exc
        self.pose = matrix(row.get('pose', [0] * 6))
        self.near, self.far = _vector(row.get('range', [0, 10]), 2, label + '.range')
        require(0 <= self.near < self.far, f'{label} 量程应非负递增')
        self.target = None
        if 'target' in row:
            target = row['target']
            require(isinstance(target, str) and target, f'{label}.target 需要几何体名称')
            try:
                self.target = plant.model.geom(target).id
            except KeyError as exc:
                raise ValueError(f'{label} 未知几何体 {target}') from exc
        if vision:
            size = row.get('size', [640, 480])
            require(isinstance(size, list) and len(size) == 2, f'{label}.size 需要宽和高')
            self.width, self.height = (_count(n, label + '.size', 1, 16384) for n in size)
            angle = real(row.get('fovy', math.pi / 3), label + '.fovy', 1e-5, math.pi - 1e-5)
            self.focal = self.height / (2 * math.tan(angle / 2))
            self.component = row.get('component', 'u')
            require(self.component in ('u', 'v', 'depth'), f'{label}.component 应为 u、v 或 depth')

    def _measure(self, plant, state):
        if self.axis is not None:
            return 'ok', state[_AXIS[self.kind]][self.axis], {}

        import mujoco as mj

        frame = self.pose if self.tool is None else matrix(state['tools'][self.tool]) @ self.pose
        origin, direction = frame[:3, 3], frame[:3, 2]
        model, data = plant.model, plant.data
        extra = {}
        if self.kind == 'vision':
            delta = data.geom_xpos[self.target] - origin
            x, y, z = (frame[:3, :3].T @ delta).tolist()
            if z <= 0 or not self.near <= z <= self.far:
                return 'out_of_range', None, {}
            u = self.width / 2 + self.focal * x / z
            v = self.height / 2 + self.focal * y / z
            if not (0 <= u < self.width and 0 <= v < self.height):
                return 'out_of_view', None, {}
            direction = delta / math.hypot(*delta)
            extra = dict(u=u, v=v, depth=z)

        # 始终先求全场首交点。量程外的前景和传感器自己的支架也会挡光。
        hit = np.empty(1, dtype=np.int32)
        distance = mj.mj_ray(model, data, origin, direction, None, True, -1, hit)
        if distance < 0:
            return 'no_hit', None, {}
        geom = model.geom(int(hit[0])).name
        if self.target is not None and hit[0] != self.target:
            return 'occluded', None, dict(hit=geom)
        if self.kind == 'distance':
            if not self.near <= distance <= self.far:
                return 'out_of_range', None, dict(hit=geom)
            return 'ok', distance, dict(hit=geom)
        return 'ok', extra[self.component], dict(hit=geom, projection=extra)

    def sample(self, plant, state, tick):
        now = state['t']
        if self.faults and tick >= self.faults[0][1]:
            self.faults.popleft()
        fault = self.faults[0][2] if self.faults and tick >= self.faults[0][0] else None
        # 每通道每拍独立消耗一次噪声，插入故障不会改变后续采样的随机序列。
        noise = self.random.gauss(0, self.noise) if self.noise else 0.0
        if fault in ('drop', 'stuck'):
            packet = dict(seq=tick, t=now, status=fault, valid=False, value=None)
            if fault == 'stuck' and self.last is not None:
                packet.update(self.last)
        else:
            try:
                status, raw, extra = self._measure(plant, state)
                value = None if raw is None else float(real(raw, self.kind, -1e12, 1e12) + self.bias + noise)
                # 未自报错的偏移故障保留正常状态码与时间戳。
                if fault == 'offset' and value is not None:
                    value += self.faults[0][3]
            except (KeyError, TypeError, ValueError, ArithmeticError):
                status, value, extra = 'invalid', None, {}
            packet = dict(seq=tick, t=now, status=status, valid=status == 'ok', value=value, **extra)
            if packet['valid']:
                self.last = dict(seq=tick, t=now, value=value)
        self.queue.append(packet)
        if len(self.queue) <= self.delay:
            return dict(seq=None, t=None, age=None, status='warming', valid=False, value=None)
        packet = self.queue.popleft()
        packet['age'] = now - packet['t']
        if packet['valid'] and packet['age'] > self.max_age + 1e-9:
            packet.update(valid=False, status='stale')
        return packet


class Bank:
    """按物理步采集全组传感器，返回本步到达的包。采样的模型和状态须处于同一时刻。"""

    def __init__(self, plant, sensors):
        require(isinstance(sensors, dict) and len(sensors) <= 32, 'sensors 需要至多 32 路传感器')
        self.plant = plant
        self.channels = {name(k, '传感器'): _Channel(k, row, plant) for k, row in sensors.items()}
        require(sum(c.delay for c in self.channels.values()) <= 32_000, '传感器延迟队列过大')
        self.tick = 0

    def sample(self, state):
        packets = {k: c.sample(self.plant, state, self.tick) for k, c in self.channels.items()}
        self.tick += 1
        return packets


class VisionPoint:
    """固定相机的三路同步标量反投影。只保留标定值，不持有采样器和模型。"""

    def __init__(self, channels, bank):
        require(isinstance(channels, list) and len(channels) == 3 and
                all(isinstance(k, str) and k in bank.channels for k in channels),
                'channels 需要三路已声明的视觉传感器')
        self.channels = tuple(channels)
        group = [bank.channels[k] for k in channels]
        for c, component in zip(group, ('u', 'v', 'depth')):
            require(c.kind == 'vision' and c.tool is None and c.component == component and c.required,
                    'channels 需依序绑定 required=true 的固定相机 u、v、depth')
        first = group[0]
        for field in ('target', 'delay', 'width', 'height', 'focal', 'near', 'far'):
            require(all(getattr(c, field) == getattr(first, field) for c in group),
                    f'视觉通道 {field} 不一致')
        require(all((c.pose == first.pose).all() for c in group), '视觉通道 pose 不一致')
        self.target = first.target
        self.pose = first.pose.copy()
        self.width, self.height, self.focal = first.width, first.height, first.focal
        self.near, self.far = first.near, first.far

    def point(self, samples):
        packets = [samples[k] for k in self.channels]
        first = packets[0]
        require(all(p['valid'] and (p['seq'], p['t']) == (first['seq'], first['t'])
                    for p in packets), '视觉通道缺失或采样时刻不一致')
        u, v, z = (p['value'] for p in packets)
        if not (0 <= u < self.width and 0 <= v < self.height and z > 0 and self.near <= z <= self.far):
            return None
        local = [(u - self.width / 2) * z / self.focal, (v - self.height / 2) * z / self.focal, z]
        return self.pose[:3, :3] @ local + self.pose[:3, 3]
