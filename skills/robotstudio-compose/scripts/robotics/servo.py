"""物理步伺服。只返回限幅后的驱动力，不写位置、速度或仿真时钟。"""

import math

import numpy as np
from planning import require

from .assembly import _fields, _number
from .behaviors import name, real
from .perception import Bank, _count


def _clip(x, bound):
    return max(-bound, min(bound, x))


def _feedback(bank, key):
    require(isinstance(key, str) and key in bank.channels, f'未知传感器 {key}')
    channel = bank.channels[key]
    require(channel.required, f'反馈传感器 {key} 必须 required=true')
    return channel


class _Axis:
    def __init__(self, key, model, row, bank):
        import mujoco as mj

        try:
            j, motor = model.joint(key).id, model.actuator(key).id
        except KeyError as exc:
            raise ValueError(f'未知驱动轴或电机 {key}') from exc
        hinge = model.jnt_type[j] == mj.mjtJoint.mjJNT_HINGE
        require(hinge or model.jnt_type[j] == mj.mjtJoint.mjJNT_SLIDE, f'{key} 需要单轴关节')
        require(model.actuator_trnid[motor, 0] == j and model.actuator_gear[motor, 0] == 1,
                f'{key} 需要同名直接驱动电机')
        self.dof = int(model.jnt_dofadr[j])
        self.low, self.high = model.jnt_range[j].tolist() if model.jnt_limited[j] else (-math.inf, math.inf)
        self.speed = float(model.jnt_user[j, 0]) if model.nuser_jnt else (4.0 if hinge else 1.0)
        require(isinstance(row, dict), f'servo.axes.{key} 需要对象')
        self.mode = row.get('mode', 'pid')
        fields = 'mode limit'
        if self.mode == 'pid':
            _fields(row, key, '', fields + ' kp kd ki i_limit')
        elif self.mode == 'impedance':
            _fields(row, key, 'stiffness damping', fields + ' inertia sensor')
            require(('sensor' in row) == ('inertia' in row), f'{key} 虚拟惯量与力传感器应成对指定')
            self.stiffness = real(row['stiffness'], key + '.stiffness', 1e-12, 1e9)
            self.damping = real(row['damping'], key + '.damping', 0)
            self.inertia = real(row['inertia'], key + '.inertia', 1e-12) if 'inertia' in row else None
        elif self.mode == 'force':
            _fields(row, key, 'sensor target', fields + ' kp kd ki i_limit travel')
            self.goal = real(row['target'], key + '.target')
            self.travel = real(row.get('travel', 0.5 if hinge else 0.05), key + '.travel', 1e-12)
        else:
            raise ValueError(f'{key} 未知伺服模式')
        if 'sensor' in row:
            ch = _feedback(bank, row['sensor'])
            require(ch.kind == 'force' and ch.axis == key, f'{key} 需要同轴接触力或力矩反馈')
            self.sensor = row['sensor']

        self.limit = real(row.get('limit', 1e6), key + '.limit', 1e-12)
        if model.actuator_forcelimited[motor]:
            low, high = model.actuator_forcerange[motor].tolist()
            self.limit = min(self.limit, -low, high)
        if model.actuator_ctrllimited[motor]:
            low, high = model.actuator_ctrlrange[motor].tolist()
            self.limit = min(self.limit, -low, high)
        require(self.limit > 0, f'{key} 需要双向限力电机')
        self.kp = real(row['kp'], key + '.kp', 0, 1e9) if 'kp' in row else None
        self.kd = real(row['kd'], key + '.kd', 0, 1e9) if 'kd' in row else None
        self.ki = real(row.get('ki', 0), key + '.ki', 0, 1e9)
        self.i_limit = real(row.get('i_limit', self.limit), key + '.i_limit', 0)
        self.integral = 0.0
        self.previous = None

    def control(self, target, q, v, samples, dt, holding):
        # 返回期望加速度、直接力项与控制误差。自动增益经 M(q) 换算，显式增益用力单位。
        omega = min(140.0, 0.2 / dt)
        error = target - q
        if holding:
            self.previous = None
            self.integral = 0.0
            return self._tracking(error, q, v, 0, omega, dt), 0.0, error
        rate = 0.0 if self.previous is None else _clip((target - self.previous) / dt, self.speed)
        self.previous = target
        if self.mode == 'pid' and self.kp is None and self.kd is None:
            return self._tracking(error, q, v, rate, omega, dt), 0.0, error
        if self.mode == 'impedance':
            spring = self.stiffness * error + self.damping * (rate - v)
            if self.inertia is None:
                return 0.0, spring, error
            external = samples[self.sensor]['value']
            return (spring + external) / self.inertia, -external, error
        if self.mode == 'force':
            # 外力作用于本轴；要增加负向反力，电机需沿正向施力。
            error = samples[self.sensor]['value'] - self.goal
            effort = -self.goal + (0.2 if self.kp is None else self.kp) * error
            rate = 0.0
            acceleration = 0.0
        elif self.kp is None:
            acceleration, effort = omega**2 * error, 0.0
        else:
            acceleration, effort = 0.0, self.kp * error
        if self.kd is None:
            acceleration += 2 * omega * (rate - v)
        else:
            effort += self.kd * (rate - v)
        return acceleration, effort, error

    def _tracking(self, error, q, v, rate, omega, dt):
        # 以半隐式步末速度约束默认伺服。接近两端时提前降速，硬限位仍由本体实测。
        desired = v + (omega**2 * error + 2 * omega * (rate - v)) * dt
        desired = _clip(desired, self.speed)
        desired = max((self.low - q) * omega / 2, min((self.high - q) * omega / 2, desired))
        return (desired - v) / dt

    def apply(self, effort, error, dt):
        new = _clip(self.integral + self.ki * error * dt, self.i_limit)
        # 饱和时允许积分退回，不允许继续推向饱和端。
        if abs(effort + new) <= self.limit or (effort + new) * (new - self.integral) <= 0:
            self.integral = new
        raw = _number(effort + self.integral, '控制力')
        return raw, _clip(raw, self.limit)


