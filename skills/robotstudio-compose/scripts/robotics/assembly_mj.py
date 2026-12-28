"""v3 装配树的独立 MJCF 模型、给定关节速度重放与几何实测。"""

import hashlib
import math
import xml.etree.ElementTree as ET
from itertools import combinations

import numpy as np

from .assembly import matrix, validate_shape
from .continuous import Sweep

_STEP = 0.01
_TRAVEL = {'slide': 0.005, 'hinge': 0.02}
_JOINT = {'prismatic': 'slide', 'revolute': 'hinge'}
_TOL = 1e-8
_PENETRATION = 1e-6
_ROUNDING = 1e-12
_MAX_STEPS = 200_000
_MAX_POSES = 8_000_000
_MAX_PAIRS = 20_000_000
_MAX_CONTACTS = 32


def _obstacles(obstacles):
    if not isinstance(obstacles, list) or len(obstacles) > 128:
        raise ValueError('obstacles 需要至多 128 个形体')
    return [validate_shape(obj) for obj in obstacles]


def _groups(links):
    # 每个活动关节引入一个刚体。掩码只排除同刚体内部和障碍之间的组合。
    group = {'base': 'base'}
    parent = {'base': None}
    for row in links:
        name, root = row['id'], group[row['parent']]
        if row['joint'] == 'fixed':
            group[name] = root
        else:
            group[name] = name
            parent[name] = root
    bits = {name: 1 << i for i, name in enumerate(parent)}
    all_bits = sum(bits.values())
    filters = {name: (bit, all_bits ^ bit) for name, bit in bits.items()}
    filters[None] = (0, all_bits)
    return group, parent, filters


def _shapes(links, obstacles):
    for i, obj in enumerate(obstacles):
        yield f'obstacle/{i}', None, obj
    for row in links:
        for i, obj in enumerate(row['shapes']):
            yield f'shape/{row["id"]}/{i}', row['id'], obj


def _add(parent, tag, **attrs):
    def text(x):
        if isinstance(x, str):
            return x
        if isinstance(x, (tuple, list)):
            return ' '.join(text(v) for v in x)
        if not math.isfinite(x):
            raise ValueError(f'MJCF {tag} 出现非有限数值')
        return format(x, '.17g')

    return ET.SubElement(parent, tag, {k: text(v) for k, v in attrs.items()})


def xml(a, obstacles):
    """从归一装配直接输出局部位姿。单独加载模型时各轴位于 home。"""
    obstacles = _obstacles(obstacles)
    spec = a.spec
    group, _, filters = _groups(spec['links'])
    root = ET.Element('mujoco', model='assembly-v3')
    _add(
        root,
        'compiler',
        angle='radian',
        eulerseq='XYZ',
        fusestatic='false',
        inertiafromgeom='false',
    )
    option = _add(root, 'option', gravity=(0, 0, 0), integrator='Euler', timestep=_STEP)
    _add(option, 'flag', nativeccd='disable', filterparent='disable')
    world = _add(root, 'worldbody')
    base = spec['base']
    bodies = {
        None: world,
        'base': _add(world, 'body', name='link/base', pos=base[:3], euler=base[3:]),
    }
    for row in spec['links']:
        name, origin = row['id'], row['origin']
        frame = _add(bodies[row['parent']], 'frame', pos=origin[:3], euler=origin[3:])
        if row['joint'] == 'fixed':
            bodies[name] = _add(frame, 'body', name=f'link/{name}')
            continue
        # MuJoCo 按 q-ref 运动。把 home 留在子坐标中，保留 frame 的零位装配定义。
        axis, home = row['axis'], row['home']
        offset = (
            {'axisangle': [*axis, home]}
            if row['joint'] == 'revolute'
            else {'pos': [x * home for x in axis]}
        )
        body = bodies[name] = _add(frame, 'body', name=f'link/{name}', **offset)
        _add(body, 'inertial', pos=(0, 0, 0), mass=1, diaginertia=(1, 1, 1))
        _add(
            body,
            'joint',
            name=name,
            type=_JOINT[row['joint']],
            axis=axis,
            ref=home,
            limited='true',
            range=row['limits'],
            user=row['speed'],
        )
    for name, tool in sorted(spec['tools'].items()):
        p = tool['pose']
        _add(
            bodies[tool['link']],
            'site',
            name=name,
            pos=p[:3],
            euler=p[3:],
            size=0.004,
            rgba=(0.08, 0.95, 0.55, 1),
        )
    contact = _add(root, 'contact')
    for name, owner, obj in _shapes(spec['links'], obstacles):
        p, size = obj['pose'], obj['size']
        half = [x / 2 for x in size] if obj['kind'] == 'box' else [size[0], size[1] / 2]
        rigid = group.get(owner)
        bit, mask = filters[rigid]
        color = (0.86, 0.24, 0.12, 0.75) if owner is None else (0.22, 0.46, 0.68, 1)
        _add(
            bodies[owner],
            'geom',
            name=name,
            type=obj['kind'],
            size=half,
            pos=p[:3],
            euler=p[3:],
            contype=bit,
            conaffinity=mask,
            rgba=color,
        )
        # 两个零自由度形体不会进入自动碰撞对。
        if rigid == 'base':
            for i in range(len(obstacles)):
                _add(contact, 'pair', geom1=name, geom2=f'obstacle/{i}')
    ET.indent(root)
    return ET.tostring(root, encoding='unicode') + '\n'


