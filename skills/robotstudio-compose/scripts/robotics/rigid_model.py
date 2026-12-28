"""将 v3 装配的几何、质量、摩擦、传动和独立电机编译为自包含 MJCF。"""

import math
import xml.etree.ElementTree as ET

from planning import require

from . import assembly_mj
from .assembly import _fields, _identifier, _number, _vector, validate_shape
from .assembly_mj import _add


def _scalar(value, label, low=0, high=1e6):
    x = _number(value, label)
    require(low <= x <= high, f'{label} 应在 [{low}, {high}] 内')
    return x


def _friction(value, key):
    from mujoco import mjMINMU

    mu = _scalar(value, f'{key}.friction', 0, 10)
    require(mu == 0 or mu >= mjMINMU,
            f'{key}.friction={mu} 低于 MuJoCo 滑动摩擦下限 {mjMINMU}，无摩擦须明确填 0')
    return mu


def _transmissions(rows, joints):
    require(isinstance(rows, (list, tuple)) and len(rows) <= 12, 'transmissions 需要至多 12 条传动')
    result = {}
    for row in rows:
        _fields(row, 'transmission', 'kind input output ratio offset')
        src, dst = (_identifier(row[k], k) for k in ('input', 'output'))
        kind = row['kind']
        require(kind in ('gear', 'belt', 'screw'), '仅支持 gear、belt 和 screw')
        require(joints.get(src) == 'revolute', f'传动需要转轴输入 {src}')
        expected = 'prismatic' if kind == 'screw' else 'revolute'
        require(joints.get(dst) == expected, f'传动输出 {dst} 应为 {expected}')
        require(dst not in result, f'传动输出重复 {dst}')
        ratio = _number(row['ratio'], 'ratio')
        require(ratio != 0, '传动比应非零')
        result[dst] = (src, ratio, _number(row['offset'], 'offset'))
    for dst in result:
        seen = set()
        while dst in result:
            require(dst not in seen, '传动关系成环')
            seen.add(dst)
            dst = result[dst][0]
    return result


def _motors(raw, drives, axes):
    require(isinstance(drives, (list, tuple)) and all(isinstance(k, str) and k in axes for k in drives)
            and len(set(drives)) == len(drives), 'drives 必须为无重复的活动轴列表')
    require(isinstance(raw, dict) and raw.keys() == set(drives), 'motors 必须逐一覆盖所有驱动轴')
    motors = {}
    for key in drives:
        row = raw[key]
        _fields(row, key, 'limit', 'damping armature frictionloss')
        motors[key] = dict(limit=_scalar(row['limit'], f'{key}.limit', 1e-12))
        for prop in ('damping', 'armature', 'frictionloss'):
            motors[key][prop] = _scalar(row.get(prop, 0), f'{key}.{prop}')
    return motors


def _volume(shape):
    size = shape['size']
    if shape['kind'] == 'box':
        return math.prod(size)
    return math.pi * size[0] * size[0] * size[1]


def _density(row, shapes, key):
    # 同一连杆上的形体按体积分配质量，质心和平行轴项由 MJCF 编译器计算。
    volume = sum(_volume(s) for s in shapes)
    require(0 < volume < math.inf, f'{key} 体积异常')
    if 'mass' in row:
        return _scalar(row['mass'], f'{key}.mass', 1e-12) / volume
    return 1000.0


def _allow(rows, groups):
    require(isinstance(rows, list) and len(rows) <= 256, 'allow 需要至多 256 对接触对象')
    allowed = set()
    for pair in rows:
        require(isinstance(pair, list) and len(pair) == 2 and
                all(isinstance(k, str) and k in groups for k in pair), f'allow 需要一对已知对象 {pair}')
        a, b = pair
        require(groups[a] != groups[b], f'同一刚体内部没有接触对 {pair}')
        key = frozenset(pair)
        require(key not in allowed, f'allow 接触对重复 {pair}')
        allowed.add(key)
    return allowed


