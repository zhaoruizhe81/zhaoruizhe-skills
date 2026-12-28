"""v3 装配的受力积分器。初态和每个物理步末都采集当前构型的接触与驱动力。"""

import math
from copy import deepcopy

import numpy as np
from planning import require

from .assembly import _number, pose
from .assembly_mj import _world
from .rigid_model import Physics


class Plant:
    """输入独立电机的 N 或 N·m，输出世界位姿和全轴测量值。首错锁存。"""

    def __init__(self, a, obstacles, spec, *, transmissions=(), drives=None, transform=None, compliance=None):
        try:
            import mujoco as mj
        except ImportError as exc:
            raise ValueError('刚体动力学需要安装 mujoco') from exc
        self._mj = mj
        self._compliance = compliance
        self._p = p = Physics(a, obstacles, spec, transmissions, drives, compliance)
        self.dt = p.dt
        self.xml = p.xml if transform is None else transform(p.xml)
        try:
            self.model = m = mj.MjModel.from_xml_string(self.xml)
            self.data = mj.MjData(m)
        except mj.FatalError as exc:
            raise ValueError(f'MuJoCo 刚体模型编译失败 {exc}') from exc
        cells = 0 if compliance is None else len(compliance.cells)
        require(m.nu == len(p.motors) and m.neq >= len(p.ratios) and m.nv == len(a.names) + 6 * len(p.loads) + cells,
                'MJCF 驱动、传动或自由度与装配不符')
        self._names = tuple(a.names)
        self._limits = dict(zip(a.names, a.limits))
        self._speeds = dict(zip(a.names, a.speeds))
        # 分叉树按 XML 深度优先编译。关节、自由度与执行器各自按名字寻址。
        ids = [m.joint(k).id for k in self._names]
        self._pos, self._dof = m.jnt_qposadr[ids], m.jnt_dofadr[ids]
        self._act = {k: m.actuator(k).id for k in p.motors}
        self._sites = {k: m.site(k).id for k in a.spec['tools']}
        self._loads = [m.body(f'load/{k}').id for k in p.loads]
        self._geoms = [m.geom(i).name for i in range(m.ngeom)]
        p.check_friction(m, self._geoms)
        if compliance is not None:
            compliance.bind(m)
        self._tick = 0
        self._failure = None
        self._frame = None
        self._observe()

    def _fail(self, code, reason, **details):
        if self._failure is None:
            self._failure = dict(code=code, reason=reason, t=self._tick * self.dt, **details)

    def _contacts(self):
        mj, m, d, p = self._mj, self.model, self.data, self._p
        rows = []
        generalized = np.zeros(m.nv)
        if d.ncon:
            # 从 Jᵀλ 中剔除关节限位、干摩擦、传动等非接触约束，兼容稀疏雅可比。
            forces = d.efc_force.copy()
            forces[d.efc_type < int(mj.mjtConstraint.mjCNSTR_CONTACT_FRICTIONLESS)] = 0
            if d.nefc:
                mj.mj_mulJacTVec(m, d, generalized, forces)
        wrench = np.empty(6)
        for i, c in enumerate(d.contact):
            names = [self._geoms[c.geom1], self._geoms[c.geom2]]
            a, b = (p.owners[k] for k in names)
            allowed = frozenset((a, b)) in p.allowed
            # 两个固定件仍可能产生无约束行的几何接触，此时力为零。
            if c.efc_address < 0:
                wrench.fill(0)
            else:
                mj.mj_contactForce(m, d, i, wrench)
            basis = c.frame.reshape(3, 3)
            normal = float(wrench[0])
            shear = wrench[1:3] @ basis[1:]
            total = shear + normal * basis[0]
            mu = p.mixed(*names)
            actual = c.friction[:2].tolist() if c.dim > 1 else [0.0, 0.0]
            depth = max(0.0, -float(c.dist))
            cap = mu * normal
            if not all(map(math.isfinite, (*total, *shear, *c.pos, normal, c.dist, *actual, cap))):
                raise FloatingPointError('接触数据非有限')
            rows.append(dict(a=a, b=b, geoms=names, point=c.pos.tolist(), normal=normal,
                             force=total.tolist(), friction=shear.tolist(), mu=mu,
                             depth=depth, allowed=allowed))
            if not allowed:
                self._fail('contact', f'禁止接触 {a} 与 {b}', **rows[-1])
            elif depth > p.depth + 1e-12:
                self._fail('penetration', f'{a} 与 {b} 穿入过深', **rows[-1], limit=p.depth)
            elif c.dim != (3 if mu else 1) or actual != [mu, mu]:
                self._fail('friction', f'{a} 与 {b} 接触摩擦混合不符', **rows[-1],
                           actual_mu=actual, dimension=int(c.dim))
            # 旋转到世界系只留相对乘积的舍入量。固定的牛顿余量会吞掉微小载荷的整个摩擦锥。
            elif normal < 0 or math.hypot(*shear) > cap + (16 * math.ulp(cap) if cap else 0):
                self._fail('friction', f'{a} 与 {b} 接触力超出摩擦锥', **rows[-1])
        return rows, generalized

    def _measure(self):
        d = self.data
        contacts, force = self._contacts()
        for values in (d.qpos, d.qvel, d.qacc, d.qfrc_bias, d.actuator_force, d.qfrc_actuator, force):
            if not np.isfinite(values).all():
                raise FloatingPointError('关节或负载状态非有限')

        def axes(vector, indices=self._dof):
            return dict(zip(self._names, vector[indices].tolist()))

        q = axes(d.qpos, self._pos)
        v = axes(d.qvel)
        effort = axes(d.qfrc_actuator)
        for key in self._names:
            lo, hi = self._limits[key]
            if not lo - 1e-8 <= q[key] <= hi + 1e-8:
                self._fail('limit', f'{key} 超出行程', joint=key, actual=q[key], limits=[lo, hi])
            speed = self._speeds[key]
            if abs(v[key]) > speed * (1 + 1e-6) + 1e-9:
                self._fail('speed', f'{key} 超速', joint=key, actual=v[key], speed=speed)
        for key, i in self._act.items():
            limit = self._p.motors[key]['limit']
            actual, command = float(d.actuator_force[i]), float(d.ctrl[i])
            if (abs(actual) > limit or abs(effort[key]) > limit or abs(actual - command) > 1e-9
                    or abs(effort[key] - actual) > 1e-9):
                self._fail('effort', f'{key} 电机实测输出异常', joint=key, actual=actual,
                           generalized=effort[key], command=command, limit=limit)
        error = {}
        for dst, (src, ratio, offset) in self._p.ratios.items():
            expected = ratio * q[src] + offset
            error[dst] = q[dst] - expected
            if not math.isfinite(error[dst]):
                raise FloatingPointError('传动误差非有限')
            if abs(error[dst]) > self._p.tolerance:
                self._fail('transmission', f'{src} 到 {dst} 传动偏差超限', joint=dst,
                           actual=q[dst], expected=expected, error=error[dst], tolerance=self._p.tolerance)
        sites = _world(d.site_xpos, d.site_xmat)
        loads = _world(d.xpos[self._loads], d.xmat[self._loads])
        state = dict(t=self._tick * self.dt, q=q, v=v, bias=axes(d.qfrc_bias), effort=effort,
                     force=axes(force), transmission_error=error, contacts=contacts,
                     tools={k: pose(sites[i]) for k, i in self._sites.items()},
                     loads=dict(zip(self._p.loads, map(pose, loads))))
        if self._compliance is not None:
            state['compliance'] = self._compliance.measure(d, force, state, self._fail)
        return state

    def _observe(self):
        d = self.data
        try:
            # mj_step 后 d.contact、site_xpos 等仍属于步首，按新构型重新求力。
            self._mj.mj_forward(self.model, d)
            if any(d.warning.number):
                self._fail('warning', 'MuJoCo 引擎警告', warnings=d.warning.number.tolist())
            if not math.isclose(d.time, self._tick * self.dt, rel_tol=1e-9, abs_tol=1e-10):
                self._fail('clock', 'MuJoCo 积分时钟异常')
            self._frame = self._measure()
        except (self._mj.FatalError, ArithmeticError, ValueError) as exc:
            if self._frame is None:
                raise ValueError(f'MuJoCo 初态求解失败 {exc}') from exc
            self._fail('engine', f'MuJoCo 状态求解失败 {exc}')

    def state(self):
        """独立快照。引擎数值失效时保留最后可读帧，failure.t 标明故障时刻。"""
        return deepcopy(dict(self._frame, failure=self._failure))

    def step(self, efforts):
        """恰好推进一个物理步。电机请求超限或已经停机时不再积分。"""
        if self._failure is not None:
            return self.state()
        require(isinstance(efforts, dict) and efforts.keys() == self._act.keys(),
                'efforts 必须逐一覆盖所有驱动轴')
        commands = {key: _number(efforts[key], key) for key in self._act}
        for key, value in commands.items():
            limit = self._p.motors[key]['limit']
            if abs(value) > limit:
                self._fail('effort', f'{key} 电机请求超限', joint=key, command=value, limit=limit)
                return self.state()
        for key, i in self._act.items():
            self.data.ctrl[i] = commands[key]
        try:
            self._mj.mj_step(self.model, self.data)
        except (self._mj.FatalError, ArithmeticError) as exc:
            self._fail('engine', f'MuJoCo 积分失败 {exc}')
            return self.state()
        self._tick += 1
        self._observe()
        return self.state()
