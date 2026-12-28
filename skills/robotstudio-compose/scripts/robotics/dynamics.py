"""受限力驱动的平行夹持试验。只向电机写指令，物料全程自由积分。"""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
from planning import require, unique

from . import dynamics_model as model


def _commands(p):
    """五次插值生成滑台、腕部和两指的参考值，末端保留一次终态观测。"""
    start, goal = p['part']['start'], p['part']['goal']
    stroke, z = p['gripper']['stroke'], p['carry_z']
    pickup = [*start, 0, 0]
    grip = [*start, stroke, stroke]
    high = [*goal[:2], z, goal[3]]
    low = [*goal[:2], goal[2] + p['control']['release_gap'], goal[3]]
    targets = {
        'settle': pickup,
        'close': grip,
        'grip': grip,
        'lift': [*start[:2], z, start[3], stroke, stroke],
        'carry': [*high, stroke, stroke],
        'lower': [*low, stroke, stroke],
        'open': [*low, 0, 0],
        'retreat': [*high, 0, 0],
        'rest': [*high, 0, 0],
    }
    last = pickup
    for phase, target in targets.items():
        n = p['steps'][phase]
        delta = [b - a for a, b in zip(last, target)]
        for i in range(n):
            u = i / n
            s = u**3 * (10 + u * (-15 + 6 * u))
            v = 30 * (u * (1 - u)) ** 2 / (n * p['control']['dt'])
            yield phase, [a + s * b for a, b in zip(last, delta)], [v * b for b in delta]
        last = target
    yield 'rest', last, [0] * 6


def _contacts(mj, m, d, names, wrench):
    pairs, unexpected = {}, set()
    for i, contact in enumerate(d.contact):
        a, b = names[contact.geom1], names[contact.geom2]
        if 'part' not in (a, b):
            unexpected.add(f'{a}/{b}')
            continue
        key, sign = (a, 1) if b == 'part' else (b, -1)
        if key not in ('Left', 'Right', 'source', 'target'):
            unexpected.add(f'{key}/part')
        mj.mj_contactForce(m, d, i, wrench)
        # 接触基按行存储，正方向作用于 geom2。统一换算为世界系对物料施力。
        basis = contact.frame.reshape(3, 3)
        normal, u, v = wrench[:3].tolist()
        shear = sign * (u * basis[1] + v * basis[2])
        total = shear + (sign * normal) * basis[0]
        if key not in pairs:
            pairs[key] = {
                'points': 0,
                'normal': 0,
                'force': [0.0, 0.0, 0.0],
                'friction': [0.0, 0.0, 0.0],
                'depth': 0,
                'cone_error': 0,
            }
        row = pairs[key]
        row['points'] += 1
        row['normal'] += normal
        row['depth'] = max(row['depth'], -float(contact.dist))
        excess = math.hypot(u, v) - float(contact.friction[0]) * normal
        row['cone_error'] = max(row['cone_error'], excess, -normal)
        for axis in range(3):
            row['force'][axis] += float(total[axis])
            row['friction'][axis] += float(shear[axis])
    return pairs, sorted(unexpected)