_ATTRS = {
    'mujoco': 'model',
    'compiler': 'angle eulerseq fusestatic inertiafromgeom',
    'option': 'gravity integrator timestep',
    'flag': 'nativeccd filterparent',
    'worldbody': '',
    'frame': 'pos euler',
    'body': 'name pos axisangle euler',
    'inertial': 'pos mass diaginertia',
    'joint': 'name type axis ref limited range user',
    'site': 'name pos euler size rgba',
    'geom': 'name type size pos euler contype conaffinity rgba',
    'contact': '',
    'pair': 'geom1 geom2',
}
_NUMERIC = {
    'pos',
    'euler',
    'axisangle',
    'axis',
    'range',
    'ref',
    'user',
    'mass',
    'diaginertia',
    'size',
    'gravity',
    'timestep',
    'rgba',
    'contype',
    'conaffinity',
}


def _screen(text):
    """只让自包含装配子集进入编译器，保留传入的数值、名字与层次供实际回读。"""
    if (
        type(text) is not str
        or len(text) > 8 * 1024 * 1024
        or not text.isascii()
        or '<!' in text
        or '<?' in text
        or '\0' in text
        or text.count('<') > 68_000
    ):
        raise ValueError('xml_text 需要受限的自包含装配 MJCF')
    try:
        tree = ET.fromstring(text)
    except ET.ParseError as exc:
        raise ValueError(f'xml_text 解析错误 {exc}') from exc
    if tree.tag != 'mujoco':
        raise ValueError('xml_text 缺少 mujoco 根元素')
    count = pairs = 0
    for e in tree.iter():
        if e.tag not in _ATTRS or e.attrib.keys() - set(_ATTRS[e.tag].split()):
            raise ValueError(f'xml_text 含外部引用或未知元素、属性 {e.tag}')
        if e.tag == 'pair':
            pairs += 1
        else:
            count += 1
        if count > 1024 or pairs > 65_536 or any(len(x) > 256 for x in e.attrib.values()):
            raise ValueError('xml_text 元素或属性超限')
        for key in e.attrib.keys() & _NUMERIC:
            if not all(math.isfinite(float(v)) for v in e.get(key).split()):
                raise ValueError(f'xml_text {e.tag}.{key} 含非有限数值')


class _Mismatch(Exception):
    pass


def _match(field, actual, expected):
    if isinstance(actual, np.ndarray):
        if not np.isfinite(actual).all():
            raise ValueError(f'MJCF {field} 含非有限数值')
        same = np.allclose(actual, expected, rtol=0, atol=_ROUNDING)
        actual = actual.tolist()
    else:
        same = actual == expected
    if not same:
        raise _Mismatch(
            {
                'code': 'model',
                'reason': f'MJCF 回读 {field} 不符',
                'field': field,
                'actual': actual,
                'expected': expected,
            }
        )


