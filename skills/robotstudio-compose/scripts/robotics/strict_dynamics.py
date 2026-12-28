"""Compare the unmodified rig to an issuer-defined fixture, then remeasure locked limits."""

from copy import deepcopy

from planning import require

from . import dynamics as backend
from . import dynamics_checks, dynamics_model
from .behaviors import real
from .strict_common import check, fields

EXTRA = ('resolved.json',)
__all__ = ['EXTRA', 'apply', 'backend', 'compile_spec', 'measure']


def apply(raw, trial):
    plan = deepcopy(raw)
    if 'mass' in trial:
        plan['part']['mass'] = trial['mass']
    if 'friction' in trial:
        plan['gripper']['friction'] = trial['friction']
    return plan


def compile_spec(spec, rows, inputs, hidden):
    fields(spec, 'gravity part gripper supports', 'assembly control checks stroke_min')
    minimum = spec.get('stroke_min')
    original = {k: v for k, v in spec.items() if k != 'stroke_min'}
    original.update(version=1, name='Rig')
    p = dynamics_model.resolve(deepcopy(original))
    require(all(p['supports'].values()), '动力学题须冻结两处支撑')
    if 'stroke_min' in spec:
        real(minimum, 'stroke_min', 0.0005, p['gripper']['stroke'])
    seen = {(p['part']['mass'], p['gripper']['friction'])}
    for trial in hidden:
        fields(trial, '', 'mass friction')
        variant = dynamics_model.resolve(apply(original, trial))
        pair = variant['part']['mass'], variant['gripper']['friction']
        require(pair not in seen, '载荷和摩擦与已有工况相同')
        seen.add(pair)
    keys = {'dt', 'limit', *spec.get('control', {})}
    control = {k: p['control'][k] for k in keys}
    return {k: p[k] for k in ('gravity', 'part', 'gripper', 'supports', 'assembly', 'checks')} | {
        'control': control,
        **({'stroke_min': minimum} if minimum is not None else {}),
    }


def measure(spec, observed, trial):
    actual = observed['resolved.json']
    frozen = apply(spec, trial or {})
    if 'stroke_min' in frozen:
        minimum, maximum = frozen['stroke_min'], frozen['gripper']['stroke']
        stroke = actual['gripper']['stroke']
        yield check('rig.stroke', [minimum, maximum], stroke, minimum <= stroke <= maximum)
        frozen['gripper']['stroke'] = stroke
    for k in ('gravity', 'part', 'gripper', 'supports', 'assembly'):
        yield check(f'rig.{k}', frozen[k], actual[k])
    for k, limit in frozen['control'].items():
        yield check(f'rig.control.{k}', limit, actual['control'][k])
    for k, limit in frozen['checks'].items():
        submitted = actual['checks'][k]
        ok = submitted >= limit if k.startswith('min_') else submitted <= limit
        yield check(f'rig.checks.{k}', limit, submitted, ok)
    # Recompute from primary rows, including slip, contact, speed and attitude. Do
    # not reuse plan thresholds or trust the stored aggregate/verdict.
    report = dynamics_checks.evaluate(
        dict(actual, checks=frozen['checks']), observed['trace.jsonl']
    )
    for k, row in report['checks'].items():
        bounds = {which: row[which] for which in ('min', 'max') if which in row}
        measurement = {key: row[key] for key in ('actual', 'tick', 'phase')}
        yield check(f'measured.{k}', bounds, measurement, row['ok'], 'measured')
