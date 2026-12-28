"""Execute generated exports, measure every effect and challenge one call at a time."""

from copy import deepcopy

from planning import require

from . import assembly_audit, certification, controller, machine
from .limits import within
from .mining_patterns import KINDS
from .project import encode, put, sha
from .skillshelf_plan import actions


def _instrument(program, exports):
    program = certification.instrument(program)
    expected = {}

    def kind(name):
        kinds = {kind(s['name']) if s['op'] == 'call' else KINDS[s['op']]
                 for s in exports[name]['steps'] if s['op'] != 'delay'}
        return next(iter(kinds)) if len(kinds) == 1 else 'composition'

    def visit(task, steps):
        entries = []
        for i, step in enumerate(steps):
            if step['op'] == 'enter':
                entries.append(i)
            if step['op'] == 'if':
                for key in ('then', 'else'):
                    visit(task, step[key])
            if step['op'] != 'leave':
                continue
            start = entries.pop()
            if step['name'] not in exports:
                continue
            site = step['site']
            body = exports[step['name']]['steps']
            leaf = len(body) == 1 and body[0]['op'] in KINDS
            if leaf:
                # The point survives even on a failed guard or wait with no leave record.
                require(steps[i - 2]['op'] == 'enter' and steps[i - 1]['op'] == body[0]['op'],
                        '展开后的动作与导出不符')
                steps[i - 1]['point'] = site
            expected[site] = dict(task=task, site=site, parent=step['parent'], name=step['name'],
                                  kind=kind(step['name']), leaf=leaf)
            if not leaf:
                expected[site]['schedule'] = [s for s in steps[start + 1:i]
                                              if s['op'] in ('enter', 'delay')]

    for task, steps in program.items():
        visit(task, steps)
    return program, expected


def _behavior(trace):
    events = []
    for event in trace['events']:
        row = event.copy()
        if 'action' in row:
            row['action'] = {k: v for k, v in row['action'].items() if k not in ('site', 'point')}
        events.append(row)
    return sha(encode([trace['ok'], trace['frames'], events]))


def _review(folder, assembly, plan, trace):
    verdict, data = machine.review_trace(assembly, plan, trace, 'mujoco')
    folder.mkdir(parents=True)
    for filename in ('trace.json', 'verdict.json', 'mujoco.json'):
        put(folder / filename, data[filename])
    return verdict, data['mujoco.json']


def _event(trace, call):
    hits = [e for e in trace['events'] if e.get('action', {}).get('point') == call['site']]
    if len(hits) == 1 and hits[0]['task'] == call['task'] and hits[0]['start'] == call['start']:
        return hits[0]
    return None


def _effect(assembly, trace, call):
    event = _event(trace, call)
    if not event or event['end'] != call['end']:
        return None
    step = event['action']
    start, end = call['start'], call['end']
    frames = trace['frames']
    before, after = frames[start], frames[end]
    if step['op'] == 'set':
        key = step['signal']
        if before['signals'][key] != step['value'] and after['signals'][key] == step['value']:
            return dict(signal=key, before=before['signals'][key], after=after['signals'][key])
    elif step['op'] == 'guard':
        axis = assembly.names.index(step['joint'])
        guard = dict(joint=axis, value=step['value'], tolerance=step['tolerance'])
        discriminates = any(not within(x, step['value'], step['tolerance']) for x in assembly.limits[axis])
        if guard in before['guards'] and discriminates:
            return dict(joint=step['joint'], reading=before['q'][axis], tick=start)
    elif step['op'] == 'wait':
        key = step['signal']
        reading = frames[end - 1].get('inputs', {}).get(key)
        if (reading and reading['source'] in ('joint', 'tool') and reading['seq'] == end - 1
                and reading['high'] is step['value']):
            return dict(signal=key, reading=reading, tick=end - 1)
    else:
        axes = (assembly.indices(step['tool']) if 'tool' in step else
                [assembly.names.index(k) for k in step['to']])
        delta = {assembly.names[i]: after['q'][i] - before['q'][i] for i in axes}
        if any(not within(after['q'][i], before['q'][i], 1e-9) for i in axes):
            return dict(displacement=delta)
    return None


def _inject(assembly, plan, trace, call):
    # Change exactly one expanded instruction. A repeated source action may have many points.
    faulty = deepcopy(plan)
    step, = [s for s in actions(faulty['program'][call['task']]) if s.get('point') == call['site']]
    original = step.copy()
    frame = trace['frames'][call['start']]
    op = step['op']
    if op in ('line', 'move'):
        step['target'] = frame['tools'][step['tool']][:len(step['target'])]
    elif op == 'joint':
        step['to'] = {k: frame['q'][assembly.names.index(k)] for k in step['to']}
    elif op == 'set':
        step['value'] = frame['signals'][step['signal']]
    elif op == 'guard':
        axis = assembly.names.index(step['joint'])
        step['value'] = max(assembly.limits[axis], key=lambda x: abs(x - frame['q'][axis]))
    else:
        # Give just this reader a stuck signal. All other consumers see the real sensor.
        key = next(f'FaultInput{i}' for i in range(65) if f'FaultInput{i}' not in plan['signals'])
        faulty['inputs'][key] = dict(source='digital', initial=not step['value'], max_age=plan['timeout'])
        faulty['signals'] = sorted([*plan['signals'], key])
        step['signal'] = key
    return faulty, dict(original=original, injected=step)


