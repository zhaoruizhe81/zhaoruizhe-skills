"""Closed-loop exam inputs. Only the issuer may change the apparatus or the stimuli."""

import math
from copy import deepcopy

from planning import require

from .assembly import _fields
from .behaviors import real
from .challenge import _json
from .process_window import complete, includes
from .project import encode


def checks(plan):
    return plan.get('mechanism', {}).get('checks', []) + plan['checks']


def limits(plan):
    axes = plan.get('servo', {}).get('axes', {})
    return {key: min(row['limit'], axes.get(key, {}).get('limit', row['limit']))
            for key, row in plan['physics']['motors'].items()}


def select(plan):
    """Run the same design search as coupled once per question, outside the attempt loop."""
    from . import morphology

    require(not plan.keys() & {'mechanism', 'topology'}, '机构来源只能选一项')
    files, result = morphology._search(morphology.Request(plan['morphology']))
    require(result['ok'], f"题目机构搜索失败 {result['first_unmet']}")
    return {name: files[name] for name in ('search.json', 'topology.json')}


def selected(plan, topology):
    raw = dict(plan, topology=_json(topology))
    del raw['morphology']
    return raw


def _patch(rows, changes, label, allowed, defaults, *, extend=False):
    require(isinstance(changes, dict) and changes, f'{label} 须为非空对象')
    for key, patch in changes.items():
        require(extend or key in rows, f'{label} 不存在 {key}')
        _fields(patch, f'{label}.{key}', '', allowed)
        row = rows.setdefault(key, {})
        require(patch and any(v != row.get(k, defaults.get(k)) for k, v in patch.items()),
                f'{label}.{key} 扰动未改变参数')
        row.update(deepcopy(patch))


def _variant(base, change):
    _fields(change, 'hidden', '', 'physics sensors samples')
    require(change, '隐藏工况为空')
    plan = deepcopy(base)
    if 'physics' in change:
        physics = change['physics']
        _fields(physics, 'physics', '', 'links loads motors')
        require(physics, '隐藏物理参数为空')
        for kind, rows in physics.items():
            fields = {'motors': 'damping frictionloss', 'links': 'mass friction',
                      'loads': 'mass friction pose'}[kind]
            _patch(plan['physics'].setdefault(kind, {}), rows, kind, fields,
                   dict(damping=0, frictionloss=0, friction=0.6), extend=kind == 'links')
    if 'sensors' in change:
        _patch(plan.get('sensors', {}), change['sensors'], 'sensors',
               'delay max_age noise bias seed faults', dict(delay=0, noise=0, bias=0, seed=0, faults=[]))
    if 'samples' in change:
        require('mechanism' in plan, '外部采样扰动须使用 v3 输入')
        plan['samples'] = deepcopy(change['samples'])
    return plan


def validate_samples(inputs, schedule, dt, last_tick, *, required_tick=0):
    """Check the external image even on scans an early-stopping attempt would never reach."""
    from .sensors import Bank

    bank = Bank(None, {'inputs': inputs})
    previous = -1
    observed = set()
    if 0 not in schedule:
        initial, _ = bank.read(0, {'t': 0.0}, None)
        observed.update(initial.items())
    for tick, packet in schedule.items():
        require(tick <= last_tick, f'采样周期 {tick} 超过控制时限或物理步数上限')
        require(packet, f'周期 {tick} 缺少采样')
        # Between two updates the last skipped scan has the oldest input image.
        if tick > previous + 1:
            failure = bank.expired((tick - 1) * dt)
            require(not failure, failure)
        try:
            bits, _ = bank.read(tick, {'t': tick * dt}, packet)
            observed.update(bits.items())
        except ValueError as exc:
            raise ValueError(f'周期 {tick} 的外部采样无效，{exc}') from exc
        previous = tick
    if required_tick > previous:
        failure = bank.expired(required_tick * dt)
        require(not failure, failure)
    return observed


def distinct_scenarios(scenarios):
    """Compare validated stimuli without changing the original packets used for replay."""
    seen = {}
    for tag, plan in scenarios:
        # Bank has already checked per-port sequence, freshness and uniqueness.
        # Only the timestamp, value and arrival tick affect the input image.
        samples = tuple((row['tick'], tuple(sorted((p['signal'], p['t'], p['value']) for p in row['samples'])))
                        for row in plan.get('samples', []))
        key = (plan.get('physics', {}), plan.get('sensors', {}), samples)
        for previous, prior in seen.items():
            require(key != prior, f'{tag} 与 {previous} 的工况重复，环境和外部采样没有实际变化')
        seen[tag] = key


