"""Inspect the source graph and raw transmission parameters, then replay its solids."""

import math

from planning import require

from . import assembly_mj
from . import topology as backend
from .assembly import matrix, validate_shape
from .behaviors import name, real
from .strict_common import check, evidence, fields
from .topology_model import Edge, Law, Model, Port, unit, vector

EXTRA = ()
__all__ = ['EXTRA', 'apply', 'backend', 'compile_spec', 'incompatible', 'measure']
_PARAMETERS = {
    'gear': ('teeth', 'internal'),
    'belt': ('radii', 'crossed'),
    'screw': ('lead', 'left_hand'),
}


def _links(rows, axes, drives):
    require(isinstance(rows, list) and len(rows) <= 12, '传动须为数组')
    links = {}
    for row in rows:
        kind = row.get('kind')
        require(kind in _PARAMETERS, '未知传动类型')
        param, flag = _PARAMETERS[kind]
        fields(row, 'kind input output ' + param, 'offset ' + flag)
        src, dst = name(row['input']), name(row['output'])
        require(
            axes.get(src) == 'revolute'
            and src != dst
            and dst not in links
            and dst not in drives
            and axes.get(dst) == ('prismatic' if kind == 'screw' else 'revolute'),
            f'{src} → {dst} 的类型或驱动归属无效',
        )
        data = row[param]
        if kind == 'screw':
            real(data, param, 1e-9)
        else:
            require(isinstance(data, list) and len(data) == 2, f'{param} 须为一对数值')
            for x in data:
                real(x, param, 1e-9)
                require(kind != 'gear' or type(x) is int, '齿数须为正整数')
        require(type(row.get(flag, False)) is bool, '传动方向须为布尔值')
        links[dst] = {flag: False, 'offset': 0, **row}
        real(links[dst]['offset'], 'offset')
    for dst in links:
        seen = set()
        while dst in links:
            require(dst not in seen, '传动链成环')
            seen.add(dst)
            dst = links[dst]['input']
    return links


def _graph(raw):
    return {r['id']: [r['kind'], r['a']['body'], r['b']['body']] for r in raw['connections']}


def _drive_laws(rows, drives, dt):
    require(isinstance(rows, dict) and set(rows) == set(drives), '时间律须覆盖全部独立驱动')
    laws = [Law(row, dt) for row in rows.values()]
    require(len({law.steps for law in laws}) == 1, '各轴驱动时长不一致')


def compile_spec(spec, rows, inputs, hidden):
    fields(spec, 'connections drives transmissions tolerance', 'fixed')
    edges, drives = spec['connections'], spec['drives']
    require(isinstance(edges, dict) and 1 <= len(edges) <= 56, '须指定全部连接')
    axes = {}
    for key, edge in edges.items():
        name(key)
        require(isinstance(edge, list) and len(edge) == 3, '连接须指定类型和两端刚体')
        kind, a, b = edge
        require(
            kind in ('revolute', 'prismatic', 'fixed', 'point', 'distance') and name(a) != name(b),
            '无效的连接类型或刚体',
        )
        if kind in ('revolute', 'prismatic'):
            axes[key] = kind
    connected = {'base'}
    for _ in range(len(edges)):
        before = len(connected)
        for kind, a, b in edges.values():
            if kind not in ('point', 'distance') and (a in connected or b in connected):
                connected.update((a, b))
        if before == len(connected):
            break
    require(
        all(a in connected and b in connected for _, a, b in edges.values()), '冻结连接图未连通'
    )
    require(len(axes) <= 12 and len(connected) <= 45, '冻结机构的活动轴或刚体数过多')
    require(len({k.lower() for k in connected}) == len(connected), '刚体名大小写冲突')
    require(len({k.lower() for k in edges} | {'base'}) == len(edges) + 1, '连接名冲突')
    require(
        isinstance(drives, list)
        and drives
        and len(set(drives)) == len(drives)
        and set(drives) <= axes.keys(),
        '独立驱动须为不同的活动轴',
    )
    tol = real(spec['tolerance'], 'tolerance', 1e-8, 0.01)
    links = _links(spec['transmissions'], axes, drives)
    fixed = spec.get('fixed', {})
    _fixed(fixed, edges, connected, axes.keys() - links.keys() - set(drives), drives)
    for trial in hidden:
        fields(trial, 'drives')
        require('dt' in fixed, '隐藏驱动工况须冻结 dt')
        require(trial['drives'] != fixed.get('drives'), '隐藏驱动与固定工况相同')
        _drive_laws(trial['drives'], drives, fixed['dt'])
    return {
        'connections': edges,
        'drives': sorted(drives),
        'transmissions': links,
        'tolerance': tol,
        'fixed': fixed,
    }


