"""Measurements on authenticated domain records. No embedded thresholds or verdicts."""

import math
from itertools import pairwise

from planning import require

from .limits import delta, within


def reader(domain, plan, evidence):
    if domain == 'control':
        return _control(evidence)
    if domain == 'dynamics':
        return _dynamics(evidence['trace.jsonl'])
    return _topology(plan, evidence['trace.json'])


def _le(value, limit):
    # Allow arithmetic roundoff at inclusive bounds, without a fixed absolute tolerance.
    return value <= limit or math.isclose(value, limit, rel_tol=1e-14)


def _duration(frames, r):
    end = frames[-1]['t']
    return _le(end, r['maximum']), {'seconds': end}


def _axis(kind, r, frames, names, types):
    name = r['axis']
    i = names.index(name)
    require(
        types[name] == ('prismatic' if r['unit'] == '米' else 'revolute'),
        f'{name} 轴类型与题面单位不符',
    )
    if kind == 'stroke':
        values = [f['q'][i] for f in frames]
        low, high = min(values), max(values)
        stroke = float(delta(high, low))
        return _le(r['minimum'], stroke), {
            'minimum': low,
            'maximum': high,
            'stroke': stroke,
        }
    if kind == 'axis_end':
        frame = frames[-1]
    else:
        window = [f for f in frames if r['start'] <= f['t'] <= r['end']]
        require(window, f'{name} 到位窗内没有实测帧')
        frame = min(window, key=lambda f: abs(delta(f['q'][i], r['target'])))
    value = frame['q'][i]
    error = float(abs(delta(value, r['target'])))
    return within(value, r['target'], r['tolerance']), {'t': frame['t'], 'value': value, 'error': error}


def _control(files):
    trace = files['trace.json']
    frames, records = trace['frames'], files['samples.json']['records']
    links = files['resolved.json']['assembly']['links']
    axes = {link['id']: link['joint'] for link in links if link['joint'] != 'fixed'}
    require(len(records) == len(frames) and len(frames[0]['q']) == len(axes), '控制周期或轴数不符')
    # Each tick samples frame i and issues a command for frame i+1. The final scan
    # acknowledges termination without advancing the simulated clock.
    for i, row in enumerate(records):
        command, f = row['command'], frames[min(i + 1, len(frames) - 1)]
        require(
            row['tick'] == i
            and not command['stopped']
            and command['t'] == f['t']
            and command['q'] == f['q']
            and all(f['signals'][k] == v for k, v in command['outputs'].items()),
            f'周期 {i} 的输出和实测帧不同步',
        )

    def measure(kind, r):
        if kind == 'duration':
            return _duration(frames, r)
        if kind in ('axis_window', 'axis_end'):
            return _axis(kind, r, frames, list(axes), axes)
        signal = r['signal']
        if kind == 'sample':
            tick = r['tick']
            rows = [s for s in records[tick]['samples'] if s['signal'] == signal]
            require(len(rows) == 1, f'周期 {tick} 未收到 {signal} 的新样本')
            sample = rows[0]
            image = frames[tick]['inputs'][signal]
            require(all(sample[k] == image[k] for k in ('seq', 't', 'value')), '输入映像不符')
            actual = sample['value']
            same_type = isinstance(actual, bool) == isinstance(r['value'], bool)
            return same_type and actual == r['value'], dict(sample, tick=tick)
        if kind == 'branch':
            decisions = [e for e in trace['events'] if e['task'] == r['task'] and e['op'] == 'if']
            require(len(decisions) >= r['index'], f'{r["task"]} 仅执行了 {len(decisions)} 次判断')
            event = decisions[r['index'] - 1]
            tick = event['start']
            frame = frames[tick]
            observed = frame['signals'][event['signal']]
            actual = {
                'tick': tick,
                't': frame['t'],
                'signal': event['signal'],
                'state': observed,
                'branch': event['branch'],
                'input': frame['inputs'].get(event['signal']),
            }
            return (
                event['observed'] == observed
                and all(actual[k] == r[k] for k in ('tick', 'signal', 'state', 'branch'))
            ), actual

        require(signal in records[0]['command']['outputs'], f'{signal} 不是控制输出')
        if kind == 'final':
            value = frames[-1]['signals'][signal]
            return value == r['state'], {'state': value, 't': frames[-1]['t']}
        rises, widths = [], []
        for a, b in pairwise(frames):
            before, after = a['signals'][signal], b['signals'][signal]
            if not before and after:
                rises.append(b['t'])
            elif before and not after:
                widths.append(round(b['t'] - rises[-1], 12))
        actual = {
            'rises': len(rises),
            'first_high': rises[0] if rises else None,
            'pulses': len(widths),
            'shortest': min(widths, default=None),
        }
        if kind == 'rises':
            return len(rises) == r['count'], actual
        if kind == 'first_high':
            return bool(rises) and rises[0] <= r['maximum'], actual
        require(kind == 'pulse', f'未知控制指标 {kind}')
        ok = len(rises) == len(widths) == r['count'] and min(widths) >= r['minimum']
        return ok, actual

    return measure