def _inspect(mj, m, a, obstacles, report):
    links = a.spec['links']
    group, parent, filters = _groups(links)
    shapes = {name: (owner, obj) for name, owner, obj in _shapes(links, obstacles)}
    bodies = [m.body(i).name for i in range(1, m.nbody)]
    joints = [m.joint(i).name for i in range(m.njnt)]
    tools = [m.site(i).name for i in range(m.nsite)]
    geoms = [m.geom(i).name for i in range(m.ngeom)]
    _match('body.names', sorted(bodies), sorted(f'link/{k}' for k in group))
    _match('joint.names', sorted(joints), sorted(a.names))
    _match('site.names', sorted(tools), sorted(a.spec['tools']))
    _match('geom.names', sorted(geoms), sorted(shapes))
    _match('option.gravity', m.opt.gravity, [0, 0, 0])
    _match('option.timestep', m.opt.timestep, _STEP)
    _match('option.integrator', int(m.opt.integrator), int(mj.mjtIntegrator.mjINT_EULER))
    flags = mj.mjtDisableBit.mjDSBL_NATIVECCD | mj.mjtDisableBit.mjDSBL_FILTERPARENT
    _match('option.disableflags', int(m.opt.disableflags), int(flags))
    _match('joint.user', m.nuser_jnt, 1)
    ids = {name: m.body(f'link/{name}').id for name in group}
    ids[None] = 0
    _match('base.parent', int(m.body_parentid[ids['base']]), 0)
    for row in links:
        name = row['id']
        bid = ids[name]
        _match(f'{name}.parent', int(m.body_parentid[bid]), ids[row['parent']])
        rigid = group[name]
        _match(f'{name}.weld', int(m.body_weldid[bid]), 0 if rigid == 'base' else ids[rigid])
        if row['joint'] == 'fixed':
            continue
        j = m.joint(name).id
        kind = mj.mjtJoint(m.jnt_type[j]).name.removeprefix('mjJNT_').lower()
        _match(f'{name}.type', kind, _JOINT[row['joint']])
        _match(f'{name}.body', int(m.jnt_bodyid[j]), bid)
        _match(f'{name}.limited', bool(m.jnt_limited[j]), True)
        _match(f'{name}.axis', m.jnt_axis[j], row['axis'])
        _match(f'{name}.limits', m.jnt_range[j], row['limits'])
        qpos = int(m.jnt_qposadr[j])
        _match(f'{name}.home', m.qpos0[qpos : qpos + 1], [row['home']])
        _match(f'{name}.speed', m.jnt_user[j], [row['speed']])
        report['joints'][name] = {
            'type': kind,
            'axis': m.jnt_axis[j].tolist(),
            'limits': m.jnt_range[j].tolist(),
            'home': float(m.qpos0[qpos]),
            'speed': float(m.jnt_user[j, 0]),
            'qpos': qpos,
            'dof': int(m.jnt_dofadr[j]),
        }
    for i, name in enumerate(tools):
        _match(f'{name}.link', int(m.site_bodyid[i]), ids[a.spec['tools'][name]['link']])
    members = {k: [] for k in filters}
    for i, name in enumerate(geoms):
        owner, obj = shapes[name]
        _match(f'{name}.body', int(m.geom_bodyid[i]), ids[owner])
        kind = mj.mjtGeom(m.geom_type[i]).name.removeprefix('mjGEOM_').lower()
        _match(f'{name}.type', kind, obj['kind'])
        size = 2 * m.geom_size[i] if kind == 'box' else m.geom_size[i, :2] * [1, 2]
        _match(f'{name}.size', size, obj['size'])
        rigid = group.get(owner)
        _match(
            f'{name}.filter',
            [int(m.geom_contype[i]), int(m.geom_conaffinity[i])],
            list(filters[rigid]),
        )
        members[rigid].append(i)
    fixed_pairs = {tuple(sorted((i, j))) for i in members['base'] for j in members[None]}
    _match('contact.pair.count', m.npair, len(fixed_pairs))
    for i, j in zip(m.pair_geom1, m.pair_geom2):
        pair = tuple(sorted((int(i), int(j))))
        _match(f'contact.pair {geoms[i]} {geoms[j]}', pair in fixed_pairs, True)
        fixed_pairs.remove(pair)
    # 每个不同组的形体对都占用检测预算，包括安装配合和显式静态对。
    report['candidate_pairs'] = sum(len(u) * len(v) for u, v in combinations(members.values(), 2))
    report['adjacent_pairs'] = sum(
        len(members[k]) * len(members[p]) for k, p in parent.items() if p is not None
    )
    report['exemptions'] = {
        'same_rigid': {k: [geoms[i] for i in members[k]] for k in parent if len(members[k]) > 1},
        'obstacle_group': [geoms[i] for i in members[None]],
        'initial_overlap': [],
    }
    return (
        [k.split('/')[1] for k in bodies],
        tools,
        geoms,
        np.stack([matrix(shapes[k][1]['pose']) for k in geoms]),
    )


