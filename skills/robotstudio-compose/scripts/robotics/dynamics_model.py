"""平行夹爪台架的试验参数、v3 装配树与带质量和限力的 MJCF。"""

import math
import xml.etree.ElementTree as ET

from planning import require

from .assembly import Assembly
from .assembly_mj import _add
from .behaviors import exact, name, real

AXES = ('X', 'Y', 'Z', 'Yaw', 'Left', 'Right')
SECONDS = {
    'settle': 0.1,
    'close': 0.18,
    'grip': 0.08,
    'lift': 0.42,
    'carry': 0.7,
    'lower': 0.42,
    'open': 0.16,
    'retreat': 0.36,
    'rest': 0.18,
}
ASSEMBLY = {
    'size': [0.09, 0.13, 0.02],
    'masses': [0.5, 0.4, 0.6, 0.24],
    'limits': [[-1, 1], [-1, 1], [0.02, 0.5], [-math.pi, math.pi]],
    'speeds': [1.2, 1.2, 1, 4, 0.5],
}
CONTROL = {
    'dt': 0.001,
    'lift': 0.1,
    'release_gap': 0.004,
    'seconds': {},
    'kp': [3500, 3000, 4500, 3.5, 800],
    'kd': [150, 120, 130, 0.1, 19],
    'limit': [45, 40, 35, 1, 5],
}
CHECKS = {
    'min_lift': 0.06,
    'min_normal': 0.25,
    'max_slip': 0.004,
    'position': 0.003,
    'angle': 0.04,
    'linear_speed': 0.005,
    'angular_speed': 0.03,
}


def _options(obj, defaults, label):
    require(isinstance(obj, dict) and obj.keys() <= defaults.keys(), f'{label} 字段无效')
    return {**defaults, **obj}


def _vec(obj, key, count, lo=-5, hi=5):
    values = obj[key]
    require(isinstance(values, list) and len(values) == count, f'{key} 需要 {count} 个数')
    for value in values:
        real(value, key, lo, hi)
    return values


def resolve(raw):
    """只接受数据参数。行程不可达属于输入错误，抓不住或缺台面留给求解器。"""
    p = _options(
        raw,
        {
            'assembly': {},
            'control': {},
            'checks': {},
            'version': None,
            'name': None,
            'gravity': None,
            'part': None,
            'gripper': None,
            'supports': None,
        },
        '试验',
    )
    require(type(p['version']) is int and p['version'] == 1, '动力学试验需要 version=1')
    name(p['name'])
    real(p['gravity'], 'gravity', 0.1, 30)
    part, hand = p['part'], p['gripper']
    exact(part, 'size mass start goal', 'part')
    exact(hand, 'size mass gap stroke friction', 'gripper')
    for item in (part, hand):
        _vec(item, 'size', 3, 0.003, 0.5)
        real(item['mass'], 'mass', 0.005, 20)
    start, goal = (_vec(part, key, 4) for key in ('start', 'goal'))
    real(hand['gap'], 'gap', 0.005, 1)
    real(hand['stroke'], 'stroke', 0.0005, hand['gap'] / 2 - 0.0001)
    real(hand['friction'], 'friction', 0, 3)
    require(hand['gap'] > part['size'][1], '初始夹口须宽于物料')
    require(hand['size'][2] < part['size'][2], '指垫须低于物料高度')
    exact(p['supports'], 'source target', 'supports')
    for pad in p['supports'].values():
        if pad is not None:
            exact(pad, 'size pose friction', '支撑')
            _vec(pad, 'size', 3, 0.003, 4)
            _vec(pad, 'pose', 4)
            real(pad['friction'], 'friction', 0, 3)

    a = p['assembly'] = _options(p['assembly'], ASSEMBLY, 'assembly')
    _vec(a, 'size', 3, 0.005, 1)
    _vec(a, 'masses', 4, 0.02, 50)
    _vec(a, 'speeds', 5, 0.001, 20)
    require(isinstance(a['limits'], list) and len(a['limits']) == 4, '需要四轴行程')
    for i in range(4):
        lo, hi = _vec(a['limits'], i, 2, -10, 10)
        require(
            lo < hi and lo <= start[i] <= hi and lo <= goal[i] <= hi, f'{AXES[i]} 起终位姿超出行程'
        )

    c = p['control'] = _options(p['control'], CONTROL, 'control')
    _vec(c, 'kp', 5, 0.001, 100000)
    _vec(c, 'kd', 5, 0, 2000)
    _vec(c, 'limit', 5, 0.0001, 1000)
    real(c['lift'], 'lift', 0.005, 2)
    real(c['release_gap'], 'release_gap', 0, min(0.05, c['lift']))
    p['carry_z'] = max(start[2], goal[2]) + c['lift']
    require(p['carry_z'] <= a['limits'][2][1], '搬运高度超出 Z 行程')
    dt = real(c['dt'], 'dt', 0.00025, 0.001)
    c['seconds'] = _options(c['seconds'], SECONDS, 'seconds')
    p['steps'] = {}
    for phase, seconds in c['seconds'].items():
        real(seconds, phase, 0.05 if phase in ('settle', 'grip', 'rest') else 0.02, 5)
        ticks = seconds / dt
        require(abs(ticks - round(ticks)) < 1e-8, f'{phase} 必须为 dt 的整数倍')
        p['steps'][phase] = round(ticks)
    require(sum(p['steps'].values()) <= 6000, '动力学试验最多 6000 步')

    checks = p['checks'] = _options(p['checks'], CHECKS, 'checks')
    for key, upper in zip(CHECKS, [2, 100, 0.1, 0.1, 0.5, 0.1, 1]):
        real(checks[key], key, 1e-8, upper)
    distance = math.dist(start[:2], goal[:2])
    require(
        distance > 4 * max(checks['position'], checks['max_slip']), '水平搬运行程须显著大于容差'
    )
    p['axes'] = list(AXES)
    return p