def _simulate(mj, p, xml):
    m = mj.MjModel.from_xml_string(xml)
    d = mj.MjData(m)
    require(
        (m.nq, m.nv, m.nu, m.neq, m.ntendon) == (13, 12, 6, 0, 0)
        and m.joint('part').id == 6
        and m.jnt_type[6] == mj.mjtJoint.mjJNT_FREE
        and all(m.joint(k).id == m.actuator(k).id == i for i, k in enumerate(model.AXES)),
        '动力学模型拓扑与控制轴不符',
    )
    names = [m.geom(i).name for i in range(m.ngeom)]
    wrench = np.empty(6)
    c = p['control']
    # 仅前馈空载 Z 滑台、腕与两指自重，仍经同一个限力电机。
    empty = sum(p['assembly']['masses'][2:]) + 2 * p['gripper']['mass']
    kp, kd = ([*c[k], c[k][-1]] for k in ('kp', 'kd'))
    end = sum(p['steps'].values())
    for tick, (phase, ref, rate) in enumerate(_commands(p)):
        # Euler 步后的接触、驱动力仍属于步首。先快照步首状态，避免错配一帧。
        q, v = d.qpos.tolist(), d.qvel.tolist()
        ctrl = [kp[i] * (ref[i] - q[i]) + kd[i] * (rate[i] - v[i]) for i in range(6)]
        ctrl[2] += p['gravity'] * empty
        d.ctrl[:] = ctrl
        if tick < end:
            mj.mj_step(m, d)
        else:
            mj.mj_forward(m, d)
        require(
            not any(d.warning.number) and abs(d.time - min(tick + 1, end) * c['dt']) < 1e-8,
            f'MuJoCo 第 {tick} 步出现警告或时钟异常',
        )
        contacts, collisions = _contacts(mj, m, d, names, wrench)
        yield {
            'tick': tick,
            't': tick * c['dt'],
            'phase': phase,
            'q': q[:6],
            'dq': v[:6],
            'ref': ref,
            'rate': rate,
            'ctrl': ctrl,
            'force': d.actuator_force.tolist(),
            'part': q[6:],
            'twist': v[6:],
            'contacts': contacts,
            'collisions': collisions,
        }


def _encode(x):
    return (
        json.dumps(x, allow_nan=False, ensure_ascii=False, separators=(',', ':')) + '\n'
    ).encode()


def _trial(plan, directory, replay):
    from .dynamics_checks import evaluate

    require(plan.is_file() and plan.stat().st_size <= 65536, '需要 64 KiB 以内的试验规划')
    source = plan.read_bytes()
    p = model.resolve(json.loads(source.decode('utf-8-sig'), object_pairs_hook=unique))
    a = model.assembly(p)
    xml = model.xml(p, a)
    try:
        import mujoco as mj
    except ImportError as exc:
        raise ValueError('动力学试验需要安装 mujoco') from exc

    inputs = {
        'plan.json': source,
        'resolved.json': _encode(p),
        'assembly.json': _encode(a.spec),
        'model.xml': xml.encode(),
    }
    if replay:
        require(directory.is_dir() and not directory.is_symlink(), '需要动力学实测目录')
        paths = list(directory.iterdir())
        require(
            {f.name for f in paths} == {*inputs, 'trace.jsonl', 'verdict.json'}
            and all(f.is_file() and not f.is_symlink() for f in paths),
            '动力学证据文件缺失、多余或为链接',
        )
    else:
        directory.mkdir(parents=True, exist_ok=False)

    def evidence(key, data):
        path = directory / key
        if replay:
            require(
                path.stat().st_size == len(data) and path.read_bytes() == data,
                f'动力学重放不符 {key}',
            )
        else:
            with path.open('xb') as fp:
                fp.write(data)

    for key, data in inputs.items():
        evidence(key, data)
    digest = hashlib.sha256()

    def record(fp):
        for row in _simulate(mj, p, xml):
            line = _encode(row)
            if replay:
                require(fp.read(len(line)) == line, f'重放轨迹不符 trace.jsonl 第 {row["tick"]} 步')
            else:
                fp.write(line)
            digest.update(line)
            yield row
        if replay:
            require(not fp.read(1), 'trace.jsonl 存在多余记录')

    with (directory / 'trace.jsonl').open('rb' if replay else 'xb') as fp:
        result = evaluate(p, record(fp))
    hashes = {key: hashlib.sha256(data).hexdigest() for key, data in inputs.items()}
    hashes['trace.jsonl'] = digest.hexdigest()
    result.update(
        status='passed' if result['ok'] else 'failed',
        backend='mujoco',
        version=mj.__version__,
        plan=hashes['plan.json'],
        files=hashes,
    )
    evidence('verdict.json', _encode(result))
    return dict(result, reproduced=True) if replay else result


def run(plan: Path, out: Path) -> dict:
    """在新目录中执行试验；失败样本也保留全程证据。"""
    return _trial(Path(plan), Path(out), False)


def audit(plan: Path, directory: Path) -> dict:
    """根据外部规划重建和重算，逐字节核对目录内所有文件。"""
    return _trial(Path(plan), Path(directory), True)
