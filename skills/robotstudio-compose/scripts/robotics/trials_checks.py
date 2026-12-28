"""Independent observations from physical substeps, including incomplete control scans."""

import json
from collections import Counter

from planning import require, unique

from . import assembly_audit, trials_contract
from .challenge import _json
from .controller import difference
from .limits import delta, within
from .process_window import complete, includes, sample


def _peak(row, x, t, reference=0):
    if row['actual'] is None or abs(delta(x, reference)) > abs(delta(row['actual'], reference)):
        row.update(actual=x, worst_at=t)


def _observe(row, state, signals, previous, reference, duration):
    c = row['check']
    kind, t = c['kind'], state['t']
    if kind == 'window':
        if includes(c, t):
            actual = row['actual']
            x = sample(c, state, reference)
            if not actual['samples'] or x < actual['minimum']:
                actual.update(minimum=x, minimum_at=t)
            if not actual['samples'] or x > actual['maximum']:
                actual.update(maximum=x, maximum_at=t)
            actual['samples'] += 1
            if x < c['minimum'] or x > c['maximum']:
                actual['failed'] += 1
                actual.setdefault('first_unmet', dict(t=t, value=x))
    elif kind == 'interlock':
        # The old high level covers the entire step that ended at the falling edge.
        if signals[c['signal']] or previous[c['signal']]:
            _peak(row, difference(state['tools'][c['tool']], c['target']), t)
    elif kind == 'force':
        if t >= duration - c['seconds'] - 1e-12:
            _peak(row, state['force'][c['axis']], t, c['value'])
    elif kind == 'tracking':
        axis = c['axis']
        _peak(row, abs(float(delta(state['q'][axis], reference[axis]))), t)
    elif kind in ('speed', 'effort'):
        _peak(row, abs(state['v' if kind == 'speed' else 'effort'][c['axis']]), t)


def _finish(row, last, actual):
    c = row['check']
    kind = c['kind']
    if kind == 'window':
        summary = row['actual']
        summary['complete'] = complete(c, last['t']) and summary['samples'] > 0
        ok = summary['complete'] and summary['failed'] == 0
    elif kind == 'axis':
        row['actual'] = last['q'][c['joint']]
        ok = within(row['actual'], c['value'], c['tolerance'])
    elif kind in ('at', 'load'):
        field = 'tool' if kind == 'at' else 'load'
        row['actual'] = difference(last[field + 's'][c[field]], c['target'])
        ok = row['actual'] <= c['tolerance']
    elif kind == 'duration':
        row['actual'] = last['t']
        ok = last['t'] <= c['maximum'] + 1e-9
    elif kind in ('signal', 'pulse', 'visits'):
        return assembly_audit.measure(None, actual, c)
    elif kind == 'interlock':
        ok = row['actual'] is not None and row['actual'] <= c['tolerance']
    elif kind == 'force':
        ok = last['t'] + 1e-12 >= c['seconds'] and within(row['actual'], c['value'], c['tolerance'])
    else:
        require(kind in ('tracking', 'speed', 'effort'), f'未知闭环实测判据 {kind}')
        ok = row['actual'] <= c['maximum']
    return dict(row, ok=bool(ok))


def _stimuli(plan, packets, actual, scans):
    for key, spec in plan.get('sensors', {}).items():
        expected = Counter(warming=spec.get('delay', 0))
        for fault in spec.get('faults', []):
            expected[fault['kind']] += fault['steps']
        if sum(expected.values()):
            seen = {k: packets[key, k] for k in expected}
            yield dict(check=dict(kind='sensor', sensor=key, expected=dict(expected)), actual=seen,
                       ok=seen == expected)
    for item in plan.get('samples', []):
        tick = item['tick']
        if tick >= len(actual):
            yield dict(check=dict(kind='samples', tick=tick), ok=False, actual=None)
            break
        image = scans[tick].get('inputs', {})
        if any(any(k not in p or image.get(p['signal'], {}).get(k) != p[k] for k in ('seq', 't', 'value'))
               for p in item['samples']):
            yield dict(check=dict(kind='samples', tick=tick), ok=False, actual=image)
            break


def _count_packets(packets, samples, offsets, step):
    for key, packet in samples.items():
        packets[key, packet['status']] += 1
        if key in offsets and packet['valid']:
            # An offset is deliberately not advertised in the sensor's status.
            delay, intervals = offsets[key]
            seq = step - delay
            if packet['seq'] == seq and any(seq in span for span in intervals):
                packets[key, 'offset'] += 1


