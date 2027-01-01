"""Cross-node assertions over complete, simultaneous CM3 screen reads."""

from .evidence_io import EvidenceMissing
from .validation import choice, fields, integer, require


def validate(plan, nodes):
    if 'joint' not in plan:
        require('peer' not in plan, 'peer 需要联合观察计划')
        return
    points = {p['id']: p for p in plan['points']}
    rows = plan['joint']
    require(set(nodes) == {'U1', 'U2'} and isinstance(rows, list) and 1 <= len(rows) <= 64,
            '联合观察需要两个节点和 1..64 个断言')
    for i, row in enumerate(rows):
        where = f'/joint/{i}'
        fields(row, where, ('left', 'right', 'op'), ('value',))
        for side in ('left', 'right'):
            choice(row[side], where+'/'+side, points)
        left, right = (points[row[k]] for k in ('left', 'right'))
        require(left['node'] != right['node'], f'{where} 必须引用不同节点')
        choice(row['op'], where+'/op', ('eq', 'ne', 'delta'))
        if row['op'] == 'delta':
            integer(row.get('value'), 1-(1 << right.get('bits', 32)), (1 << left.get('bits', 32))-1, where+'/value')
        else:
            require('value' not in row, f'{where} 仅 delta 接受 value')


def layout(profile, dual, target):
    # Preserve both original calibration fingerprints. Compose the measured
    # single source viewport with both measured register/RAM windows.
    single = profile['layouts'].get('single')
    if not single or not single['breakpoint']:
        raise EvidenceMissing('联合断点需要同一环境的源码断点和双节点窗口标定')
    rects = dual['rects'].copy()
    ram_top = min(rects[f'RAM at 0x20000000 - U{i}'][1] for i in (1, 2))
    left, top, right, bottom = single['rects']['Source Code - U1']
    rects['Source Code - U1'] = [left, ram_top-5-(bottom-top), right, ram_top-5]
    left, top, right, bottom = rects['Registers - U2']
    rects['Registers - U1'] = [left, top-10-(bottom-top), right, top-10]
    visible = []
    for name, box in rects.items():
        if name.startswith('Variables') or name == 'Source Code - U2':
            continue
        x, y, r, b = box
        if (not (0 <= x < r <= profile['frame'][0] and 0 <= y < b <= profile['bar'][1])
                or any(x < ar and r > ax and y < ab and b > ay for ax, ay, ar, ab in visible)):
            raise EvidenceMissing('双节点源码窗与观测窗重叠或越界')
        visible.append(box)
    return target_layout(dict(dual, rects=rects, breakpoint=True, breakpointNode='U1'), target)


def target_layout(dual, target):
    if target == dual['breakpointNode']:
        return dual
    rects = dual['rects'].copy()
    a, b = 'Source Code - U1', 'Source Code - U2'
    rects[a], rects[b] = rects[b], rects[a]
    return dict(dual, rects=rects, breakpointNode=target)


def synchronize(plan, observation, nodes):
    reads = observation['reads']
    frames = [observation['frames'][key] for key in reads]
    points = {p['id']: p['node'] for p in plan['points']}
    if (len(frames) != 2 or len(set(reads)) != 2 or set(points.values()) != set(nodes)
            or frames[0]['samples'] != frames[1]['samples'] or frames[1]['hostNs']-frames[0]['hostNs'] < 800000000
            or any(row['pausedNs'] != observation['pausedNs'] or set(row['samples']) != points.keys()
                   or any(row['samples'][k]['node'] != ref for k, ref in points.items()) for row in frames)):
        raise EvidenceMissing('缺少同窗、同一暂停时刻、位号完整的两次联合读数')
    groups = {}
    for ref, node in nodes.items():
        handles = {k: observation['handles'][f'CM3\\{k} - {ref}'] for k in ('Registers', 'RAM at 0x20000000')}
        groups[ref] = dict(programSha256=node['sha256'], handles=handles,
                           samples={k: frames[0]['samples'][k] for k in points if points[k] == ref})
    observation['joint'] = dict(nodes=groups, pausedNs=observation['pausedNs'],
                                evidence=[{k: f[k] for k in ('frame', 'sha256', 'hostNs')} for f in frames],
                                pid=observation['desktop']['pid'], hwnd=observation['desktop']['hwnd'])


def evaluate(plan, first, evaluation):
    rows = evaluation['joint'] = []
    for i, rule in enumerate(plan['joint']):
        left, right = (first['samples'][rule[k]] for k in ('left', 'right'))
        delta = left['value'] - right['value']
        op = rule['op']
        actual = {'eq': delta == 0, 'ne': delta != 0, 'delta': delta}[op]
        expected = rule.get('value', True)
        rows.append(dict(assertion=rule, left=left, right=right, delta=delta, actual=actual,
                         pausedNs=first['pausedNs'], evidence=first['frame'], status='pass' if actual == expected else 'fail'))
        if actual != expected and not evaluation['firstDifference']:
            evaluation['firstDifference'] = dict(signal=f'joint[{i}]', assertion=rule, expected=expected,
                                                  actual=actual, evidence=first['frame'], pausedNs=first['pausedNs'],
                                                  reason='同一暂停时刻的跨节点断言不符')
    return 'fail' if any(row['status'] == 'fail' for row in rows) else 'pass'