class Physics:
    """只接收数值及装配引用，保留建模和逐步校验共用的上限。"""

    def __init__(self, a, obstacles, spec, transmissions, drives, compliance=None):
        _fields(spec, 'physics', 'motors', 'dt gravity links loads allow obstacle_friction '
                'max_penetration transmission_tolerance')
        self.dt = _scalar(spec.get('dt', 0.001), 'dt', 1e-6, 0.01)
        self.gravity = _vector(spec.get('gravity', [0, 0, -9.81]), 3, 'gravity')
        self.depth = _scalar(spec.get('max_penetration', 0.001), 'max_penetration', 0, 0.01)
        self.tolerance = _scalar(spec.get('transmission_tolerance', 1e-4),
                                 'transmission_tolerance', 1e-12, 0.001)
        links = a.spec['links']
        joints = {link['id']: link['joint'] for link in links}
        self.ratios = _transmissions(transmissions, joints)
        self.motors = _motors(spec['motors'], a.names if drives is None else drives, a.names)
        require(not self.ratios.keys() & self.motors.keys(), '传动输出与独立驱动轴重复')
        props = spec.get('links', {})
        require(isinstance(props, dict) and props.keys() <= joints.keys(), 'links 引用了未知连杆')
        groups = assembly_mj._groups(links)[0]
        del groups['base']
        self.density, self.friction = {}, {}
        for link in links:
            key = link['id']
            row = props.get(key, {})
            _fields(row, key, '', 'mass friction')
            self.density[key] = _density(row, link['shapes'], key)
            self.friction[key] = _friction(row.get('friction', 0.6), key)

        self.loads = {}
        loads = spec.get('loads', {})
        require(isinstance(loads, dict) and len(loads) <= 64, 'loads 需要至多 64 个自由负载')
        seen = {k.lower() for k in ('base', *joints, *a.spec['tools'])}
        for key, row in loads.items():
            _identifier(key, 'load')
            require(key.lower() not in seen, f'负载重名 {key}')
            seen.add(key.lower())
            _fields(row, key, 'pose mass shapes', 'friction')
            shapes = row['shapes']
            require(isinstance(shapes, list) and 1 <= len(shapes) <= 16, f'{key} 需要 1~16 个实体')
            shapes = [validate_shape(s) for s in shapes]
            self.loads[key] = (_vector(row['pose'], 6, f'{key}.pose'), shapes)
            self.density[key] = _density(row, shapes, key)
            self.friction[key] = _friction(row.get('friction', 0.6), key)
            groups[key] = key

        obstacles = assembly_mj._obstacles(obstacles)
        fixed = {f'obstacle/{i}' for i in range(len(obstacles))}
        friction = spec.get('obstacle_friction', {})
        require(isinstance(friction, dict) and friction.keys() <= fixed, 'obstacle_friction 引用了未知障碍')
        for key in fixed:
            groups[key] = None
            self.friction[key] = _friction(friction.get(key, 0.6), key)
        self.allowed = _allow(spec.get('allow', []), groups)
        self.xml = self._xml(a, obstacles, compliance)

    def mixed(self, a, b):
        return min(self.coefficients[a], self.coefficients[b])

    def check_friction(self, m, names):
        from mujoco import mjtEnableBit

        require(not m.opt.enableflags & mjtEnableBit.mjENBL_OVERRIDE, '禁止覆盖模型接触参数')
        require(len(names) == len(self.owners) and set(names) == self.owners.keys(), '模型形体不符')
        for i, name in enumerate(names):
            mu = self.coefficients[name]
            require(m.geom_friction[i, 0] == mu and m.geom_condim[i] == (3 if mu else 1)
                    and m.geom_priority[i] == self.priority[mu], f'{name} 摩擦系数、维度或混合优先级不符')
        pairs = set(self.pairs)
        for i, (a, b) in enumerate(zip(m.pair_geom1, m.pair_geom2)):
            key = frozenset((names[a], names[b]))
            require(key in pairs, '模型包含未声明的显式接触对')
            pairs.remove(key)
            mu = self.mixed(names[a], names[b])
            require(m.pair_dim[i] == (3 if mu else 1) and all(x == mu for x in m.pair_friction[i, :2]),
                    f'{names[a]} 和 {names[b]} 显式接触摩擦混合不符')
        require(not pairs, '模型遗漏显式接触对')

    def _xml(self, a, obstacles, compliance):
        # 沿用 v3 的坐标、home、实体掩码、父子检测及固定件与障碍的显式几何对。
        root = ET.fromstring(assembly_mj.xml(a, obstacles))
        root.set('model', 'rigid-v3')
        root.find('compiler').set('inertiafromgeom', 'true')
        root.remove(root.find('option'))
        option = _add(root, 'option', timestep=self.dt, gravity=self.gravity, integrator='Euler',
                      solver='Newton', cone='elliptic', impratio=20, iterations=100, tolerance=1e-12)
        _add(option, 'flag', filterparent='disable')
        ref = [max(0.004, 2 * self.dt), 1]
        _add(_add(root, 'default'), 'geom', solref=ref, solimp=[0.96, 0.995, 0.001])
        world = root.find('worldbody')
        for body in world.iter('body'):
            inertial = body.find('inertial')
            if inertial is not None:
                body.remove(inertial)
        for key, (p, shapes) in self.loads.items():
            body = _add(world, 'body', name=f'load/{key}', pos=p[:3], euler=p[3:])
            _add(body, 'freejoint', name=f'load/{key}')
            for i, s in enumerate(shapes):
                p, size = s['pose'], s['size']
                half = [x / 2 for x in size] if s['kind'] == 'box' else [size[0], size[1] / 2]
                _add(body, 'geom', name=f'load/{key}/{i}', type=s['kind'], size=half,
                     pos=p[:3], euler=p[3:], rgba=[0.92, 0.56, 0.13, 1])

        if compliance is not None:
            compliance.mount(root, self)

        # 低摩擦面取较高优先级，μ=0 时对整对接触只保留法向约束。
        self.owners, self.coefficients = {}, {}
        for geom in world.iter('geom'):
            name = geom.get('name')
            key = name if name.startswith('obstacle/') else name.split('/')[1]
            self.owners[name] = key
            if name.startswith('cell/'):
                self.coefficients[name] = compliance.mu
            else:
                self.coefficients[name] = self.friction[key]
                if key in self.density:
                    geom.set('density', format(_number(self.density[key], key), '.17g'))
        self.priority = {v: i for i, v in enumerate(sorted(set(self.coefficients.values()), reverse=True))}
        for geom in world.iter('geom'):
            mu = self.coefficients[geom.get('name')]
            geom.set('priority', str(self.priority[mu]))
            geom.set('condim', '3' if mu else '1')
            geom.set('friction', f'{mu:.17g} 0 0')

        # 显式 pair 跳过 geom 的优先级和摩擦混合，必须单独给定双切向系数。
        self.pairs = set()
        for pair in root.findall('contact/pair'):
            left, right = pair.get('geom1'), pair.get('geom2')
            self.pairs.add(frozenset((left, right)))
            mu = self.mixed(left, right)
            pair.set('condim', '3' if mu else '1')
            pair.set('friction', f'{mu:.17g} {mu:.17g} 0 0 0')

        motors = _add(root, 'actuator')
        joints = {j.get('name'): j for j in world.iter('joint')}
        for key, motor in self.motors.items():
            for prop in ('damping', 'armature', 'frictionloss'):
                joints[key].set(prop, format(motor[prop], '.17g'))
            bounds = [-motor['limit'], motor['limit']]
            _add(motors, 'motor', name=key, joint=key, gear=1, ctrllimited='true',
                 ctrlrange=bounds, forcelimited='true', forcerange=bounds)

        equality = _add(root, 'equality')
        home = dict(zip(a.names, a.home))
        for dst, (src, ratio, offset) in self.ratios.items():
            # MuJoCo 拟合 q - qpos0，而拓扑约束写的是绝对 q。
            constant = ratio * home[src] + offset - home[dst]
            first, second = dst, src
            if abs(ratio) < 1:
                # 小导程丝杠用等价逆式，避免软等式在米制一侧产生明显重力沉降。
                first, second = src, dst
                constant, ratio = -constant / ratio, 1 / ratio
            _add(equality, 'joint', name=f'{src}/{dst}', joint1=first, joint2=second,
                 polycoef=[constant, ratio, 0, 0, 0], solref=[2 * self.dt, 1],
                 solimp=[0.999, 0.9999, 0.0001])
        ET.indent(root)
        return ET.tostring(root, encoding='unicode') + '\n'
