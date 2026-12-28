"""只读逐步观测，按外部要求核算载荷、双指摩擦、转运和稳定支撑。"""

import math
from itertools import zip_longest

from planning import require


def _angle(part, yaw):
    # 与纯偏航目标的相对四元数。翻倒和侧倾也计入误差。
    w, x, y, z = part[3:]
    c, s = math.cos(yaw / 2), math.sin(yaw / 2)
    return 2 * math.atan2(math.hypot(x, y, z * c - w * s), abs(w * c + z * s))


def _clock(p):
    for phase, steps in p['steps'].items():
        for i in range(steps):
            yield phase, i
    yield 'rest', p['steps']['rest']


def _balance(previous, current, dt, mass, weight):
    forces = previous['contacts'].values()
    residual = []
    for i in range(3):
        applied = sum(contact['force'][i] for contact in forces) - (weight if i == 2 else 0)
        rate = (current['twist'][i] - previous['twist'][i]) / dt
        residual.append(mass * rate - applied)
    return math.hypot(*residual)


def evaluate(p, frames):
    """逐帧评定。保留每项最差值与首次越界，失败后仍读完整个序列。"""
    dt = p['control']['dt']
    start, goal, mass = (p['part'][k] for k in ('start', 'goal', 'mass'))
    weight = mass * p['gravity']
    stroke = p['gripper']['stroke']
    limits = [*p['assembly']['limits'], [0, stroke], [0, stroke]]
    steps = sum(p['steps'].values())
    speeds = p['assembly']['speeds']
    caps = p['control']['limit']
    tol = p['checks']
    axes = p['axes']
    peaks, saturated = dict.fromkeys(axes, 0.0), dict.fromkeys(axes, 0)
    checks = {}
    first = previous = None
    carry_shear = 0.0
    carry_start = None
    support = {}

    def check(key, value, bound, *, minimum=False):
        nonlocal first
        require(math.isfinite(value), f'非有限观测 {key}')
        prior = checks.get(key)
        if prior and (value >= prior['actual'] if minimum else value <= prior['actual']):
            return
        ok = value >= bound if minimum else value <= bound
        result = {'ok': ok, 'tick': tick, 'phase': phase, 'actual': value}
        result['min' if minimum else 'max'] = bound
        checks[key] = result
        if first is None and not ok:
            first = dict(code=key, **result)

    for tick, (at, row) in enumerate(zip_longest(_clock(p), frames)):
        require(at and row, '动力学轨迹帧数不符')
        phase, index = at
        require(
            row['tick'] == tick and row['phase'] == phase and row['t'] == tick * dt,
            f'第 {tick} 步时钟或阶段不符',
        )
        part, twist, q, contacts = (row[k] for k in ('part', 'twist', 'q', 'contacts'))
        if previous:
            check(
                'force_balance', _balance(previous, row, dt, mass, weight), max(1e-5, 1e-5 * weight)
            )
            predicted = [x + dt * v for x, v in zip(previous['part'][:3], twist)]
            check('integration', math.dist(part[:3], predicted), 1e-9)
        previous = row
        for i, axis in enumerate(axes):
            j = min(i, 4)
            lo, hi = limits[i]
            check('joint_overrun', max(0, lo - q[i], q[i] - hi), 0.0001)
            check('speed_ratio', abs(row['dq'][i]) / speeds[j], 1.000001)
            force, command = row['force'][i], row['ctrl'][i]
            peaks[axis] = max(peaks[axis], abs(force))
            saturated[axis] += int(abs(command) > caps[j] and tick < steps)
            check('drive_error', abs(force - min(caps[j], max(-caps[j], command))), 1e-9)
        check('unexpected_contacts', len(row['collisions']), 0)
        for key, contact in contacts.items():
            check('penetration', contact['depth'], 0.001)
            check('friction_cone', contact['cone_error'], 1e-6)
            if key in ('Left', 'Right'):
                shear = math.hypot(*contact['friction'])
                check('jaw_friction', shear - contact['normal'] * p['gripper']['friction'], 1e-6)

        initial = phase == 'settle' and index >= p['steps']['settle'] // 2
        if initial or phase == 'rest':
            key, target = ('source', start) if initial else ('target', goal)
            # 只认可台面向上的法向分量，侧壁摩擦悬停不能算作落稳。
            force_z = (
                contacts[key]['force'][2] - contacts[key]['friction'][2] if key in contacts else 0.0
            )
            support[key] = force_z
            check(key + '_support', abs(force_z / weight - 1), 0.2)
            check(key + '_exclusive', len(contacts.keys() - {key}), 0)
            check(key + '_position', math.dist(part[:3], target[:3]), tol['position'])
            check(key + '_angle', _angle(part, target[3]), tol['angle'])
            check(key + '_speed', math.hypot(*twist[:3]), tol['linear_speed'])
            check(key + '_spin', math.hypot(*twist[3:]), tol['angular_speed'])

        if phase in ('grip', 'lift', 'carry', 'lower'):
            for key in ('Left', 'Right'):
                normal = contacts[key]['normal'] if key in contacts else 0.0
                check(key + '_normal', normal, tol['min_normal'], minimum=True)
            check('slip', math.dist(part[:3], q[:3]), tol['max_slip'])
            check('grip_angle', _angle(part, q[3]), tol['angle'])
        if phase == 'carry':
            if index == 0:
                carry_start = part[:2]
                check('pickup_xy', math.dist(carry_start, start[:2]), tol['max_slip'])
            check('lift', part[2] - max(start[2], goal[2]), tol['min_lift'], minimum=True)
            check('airborne', len(contacts.keys() - {'Left', 'Right'}), 0)
            shear = sum(contacts[k]['friction'][2] for k in ('Left', 'Right') if k in contacts)
            carry_shear += shear
            check('friction_z', shear, 0.5 * weight, minimum=True)
        if phase == 'lower' and index == 0:
            check(
                'transfer',
                math.dist(carry_start, part[:2]),
                math.dist(start[:2], goal[:2]) - 2 * tol['max_slip'],
                minimum=True,
            )
            check('arrival_xy', math.dist(part[:2], goal[:2]), tol['max_slip'])
            check('carry_load', abs(carry_shear / p['steps']['carry'] / weight - 1), 0.05)
        if phase == 'open' and index == 0:
            check('lowered', abs(part[2] - goal[2]), p['control']['release_gap'] + tol['max_slip'])
            check('release_xy', math.dist(part[:2], goal[:2]), tol['max_slip'])
        if phase in ('retreat', 'rest'):
            check('released', len(contacts.keys() & {'Left', 'Right'}), 0)
            check('reopened', max(q[4:]), stroke * 0.1)
        if phase == 'rest':
            check('retracted', q[2] - goal[2], tol['min_lift'], minimum=True)

    return {
        'ok': first is None,
        'first_unmet': first,
        'checks': checks,
        'frames': tick + 1,
        'duration': tick * dt,
        'weight': weight,
        'peak_force': peaks,
        'saturated_steps': saturated,
        'mean_carry_friction_z': carry_shear / p['steps']['carry'],
        'support_z': support,
        'final_part': part,
        'final_twist': twist,
    }