class _Correction:
    def __init__(self, row, bank, axes):
        _fields(row, 'correction', 'axis sensor target gain limit rate', 'mode')
        self.axis = name(row['axis'], 'correction.axis')
        require(self.axis in axes and axes[self.axis].mode != 'force', '轨迹修正需要位置或阻抗轴')
        self.sensor = row['sensor']
        _feedback(bank, self.sensor)
        self.target = real(row['target'], 'correction.target')
        self.gain = real(row['gain'], 'correction.gain')
        require(self.gain != 0, 'correction.gain 需要非零值')
        self.limit = real(row['limit'], 'correction.limit', 1e-12)
        self.rate = real(row['rate'], 'correction.rate', 1e-12)
        self.mode = row.get('mode', 'proportional')
        require(self.mode in ('proportional', 'integral'), '未知修正模式')
        self.offset = 0.0

    def update(self, axis, target, samples, dt):
        delta = self.gain * (samples[self.sensor]['value'] - self.target)
        step = delta * dt if self.mode == 'integral' else delta - self.offset
        offset = _clip(self.offset + _clip(step, self.rate * dt), self.limit)
        corrected = max(axis.low, min(axis.high, target + offset))
        self.offset = corrected - target
        return corrected


class Loop:
    """逐拍读取状态与原始参考，计算反馈、修正、恢复或锁停。实例只供一次运行使用。"""

    def __init__(self, plant, drives, spec, sensors):
        _fields(spec, 'servo', '', 'axes corrections recovery online')
        require(isinstance(drives, (tuple, list)) and all(isinstance(k, str) for k in drives)
                and len(set(drives)) == len(drives), 'drives 需要不重复的驱动轴名')
        self.plant = plant
        self.dt = real(plant.dt, 'dt', 1e-9, 1)
        self.bank = Bank(plant, sensors)
        rows = spec.get('axes', {})
        require(isinstance(rows, dict) and rows.keys() <= set(drives), 'servo.axes 仅能配置驱动轴')
        self.axes = {k: _Axis(k, plant.model, rows.get(k, {}), self.bank) for k in drives}
        self.acceleration = np.zeros(plant.model.nv)
        self.inertia_force = np.empty(plant.model.nv)
        rules = spec.get('corrections', [])
        require(isinstance(rules, list) and len(rules) <= len(drives), '每驱动轴至多一条轨迹修正')
        self.corrections = {}
        for row in rules:
            rule = _Correction(row, self.bank, self.axes)
            require(rule.axis not in self.corrections, f'{rule.axis} 重复轨迹修正')
            self.corrections[rule.axis] = rule
        self.online = None
        if 'online' in spec:
            from .online import Online

            self.online = Online(plant, spec['online'], self.bank, self.axes, self.corrections)
        recovery = spec.get('recovery', {'steps': 0, 'attempts': 0})
        _fields(recovery, 'recovery', 'steps attempts')
        self.max_steps = _count(recovery['steps'], 'recovery.steps')
        self.max_attempts = _count(recovery['attempts'], 'recovery.attempts')
        self.phase = 'active'
        self.attempts = self.steps = 0
        self.hold = None
        self.failure = None
        self.last_t = None
        self.status = {}

    @property
    def recovering(self):
        return self.phase in ('warming', 'recovering')

    @property
    def recovery(self):
        return dict(state=self.phase, attempts=self.attempts, steps=self.steps)

    def _finish(self, out):
        out.update(recovering=self.recovering, recovery=self.recovery,
                   failure=None if self.failure is None else self.failure.copy())
        return out

    def _stop(self, out, code, reason, **details):
        self.phase = 'stopped'
        self.failure = dict(code=code, reason=reason, **details)
        self.failure.setdefault('t', out['t'])
        out['events'].append(dict(t=self.failure['t'], code='stopped', cause=code))
        return self._finish(out)

    def _monitor(self, out, q):
        events, now = out['events'], out['t']
        bad, warming = [], []
        for key, packet in out['samples'].items():
            status = packet['status']
            if status != self.status.get(key, 'ok'):
                events.append(dict(t=now, code='sensor', sensor=key, status=status))
            self.status[key] = status
            if self.bank.channels[key].required and not packet['valid']:
                (warming if status == 'warming' else bad).append(key)
        diagnosis = self.online.step(out, q, bad, warming) if self.online else None
        if bad or diagnosis:
            detail = dict(sensors=bad)
            reason = f'必需传感器失效 {bad}'
            timeout = f'传感器恢复超时 {bad}'
            if diagnosis:
                detail['diagnosis'] = diagnosis
                reason = f"在线控制故障 {diagnosis['code']}"
                timeout = f"在线控制恢复超时 {diagnosis['code']}"
            if self.phase != 'recovering':
                if self.attempts >= self.max_attempts or not self.max_steps:
                    code = 'sensor_failure' if bad else 'online_failure'
                    return self._stop(out, 'recovery_limit' if self.attempts else code, reason, **detail)
                self.attempts += 1
                self.steps = 0
                self.phase = 'recovering'
                events.append(dict(t=now, code='recovery_started', attempt=self.attempts, **detail))
            if self.steps >= self.max_steps:
                return self._stop(out, 'recovery_timeout', timeout, **detail)
            self.steps += 1
        elif warming:
            self.phase = 'warming'
        else:
            if self.recovering:
                events.append(dict(t=now, code='recovered' if self.attempts else 'ready'))
                if self.online and 'resolved' in out['online']:
                    events[-1]['diagnosis'] = out['online']['resolved']
            self.phase = 'active'
            self.hold = None
            self.steps = 0
        if self.recovering and self.hold is None:
            self.hold = q.copy()

    def check_online(self, state):
        """扫描结束时用最后一次实际积分结果核对在线轨迹与目标。"""
        if self.online:
            return self.online.finish(state)

    def check_travel(self, state, targets):
        """用本步原始目标检查力控行程。只读快照，供步首和积分后共用。"""
        for key, axis in self.axes.items():
            if axis.mode != 'force':
                continue
            q = _number(state['q'][key], key + '.q')
            target = _number(targets[key], key + '.target')
            actual = abs(q - target)
            if actual > axis.travel:
                return dict(code='force_travel', reason=f'{key} 力控超过允许搜索行程', axis=key,
                            t=_number(state['t'], 't'), actual=actual, limit=axis.travel)
        return None

    def step(self, state, targets):
        """只消费本拍到达的样本。failure 锁存后所有驱动返回零，调用方应立即结束积分。"""
        import mujoco as mj

        out = dict(t=self.last_t or 0.0, efforts=dict.fromkeys(self.axes, 0.0), targets={},
                   corrected={}, samples={}, events=[], axes={})
        if self.failure is not None:
            return self._finish(out)
        try:
            now = out['t'] = _number(state['t'], 't')
            if state.get('failure') is not None:
                return self._stop(out, **state['failure'])
            if self.last_t is not None and abs(now - self.last_t - self.dt) > 1e-9:
                return self._stop(out, 'clock', '伺服采样需逐物理步推进')
            self.last_t = now
            require(isinstance(targets, dict) and targets.keys() == self.axes.keys(), '目标需逐一覆盖驱动轴')
            q, v, bias = ({k: _number(state[field][k], k + '.' + field) for k in self.axes}
                          for field in ('q', 'v', 'bias'))
            for k, axis in self.axes.items():
                target = _number(targets[k], k + '.target')
                require(axis.low - 1e-9 <= target <= axis.high + 1e-9, f'{k} 目标超出关节行程')
                out['targets'][k] = target
            out['samples'] = self.bank.sample(state)
            failure = self._monitor(out, q)
            if failure:
                return failure
            corrected = out['corrected'] = (self.hold or out['targets']).copy()
            if self.online:
                self.online.apply(corrected)
            if not self.recovering:
                for k, rule in self.corrections.items():
                    corrected[k] = rule.update(self.axes[k], corrected[k], out['samples'], self.dt)
            failure = self.check_travel(state, out['targets'])
            if failure:
                return self._stop(out, **failure)
            local = {}
            for k, axis in self.axes.items():
                acc, effort, error = axis.control(corrected[k], q[k], v[k], out['samples'],
                                                  self.dt, self.recovering)
                self.acceleration[axis.dof] = _number(acc, k + '.acceleration')
                local[k] = (effort + bias[k], error)

            # 单次矩阵乘法保留驱动轴间惯性耦合；自由负载和从动轴不写入加速度指令。
            mj.mj_mulM(self.plant.model, self.plant.data, self.inertia_force, self.acceleration)
            efforts = {}
            for k, axis in self.axes.items():
                effort, error = local[k]
                total = effort + float(self.inertia_force[axis.dof])
                raw, efforts[k] = axis.apply(total, 0.0 if self.recovering else error, self.dt)
                out['axes'][k] = dict(mode='hold' if self.recovering else axis.mode, error=error,
                                      integral=axis.integral, raw=raw, limit=axis.limit,
                                      saturated=abs(raw) > axis.limit)
            out['efforts'] = efforts
            return self._finish(out)
        except (ValueError, KeyError, TypeError, ArithmeticError) as exc:
            return self._stop(out, 'servo_input', str(exc))
