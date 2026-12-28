"""Single-sample interventions with a second, decision-local causal check."""

from collections import deque
from copy import deepcopy
from types import SimpleNamespace

from planning import load, require

from . import controller, machine
from . import feedback as backend
from .assembly import Assembly, validate_shape
from .behaviors import name, real, value
from .limits import within
from .project import encode, sha
from .strict_common import check, fields

EXTRA = ('verdict.json', 'mujoco.json')


def _state(spec, reading):
    if spec['source'] == 'digital':
        value('bool', reading)
        return reading
    return real(reading, '模拟量') >= spec['threshold']


def _sensors(spec, inputs, assembly):
    definitions = spec['inputs']
    require(isinstance(definitions, dict) and 1 <= len(definitions) <= 64, '缺少输入定义')
    require(
        len({k.lower() for k in definitions} | {'rsq_hold'}) == len(definitions) + 1, '输入名称冲突'
    )
    last = {}
    for key, sensor in definitions.items():
        name(key)
        require(isinstance(sensor, dict), '输入须为对象')
        source = sensor.get('source')
        if source in ('joint', 'tool'):
            fields(
                sensor,
                'source joint value tolerance'
                if source == 'joint'
                else 'source tool target tolerance',
            )
            name(sensor[source])
            if assembly:
                scope = assembly.names if source == 'joint' else assembly.spec['tools']
                require(sensor[source] in scope, f'{key} 引用了装配中不存在的对象')
            value('positive', sensor['tolerance'])
            if source == 'joint':
                real(sensor['value'], key)
            else:
                value('pose', sensor['target'])
            continue
        require(source in ('analog', 'digital'), f'{key} 输入类型无效')
        fields(sensor, 'source initial max_age' + (' threshold' if source == 'analog' else ''))
        if source == 'analog':
            real(sensor['threshold'], key)
        _state(sensor, sensor['initial'])
        real(sensor['max_age'], key, 0, 3600)
        last[key] = (-1, 0)
    samples = {}
    for tick, packet in backend._schedule(inputs).items():
        now = tick * spec['dt']
        require(packet and now <= spec['timeout'] + 1e-9, '采样为空或在时限外')
        for row in packet:
            fields(row, 'signal seq t value')
            key = name(row['signal'])
            require(key in last and (tick, key) not in samples, f'未知、内部或重复的输入 {key}')
            seq, stamp = last[key]
            require(type(row['seq']) is int and row['seq'] > seq, f'{key} 采样序号倒置')
            real(row['t'], key, stamp, now + 1e-9)
            require(now - row['t'] <= definitions[key]['max_age'] + 1e-9, f'{key} 采样过期')
            last[key] = (row['seq'], row['t'])
            _state(definitions[key], row['value'])
            samples[tick, key] = row
    return samples


def _effect(effect, branch, spec, assembly):
    require(isinstance(effect, dict), '响应须为对象')
    output = 'output' in effect
    fields(effect, 'tick low high ' + ('output' if output else 'axis tolerance'))
    tick = effect['tick']
    require(
        type(tick) is int and branch['tick'] < tick <= spec['timeout'] / spec['dt'] + 1e-9,
        '响应周期须晚于判断且在时限内',
    )
    lo, hi = effect['low'], effect['high']
    if output:
        reserved = {k.lower() for k in spec['inputs']} | {'rsq_hold'}
        require(name(effect['output']).lower() not in reserved, '输入不能作为控制响应')
        require(type(lo) is bool and type(hi) is bool and lo != hi, '输出须规定不同的布尔状态')
    else:
        name(effect['axis'])
        if assembly:
            require(effect['axis'] in assembly.names, '响应轴不在冻结装配中')
        tol = real(effect['tolerance'], '响应容差', 0)
        require(abs(real(hi, '高态') - real(lo, '低态')) > 2 * tol, '两种轴位的响应区间须分离')