def _prefix(positive, negative, start):
    if len(negative['frames']) <= start:
        return False
    for i in range(start + 1):
        a, b = positive['frames'][i], negative['frames'][i]
        if a['t'] != b['t'] or a['q'] != b['q'] or any(
            b['signals'].get(k) is not v for k, v in a['signals'].items()
        ):
            return False
    return True


def _witness(assembly, positive, negative, call, mutation):
    start = call['start']
    step = mutation['injected']
    original = _event(positive, call)
    if (not original or original['action'] != mutation['original'] or step == mutation['original']
            or not _prefix(positive, negative, start) or step.get('point') != call['site']):
        return None
    if step['op'] in ('guard', 'wait'):
        error = negative['first_unmet']
        if (not error or negative['ok'] or error['task'] != call['task'] or error['action'] != step
                or error['t'] != negative['frames'][-1]['t']):
            return None
        if step['op'] == 'guard':
            if len(negative['frames']) != start + 1 or error['reason'] != f'{step["joint"]} 未到位，联锁停止':
                return None
        else:
            value, signal = step['value'], step['signal']
            dt = negative['dt']
            elapsed = error['t'] - start * dt
            if (error['reason'] != f'等待 {signal}={value} 超时'
                    or not step['timeout'] - 1e-9 <= elapsed < step['timeout'] + dt + 1e-9
                    or any(f['signals'][signal] is value for f in negative['frames'][start:])):
                return None
        return dict(source='controller', failure=error)

    event = _event(negative, call)
    if not event or event['action'] != step or event['end'] >= len(negative['frames']):
        return None
    local = negative['frames'][start:event['end'] + 1]
    if step['op'] == 'set':
        if local[-1]['signals'][step['signal']] != local[0]['signals'][step['signal']]:
            return None
    else:
        axes = (assembly.indices(step['tool']) if 'tool' in step else
                [assembly.names.index(k) for k in step['to']])
        if any(not within(row['q'][i], local[0]['q'][i], 1e-9) for row in local for i in axes):
            return None
    # A following guard can halt the scan before leave commits. Judge only this action's
    # already committed frames against the original local contract, never the later error.
    for check in call['checks']:
        result = assembly_audit.measure(assembly, local, check)
        if not result['ok']:
            return dict(source='local', start=start, end=event['end'], failure=result)
    return None


def _reexecute(assembly, faulty, trace):
    sample = None
    if 'native_choice' in faulty:
        key = faulty['native_choice']['input']

        def sample(frame):
            tick = round(frame['t'] / faulty['dt'])
            row = trace['frames'][min(tick, len(trace['frames']) - 1)]
            return [dict(signal=key, seq=tick, t=frame['t'], value=row['inputs'][key]['value'])]

    return controller.execute(assembly, faulty, sample=sample)


def _trial(folder, assembly, plan, trace, call):
    faulty, mutation = _inject(assembly, plan, trace, call)
    negative = _reexecute(assembly, faulty, trace)
    verdict, geometry = _review(folder, assembly, faulty, negative)
    witness = _witness(assembly, trace, negative, call, mutation)
    fault = dict(task=call['task'], site=call['site'], parent=call['parent'], start=call['start'],
                 mutation=mutation, witness=witness, geometry=geometry['ok'],
                 ok=bool(witness and geometry['ok'] and not verdict['ok']))
    put(folder / 'fault.json', fault)
    return fault


def _gaps(body, children, dt):
    # Enter/leave take zero ticks. Only explicit delays may separate sibling calls.
    records, left, ticks = [], None, 0
    rows = iter(children)
    for step in body:
        if step['op'] == 'delay':
            ticks += controller.ticks(step['seconds'], dt)
        else:
            right = next(rows)
            require(right['name'] == step['name'], '子调用顺序不符')
            if left is not None:
                records.append(dict(left=left['site'], right=right['site'], expected=ticks,
                                    actual=right['start'] - left['end']))
            left, ticks = right, 0
    require(len(records) == len(children) - 1 and records, '组合需要连续子调用')
    return records


