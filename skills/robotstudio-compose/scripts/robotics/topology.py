"""Generate and replay constrained linkage motion as a self-contained v3 program."""

import json
import math
from pathlib import Path

import numpy as np
from planning import require, unique

from .assembly import _bounded_step, pose
from .project import encode, put, sha
from .topology_model import Infeasible, Model
from .topology_verify import Refine, verify


def _correct(model, z, t):
    free = slice(model.nd, None)
    for _ in range(40):
        residual, jac, spans = model.system(z, t)
        error = math.hypot(*residual)
        if error <= 1e-11:
            model.rank(jac, spans, t)
            return jac
        if not len(z[free]):
            break
        step = _bounded_step(jac[:, free], -residual, (model.low - z)[free], (model.high - z)[free], 1e-9)
        if max(abs(step)) < 1e-13:
            break
        for k in range(12):
            candidate = z.copy()
            candidate[free] = np.clip(z[free] + step * 0.5 ** k, model.low[free], model.high[free])
            try:
                nxt = model.system(candidate, t)[0]
            except Infeasible:
                continue
            if math.hypot(*nxt) < error:
                z[:] = candidate
                break
        else:
            break
    worst = max(zip(model.cuts, spans), key=lambda pair: math.hypot(*residual[pair[1]]))[0]
    raise Infeasible('closure', f'{worst.id} 限位内闭合不可达或迭代未收敛，残差 {error:.8g}', t)


def _rates(model):
    for i, (key, law) in enumerate(model.drives.items()):
        for (t0, q0), (t1, q1) in zip(law.points, law.points[1:]):
            for t, q in ((t0, q0), (t1, q1)):
                if not model.low[i] - 1e-12 <= q <= model.high[i] + 1e-12:
                    raise Infeasible('limit', f'{key} 超出驱动或传动输出行程', t)
            peak = law.bounds[law.law][0] * abs(q1 - q0) / (t1 - t0)
            for edge in model.axes.values():
                rate = abs(model.coef[edge.index, i]) * peak
                if rate > edge.speed * (1 + 1e-10):
                    raise Infeasible('speed', f'{edge.id} 时间律峰值 {rate:.8g} 超速', t0)


def _trajectory(model, factor):
    dt = model.dt / factor
    z, jac = model.seed.copy(), None
    lower, upper = np.array([e.limits for e in model.axes.values()]).T
    speeds = np.array([e.speed for e in model.axes.values()])
    frames = []
    for tick in range(model.steps * factor + 1):
        t = tick * dt
        command = np.array([law.sample(tick, factor) for law in model.drives.values()])
        if jac is not None and model.cuts:
            # Continue on the previous assembly branch using its implicit tangent.
            rhs = -jac[:, :model.nd] @ (command - z[:model.nd])
            z[model.nd:] += np.linalg.lstsq(jac[:, model.nd:], rhs, rcond=1e-12)[0]
            z = np.clip(z, model.low, model.high)
        z[:model.nd] = command
        jac = _correct(model, z, t)
        q = model.expand(z)
        if not np.isfinite(q).all() or np.any(q < lower - 1e-11) or np.any(q > upper + 1e-11):
            raise Infeasible('limit', '闭合解超出关节限位', t)
        q = np.clip(q, lower, upper)
        if frames:
            rates = abs(q - frames[-1]) / dt
            if np.any(rates > speeds * (1 + 1e-10)):
                key = model.names[(rates / speeds).argmax()]
                raise Infeasible('speed', f'{key} 超速或闭合分支不连续', t)
        frames.append(q)
    return frames