def compile_spec(spec, rows, inputs, hidden):
    fields(spec, 'dt timeout inputs checks effects', 'assembly obstacles')
    dt = real(spec['dt'], 'dt', 0.001, 0.25)
    real(spec['timeout'], 'timeout', dt, min(3600, 100000 * dt))
    assembly = Assembly(spec['assembly']) if 'assembly' in spec else None
    if assembly:
        spec['assembly'] = assembly.spec
    obstacles = spec.setdefault('obstacles', [])
    require(isinstance(obstacles, list) and len(obstacles) <= 128, 'obstacles 超限')
    spec['obstacles'] = [validate_shape(obj) for obj in obstacles]
    checks = spec['checks']
    require(isinstance(checks, list) and 1 <= len(checks) <= 256, '须冻结原工况 checks')
    for c in checks:
        require(isinstance(c, dict), '自检须为对象')
        # Validate check types now even when the author leaves assembly design open.
        scope = assembly or SimpleNamespace(names=[c.get('joint')], spec={'tools': [c.get('tool')]})
        controller.fields(c, scope)
    sensors = spec['inputs']
    samples = _sensors(spec, inputs, assembly)
    for row in rows:
        if row['kind'] == 'sample':
            r = row['expected']
            sample = samples.get((r['tick'], r['signal']))
            require(
                sample
                and sample['value'] == r['value']
                and isinstance(sample['value'], bool) == isinstance(r['value'], bool),
                f'{row["id"]} 与公开输入不符',
            )
    branches = {r['id']: r['expected'] for r in rows if r['kind'] == 'branch'}
    effects = spec['effects']
    require(
        branches and isinstance(effects, dict) and effects.keys() == branches.keys(),
        '每条判断须单独指定 effects',
    )
    seen = set()
    for key, branch in branches.items():
        at = branch['task'], branch['index']
        require(at not in seen, '同一判断重复引用')
        seen.add(at)
        signal = branch['signal']
        sample = samples.get((branch['tick'], signal))
        require(
            sample and _state(sensors[signal], sample['value']) == branch['state'],
            f'{key} 需要判断当期相符的新样本',
        )
        group = effects[key]
        require(isinstance(group, list) and 1 <= len(group) <= 32, f'{key} 缺少指定动作')
        for effect in group:
            _effect(effect, branch, spec, assembly)
    tested = set()
    for trial in hidden:
        fields(trial, 'branch value')
        key = trial['branch']
        require(key in branches, '隐藏工况须引用题面判断编号')
        b = branches[key]
        require(_state(sensors[b['signal']], trial['value']) != b['state'], f'{key} 未翻转输入电平')
        tested.add(key)
    require(tested == branches.keys(), '每条判断至少需要一组隐藏反事实')
    return dict(spec, branches=branches)


def schedule(contract, trial):
    rows = deepcopy(contract['inputs'])
    if trial:
        b = contract['engineering']['branches'][trial['branch']]
        packet = backend._schedule(rows)[b['tick']]
        sample = next(s for s in packet if s['signal'] == b['signal'])
        sample['value'] = trial['value']
    return rows


def bind(observed, inputs):
    samples = observed['samples.json']
    require(samples['mode'] == 'file' and not samples['realtime'], '须按冻结文件离线运行')
    pending = backend._schedule(inputs)
    for i, row in enumerate(samples['records']):
        require(
            row['tick'] == i and encode(row['samples']) == encode(pending.pop(i, [])),
            f'周期 {i} 的实际输入与冻结序列不符',
        )
    require(not pending or not observed['trace.json']['ok'], '冻结样本尚未全部消费')


def probe_failure(observed):
    # The original top-level checks describe the nominal stimulus only. Every probe
    # must still finish, pass local module obligations and replay its entire geometry.
    for key in ('trace.json', 'mujoco.json'):
        if not observed[key]['ok']:
            return observed[key]['first_unmet'] or {'code': key}
    for c in observed['verdict.json']['checks']:
        if not c['ok'] and ('module' in c or c['check']['kind'] in ('duration', 'interlock')):
            return c
    return None


def measure(spec, observed):
    resolved = observed['resolved.json']
    for k in ('dt', 'timeout', 'inputs', 'checks', 'assembly', 'obstacles'):
        if k in spec:
            yield check(f'control.{k}', spec[k], resolved[k])
    contact = observed['mujoco.json']
    fits = contact.get('exemptions', {}).get('initial_overlap', [])
    yield check(
        'geometry.contact',
        True,
        contact['first_unmet'] or fits or contact['ok'],
        contact['ok'] and not fits,
        'contact',
    )


def _decisions(trace, branch):
    return [e for e in trace['events'] if e['task'] == branch['task'] and e['op'] == 'if']