def assembly(p):
    """所有关节、碰撞盒和 TCP 同源，零位定义与 v3 相同。"""
    a, part, hand = p['assembly'], p['part'], p['gripper']
    plate = a['size']
    top = part['size'][2] / 2 + 0.005 + plate[2] / 2
    pitch = plate[2] + 0.005
    rail = top + 2 * pitch + a['limits'][2][1]
    links = []

    def link(i, parent, axis, z, offset=0):
        jaw = i >= 4
        shape = {'kind': 'box', 'pose': [0, 0, z, 0, 0, 0], 'size': hand['size'] if jaw else plate}
        links.append(
            {
                'id': AXES[i],
                'parent': parent,
                'axis': axis,
                'origin': [0, offset, 0, 0, 0, 0],
                'joint': 'revolute' if i == 3 else 'prismatic',
                'shapes': [shape],
                'home': 0 if jaw else part['start'][i],
                'speed': a['speeds'][min(i, 4)],
                'limits': [0, hand['stroke']] if jaw else a['limits'][i],
            }
        )

    link(0, 'base', [1, 0, 0], rail + pitch)
    link(1, 'X', [0, 1, 0], rail)
    link(2, 'Y', [0, 0, 1], top + pitch)
    link(3, 'Z', [0, 0, 1], top)
    half = (hand['gap'] + hand['size'][1]) / 2
    link(4, 'Yaw', [0, 1, 0], 0, -half)
    link(5, 'Yaw', [0, -1, 0], 0, half)
    return Assembly({'links': links, 'tools': {'Grip': {'link': 'Yaw', 'pose': [0] * 6}}})


def xml(p, a):
    root = ET.Element('mujoco', model=p['name'])
    _add(root, 'compiler', angle='radian', eulerseq='XYZ', inertiafromgeom='true')
    opt = _add(
        root,
        'option',
        gravity=[0, 0, -p['gravity']],
        timestep=p['control']['dt'],
        integrator='Euler',
        cone='elliptic',
        solver='Newton',
        impratio=20,
        iterations=80,
        tolerance=1e-12,
    )
    _add(opt, 'flag', filterparent='disable')
    _add(_add(root, 'default'), 'geom', type='box', solref=[0.004, 1], solimp=[0.96, 0.995, 0.001])
    world = _add(root, 'worldbody')
    motors = _add(root, 'actuator')

    def box(parent, key, size, mu, **kwargs):
        # 指垫或支撑的摩擦系数优先于物料，零摩擦用纯法向约束。
        _add(
            parent,
            'geom',
            name=key,
            size=[v / 2 for v in size],
            priority=int(key != 'part'),
            friction=[mu, 0, 0],
            condim=3 if mu else 1,
            **kwargs,
        )

    for key in ('source', 'target'):
        pad = p['supports'][key]
        if pad:
            pos = pad['pose']
            box(world, key, pad['size'], pad['friction'], pos=pos[:3], euler=[0, 0, pos[3]])
    bodies = {'base': world}
    masses = [*p['assembly']['masses'], p['gripper']['mass'], p['gripper']['mass']]
    for i, row in enumerate(a.spec['links']):
        key, axis, home = row['id'], row['axis'], row['home']
        hinge = row['joint'] == 'revolute'
        # MuJoCo 以 q-ref 为位移，初始构型必须含有 home 变换。
        pos = row['origin'][:3]
        if not hinge:
            pos = [x + v * home for x, v in zip(pos, axis)]
        body = bodies[key] = _add(
            bodies[row['parent']], 'body', name=key, pos=pos, euler=[0, 0, home if hinge else 0]
        )
        _add(
            body,
            'joint',
            name=key,
            type='hinge' if hinge else 'slide',
            axis=axis,
            ref=home,
            limited='true',
            range=row['limits'],
            solreflimit=[0.004, 1],
        )
        (shape,) = row['shapes']
        box(
            body,
            key,
            shape['size'],
            p['gripper']['friction'] if i >= 4 else 0.4,
            mass=masses[i],
            pos=shape['pose'][:3],
        )
        limit = p['control']['limit'][min(i, 4)]
        _add(
            motors,
            'motor',
            name=key,
            joint=key,
            gear=1,
            forcelimited='true',
            forcerange=[-limit, limit],
        )
    _add(bodies['Yaw'], 'site', name='Grip', size=0.002)
    part = p['part']
    start = part['start']
    body = _add(world, 'body', name='part', pos=start[:3], euler=[0, 0, start[3]])
    _add(body, 'freejoint', name='part')
    box(body, 'part', part['size'], 0, mass=part['mass'], rgba=[0.95, 0.5, 0.1, 1])
    ET.indent(root)
    return ET.tostring(root, encoding='unicode') + '\n'