def _number(x):
    try:
        return type(x) in (int, float) and math.isfinite(x)
    except OverflowError:
        return False


def _trajectory(a, trace, m, report):
    joints = report['joints']
    frames = trace.get('frames') if isinstance(trace, dict) else None
    if not isinstance(frames, list) or not 1 <= len(frames) <= 100_001:
        raise ValueError('trace.frames 需要 1 至 100001 帧')
    dt = trace.get('dt')
    if not _number(dt) or not 1e-6 <= dt <= 3600:
        raise ValueError('trace.dt 需要 1e-6 至 3600 秒之间的有限数')
    report['frames'] = len(frames)
    for i, f in enumerate(frames):
        t = f.get('t') if isinstance(f, dict) else None
        if not _number(t) or abs(t - i * dt) > 1e-9 or (t <= frames[i - 1]['t'] if i else t != 0):
            raise ValueError(f'frames[{i}].t 必须从 0 按 dt 严格递增')
        q = f.get('q')
        if not isinstance(q, list) or len(q) != len(a.names) or not all(map(_number, q)):
            raise ValueError(f'frames[{i}].q 需要 {len(a.names)} 个有限实数')
        if ('tools' in frames[0] or 'tools' in f) and (
            'tools' not in frames[0]
            or not isinstance(f.get('tools'), dict)
            or f['tools'].keys() != a.spec['tools'].keys()
        ):
            raise ValueError(f'frames[{i}].tools 与装配不符')
        for name, x in zip(a.names, q):
            lo, hi = joints[name]['limits']
            if not lo <= x <= hi:
                raise _Mismatch(
                    {
                        'code': 'limit',
                        'reason': f'关节 {name} 超出限位',
                        'frame': i,
                        't': t,
                        'joint': name,
                        'actual': x,
                        'limits': [lo, hi],
                    }
                )
    q = np.asarray([f['q'] for f in frames], dtype=float)
    travel = [_TRAVEL[joints[name]['type']] for name in a.names]
    # 保留中点，按单轴行程和时间共同增密。先算完整预算，禁止截断后判通过。
    with np.errstate(over='raise', invalid='raise'):
        ratios = np.max(np.abs(np.diff(q, axis=0)) / travel, axis=1)
        counts = 2 * np.maximum(1, np.ceil(np.maximum(ratios, dt / _STEP) / 2 - 1e-12))
        steps = float(counts.sum())
    if steps > _MAX_STEPS:
        raise ValueError(f'MuJoCo 积分子步超过 {_MAX_STEPS}')
    if (steps + 1) * (m.nbody - 1 + m.ngeom + m.nsite) > _MAX_POSES:
        raise ValueError(f'MuJoCo 世界位姿核对次数超过 {_MAX_POSES}')
    if (steps + 1) * report['candidate_pairs'] > _MAX_PAIRS:
        raise ValueError(f'MuJoCo 候选碰撞对核对次数超过 {_MAX_PAIRS}')
    return frames, q, counts.astype(int).tolist()


def _world(xyz, rot):
    poses = np.empty((len(xyz), 4, 4))
    poses[:, :3, 3] = xyz
    poses[:, :3, :3] = rot.reshape(-1, 3, 3)
    poses[:, 3] = [0, 0, 0, 1]
    return poses