def _force(plan, trace, branch, inputs):
    """Change just this occurrence in the expanded program. Keep the sensor stream intact."""
    a, prepared, _ = machine.resolve(load(plan), plan.parent)
    queue = deque(prepared['program'][branch['task']])
    decisions = iter(_decisions(trace, branch))
    for _ in range(branch['index']):
        while queue[0]['op'] != 'if':
            queue.popleft()
        step = queue.popleft()
        decision = next(decisions)
        queue.extendleft(reversed(step[decision['branch']]))
    step['value'] = not step['value']
    packets = backend._schedule(inputs)
    ticks = iter(range(100001))
    result = controller.execute(a, prepared, sample=lambda _: packets.pop(next(ticks), []))
    if result['ok'] and packets:
        result.update(ok=False, first_unmet={'code': 'unconsumed', 'tick': min(packets)})
    return result


def _path(frames, read, start):
    # Discard holds and straight-line interpolation. A pure retiming preserves this path.
    path = []
    for f in frames[start:]:
        x = read(f)
        if path and x == path[-1]:
            continue
        if len(path) >= 2 and (x - path[-1]) * (path[-1] - path[-2]) > 0:
            path.pop()
        path.append(x)
    return path


def causal(plan, contract, trial, base, probe):
    key = trial['branch']
    spec = contract['engineering']
    b = spec['branches'][key]
    tick, signal = b['tick'], b['signal']
    left, right = (obs['trace.json'] for obs in (base, probe))
    events = [_decisions(t, b) for t in (left, right)]
    arm = b['branch']
    expected = [
        [tick, signal, b['state'], arm],
        [tick, signal, not b['state'], 'else' if arm == 'then' else 'then'],
    ]
    actual = [
        [e['start'], e['signal'], e['observed'], e['branch']]
        for seq in events
        for e in seq[b['index'] - 1 : b['index']]
    ]
    prefix = [r['command'] for r in base['samples.json']['records'][:tick]] == [
        r['command'] for r in probe['samples.json']['records'][:tick]
    ]
    yield check(
        f'cause.{key}.decision', expected, actual, actual == expected and prefix, 'decision'
    )
    if expected != actual or not prefix:
        return
    forced = _force(plan, left, b, contract['inputs'])
    reverse = _force(plan, right, b, schedule(contract, trial))
    yield check(
        f'cause.{key}.replay',
        True,
        {
            'forward_sha256': sha(encode(forced)),
            'reverse_sha256': sha(encode(reverse)),
            'forward_failure': forced['first_unmet'],
            'reverse_failure': reverse['first_unmet'],
        },
        forced['ok'] and reverse['ok'],
        'intervention',
    )
    axes = [r['id'] for r in base['resolved.json']['assembly']['links'] if r['joint'] != 'fixed']
    outputs = base['samples.json']['records'][0]['command']['outputs']
    for n, effect in enumerate(spec['effects'][key]):
        at = effect['tick']
        expected = [effect[k] for k in (('high', 'low') if b['state'] else ('low', 'high'))]
        channel = effect.get('axis', effect.get('output'))
        label = f'cause.{key}.{n}.{channel}'
        if 'axis' in effect and channel in axes:
            i = axes.index(channel)

            def read(f, i=i):
                return f['q'][i]
        elif 'output' in effect and channel in outputs:

            def read(f, channel=channel):
                return f['signals'][channel]
        else:
            yield check(label, effect, '响应对象不存在', False, 'counterfactual')
            continue
        frames = [t['frames'] for t in (left, right, forced, reverse)]
        values = [read(fs[at]) if at < len(fs) else None for fs in frames]
        targets = expected + expected[::-1]
        tol = effect.get('tolerance', 0)
        matches = all(
            x is not None and (x is y if type(y) is bool else within(x, y, tol))
            for x, y in zip(values, targets, strict=True)
        )
        paths = [_path(fs, read, tick) for fs in frames]
        changed = all(
            len(paths[i]) != len(paths[j])
            or any(abs(x - y) > tol for x, y in zip(paths[i], paths[j], strict=True))
            for i, j in ((0, 1), (0, 2), (1, 3))
        )
        actual = {
            'tick': at,
            'base': values[0],
            'hidden': values[1],
            'forced': values[2],
            'reverse': values[3],
            'path_changed': changed,
        }
        yield check(label, effect, actual, matches and changed, 'counterfactual')
