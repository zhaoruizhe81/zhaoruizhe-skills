"""Distributed pad cells, relative spring network and in-step measurements."""

import math
from decimal import Decimal

import numpy as np
from planning import require

from .assembly import _fields, _identifier, _vector, matrix
from .assembly_mj import _add
from .rigid_model import _scalar


class Fixture:
    def __init__(self, pads, grip, fit):
        self.coupon, self.domain = fit['coupon'], fit['domain']
        params = fit['parameters']
        self.k, self.c = params['stiffness_N_m'], params['damping_Ns_m']
        self.g, self.mu = params['coupling_N_m'], params['friction']
        self.depth = self.coupon['thickness_m']
        _fields(grip, 'grip', 'load tool from_s hold_s min_lift_m max_slip_m max_strain '
                'min_cells min_compression_m min_spread_m min_cell_N max_pad_N')
        self.load = _identifier(grip['load'], 'load')
        self.tool = _identifier(grip['tool'], 'tool')
        self.start = _scalar(grip['from_s'], 'from_s', 0, 600)
        self.hold = _scalar(grip['hold_s'], 'hold_s', 1e-6, 600)
        self.lift = _scalar(grip['min_lift_m'], 'min_lift_m', 1e-6, 100)
        self.slip = _scalar(grip['max_slip_m'], 'max_slip_m', 1e-9, self.lift)
        require(self.slip < self.lift, '允许滑移必须小于提升量')
        self.strain = _scalar(grip['max_strain'], 'max_strain', 1e-6, 0.5)
        limit = min(self.strain * self.depth, self.domain['compression_m'])
        self.minimum = _scalar(grip['min_compression_m'], 'min_compression_m', 1e-9, limit)
        self.spread = _scalar(grip['min_spread_m'], 'min_spread_m', 1e-9, limit)
        self.threshold = _scalar(grip['min_cell_N'], 'min_cell_N', 1e-9, self.domain['normal_N'])
        self.count = grip['min_cells']
        require(type(self.count) is int and 2 <= self.count <= 64, '每指需要 2 至 64 个承力单元')
        minimum_force = float(self.count * Decimal(str(self.threshold)))
        self.max_force = _scalar(grip['max_pad_N'], 'max_pad_N', minimum_force)
        require(isinstance(pads, list) and 2 <= len(pads) <= 8, '夹具需要 2 至 8 个指垫')
        self.pads, self.cells, self.edges = {}, [], []
        for pad in pads:
            _fields(pad, 'pad', 'link pose grid')
            key = _identifier(pad['link'], 'link')
            require(key not in self.pads, '每连杆只允许一个指垫')
            pose = _vector(pad['pose'], 6, key + '.pose')
            grid = pad['grid']
            require(isinstance(grid, list) and len(grid) == 2
                    and all(type(n) is int and 1 <= n <= 8 for n in grid)
                    and self.count <= math.prod(grid), '指垫网格须能容纳规定的承力单元数')
            start = len(self.cells)
            ny, nz = grid
            for z in range(nz):
                for y in range(ny):
                    i = len(self.cells)
                    self.cells.append(f'cell/{key}/{y}/{z}')
                    if y:
                        self.edges.append((i - 1, i))
                    if z:
                        self.edges.append((i - ny, i))
            self.pads[key] = (pose, grid, slice(start, len(self.cells)))
        require(len(self.cells) <= 64, '夹具至多 64 个单元')
        self.peaks = dict(strain=0.0, contact_N=0.0, spring_error_N=0.0, balance_error_N=0.0,
                          geometry_error_m=0.0, slip_m=0.0, lift_m=0.0)
        self.holding = 0
        self.monitored = 0

    def mount(self, root, physics):
        self.dt = physics.dt
        self.start_tick = math.ceil(Decimal(str(self.start)) / Decimal(str(self.dt)))
        require(self.hold >= self.dt, '保持时间须覆盖至少一个物理步')
        require(self.load in physics.loads and physics.gravity[:2] == [0, 0] and physics.gravity[2] < 0,
                '夹持试验需要已声明的自由负载与沿负 Z 的重力')
        width, height, gap, mass = (self.coupon[k] for k in ('width_m', 'height_m', 'gap_m', 'mass_kg'))
        # 四邻域离散 Laplacian 的最大特征值不超过 8。约束最短本征周期的采样间隔。
        require(self.dt * math.sqrt((self.k + 8 * self.g) / mass) <= 0.5, '物理步长对单元刚度和质量过大')
        world = root.find('worldbody')
        for key, (pose, grid, indices) in self.pads.items():
            body = world.find(f".//body[@name='link/{key}']")
            require(body is not None and frozenset((key, self.load)) in physics.allowed,
                    f'{key} 需要已声明连杆和工件接触许可')
            frame = _add(body, 'frame', pos=pose[:3], euler=pose[3:])
            ny, nz = grid
            for i, name in enumerate(self.cells[indices]):
                y = (i % ny - (ny - 1) / 2) * (width + gap)
                z = (i // ny - (nz - 1) / 2) * (height + gap)
                # 接触面沿 +X，压缩为正。只把表皮做成碰撞实体，弹性层留作压缩行程。
                cell = _add(frame, 'body', name=name, pos=[0.875 * self.depth, y, z])
                _add(cell, 'joint', name=name, type='slide', axis=[-1, 0, 0], stiffness=self.k,
                     damping=self.c, springref=0, limited='false')
                _add(cell, 'geom', name=name, type='box', mass=mass, size=[self.depth / 8, width / 2, height / 2],
                     rgba=[0.15, 0.66, 0.5, 1])
        tendons = _add(root, 'tendon')
        for i, j in self.edges:
            spring = _add(tendons, 'fixed', name=f'edge/{i}/{j}', stiffness=self.g, springlength=0)
            _add(spring, 'joint', joint=self.cells[i], coef=1)
            _add(spring, 'joint', joint=self.cells[j], coef=-1)

    def bind(self, model):
        import mujoco as mj

        self.m, self.mj = model, mj
        joints = [model.joint(k).id for k in self.cells]
        self.qpos, self.dof = model.jnt_qposadr[joints], model.jnt_dofadr[joints]
        self.joints = joints
        self.geom = [model.geom(k).id for k in self.cells]
        bodies = model.geom_bodyid[self.geom]
        self.parent = model.body_parentid[bodies]
        self.rest = model.body_pos[bodies]
        self.index = {key: i for i, key in enumerate(self.cells)}
        require(self.tool in {model.site(i).name for i in range(model.nsite)}, '未知夹持工具')
        require((model.jnt_type[joints] == mj.mjtJoint.mjJNT_SLIDE).all()
                and (model.jnt_stiffness[joints] == self.k).all() and (model.dof_damping[self.dof] == self.c).all()
                and model.ntendon == len(self.edges) and (model.tendon_stiffness == self.g).all()
                and (model.body_mass[bodies] == self.coupon['mass_kg']).all(), '编译后的单元物性与标定不符')
        self.laplacian = np.zeros((len(joints), len(joints)))
        for i, j in self.edges:
            self.laplacian[i, i] += 1
            self.laplacian[j, j] += 1
            self.laplacian[i, j] = self.laplacian[j, i] = -1
        self.inertia = np.empty(model.nv)

    def _grip(self, state, pads, fail):
        tool = matrix(state['tools'][self.tool])
        load = state['loads'][self.load][:3]
        relative = tool[:3, :3].T @ (load - tool[:3, 3])
        if state['t'] == 0:
            self.initial = relative
            self.height = load[2]
        slip = math.dist(relative, self.initial)
        rise = load[2] - self.height
        self.peaks['lift_m'] = max(self.peaks['lift_m'], rise)
        if round(state['t'] / self.dt) >= self.start_tick:
            self.monitored += 1
            self.peaks['slip_m'] = max(self.peaks['slip_m'], slip)
            if slip > self.slip:
                fail('slip', '工件相对工具滑移超限', actual=slip, limit=self.slip)
            for key, row in pads.items():
                if row['active'] < self.count or row['spread_m'] < self.spread:
                    fail('grip', '指垫承力单元数或压缩差不足', pad=key, **row)
            if rise >= self.lift:
                self.holding += 1
                for c in state['contacts']:
                    if self.load in (c['a'], c['b']) and self.index.keys().isdisjoint(c['geoms']):
                        fail('support', '提升后工件仍接触指垫以外的实体', geoms=c['geoms'])
            else:
                self.holding = 0
        return slip, rise

    def measure(self, d, generalized, state, fail):
        q, v = d.qpos[self.qpos], d.qvel[self.dof]
        delta = self.laplacian @ q
        restoring = self.k * q + self.c * v + self.g * delta
        passive = d.qfrc_passive[self.dof]
        reaction = generalized[self.dof]
        axis = d.xaxis[self.joints]
        rest = d.xpos[self.parent] + np.einsum('ijk,ik->ij', d.xmat[self.parent].reshape(-1, 3, 3), self.rest)
        shift = d.geom_xpos[self.geom] - rest
        geometry = np.linalg.norm(shift - axis * q[:, None], axis=1)
        self.mj.mj_mulM(self.m, d, self.inertia, d.qacc)
        balance = self.inertia[self.dof] + d.qfrc_bias[self.dof] - passive - reaction
        normal = np.zeros(len(q))
        projected = np.zeros(len(q))
        for contact in state['contacts']:
            for side, geom in enumerate(contact['geoms']):
                if geom not in self.index:
                    continue
                i = self.index[geom]
                if self.load not in (contact['a'], contact['b']):
                    fail('support', '指垫接触非目标实体', geoms=contact['geoms'])
                normal[i] += contact['normal']
                projected[i] += (1 if side else -1) * (axis[i] @ contact['force'])
        strain = q / self.depth
        metrics = dict(strain=abs(strain), contact_N=normal, geometry_error_m=geometry,
                       spring_error_N=abs(passive + restoring),
                       balance_error_N=np.maximum(abs(balance), abs(projected - reaction)))
        for key, vector in metrics.items():
            peak = float(np.max(vector))
            if not math.isfinite(peak):
                raise FloatingPointError('单元状态非有限')
            self.peaks[key] = max(self.peaks[key], peak)
        for key, vector, upper in [('strain', abs(strain), self.strain), ('geometry_error_m', geometry, 1e-10),
                                   ('spring_error_N', metrics['spring_error_N'], 1e-8),
                                   ('balance_error_N', metrics['balance_error_N'], 1e-6),
                                   ('compression_m', abs(q), self.domain['compression_m']),
                                   ('speed_m_s', abs(v), self.domain['speed_m_s']),
                                   ('neighbor_delta_m', abs(delta), self.domain['neighbor_delta_m']),
                                   ('normal_N', normal, self.domain['normal_N'])]:
            i = int(vector.argmax())
            if vector[i] > upper:
                fail('material', f'单元 {key} 超限', cell=self.cells[i], field=key, actual=float(vector[i]), limit=upper)
        pads = {}
        active = (q >= self.minimum) & (normal >= self.threshold) & (reaction >= self.threshold)
        for key, (_, _, section) in self.pads.items():
            force = float(normal[section].sum())
            if force > self.max_force:
                fail('overload', '指垫总法向力超限', pad=key, actual=force, limit=self.max_force)
            pads[key] = dict(normal_N=force, active=int(active[section].sum()),
                             spread_m=float(np.ptp(q[section])))
        slip, rise = self._grip(state, pads, fail)
        return dict(pads=pads, slip_m=slip, lift_m=rise, compression_m=q.tolist(), strain=strain.tolist(),
                    speed_m_s=v.tolist(), neighbor_delta_m=delta.tolist(), normal_N=normal.tolist(),
                    contact_N=reaction.tolist(), passive_N=passive.tolist(), balance_N=balance.tolist())

    def summary(self):
        duration = float(max(0, self.holding - 1) * Decimal(str(self.dt)))
        return dict(ok=duration >= self.hold, cells=self.cells, edges=list(map(list, self.edges)), monitored=self.monitored,
                    hold_s=duration, min_hold_s=self.hold, peaks=self.peaks)