def validate_windows(checks, dt, duration, *, control_dt=None):
    required = 0
    for check in checks:
        if check['kind'] == 'window':
            require(complete(check, duration), '工艺窗口超出试验时限')
            required = max(required, check['end'])
            if dt is not None:
                # Compare actual grid timestamps, including non-integral window boundaries.
                i = int(check['start'] / dt)
                require(any(includes(check, j * dt) for j in (i, i + 1, i + 2)), '窗口内没有完整物理步')
        if 'seconds' in check:
            require(check['seconds'] <= duration + 1e-12, '保持时长超出试验时限')
            required = max(required, check['seconds'])
        if control_dt and check['kind'] in ('visits', 'axis_visits'):
            points = check.get('targets', check.get('values'))
            required = max(required, (len(points) - 1) * control_dt)
    if not control_dt:
        return 0
    ticks = math.ceil(required / control_dt - 1e-10)
    require(ticks * control_dt <= duration + 1e-9, '试验时限不足以完成实测控制帧')
    return ticks


def validate_scenario(plan, root):
    from . import coupled
    from .rigid_sweep import Sweep

    # Compile in the exact key order used when the examiner writes plan.json.
    exp = coupled.Experiment(_json(encode(plan)), root)
    first = exp.plant.state()['failure'] or Sweep(exp.plant, exp.physics).summary()['first_unmet']
    require(not first, f'题目初态物理检查失败 {first}')
    dt = exp.p['dt']
    ticks = min(math.floor(exp.p['timeout'] / dt + 1e-9), 60000 // exp.stride)
    require(ticks > 0, '物理步预算不足一个控制周期')
    inputs = {key: spec for key, spec in exp.p.get('inputs', {}).items()
              if spec['source'] in ('analog', 'digital') and key not in exp.bindings}
    steps = ticks * exp.stride
    required = validate_windows(checks(plan), exp.plant.dt, steps * exp.plant.dt, control_dt=dt)
    validate_samples(inputs, exp.schedule, dt, ticks, required_tick=required)
    for key, channel in exp.loop.bank.channels.items():
        require(channel.delay < steps, f'{key} 延迟超过试验时限')
        require(not channel.required or channel.max_age + 1e-9 >= channel.delay * exp.plant.dt,
                f'{key} 必需通道的延迟超过有效期')
        for _, end, kind, _ in channel.faults:
            recovery = int(channel.required and kind in ('drop', 'stuck'))
            require(end + channel.delay + recovery <= steps,
                    f'{key} 故障到达或恢复超出试验时限')
    return exp


def prepare(plan, hidden, editable, root):
    _fields(plan, '题目', 'version physics servo checks', 'mechanism topology sensors samples bindings')
    require(type(plan['version']) is int and plan['version'] == 4 and
            ('mechanism' in plan) != ('topology' in plan), '题目须内嵌一份 v3 机构或 v1 拓扑')
    model = plan.get('mechanism', plan.get('topology'))
    require(isinstance(model, dict) and 'path' not in model and model.get('modules', []) == [],
            '题目须自包含，禁止引用外部工程或模块')
    require(editable in (['servo'], ['servo', 'program'], ['program', 'servo']) and
            ('program' not in editable or 'mechanism' in plan), 'editable 仅允许 servo 和 v3 program')
    require(isinstance(hidden, list) and 1 <= len(hidden) <= 32, '每题须有 1~32 个隐藏工况')
    validate_scenario(plan, root)
    objectives = {'axis', 'at', 'visits', 'interlock', 'load', 'force'}
    if 'program' not in editable:
        objectives.add('tracking')
    # An editable reference can be held at home for a perfect tracking score.
    require(any(c['kind'] in objectives or (c['kind'] == 'window' and
                (c['metric'] != 'tracking' or 'tracking' in objectives)) for c in checks(plan)),
            '缺少冻结的实测任务判据')
    scenarios = [plan]
    for i, change in enumerate(hidden, 1):
        try:
            variant = _variant(plan, change)
            validate_scenario(variant, root)
        except ValueError as exc:
            raise ValueError(f'隐藏工况 {i} 无效，{exc}') from exc
        scenarios.append(variant)
    distinct_scenarios((f'隐藏工况 {i}' if i else '公开工况', p) for i, p in enumerate(scenarios))
    return scenarios


def public(plan):
    question = deepcopy(plan)
    del question['servo']
    if 'mechanism' in question:
        del question['mechanism']['program']
    return encode(question)


def combine(scenarios, editable, source, root):
    """Replace whole controller sections, never merge arbitrary user-supplied paths."""
    from . import coupled

    submission = _json(source)
    _fields(submission, '交卷', ' '.join(editable))
    servo = submission['servo']
    _fields(servo, 'servo', '', 'axes corrections recovery online')
    axes = servo.setdefault('axes', {})
    caps = limits(scenarios[0])
    require(isinstance(axes, dict) and axes.keys() <= caps.keys(), '伺服轴不属于冻结的电机集合')
    for key, cap in caps.items():
        row = axes.setdefault(key, {})
        require(isinstance(row, dict), f'{key} 伺服参数须为对象')
        real(row.setdefault('limit', cap), f'{key}.limit 超出冻结限值 {cap}', 1e-12, cap)
    plans = []
    for scenario in scenarios:
        plan = deepcopy(scenario)
        plan['servo'] = servo
        if 'program' in editable:
            plan['mechanism']['program'] = submission['program']
        # Validate the exact key order used by the subsequent replay.
        blob = encode(plan)
        coupled.validate(_json(blob), root)
        plans.append(blob)
    return plans