class _Replay:
    def __init__(self, mj, m, a, obstacles, report):
        self.mj, self.model, self.a, self.report = mj, m, a, report
        self.links, self.tools, self.geoms, self.local = _inspect(mj, m, a, obstacles, report)
        joints = [report['joints'][k] for k in a.names]
        self.pos = [j['qpos'] for j in joints]
        self.dof = [j['dof'] for j in joints]
        self.speeds = np.array([j['speed'] for j in joints])
        self.data = mj.MjData(m)
        self.cylinder = m.geom_type == mj.mjtGeom.mjGEOM_CYLINDER
        self.weld = m.body_weldid[m.geom_bodyid]
        self.parent = m.body_weldid[m.body_parentid]
        self.fits = {}
        self.active = {}

    def fail(self, code, reason, **evidence):
        if self.report['first_unmet'] is None:
            self.report['first_unmet'] = dict(code=code, reason=reason, **evidence)

    def peak(self, key, names, errors, actual, expected):
        i = int(errors.argmax())
        value = float(errors[i])
        if not math.isfinite(value):
            raise ValueError(f'{key} 非有限误差 {self.at}')
        peaks = self.report['peaks']
        if key not in peaks or value > peaks[key]['error']:
            row = dict(
                **self.at,
                name=names[i],
                error=value,
                actual=actual[i].tolist(),
                expected=expected[i].tolist(),
            )
            peaks[key] = row
            if value > _TOL:
                self.fail(key, f'MuJoCo {names[i]} 的 {key} 误差超限', **row, tolerance=_TOL)

    def compare(self, kind, names, actual, expected):
        delta = actual[:, :3] - expected[:, :3]
        position = np.linalg.norm(delta[:, :, 3], axis=1)
        # ||R1-R2||_F = 2 sqrt(2) sin(theta/2)，避免接近零角时 acos 的精度损失。
        sine = np.linalg.norm(delta[:, :, :3], axis=(1, 2)) / math.sqrt(8)
        angle = 2 * np.arcsin(np.minimum(1, sine))
        self.peak(kind + '_position', names, position, actual[:, :3, 3], expected[:, :3, 3])
        self.peak(kind + '_rotation', names, angle, actual[:, :3, :3], expected[:, :3, :3])

    def _pair(self, i, j):
        # 障碍和固定机架均焊到世界，须先按所属 body 区分。
        if not self.model.geom_bodyid[i] or not self.model.geom_bodyid[j]:
            return 'obstacle', None
        a, b = self.weld[i], self.weld[j]
        if self.parent[a] == b:
            return 'adjacent', self.links[a - 1]
        if self.parent[b] == a:
            return 'adjacent', self.links[b - 1]
        return 'self', None

    def _penetrations(self):
        # 同对形体的多点接触先合并，避免首点和最深点不同导致首帧自报加深。
        measured = {}
        for c in self.data.contact:
            if not math.isfinite(c.dist) or not np.isfinite(c.pos).all():
                raise ValueError(f'MuJoCo 接触数据异常 {self.at}')
            key = tuple(sorted((c.geom1, c.geom2)))
            if key not in measured or c.dist < measured[key].dist:
                measured[key] = c
        for (i, j), c in measured.items():
            kind, joint = self._pair(i, j)
            depth, method = -float(c.dist), 'mujoco'
            if kind == 'adjacent':
                depth, method = self.sweep.adjacent_depth(self.data, i, j, float(c.dist))
            if depth <= _PENETRATION + _ROUNDING:
                continue
            yield self.sweep.names(i, j), kind, joint, c, depth, method

    def _add_contact(self, row):
        r = self.report
        r['contact_count'] += 1
        if len(r['contacts']) < _MAX_CONTACTS:
            r['contacts'].append(row)

    def _record(self, row):
        i, j = row['geoms']
        source = '连续扫掠' if 'interval' in row and row['raw_distance'] is None else 'MuJoCo'
        self.fail('contact', f'{source} 检出穿入 {i} 与 {j}', **row)
        r = self.report
        if r['deepest'] is None or row['distance'] < r['deepest']['distance']:
            r['deepest'] = row

    def _swept(self, measured):
        observed = set(self.active)
        for pair, _, _, _, depth, _ in measured:
            allowance = self.fits.get(pair, {}).get('initial_depth', 0.0)
            if depth - allowance > _PENETRATION + _ROUNDING:
                observed.add(pair)
        dt = self.model.opt.timestep
        start = self.at['t'] - dt
        for hit, i, j, allowance in self.sweep.between(
            self.data, self.at['substep'], self.fits, observed, {row[0] for row in measured}
        ):
            kind, joint = self._pair(i, j)
            pair = self.sweep.names(i, j)
            if 'released' in hit:
                self.fits.pop(pair)['released_t'] = start + dt * hit['released']
                allowance = 0.0
                if 'u' not in hit:
                    continue
            interval = [start + dt * u for u in hit['interval']]
            t = start + dt * hit.get('u', hit['interval'][0])
            row = dict(
                self.at,
                t=t,
                engine_time=self.data.time - (self.at['t'] - t),
                kind=kind,
                geoms=list(pair),
                interval=interval,
            )
            if joint is not None:
                row.update(joint=joint, allowed_depth=allowance)
            if 'reason' in hit:
                self.fail('ccd_unresolved', f'{hit["reason"]} {pair[0]} 与 {pair[1]}', **row)
                continue
            row.update(
                distance=-hit['depth'],
                method=hit['method'],
                point=hit['point'],
                raw_distance=hit['raw_distance'],
                end=t,
                deepest_t=t,
            )
            if joint is not None:
                row['added_depth'] = hit['depth'] - allowance
                if pair in self.fits:
                    fit = self.fits[pair]
                    fit['raw_peak_depth'] = max(fit['raw_peak_depth'], -(hit['raw_distance'] or 0.0))
                    if hit['depth'] > fit['peak_depth']:
                        fit.update(peak_depth=hit['depth'], peak_t=t)
            self._add_contact(row)
            self._record(row)

    def contacts(self):
        current, still_fitted = {}, {}
        r = self.report
        measured = list(self._penetrations())
        if self.at['frame']:
            self._swept(measured)
        for pair, kind, joint, c, depth, method in measured:
            raw = float(c.dist)
            if kind == 'adjacent' and self.at['frame'] == 0:
                fit = {
                    'geoms': list(pair),
                    'joint': joint,
                    'method': method,
                    'initial_depth': depth,
                    'peak_depth': depth,
                    'peak_t': 0.0,
                    'raw_peak_depth': -raw,
                    'released_t': None,
                }
                self.fits[pair] = fit
                r['exemptions']['initial_overlap'].append(fit)
            allowance = 0.0
            if pair in self.fits:
                fit = still_fitted[pair] = self.fits[pair]
                allowance = fit['initial_depth']
                fit['raw_peak_depth'] = max(fit['raw_peak_depth'], -raw)
                if depth > fit['peak_depth']:
                    fit.update(peak_depth=depth, peak_t=self.at['t'])
                if depth - allowance <= _PENETRATION + _ROUNDING:
                    continue
            row = self.active.get(pair)
            if row is None:
                row = dict(**self.at, kind=kind, geoms=list(pair), distance=0.0)
                if joint is not None:
                    row.update(joint=joint, allowed_depth=allowance)
                self._add_contact(row)
            current[pair] = row
            row['end'] = self.at['t']
            if -depth < row['distance']:
                row.update(distance=-depth, deepest_t=self.at['t'], point=c.pos.tolist())
                if joint is not None:
                    row.update(added_depth=depth - allowance, method=method, raw_distance=raw)
                self._record(row)
        # 离开安装配合后，再次进入视为新接触。
        for pair in self.fits.keys() - still_fitted.keys():
            self.fits[pair]['released_t'] = self.at['t']
        self.fits = still_fitted
        self.active = current

    def observe(self, target, at, frame=None, *, velocity=None, terminal=False):
        self.at = at
        m, d, r = self.model, self.data, self.report
        self.mj.mj_fwdPosition(m, d)
        if any(d.warning.number) or not math.isfinite(d.time) or abs(d.time - at['t']) > 1e-7:
            raise ValueError(f'MuJoCo 引擎警告或时钟异常 {at} {d.warning.number.tolist()}')
        at['engine_time'] = float(d.time)
        if velocity is not None:
            measured = d.qvel[self.dof]
            self.peak('velocity', self.a.names, np.abs(measured - velocity), measured, velocity)
            rates = np.abs(measured)
            for k in np.flatnonzero(rates > self.speeds * (1 + 1e-6) + 1e-9):
                self.fail(
                    'speed',
                    f'关节 {self.a.names[k]} 超速',
                    **at,
                    joint=self.a.names[k],
                    actual=float(rates[k]),
                    speed=float(self.speeds[k]),
                )
        actual = d.qpos[self.pos]
        self.peak('joint', self.a.names, np.abs(actual - target), actual, target)
        links, tools = self.a.fk(target)
        expected = np.stack([np.eye(4)] + [links[k] for k in self.links])
        bodies = _world(d.xpos[1:], d.xmat[1:])
        sites = _world(d.site_xpos, d.site_xmat)
        self.compare('link', self.links, bodies, expected[1:])
        self.compare('tool', self.tools, sites, np.stack([tools[k] for k in self.tools]))
        self.compare(
            'geom',
            self.geoms,
            _world(d.geom_xpos, d.geom_xmat),
            expected[m.geom_bodyid] @ self.local,
        )
        if frame is not None and 'tools' in frame:
            recorded = np.stack([matrix(frame['tools'][k]) for k in self.tools])
            self.compare('trace_tool', self.tools, sites, recorded)
        self.contacts()
        if terminal:
            r['terminal'] = {
                't': at['t'],
                'engine_time': float(d.time),
                'q': actual.tolist(),
                'links': {k: x.ravel().tolist() for k, x in zip(self.links, bodies)},
                'tools': {k: x.ravel().tolist() for k, x in zip(self.tools, sites)},
            }

    def run(self, trace):
        m, d, mj, r = self.model, self.data, self.mj, self.report
        frames, q, counts = _trajectory(self.a, trace, m, r)
        self.sweep = Sweep(mj, m, self.cylinder, self.weld, _PENETRATION + _ROUNDING, self.geoms)
        self.observe(
            q[0],
            {'t': 0.0, 'frame': 0, 'substep': 0, 'substeps': 0},
            frames[0],
            terminal=not counts,
        )
        flags = m.opt.disableflags
        for i, n in enumerate(counts, 1):
            dt = trace['dt']
            diff = q[i] - q[i - 1]
            velocity = diff / dt
            m.opt.timestep = dt / n
            delta = np.empty_like(diff)
            delta[self.pos] = diff
            self.sweep.begin(d, delta, n, self.fits)
            for j in range(1, n + 1):
                # 仅输入关节速度，补偿偏置力。测量时恢复接触，穿入冲量不改变后续积分。
                d.qvel[self.dof] = velocity
                mj.mj_fwdVelocity(m, d)
                d.qfrc_applied[:] = d.qfrc_bias
                m.opt.disableflags = flags | mj.mjtDisableBit.mjDSBL_CONSTRAINT
                mj.mj_step(m, d)
                m.opt.disableflags = flags
                r['steps'] += 1
                end = j == n
                t = frames[i]['t'] if end else (i - 1 + j / n) * dt
                at = {'t': t, 'frame': i, 'substep': j, 'substeps': n}
                target = q[i] if end else q[i - 1] + diff * (j / n)
                self.observe(
                    target,
                    at,
                    frames[i] if end else None,
                    velocity=velocity,
                    terminal=end and i == len(counts),
                )
        r.update(
            ok=r['first_unmet'] is None,
            max_joint_error=r['peaks']['joint']['error'],
            max_tcp_error=r['peaks']['tool_position']['error'],
        )