def _dynamics(frames):
    held = [f for f in frames if f['phase'] in ('grip', 'lift', 'carry', 'lower')]
    carry = [f for f in held if f['phase'] == 'carry']
    rest = [f for f in frames if f['phase'] == 'rest']
    require(carry and rest and any(f['phase'] == 'lower' for f in held), '缺少完整搬运阶段')
    lowering = next(f for f in held if f['phase'] == 'lower')
    reference = max(frames[0]['part'][2], rest[-1]['part'][2])
    jaws = ('Left', 'Right')

    def measure(kind, r):
        if kind == 'duration':
            return _duration(frames, r)
        if kind == 'transfer':
            start, end = carry[0]['part'][:2], lowering['part'][:2]
            distance = math.dist(start, end)
            return _le(r['minimum'], distance), {'start': start, 'end': end, 'distance': distance}
        if kind in ('pickup', 'landing'):
            target = [r[k] for k in ('x', 'y', 'z')]
            rows = rest if kind == 'landing' else frames[:1]

            def metric(f):
                return math.dist(f['part'][:3], target)
        elif kind == 'slip':
            rows = held

            def metric(f):
                return math.dist(f['part'][:3], f['q'][:3])
        elif kind == 'normal':
            rows = held

            def metric(f):
                return min(f['contacts'][key]['normal'] for key in jaws)
        elif kind == 'lift':
            rows = carry

            def metric(f):
                return f['part'][2] - reference
        else:
            require(kind == 'friction', f'未知动力学指标 {kind}')
            rows = carry

            def metric(f):
                return sum(f['contacts'][key]['friction'][2] for key in jaws)

        choose = min if 'minimum' in r else max
        frame = choose(rows, key=metric)
        value = metric(frame)
        ok = _le(r['minimum'], value) if 'minimum' in r else _le(value, r['maximum'])
        actual = {
            'value': value,
            'frames': len(rows),
            'tick': frame['tick'],
            't': frame['t'],
            'phase': frame['phase'],
            'position': frame['part'][:3],
        }
        if kind == 'landing':
            supported = all(
                set(f['contacts']) == {'target'}
                and f['contacts']['target']['force'][2] > f['contacts']['target']['friction'][2]
                for f in rest
            )
            actual['supported'] = supported
            ok = ok and supported
        if kind == 'lift':
            actual['reference_z'] = reference
        return ok, actual

    return measure


def _closures(plan, frames):
    """Reconstruct physical ports on the spanning tree, including mid-chord samples."""
    from .controller import rotation_error
    from .topology_model import Model

    model = Model(plan)
    require(model.cuts, '开链没有可检验的闭合连接')
    tree = model.assembly(frames[0]['q'])
    indices = [model.axes[name].index for name in tree.names]
    peaks = {}

    def observe(t, q):
        links, _ = tree.fk([q[i] for i in indices])

        def port(p):
            name, offset = model.mapping[p.body]
            return links[name] @ offset @ p.local

        for edge in model.cuts:
            left, right = port(edge.a), port(edge.b)
            if edge.active:
                left = left @ edge.motion(q[edge.index])[0]
            length = math.dist(left[:3, 3], right[:3, 3])
            errors = {'closure': abs(length - getattr(edge, 'length', 0))}
            if edge.treeable:
                errors['rotation'] = rotation_error(left[:3, :3], right[:3, :3])
            for key, error in errors.items():
                if key not in peaks or error > peaks[key]['error']:
                    peaks[key] = {
                        'error': error,
                        't': t,
                        'connection': edge.id,
                        'samples': len(frames) * 2 - 1,
                    }

    observe(frames[0]['t'], frames[0]['q'])
    for a, b in pairwise(frames):
        observe((a['t'] + b['t']) / 2, [(x + y) / 2 for x, y in zip(a['q'], b['q'])])
        observe(b['t'], b['q'])
    return peaks


def _topology(plan, trace):
    frames, names = trace['frames'], trace['axes']
    edges = plan['connections']
    axes = {e['id']: e['kind'] for e in edges if e['kind'] in ('revolute', 'prismatic')}
    require(list(axes) == names and len(frames) >= 2, '拓扑实测轴序或帧数不符')
    peaks = None

    def measure(kind, r):
        nonlocal peaks
        if kind == 'duration':
            return _duration(frames, r)
        if kind in ('connections', 'cycles'):
            # The audited graph is connected. The implicit base adds one vertex.
            count = len(edges) if kind == 'connections' else len(edges) - len(plan['bodies'])
            return count == r['count'], {'count': count}
        if kind in ('stroke', 'axis_end'):
            return _axis(kind, r, frames, names, axes)
        if kind == 'ratio':
            i, j = names.index(r['input']), names.index(r['axis'])
            x, y = frames[0]['q'][i], frames[0]['q'][j]
            worst = None
            for f in frames[1:]:
                # Preserve correlated binary displacements from the transmission solver.
                dx, dy = f['q'][i] - x, f['q'][j] - y
                if dx == 0:
                    require(dy == 0, f'{f["t"]} 秒输入回到初值而输出未复位')
                    continue
                ratio = dy / dx
                error = float(abs(delta(ratio, r['target'])))
                require(math.isfinite(error), '比值超出数值范围')
                if worst is None or error > worst['error']:
                    worst = {
                        'ratio': ratio,
                        'error': error,
                        't': f['t'],
                        'delta_in': dx,
                        'delta_out': dy,
                    }
            require(worst, '输入轴全程未动，缺少输出比证据')
            return _le(worst['error'], r['tolerance']), worst
        require(kind in ('closure', 'rotation'), f'未知拓扑指标 {kind}')
        if peaks is None:
            peaks = _closures(plan, frames)
        require(kind in peaks, '当前闭合约束没有可验的角度条件')
        return _le(peaks[kind]['error'], r['maximum']), peaks[kind]

    return measure