def _bindings(plan, frame, cmd, history, tick):
    for port, sensor in plan.get('bindings', {}).items():
        spec = plan['mechanism']['inputs'][port]
        sample = cmd['samples'][sensor] if cmd else None
        if sample and sample['valid']:
            history[port] = {k: sample[k] for k in ('seq', 't', 'value')}
        packet = history.setdefault(port, dict(seq=-1, t=0, value=spec['initial']))
        high = packet['value'] >= spec['threshold']
        saved = frame.get('inputs', {}).get(port, {})
        if (any(saved.get(k) != value for k, value in packet.items()) or
                saved.get('high') is not high or frame['signals'][port] is not high):
            return dict(ok=False, check=dict(kind='binding', port=port, sensor=sensor,
                                             tick=tick, expected=packet), actual=saved)


def measure(plan, directory, proof, *, checks=None, observe=None):
    """Scan the raw history once. Never use a requested position as a measured position."""
    actual = _json((directory / 'actual.json').read_bytes())
    scans = _json((directory / 'scans.json').read_bytes())['frames']
    dt, stride, axes = proof['dt'], proof['stride'], proof['axes']
    require(len(actual) == proof['steps'] // stride + 1, '实测扫描帧数不符')
    if checks is None:
        checks = trials_contract.checks(plan)
    rows = [dict(check=c, actual=dict(samples=0, failed=0) if c['kind'] == 'window' else None)
            for c in checks]
    active = [r for r in rows if r['check']['kind'] in
              ('window', 'interlock', 'force', 'tracking', 'speed', 'effort')]
    caps = trials_contract.limits(plan)
    peak = dict.fromkeys(caps, 0.0)
    packets = Counter()
    offsets = {}
    for key, spec in plan.get('sensors', {}).items():
        intervals = [range(f['start'], f['start'] + f['steps']) for f in spec.get('faults', [])
                     if f['kind'] == 'offset']
        if intervals:
            offsets[key] = spec.get('delay', 0), intervals
    history, mismatch = {}, None
    previous = actual[0]['signals']
    last = None
    with (directory / 'steps.jsonl').open('rb') as stream:
        for i, line in enumerate(stream):
            record = json.loads(line, object_pairs_hook=unique)
            last, cmd = record['state'], record['command']
            tick, sub = divmod(i, stride)
            require(last['t'] == i * dt and (cmd is None) == (i == 0), '物理步时钟或首帧不符')
            frame = actual[tick]
            if not sub:
                require(frame['t'] == last['t'] and frame['tools'] == last['tools'] and
                        frame['q'] == [last['q'][k] for k in axes] and frame['signals'] == scans[tick]['signals'],
                        '实测扫描与物理子步不符')
                if mismatch is None:
                    mismatch = _bindings(plan, scans[tick], cmd, history, tick)
            if i:
                require(cmd['t'] == (i - 1) * dt, '指令未绑定步首状态')
                j, offset = divmod(i - 1, stride)
                # The last step uses the exact commanded endpoint, even across zero.
                reference = {k: b if not sub else a + (b - a) * ((offset + 1) / stride)
                             for k, a, b in zip(axes, scans[j]['q'], scans[j + 1]['q'])}
                require(cmd['targets'] == {k: reference[k] for k in caps}, '参考轨迹与伺服目标不符')
                _count_packets(packets, cmd['samples'], offsets, i - 1)
            else:
                reference = dict(zip(axes, scans[0]['q']))
            for key in caps:
                peak[key] = max(peak[key], abs(last['effort'][key]), abs(cmd['efforts'][key]) if i else 0)
            for row in active:
                _observe(row, last, frame['signals'], previous, reference, proof['duration'])
            if observe is not None:
                observe(last, frame['signals'], previous, not sub)
            previous = frame['signals']
    require(last and i == proof['steps'] and last['t'] == proof['duration'], '终止实测帧或步数不符')
    # A failed servo command was sampled but never integrated into steps.jsonl.
    if (directory / 'stop.json').is_file():
        stop = _json((directory / 'stop.json').read_bytes())
        samples = stop.get('command', stop)['samples']
        _count_packets(packets, samples, offsets, proof['steps'])
    results = [_finish(row, last, actual) for row in rows]
    results.append(dict(check=dict(kind='motors', limits=caps), actual=peak,
                        ok=all(peak[k] <= caps[k] for k in caps)))
    results.extend(_stimuli(plan, packets, actual, scans))
    if plan.get('bindings'):
        results.append(mismatch or dict(ok=True, check=dict(kind='bindings', ports=plan['bindings']),
                                        actual=history))
    return results