def evaluate(a, obstacles, trace, xml_text):
    """编译传入的 MJCF，由引擎积分并复测关节、刚体、工具和几何。"""
    obstacles = _obstacles(obstacles)
    _screen(xml_text)
    try:
        import mujoco as mj
    except ImportError as exc:
        raise ValueError('装配复算需要安装 mujoco') from exc
    report = {
        'ok': False,
        'first_unmet': None,
        'engine': 'MuJoCo',
        'version': mj.__version__,
        'xml_sha256': hashlib.sha256(xml_text.encode()).hexdigest(),
        'drive': 'prescribed_velocity',
        'frames': 0,
        'steps': 0,
        'joints': {},
        'peaks': {},
        'terminal': None,
        'tolerance': _TOL,
        'penetration_tolerance': _PENETRATION,
        'contacts': [],
        'contact_count': 0,
        'deepest': None,
    }
    try:
        model = mj.MjModel.from_xml_string(xml_text)
        with np.errstate(over='raise', invalid='raise', divide='raise'):
            _Replay(mj, model, a, obstacles, report).run(trace)
    except _Mismatch as exc:
        report['first_unmet'] = exc.args[0]
    except (mj.FatalError, FloatingPointError, OverflowError) as exc:
        raise ValueError(f'MuJoCo 装配复算异常 {exc}') from exc
    return report