def _handoff(folder, assembly, plan, trace, call, gap, tick):
    # Delay only the last handoff, leaving all child instructions and postconditions intact.
    faulty = deepcopy(plan)
    delay = dict(op='delay', seconds=plan['dt'], handoff=call['site'])

    def insert(rows):
        for i, step in enumerate(rows):
            if step.get('point') == gap['right']:
                require(i and rows[i - 1]['op'] == 'enter', '缺少子调用入口')
                rows.insert(i - 1, delay)
                return True
            if step['op'] == 'if' and (insert(step['then']) or insert(step['else'])):
                return True
        return False

    require(insert(faulty['program'][call['task']]), '未找到交接点')
    negative = _reexecute(assembly, faulty, trace)
    verdict, geometry = _review(folder, assembly, faulty, negative)
    witness = None
    calls = {c['site']: c for c in negative['calls'] if c['task'] == call['task']}
    left, right, parent = (calls.get(k) for k in (gap['left'], gap['right'], call['site']))
    reached = any(e['task'] == call['task'] and e.get('action') == delay
                  and e['start'] == tick and e['end'] == tick + 1 for e in negative['events'])
    if (reached and parent and left and right and parent['start'] == call['start']
            and left['parent'] == right['parent'] == call['site'] and _prefix(trace, negative, tick)
            and right['start'] == tick + 1 and right['start'] - left['end'] == gap['expected'] + 1):
        witness = dict(source='handoff', failure=dict(gap, actual=right['start'] - left['end']))
    fault = dict(task=call['task'], site=call['site'], parent=call['parent'], start=call['start'],
                 mutation=dict(insert=delay, tick=tick), witness=witness, geometry=geometry['ok'],
                 controller_checks_ok=verdict['ok'], ok=bool(witness and geometry['ok']))
    put(folder / 'fault.json', fault)
    return fault


def certify(plan, root, exports, original=None):
    assembly, p, _ = machine.resolve(plan, root)
    p['program'], expected = _instrument(p['program'], exports)
    require(len(expected) <= 128, '单个规划展开后至多认证 128 次调用')
    labels = ('low', 'high') if 'native_choice' in p else ('default',)

    def execute(program):
        if 'native_choice' in program:
            return controller.choice_arms(assembly, program)
        return [controller.execute(assembly, program)]

    source = execute(machine.resolve(original, root)[1]) if original is not None else None
    traces = execute(p)
    covered, invocations, faults = set(), [], []
    first, positive = None, True
    for i, (label, trace) in enumerate(zip(labels, traces)):
        verdict, _ = _review(root / label / 'positive', assembly, p, trace)
        if source is not None:
            require(_behavior(source[i]) == _behavior(trace), '替换调用前后事件或实测帧有差异')
            put(root / label / 'original.json', source[i])
        if not verdict['ok']:
            positive = False
            first = first or dict(verdict['first_unmet'], branch=label)
            continue
        calls = {c['site']: c for c in trace['calls'] if c['site'] in expected}
        for site, call in calls.items():
            spec = expected[site]
            require(all(spec[k] == call[k] for k in ('task', 'name', 'parent')), '调用身份变化')
            covered.add(site)
            record = dict(spec, branch=label, start=call['start'], end=call['end'])
            invocations.append(record)
            folder = root / label / f'fault-{site}'
            if not spec['leaf']:
                children = [n for n, s in expected.items() if s['parent'] == site]
                require(children and all(n in calls and calls[n]['task'] == call['task'] and
                                         call['start'] <= calls[n]['start'] < calls[n]['end'] <= call['end']
                                         for n in children), '组合能力的调用链不完整')
                record['children'] = children
                gaps = _gaps(spec['schedule'], [calls[n] for n in children], p['dt'])
                record['gaps'] = gaps
                if any(g['actual'] != g['expected'] for g in gaps):
                    first = first or dict(reason='子调用交接节拍不符', **record)
                    continue
                tick = calls[gaps[-1]['right']]['start']
                fault = _handoff(folder, assembly, p, trace, call, gaps[-1], tick)
            else:
                effect = _effect(assembly, trace, call)
                record['effect'] = effect
                if not effect:
                    first = first or dict(reason='本次调用缺少本任务的实测效果', **record)
                    continue
                fault = _trial(folder, assembly, p, trace, call)
            faults.append(dict(branch=label, site=site, ok=fault['ok']))
            if not fault['ok']:
                reason = '故障未在目标调用点检出' if fault['geometry'] else '故障轮几何复核未通过'
                first = first or dict(reason=reason, branch=label,
                                      site=site, task=call['task'], geometry=fault['geometry'])
    if not expected or expected.keys() != covered:
        first = first or dict(reason='存在未执行的调用点或未匹配任何能力',
                              missing=sorted(expected.keys() - covered))
    result = dict(ok=first is None, positive=positive, first_unmet=first, invocations=invocations,
                  faults=faults, equivalent=source is not None, backend='mujoco', physical=False)
    put(root / 'certification.json', result)
    return result