def _program(model, frames, dt):
    a = model.assembly(frames[0])
    indices = [model.axes[k].index for k in a.names]
    moves = [dict(op='joint', to=dict(zip(a.names, q[indices].tolist()))) for q in frames[1:]]
    checks = [dict(kind='axis', joint=k, value=v, tolerance=1e-8) for k, v in moves[-1]['to'].items()]
    samples = [a.fk(frames[i][indices])[1] for i in sorted({0, len(frames) // 2, len(frames) - 1})]
    for key in model.tools:
        targets = [pose(s[key]) for s in samples]
        checks.append(dict(kind='visits', tool=key, targets=targets, tolerance=1e-8))
        checks.append(dict(kind='at', tool=key, target=targets[-1], tolerance=1e-8))
    checks.append(dict(kind='duration', maximum=dt * len(moves)))
    return dict(version=3, name=model.name, dt=dt, timeout=dt * len(moves), assembly=a.spec,
                program={'Linkage': moves}, checks=checks)


def _build(model, source):
    files = {'source.json': source, 'topology.json': encode(model.graph)}
    result = dict(name=model.name, fingerprint=sha(source), cycle_rank=len(model.cuts),
                  requested_dt=model.dt, tolerance=model.tol, attempts=[], delivered=False,
                  verified_contacts=False, v3_replayed=False)
    try:
        _rates(model)
        for level in range(model.refinements + 1):
            factor = 2 ** level
            dt = model.dt / factor
            try:
                joints = _trajectory(model, factor)
                plan = _program(model, joints, dt)
                trace, metrics = verify(model, plan, joints, factor)
            except Infeasible as exc:
                result['attempts'].append(dict(dt=dt, failure=exc.failure))
                retry = isinstance(exc, Refine) or (exc.failure['t'] > 0 and exc.failure['code'] in
                                                    ('closure', 'speed', 'branch'))
                if not retry or level == model.refinements or dt / 2 < 0.001 or model.steps * factor > 2048:
                    raise
                continue
            result['attempts'].append(dict(dt=dt, failure=None))
            result.update(ok=True, status='verified', first_unmet=None, plan='plan.json',
                          dt=dt, refinements=level, **metrics)
            files.update({'plan.json': encode(plan), 'trace.json': encode(trace)})
            break
    except Infeasible as exc:
        result.update(ok=False, status='failed', first_unmet=exc.failure)
    files['result.json'] = encode(result)
    files['manifest.json'] = encode(dict(version=1, files={k: sha(v) for k, v in files.items()}))
    return files, result


def _compute(plan):
    source = Path(plan).read_bytes()
    spec = json.loads(source.decode('utf-8-sig'), object_pairs_hook=unique)
    encode(spec)  # Also reject non-finite input outside the numerical solver.
    try:
        with np.errstate(invalid='raise', over='raise', divide='raise'):
            return _build(Model(spec), source)
    except (ArithmeticError, np.linalg.LinAlgError) as exc:
        raise ValueError('拓扑约束超出数值范围或矩阵求解失败') from exc


def run(plan: Path, out: Path) -> dict:
    """Solve the specification and write a new evidence directory, retaining failed attempts."""
    out = Path(out)
    require(not out.exists() and not out.is_symlink(), '拓扑输出必须是新目录')
    files, result = _compute(plan)
    out.mkdir(parents=True, exist_ok=False)
    for key, blob in files.items():
        put(out / key, blob)
    return result


def audit(plan: Path, directory: Path) -> dict:
    """Rebuild from the original bytes, including v3 execution and independent interval tests."""
    directory = Path(directory)
    require(directory.is_dir() and not directory.is_symlink(), '拓扑证据目录缺失或为符号链接')
    entries = list(directory.iterdir())
    require(all(f.is_file() and not f.is_symlink() for f in entries), '拓扑证据只接受普通文件')
    files, result = _compute(plan)
    require({f.name for f in entries} == files.keys(), '拓扑证据缺失或存在多余文件')
    for key, expected in files.items():
        path = directory / key
        require(path.stat().st_size == len(expected) and path.read_bytes() == expected,
                f'按原始输入重放不符 {key}')
    if result['ok']:
        # Replay the saved program itself. Cut coordinates are measured against the two
        # physical ports; no Newton solution or saved residual enters this second check.
        model = Model(json.loads(files['source.json'].decode('utf-8-sig')))
        saved = json.loads((directory / 'trace.json').read_bytes())
        program = json.loads((directory / 'plan.json').read_bytes())
        q = [np.array(r['q']) for r in saved['frames']]
        observed, metrics = verify(model, program, q, 2 ** result['refinements'])
        require(encode(observed) == files['trace.json'] and all(result[k] == v for k, v in metrics.items()),
                '从归档控制帧复算的刚体轨迹、闭合误差或限位与记录不符')
    return dict(result, reproduced=True, archived_replay=result['ok'])