def _fixed(fixed, edges, connected, passive, drives):
    def port(data):
        fields(data, 'body', 'pose')
        require(data['body'] in connected, '未知刚体')
        return Port(data['body'], matrix(vector(data.get('pose', [0] * 6), 6, 'port.pose')))

    fields(fixed, '', 'dt base bodies connections tools seed branches refinements drives')
    if 'dt' in fixed:
        real(fixed['dt'], 'dt', 0.001, 0.25)
    if 'base' in fixed:
        vector(fixed['base'], 6, 'base')
    if 'refinements' in fixed:
        n = fixed['refinements']
        require(type(n) is int and 0 <= n <= 8, 'refinements 须为 0 至 8 的整数')
    if 'connections' in fixed:
        require(isinstance(fixed['connections'], list), '固定连接须为数组')
        for row in fixed['connections']:
            Edge(row, port)
        require(
            len(fixed['connections']) == len(edges) and _graph(fixed) == edges,
            '固定连接与外部拓扑不一致',
        )
    if 'bodies' in fixed:
        bodies = fixed['bodies']
        require(
            isinstance(bodies, dict) and set(bodies) == connected - {'base'},
            '固定刚体与外部拓扑不一致',
        )
        for shapes in bodies.values():
            require(isinstance(shapes, list) and 1 <= len(shapes) <= 16, '刚体须有 1 至 16 个实体')
            for shape in shapes:
                validate_shape(shape)
    if 'tools' in fixed:
        tools = fixed['tools']
        require(isinstance(tools, dict) and 1 <= len(tools) <= 12, '工具数须为 1 至 12')
        names = {k.lower() for k in edges} | {'base'}
        for key, tool in tools.items():
            require(name(key).lower() not in names, '工具名冲突')
            names.add(key.lower())
            fields(tool, 'link pose')
            port({'body': tool['link'], 'pose': tool['pose']})
    if 'seed' in fixed:
        seed = fixed['seed']
        require(isinstance(seed, dict) and seed.keys() <= passive, 'seed 只能指定独立被动轴')
        for key, reading in seed.items():
            real(reading, key)
    if 'branches' in fixed:
        branches = fixed['branches']
        require(isinstance(branches, list) and len(branches) <= 12, '至多 12 个分支条件')
        for row in branches:
            fields(row, 'a b c normal side')
            for key in ('a', 'b', 'c'):
                port(row[key])
            unit(row['normal'], 'normal')
            require(type(row['side']) is int and row['side'] in (-1, 1), 'side 应为 1 或 -1')
    if 'drives' in fixed:
        require(
            isinstance(fixed['drives'], dict) and set(fixed['drives']) == set(drives),
            '固定驱动与外部拓扑不一致',
        )
        if 'dt' in fixed:
            _drive_laws(fixed['drives'], drives, fixed['dt'])


def incompatible(raw, spec, trial):
    # Substituting a new drive set would silently repair the submitted mechanism.
    if sorted(raw['drives']) != spec['drives']:
        return check('topology.drives', spec['drives'], sorted(raw['drives']))
    if raw['dt'] != spec['fixed']['dt']:
        return check('topology.fixed.dt', spec['fixed']['dt'], raw['dt'])
    if trial['drives'] == raw['drives']:
        return check('topology.distinct', True, False)
    return None


def apply(raw, trial):
    return dict(raw, drives=trial['drives'])


def _gain(link):
    kind = link['kind']
    if kind == 'screw':
        return (-1 if link['left_hand'] else 1) * link['lead'] / math.tau
    param, flag = _PARAMETERS[kind]
    num, den = link[param]
    reverse = not link[flag] if kind == 'gear' else link[flag]
    return (-1 if reverse else 1) * num / den


def measure(raw, spec, observed, folder, record, trial):
    trace = observed['trace.json']
    model = Model(raw)
    graph = _graph(raw)
    drives = sorted(raw['drives'])
    axes = {key: edge[0] for key, edge in graph.items()}
    links = _links(raw.get('transmissions', []), axes, drives)
    yield check('topology.drives', spec['drives'], drives)
    yield check('topology.connections', spec['connections'], graph)
    yield check('topology.transmissions', spec['transmissions'], links)
    yield check('topology.tolerance', spec['tolerance'], model.tol, model.tol <= spec['tolerance'])
    for key in ('meters', 'radians', 'drive'):
        peak = max(row[key] for row in trace['intervals'])
        yield check(
            f'interval.{key}', spec['tolerance'], peak, peak <= spec['tolerance'], 'measured'
        )
    for k, expected in spec['fixed'].items():
        if k != 'drives' or trial is None:
            yield check(f'topology.fixed.{k}', expected, raw.get(k))
    frames, names = trace['frames'], trace['axes']
    for key, link in spec['transmissions'].items():
        label = f'transmission.{key}'
        if key not in names or link['input'] not in names:
            yield check(label, link, '传动轴缺失', False)
            continue
        i, j = names.index(link['input']), names.index(key)
        gain = _gain(link)
        errors = [abs(f['q'][j] - (link['offset'] + gain * f['q'][i])) for f in frames]
        peak = max(range(len(errors)), key=errors.__getitem__)
        moving = any(f['q'][i] != frames[0]['q'][i] for f in frames)
        yield check(
            label,
            {'gain': gain, 'offset': link['offset'], 'maximum': 1e-10},
            {'error': errors[peak], 'tick': peak, 'moving': moving},
            moving and errors[peak] <= 1e-10,
            'transmission',
        )
    # Resolve the actual cut graph back to a tree, in its own joint order. Never
    # take the solver's contact flag or a separately provided v3 program as proof.
    tree = model.assembly(frames[0]['q'])
    require(tree.names == trace['v3_axes'], '生成树实测轴序不一致')
    indices = [names.index(k) for k in tree.names]
    trajectory = {
        'dt': trace['dt'],
        'frames': [{'t': f['t'], 'q': [f['q'][i] for i in indices]} for f in frames],
    }
    xml = assembly_mj.xml(tree, [])
    digest = evidence(folder / 'model.xml', xml.encode(), record)
    report = assembly_mj.evaluate(tree, [], trajectory, xml)
    proof = evidence(folder / 'contact.json', report, record)
    fits = report.get('exemptions', {}).get('initial_overlap', [])
    actual = {
        'model_sha256': digest,
        'contact_sha256': proof,
        'frames': report['frames'],
        'steps': report['steps'],
        'first_unmet': report['first_unmet'],
        'initial_overlap': fits,
    }
    yield check(
        'geometry.contact',
        {'contact_count': 0, 'initial_overlap': []},
        dict(actual, contact_count=report['contact_count']),
        report['ok']
        and report['frames'] == len(frames)
        and not fits
        and not report['contact_count'],
        'contact',
    )
