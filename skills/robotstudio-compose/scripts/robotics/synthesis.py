"""从工艺目标搜索有界的三轴机构，并从逐帧观测独立核算工艺。"""

import math
from copy import deepcopy
from itertools import pairwise, product, zip_longest

from planning import require

from . import optimization
from .assembly import Assembly, matrix, pose, validate_shape
from .behaviors import name, real
from .geometry import angle, hits_box, rotate, segment_distance

DT = 0.05
TOL = 0.0005
YAW_TOL = 0.005
BUDGET = 16
DONE = 'CycleDone'
TOOL = 'Probe'


def _fields(obj, required, optional, label):
    keys = set(required.split())
    require(
        isinstance(obj, dict) and keys <= obj.keys() <= keys | set(optional.split()),
        f'{label} 缺少必填字段或有多余字段',
    )


def _vec(x, size, label):
    require(isinstance(x, list) and len(x) == size, f'{label} 需要 {size} 个数')
    for v in x:
        real(v, label)
    return x


def _channels(targets):
    for t in targets:
        if 'line' in t:
            yield t['line']
        if 'pulse' in t:
            yield t['pulse']['signal']


def validate(spec):
    """区分题面语法错误（ValueError）与合法但可能无解的设计题。"""
    _fields(
        spec,
        'version name workspace targets cycle speed',
        'resources obstacles dt tolerance yaw_tolerance budget optimization',
        '需求',
    )
    require(type(spec['version']) is int and spec['version'] == 1, '需求需要 version=1')
    name(spec['name'])
    ws = spec['workspace']
    _fields(ws, 'min max', '', 'workspace')
    low, high = (_vec(ws[k], 3, 'workspace.' + k) for k in ('min', 'max'))
    require(all(a < b for a, b in zip(low, high)), '工作空间各维须有正跨度')
    dt = real(spec.get('dt', DT), 'dt', 0.001, 0.25)
    real(spec['cycle'], 'cycle', dt, min(3600, dt * 100000))
    tol = real(spec.get('tolerance', TOL), 'tolerance', 1e-9, 1)
    real(spec.get('yaw_tolerance', YAW_TOL), 'yaw_tolerance', 0, math.pi)
    budget = spec.get('budget', BUDGET)
    require(type(budget) is int and 1 <= budget <= 128, 'budget 需要 1~128 的整数')
    _fields(spec['speed'], 'tcp linear angular', '', 'speed')
    for key, cap in spec['speed'].items():
        real(cap, 'speed.' + key, 1e-6, 100)
    resources = spec.get('resources', {})
    _fields(resources, '', 'stroke travel sweep volume height', 'resources')
    for key, cap in resources.items():
        real(cap, 'resources.' + key, 0)
    obstacles = spec.get('obstacles', [])
    require(isinstance(obstacles, list) and len(obstacles) <= 128, 'obstacles 至多 128 个实体')
    for obstacle in obstacles:
        validate_shape(obstacle)
        for v in obstacle['size'] + obstacle['pose']:
            real(v, 'obstacles')
    targets = spec['targets']
    require(isinstance(targets, list) and 1 <= len(targets) <= 128, '需要 1~128 个目标')
    for i, t in enumerate(targets):
        label = f'targets[{i}]'
        _fields(t, 'at', 'line yaw pulse dwell', label)
        p = _vec(t['at'], 3, label + '.at')
        if 'yaw' in t:
            real(t['yaw'], label + '.yaw')
        if 'line' in t:
            require(
                i > 0 and math.dist(p, targets[i - 1]['at']) > 2 * tol,
                f'{label}.line 需要前一点且两端容差区须分离',
            )
        if 'pulse' in t:
            _fields(t['pulse'], 'signal seconds', '', label + '.pulse')
            real(t['pulse']['seconds'], label + '.pulse.seconds', 1e-6, 3600)
        if 'dwell' in t:
            real(t['dwell'], label + '.dwell', 1e-6, 3600)
    channels = {}
    for sig in _channels(targets):
        key = name(sig, '工艺信号').lower()
        require(key != 'rsq_hold', f'工艺信号 {sig} 与原生暂停输入 RSQ_Hold 冲突')
        require(
            key != DONE.lower() and channels.setdefault(key, sig) == sig,
            f'工艺信号与保留名或其他信号大小写冲突 {sig}',
        )
    require(len(channels) < 64, '至多 63 个工艺信号')
    if 'optimization' in spec:
        optimization.validate(spec)
    return {
        'ok': True,
        'checks': [
            {
                'kind': 'requirements',
                'ok': True,
                'targets': len(targets),
                'signals': sorted(channels.values()),
            }
        ],
        'first_unmet': None,
    }


def _continuous(a, b):
    return 'line' in a and a['line'] == b.get('line') and 'pulse' not in a and 'dwell' not in a


def _transits(spec, g):
    """只改空程。整机是否能通过由后端检查，包围盒仅用于生成绕行点。"""
    yield 'direct', 0, {}
    bounds = []
    for obj in spec.get('obstacles', []):
        size = obj['size']
        half = [v / 2 for v in size] if obj['kind'] == 'box' else [size[0], size[0], size[1] / 2]
        ext = [
            sum(abs(a) * b for a, b in zip(row[:3], half)) + 2 * g
            for row in matrix(obj['pose']).tolist()[:3]
        ]
        bounds.append((obj['pose'][:3], ext))
    lift, left, right = {}, {}, {}
    for i, (a, b) in enumerate(pairwise(spec['targets']), 1):
        if 'line' in b:
            continue
        p, q = a['at'], b['at']
        blocked = [
            (c, ext)
            for c, ext in bounds
            if hits_box([u - v for u, v in zip(p, c)], [u - v for u, v in zip(q, c)], ext)
        ]
        if not blocked:
            continue
        z = max(c[2] + ext[2] for c, ext in blocked)
        if 'optimization' in spec or z > max(p[2], q[2]):
            lift[i] = (p, q, max(z, p[2], q[2]))
        if 'optimization' in spec:
            axis = 1 if abs(p[0] - q[0]) >= abs(p[1] - q[1]) else 0
            for sign, vias in ((-1, left), (1, right)):
                edge = sign * max(sign * c[axis] + ext[axis] for c, ext in blocked)
                points = [p[:], q[:]]
                for point in points:
                    point[axis] = edge
                vias[i] = [a for a, b in zip(points, (p, q)) if a != b]
    if lift:
        for extra in spec.get('optimization', {}).get('lift_extra', [0]):
            vias = {
                i: [[*point[:2], z + extra] for point in (p, q) if point[2] < z + extra]
                for i, (p, q, z) in lift.items()
            }
            if any(vias.values()):
                yield 'lift', extra, vias
    for route, vias in (('side_min', left), ('side_max', right)):
        if any(vias.values()):
            yield route, 0, vias


def _program(spec, vias, profile=None):
    steps = []
    targets = spec['targets']
    dt = spec.get('dt', DT)
    speed = spec['speed']['tcp'] * (profile['speed_factor'] if profile else 1)

    def delay(count):
        if count:
            steps.append({'op': 'delay', 'seconds': count * dt})

    def minimum(seconds):
        # 按控制器保留 12 位小数的帧时钟向上取整。
        count = math.floor(seconds / dt)
        return count + int(round(count * dt, 12) < seconds)

    def switch(signal, value):
        if profile and value and signal != DONE:
            delay(profile['settle_ticks'])
        steps.append({'op': 'set', 'signal': signal, 'value': value})

    def move(p, op):
        steps.append({'op': op, 'tool': TOOL, 'target': p[:], 'speed': speed})

    for i, t in enumerate(targets):
        for point in vias.get(i, []):
            move(point, 'move')
        if 'line' in t:
            if not _continuous(targets[i - 1], t):
                switch(t['line'], True)
            move(t['at'], 'line')
            if i + 1 == len(targets) or not _continuous(t, targets[i + 1]):
                switch(t['line'], False)
        else:
            move(t['at'], 'move')
        if 'pulse' in t:
            pulse = t['pulse']
            switch(pulse['signal'], True)
            if profile:
                # 写低电平也占一拍。只有一拍的脉冲无需插入 delay。
                delay(minimum(pulse['seconds']) - 1 + profile['pulse_extra_ticks'])
            else:
                steps.append({'op': 'delay', 'seconds': pulse['seconds']})
            switch(pulse['signal'], False)
        if 'dwell' in t:
            if profile and profile['dwell_extra_ticks']:
                delay(minimum(t['dwell']) + profile['dwell_extra_ticks'])
            else:
                steps.append({'op': 'delay', 'seconds': t['dwell']})
    switch(DONE, True)
    tol = spec.get('tolerance', TOL)
    checks = [
        {'kind': 'visits', 'tool': TOOL, 'targets': [t['at'][:] for t in targets], 'tolerance': tol},
        {'kind': 'at', 'tool': TOOL, 'target': targets[-1]['at'][:], 'tolerance': tol},
        {'kind': 'duration', 'maximum': spec['cycle']},
        {'kind': 'signal', 'signal': DONE, 'value': True},
    ]
    for sig in sorted(set(_channels(targets))):
        checks.append({'kind': 'signal', 'signal': sig, 'value': False})
        widths = [t['pulse']['seconds'] for t in targets if t.get('pulse', {}).get('signal') == sig]
        if widths and not any(t.get('line') == sig for t in targets):
            checks.append({'kind': 'pulse', 'signal': sig, 'count': len(widths), 'minimum': min(widths)})
    return {'Process': steps}, checks


def _relative_pivot(oriented):
    # 以首点为原点，回转中心向量为 c。两条半径的夹角等于两次偏航之差，
    # 消去工具安装角后，对 c / |c|² 得到线性方程。用全部观测做二元最小二乘。
    first = oriented[0]
    x, y = first['at'][:2]
    aa = ab = bb = ac = bc = 0.0
    for t in oriented[1:]:
        dx, dy = t['at'][0] - x, t['at'][1] - y
        delta = t['yaw'] - first['yaw']
        s, c = math.sin(delta), math.cos(delta)
        a, b = dx * s - dy * c, dx * c + dy * s
        aa += a * a
        ab += a * b
        bb += b * b
        ac += a * s
        bc += b * s
    det = aa * bb - ab * ab
    if det <= 1e-12 * (aa + bb) ** 2:
        return None
    u, v = (bb * ac - ab * bc) / det, (aa * bc - ab * ac) / det
    norm = u * u + v * v
    if norm < 1e-14:
        return None
    return [x + u / norm, y + v / norm]


def _pivot_seeds(targets, ws, g):
    # 两条已知径向的交点以及分布最开的三点的外心，均不依赖世界原点。
    oriented = [t for t in targets if 'yaw' in t]
    if len(oriented) >= 2:
        a = oriented[0]
        b = max(oriented, key=lambda t: abs(math.sin(t['yaw'] - a['yaw'])))
        d = math.sin(b['yaw'] - a['yaw'])
        if abs(d) > 1e-7:
            x, y = a['at'][:2]
            r = ((b['at'][0] - x) * math.sin(b['yaw']) - (b['at'][1] - y) * math.cos(b['yaw'])) / d
            radial = [x + r * math.cos(a['yaw']), y + r * math.sin(a['yaw'])]
            yield radial
            if len(oriented) >= 3:
                relative = _relative_pivot(oriented)
                if relative is not None and math.dist(relative, radial) > 1e-8:
                    yield relative
    points = [t['at'][:2] for t in targets]
    x, y = points[0]
    deltas = [(a - x, b - y) for a, b in points]
    u, v = max(deltas, key=lambda p: math.hypot(*p))
    a, b = max(deltas, key=lambda p: abs(u * p[1] - v * p[0]))
    d = 2 * (u * b - v * a)
    if abs(d) > 1e-8:
        m, n = u * u + v * v, a * a + b * b
        yield [x + (m * b - v * n) / d, y + (u * n - m * a) / d]
    xs, ys = zip(*points)
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    yield [(a + b) / 2 for a, b in zip(ws['min'][:2], ws['max'][:2])]
    yield [cx, cy]
    for gap in (12 * g, max(24 * g, math.hypot(u, v) / 2)):
        left, right = min(xs) - gap, max(xs) + gap
        front, back = min(ys) - gap, max(ys) + gap
        yield from ([cx, front], [left, cy], [cx, back], [right, cy])
        yield from ([i, j] for i, j in product((left, right), (front, back)))


def _mounts(spec, g):
    targets = spec['targets']
    cart, polar = [], []
    for side, k in product((0, -1, 1), (0, 1, 2, -1)):
        yaw = k * math.pi / 2
        xs, ys = zip(*(rotate(*t['at'][:2], -yaw) for t in targets))
        # 偏置滑座为垂直主轴留出侧向净空。台柱可在轨下居中或移到两端。
        x = (min(xs) + max(xs)) / 2 - 5 * g + side * (max(xs) - min(xs)) / 2
        y = min(ys) - 10 * g
        cart.append(('XYZ', [*rotate(x, y, yaw)], yaw))
    for center in _pivot_seeds(targets, spec['workspace'], g):
        x, y = targets[0]['at'][:2]
        polar.append(('RPP', center, math.atan2(y - center[1], x - center[0])))
    seen = set()
    for pair in zip_longest(cart, polar):
        for row in pair:
            if row is None:
                continue
            family, center, yaw = row
            key = (family, *(round(x, 10) for x in [*center, yaw]))
            if key not in seen:
                seen.add(key)
                yield row


def _structures(spec, reference):
    if 'optimization' not in spec:
        routes = list(_transits(spec, reference))
        for mount, (route, _, vias) in product(_mounts(spec, reference), routes):
            yield optimization.Structure(mount, reference, route, vias, spec['targets'])
        return

    def variants(g, route, extra, vias):
        targets = spec['targets']
        if route.startswith('side_'):
            # 横绕改变径向、回转及水平行程。只把拐点加入几何计算，题面工艺点保持原样。
            targets = []
            for i, target in enumerate(spec['targets']):
                targets.extend({'at': p} for p in vias.get(i, []))
                targets.append(target)
        for mount in _mounts({**spec, 'targets': targets}, g):
            for retract in options.get('retract_extra', [0]):
                yield optimization.Structure(mount, g, route, vias, targets, extra, retract)

    options = spec['optimization']
    groups = [
        variants(g, *route) for g in options.get('sections', [reference]) for route in _transits(spec, g)
    ]
    for group in zip_longest(*groups):
        yield from (s for s in group if s is not None)


def _clocking(offsets):
    """工具绕 Z 的安装角取覆盖全部所需偏置的最短圆弧中点。"""
    if not offsets:
        return 0.0, 0.0
    vals = sorted(a % math.tau for a in offsets)
    a, b = max(pairwise(vals + [vals[0] + math.tau]), key=lambda p: p[1] - p[0])
    yaw = angle((a + b + math.tau) / 2)
    return yaw, max(abs(angle(x - yaw)) for x in offsets)


def _box(x, y, z, w, d, h):
    return {'kind': 'box', 'pose': [x, y, z, 0, 0, 0], 'size': [w, d, h]}


def _cylinder(z, radius, h):
    return {'kind': 'cylinder', 'pose': [0, 0, z, 0, 0, 0], 'size': [radius, h]}


def _assembly(spec, structure):
    family, base, yaw = structure.mount
    g, vias, targets = structure.section, structure.vias, structure.targets
    xy = [[x - base[0], y - base[1]] for x, y, _ in (t['at'] for t in targets)]
    floor = spec['workspace']['min'][2]
    zs = [t['at'][2] - floor for t in targets] + [p[2] - floor for seq in vias.values() for p in seq]
    z0 = zs[0] + 2 * g + structure.retract_extra
    zs.append(z0)
    h = max(zs) + 9 * g
    polar = family == 'RPP'
    post = h - (2 if polar else 4.5) * g
    if min(zs) < 0:
        return None, {'reason': 'workspace', 'axis': 'z', 'minimum': floor, 'actual': min(zs) + floor}
    fixed = [_cylinder(g, 5 * g, 2 * g), _cylinder((post + 2 * g) / 2, 2.5 * g, post - 2 * g)]
    links = [{'id': 'Stand', 'parent': 'base', 'joint': 'fixed', 'origin': [0] * 6, 'shapes': fixed}]

    def joint(key, origin, axis, values, shapes, turn=False):
        pad = 0.01 if turn else g / 2
        links.append(
            {
                'id': key,
                'parent': links[-1]['id'],
                'origin': [*origin, 0, 0, 0],
                'axis': axis,
                'joint': 'revolute' if turn else 'prismatic',
                'home': 0,
                'shapes': shapes,
                'limits': [min(values) - pad, max(values) + pad],
                'speed': spec['speed']['angular' if turn else 'linear'],
            }
        )

    if polar:
        radii = [math.hypot(*p) for p in xy]
        for i, t in enumerate(targets):
            if 'line' in t:
                radii.append(segment_distance(xy[i - 1], xy[i]))
        if min(radii) < 8 * g:
            return None, {'reason': 'pivot_clearance', 'minimum': 8 * g, 'actual': min(radii)}
        turns = [0.0]
        for p in xy[1:]:
            turns.append(turns[-1] + angle(math.atan2(p[1], p[0]) - yaw - turns[-1]))
        if max(turns) - min(turns) + 0.02 > math.tau:
            return None, {'reason': 'winding', 'actual': max(turns) - min(turns)}
        reach = max(radii) + 3 * g
        joint(
            'Turn',
            [0, 0, h],
            [0, 0, 1],
            turns,
            [
                _cylinder(0, 3 * g, 4 * g),
                _box(0, -2.5 * g, 0, 3 * g, 5 * g, 3 * g),
                _box(reach / 2, -5 * g, 0, reach, 3 * g, 3 * g),
            ],
            True,
        )
        joint(
            'Radius',
            [radii[0], 0, 0],
            [1, 0, 0],
            [r - radii[0] for r in radii],
            [_box(0, -2.5 * g, 0, 4 * g, 9 * g, 4 * g)],
        )
    else:
        turns = [0.0] * len(xy)
        xs, ys = zip(*(rotate(x, y, -yaw) for x, y in xy))
        fixed.append(
            _box((min(xs) + max(xs)) / 2 - 5 * g, 0, h - 3 * g, max(xs) - min(xs) + 6 * g, 4 * g, 3 * g)
        )
        reach = max(ys) + 3 * g
        joint(
            'X',
            [xs[0] - 5 * g, 0, h],
            [1, 0, 0],
            [x - xs[0] for x in xs],
            [_box(0, 0, 0, 5 * g, 4 * g, 3 * g), _box(0, reach / 2, 0, 3 * g, reach, 3 * g)],
        )
        joint(
            'Y',
            [5 * g, ys[0], 0],
            [0, 1, 0],
            [y - ys[0] for y in ys],
            [_box(-2.5 * g, 0, 0, 9 * g, 4 * g, 4 * g)],
        )
    length = h - min(zs)
    joint(
        'Z',
        [0, 0, z0 + 3 * g - h],
        [0, 0, 1],
        [z - z0 for z in zs],
        [_cylinder(length / 2, g, length), _cylinder(-1.5 * g, 0.6 * g, 3 * g)],
    )
    links[-1]['limits'][0] = max(-z0, links[-1]['limits'][0])
    offset, error = _clocking([t['yaw'] - yaw - q for t, q in zip(targets, turns) if 'yaw' in t])
    tools = {TOOL: {'link': 'Z', 'pose': [0, 0, -3 * g, 0, 0, offset]}}
    assembly = {'base': [*base, floor, 0, 0, yaw], 'links': links, 'tools': tools}
    if error > spec.get('yaw_tolerance', YAW_TOL) + 1e-12:
        return assembly, {
            'reason': 'yaw',
            'maximum': spec.get('yaw_tolerance', YAW_TOL),
            'actual': error,
        }
    return assembly, None


def _metrics(assembly):
    """对本生成器的串联链求整个限位盒的世界外包络，含回转途中极值。"""
    bx, by, bz, _, _, yaw = assembly['base']
    lo, hi = [math.inf] * 3, [-math.inf] * 3
    shift = [[0.0, 0.0] for _ in range(3)]
    start = end = yaw
    strokes, volume = [], 0.0
    for link in assembly['links']:
        for j, origin in enumerate(link['origin'][:3]):
            shift[j] = [s + origin for s in shift[j]]
        if link['joint'] == 'revolute':
            start, end = (yaw + q for q in link['limits'])
        elif link['joint'] == 'prismatic':
            k = link['axis'].index(1)
            shift[k] = [s + q for s, q in zip(shift[k], link['limits'])]
            strokes.append(link['limits'][1] - link['limits'][0])
        for obj in link['shapes']:
            x, y, z = obj['pose'][:3]
            if obj['kind'] == 'box':
                u, v, w = [d / 2 for d in obj['size']]
                radius = 0.0
                volume += 8 * u * v * w
            else:
                radius, length = obj['size']
                u = v = 0.0
                w = length / 2
                volume += math.pi * radius**2 * length
            lo[2] = min(lo[2], bz + z + shift[2][0] - w)
            hi[2] = max(hi[2], bz + z + shift[2][1] + w)
            for a, b in product(
                (x + shift[0][0] - u, x + shift[0][1] + u), (y + shift[1][0] - v, y + shift[1][1] + v)
            ):
                theta = math.atan2(b, a)
                quarter = math.pi / 2
                first, last = math.ceil((start + theta) / quarter), math.floor((end + theta) / quarter)
                extrema = [k * quarter - theta for k in range(first, last + 1)]
                for turn in [start, end, *extrema]:
                    dx, dy = rotate(a, b, turn)
                    for j, c in enumerate((bx + dx, by + dy)):
                        lo[j], hi[j] = min(lo[j], c - radius), max(hi[j], c + radius)
    return {
        'stroke': max(strokes),
        'travel': sum(strokes),
        'sweep': end - start,
        'volume': volume,
        'height': hi[2] - lo[2],
        'envelope': {'min': lo, 'max': hi},
    }


def _limits(spec, metrics):
    for key, cap in sorted(spec.get('resources', {}).items()):
        if metrics[key] > cap + 1e-12:
            return {'reason': 'resource', 'key': key, 'maximum': cap, 'actual': metrics[key]}
    for j, axis in enumerate('xyz'):
        for key, sign in (('min', -1), ('max', 1)):
            required, actual = spec['workspace'][key][j], metrics['envelope'][key][j]
            if (actual - required) * sign > 1e-12:
                return {
                    'reason': 'workspace',
                    'axis': axis,
                    'bound': key,
                    'limit': required,
                    'actual': actual,
                }
    return None


def _candidate(spec, structure, reference, profile, evaluate):
    model, issue = _assembly(spec, structure)
    row = {
        **structure.placement(spec),
        'plan': None,
        'ok': False,
        'evaluated': False,
        'metrics': None,
        'duration': None,
        'score': None,
        'first_unmet': issue,
    }
    if model is None:
        return row
    metrics = row['metrics'] = _metrics(model)
    row['first_unmet'] = issue or _limits(spec, metrics)
    if row['first_unmet']:
        return row
    program, checks = _program(spec, structure.vias, profile)
    plan = row['plan'] = {
        'version': 3,
        'name': spec['name'],
        'assembly': model,
        'program': program,
        'checks': checks,
        'dt': spec.get('dt', DT),
        'timeout': spec['cycle'],
        'obstacles': deepcopy(spec.get('obstacles', [])),
    }
    row['evaluated'] = True
    result = evaluate(deepcopy(plan))
    if result.get('controller_failure'):
        row['controller_failure'] = result['controller_failure']
    require(type(result['ok']) is bool, 'evaluate.ok 需要布尔值')
    require(
        result['first_unmet'] is None or isinstance(result['first_unmet'], dict),
        'evaluate.first_unmet 需要对象或 null',
    )
    duration = result['duration']
    if duration is not None:
        row['duration'] = real(duration, 'evaluate.duration', 0)
    if not result['ok'] or result['first_unmet'] is not None:
        row['first_unmet'] = result['first_unmet'] or {'reason': 'evaluation'}
    elif duration is None or duration > spec['cycle'] + 1e-12:
        row['first_unmet'] = {'reason': 'cycle', 'maximum': spec['cycle'], 'actual': duration}
    else:
        row['ok'] = True
        # 统一用原题的参考截面，不让较粗的导轨通过增大分母获得低分。
        span = math.dist(spec['workspace']['min'], spec['workspace']['max'])
        row['score'] = {
            'time': duration / spec['cycle'],
            'slides': metrics['travel'] / span,
            'rotation': metrics['sweep'] / math.tau,
            'material': metrics['volume'] / (span * (4 * reference) ** 2),
        }
    return row


def design(spec, evaluate):
    """对交错的拓扑、安装位置和避障路线逐项筛选。预算包括几何淘汰轮。"""
    validate(spec)
    spans = [max(v) - min(v) for v in zip(*(t['at'] for t in spec['targets']))]
    g = min(0.015, max(0.006, max(spans) / 50))
    budget = spec.get('budget', BUDGET)

    def trial(structure, profile):
        return _candidate(spec, structure, g, profile, evaluate)

    rows, available, details = optimization.search(spec, list(_structures(spec, g)), trial, budget)
    feasible = [i for i, row in enumerate(rows) if row['ok']]
    selected = min(feasible, key=lambda i: rows[i]['score']['total'], default=None)
    for i, row in enumerate(rows):
        row['decision'] = 'selected' if i == selected else 'outscored' if row['ok'] else 'rejected'
    complete = len(rows) == available
    issue = None
    if selected is None:
        issue = {
            'reason': 'no_solution' if complete else 'budget_exhausted',
            'attempted': len(rows),
            'available': available,
            'first': rows[0]['first_unmet'],
        }
    return {
        'ok': selected is not None,
        'selected': selected,
        'candidates': rows,
        'budget': budget,
        'complete': complete,
        'available': available,
        'evaluated': sum(r['evaluated'] for r in rows),
        'first_unmet': issue,
        **({'optimization': details} if details else {}),
    }


def _inside(tcp, shape, rotation):
    delta = [v - u for u, v in zip(shape['pose'][:3], tcp)]
    x, y, z = [sum(a * b for a, b in zip(axis, delta)) for axis in rotation]
    size = shape['size']
    if shape['kind'] == 'cylinder':
        return math.hypot(x, y) < size[0] - 1e-12 and abs(z) < size[1] / 2 - 1e-12
    return all(abs(v) < d / 2 - 1e-12 for v, d in zip((x, y, z), size))


class _Interval:
    """竖直转轴后的平移在随转坐标中为仿射函数。参数 u 覆盖一整个控制周期。"""

    __slots__ = ('dr', 'dz', 'left', 'pivot', 'r', 'residual', 'right', 'sag', 'speed', 'turn')

    def __init__(self, left, right, pivot, turn, dt):
        self.left, self.right = left, right
        self.pivot, self.turn = pivot, turn
        self.dz = right[2] - left[2]
        self.r = complex(*left[:2]) - pivot
        end = (complex(*right[:2]) - pivot) * complex(math.cos(turn), -math.sin(turn))
        self.dr = end - self.r
        # p(u) = pivot + exp(i*u*turn) * (r + u*dr)。去旋转后的一、二阶导数
        # 都是仿射向量，范数在闭区间端点取得最大值。Z 轴匀速，二阶导数为零。
        w = 1j * turn
        flat = max(abs(self.dr + w * r) for r in (self.r, end))
        self.speed = math.hypot(flat, self.dz) / dt
        self.sag = max(abs(w * (2 * self.dr + w * r)) for r in (self.r, end)) / 8
        self.residual = 0.0
        require(math.isfinite(self.speed) and math.isfinite(self.sag), '帧间运动超出数值范围')

    def point(self, u):
        t = self.turn * u
        xy = self.pivot + complex(math.cos(t), math.sin(t)) * (self.r + u * self.dr)
        return [xy.real, xy.imag, self.left[2] + u * self.dz]

    def certify(self, measure, limit, label, progress=None):
        """凸且 1-Lipschitz 的误差函数在曲线上的最大值 ≤ 两端较大值 + 弦偏差上界。"""
        pending = [(0.0, 1.0, measure(self.left), measure(self.right))]
        upper = 0.0
        for _ in range(4095):
            lo, hi, (a, s), (b, t) = pending.pop()
            error = max(a, b)
            require(error <= limit, f'{label} 区间内偏差 {error:.12g} 超过 {limit:.12g}')
            sag = self.sag * (hi - lo) ** 2 + self.residual
            proven = error + sag <= limit
            if progress is not None:
                # 投影截到有限线段后仍为 1-Lipschitz。先验上界和本段内部折返分别设界。
                require(max(progress - min(s, t), s - t) <= limit, f'{label} 加工折返或精度不足')
                proven &= progress - min(s, t) + sag <= limit and max(0, s - t) + 2 * sag <= limit
            if proven:
                upper = max(upper, error + sag)
                if progress is not None:
                    progress = max(progress, max(s, t) + sag)
                if not pending:
                    return upper, progress
                continue
            require(self.sag > 0, f'{label} 实测与正解偏差过大，精度未证实')
            mid = (lo + hi) / 2
            require(lo < mid < hi, f'{label} 帧间误差未收敛')
            sample = measure(self.point(mid))
            pending.append((mid, hi, sample, (b, t)))
            pending.append((lo, mid, (a, s), sample))
        raise ValueError(f'{label} 细分达到上限，帧间精度未证实')


def _observe(spec, trace, assembly, checks):
    """工艺信号取 [上升帧, 下降帧) 区间。只读观测，不参考动作事件。"""
    dt = spec.get('dt', DT)
    frames = trace['frames']
    require(
        real(trace['dt'], 'trace.dt') == dt and isinstance(frames, list) and len(frames) >= 2,
        '轨迹步长错误或首尾帧不足',
    )
    active = [row for row in assembly.spec['links'] if row['joint'] != 'fixed']
    joints = [row['joint'] for row in active]
    require(
        assembly.indices(TOOL) == [0, 1, 2]
        and joints in (['prismatic'] * 3, ['revolute', 'prismatic', 'prismatic']),
        '关节类型或工具链与三轴设计不符',
    )
    polar = joints[0] == 'revolute'
    pivot = 0j
    if polar:
        root = active[0]
        turn = assembly.fk(assembly.home)[0][root['id']]
        require(math.dist(root['axis'], turn[2, :3].tolist()) <= 1e-12, 'RPP 首轴须沿世界正 Z 回转')
        pivot = complex(*turn[:2, 3].tolist())
    names = set(_channels(spec['targets'])) | {DONE}
    ws, caps = spec['workspace'], spec['speed']
    peaks = {'tcp': 0.0, 'linear': 0.0, 'angular': 0.0}
    obstacles = [(s, matrix(s['pose'])[:3, :3].T.tolist()) for s in spec.get('obstacles', [])]
    poses, runs, intervals = [], [], []
    opened = None
    previous_fk = None

    def workspace_error(point):
        # Z 沿弦线性变化，只有 XY 需要检查内点。
        return max(max(a - x, x - b) for a, x, b in zip(ws['min'], point[:2], ws['max'])), None

    for i, frame in enumerate(frames):
        t = real(frame['t'], 'frame.t')
        require(abs(t - i * dt) <= 1e-10, f'第 {i} 帧时钟异常')
        require(t <= spec['cycle'] + 1e-12, f'第 {i} 帧超过节拍')
        q = _vec(frame['q'], 3, 'frame.q')
        tcp = _vec(frame['tools'][TOOL], 6, 'frame.tools.Probe')
        actual = pose(assembly.fk(q)[1][TOOL])
        require(
            math.dist(tcp[:3], actual[:3]) <= 1e-8
            and abs(angle(tcp[5] - actual[5])) <= 1e-8
            and max(abs(actual[3]), abs(actual[4])) <= 1e-9,
            f'第 {i} 帧关节与实测工具位姿不一致',
        )
        poses.append(tcp)
        require(
            all(a - 1e-12 <= x <= b + 1e-12 for a, x, b in zip(ws['min'], tcp, ws['max'])),
            f'第 {i} 帧 TCP 超出工作空间',
        )
        require(abs(tcp[3]) <= 1e-9 and abs(tcp[4]) <= 1e-9, f'第 {i} 帧工具倾斜')
        for j, (shape, rotation) in enumerate(obstacles):
            require(not _inside(tcp, shape, rotation), f'第 {i} 帧 TCP 进入障碍 {j}')
        if i:
            prev = frames[i - 1]
            seconds = t - prev['t']
            rotation = q[0] - prev['q'][0] if polar else 0.0
            interval = _Interval(poses[-2], tcp, pivot, rotation, seconds)
            # 原生工具和实测关节正解会有舍入差。随转系中两条轨迹的差也是仿射的。
            if previous_fk != poses[-2] or actual != tcp:
                joint_path = _Interval(previous_fk, actual, pivot, rotation, seconds)
                interval.speed = max(interval.speed, joint_path.speed)
                interval.residual = max(
                    math.dist(previous_fk[:3], poses[-2][:3]), math.dist(actual[:3], tcp[:3])
                )
            intervals.append(interval)
            peaks['tcp'] = max(peaks['tcp'], interval.speed)
            peaks['angular'] = max(peaks['angular'], abs(angle(tcp[5] - poses[-2][5])) / seconds)
            for joint, x, y in zip(joints, prev['q'], q):
                key = 'linear' if joint == 'prismatic' else 'angular'
                peaks[key] = max(peaks[key], abs(x - y) / seconds)
            for key, rate in peaks.items():
                require(rate <= caps[key] + 1e-9, f'第 {i} 帧 {key} 速度 {rate} 超过 {caps[key]}')
            if interval.sag:
                interval.certify(workspace_error, 1e-12, f'第 {i} 帧 TCP 工作空间')
        previous_fk = actual
        signals = frame['signals']
        require(
            isinstance(signals, dict)
            and signals.keys() == names
            and all(type(v) is bool for v in signals.values()),
            f'第 {i} 帧信号缺失或类型错误',
        )
        require(signals[DONE] == (i == len(frames) - 1), f'第 {i} 帧 {DONE} 时序错误')
        active = [k for k, v in signals.items() if v and k != DONE]
        require(
            len(active) <= 1 and (not active or 0 < i < len(frames) - 1),
            f'第 {i} 帧工艺信号重叠或首尾未复位',
        )
        channel = active[0] if active else None
        if opened and opened[0] != channel:
            runs.append((*opened, i))
            opened = None
        if channel and opened is None:
            opened = (channel, i)
    ranges = [max(q) - min(q) for q in zip(*(f['q'] for f in frames))]
    slides = [r for j, r in zip(joints, ranges) if j == 'prismatic']
    observed = {
        'stroke': max(slides),
        'travel': sum(slides),
        'sweep': ranges[0] if len(slides) == 2 else 0.0,
    }
    for key, value in observed.items():
        cap = spec.get('resources', {}).get(key)
        require(cap is None or value <= cap + 1e-12, f'实测 {key} {value} 超过 {cap}')
    checks.append(
        {
            'kind': 'motion',
            'ok': True,
            'duration': frames[-1]['t'],
            'frames': len(frames),
            'peaks': peaks,
            'observed': observed,
        }
    )
    return frames, poses, runs, intervals


def _line_measure(a, b):
    length = math.dist(a, b)
    direction = [(v - u) / length for u, v in zip(a, b)]

    def measure(point):
        d = [v - u for u, v in zip(a, point)]
        s = min(length, max(0.0, sum(x * y for x, y in zip(d, direction))))
        return math.dist(d, [s * x for x in direction]), s

    return measure


def _process(spec, frames, poses, runs, intervals, checks):
    targets = spec['targets']
    tol, yaw_tol = spec.get('tolerance', TOL), spec.get('yaw_tolerance', YAW_TOL)
    cursor = used = 0

    def at(k, target):
        pose = poses[k]
        return math.dist(pose[:3], target['at']) <= tol and (
            'yaw' not in target or abs(angle(pose[5] - target['yaw'])) <= yaw_tol + 1e-12
        )

    def interval(signal):
        nonlocal used
        require(used < len(runs), f'目标 {i} 缺少信号 {signal}')
        channel, start, end = runs[used]
        require(channel == signal and start >= cursor, f'目标 {i} 信号 {signal} 顺序错误')
        used += 1
        return start, end

    def hold_step(k, target):
        step = intervals[k]
        if 'yaw' in target and yaw_tol < math.pi:
            # 同一容差弧内必须连续保持。完整回转的首尾偏航可以完全相同。
            initial = angle(poses[k][5] - target['yaw'])
            require(abs(initial + step.turn) <= yaw_tol + 1e-12, f'目标 {i} 第 {k + 1} 帧保持偏航超限')
        if step.sag or step.residual:
            step.certify(
                lambda p: (math.dist(p[:3], target['at']), None),
                tol,
                f'目标 {i} 第 {k + 1} 帧保持位置',
            )

    def stationary(a, b, target):
        require(all(at(k, target) for k in range(a, b + 1)), f'目标 {i} 工艺期间离位')
        for k in range(a, b):
            hold_step(k, target)

    def timestamp(k):
        return frames[k]['t']

    def next_rise():
        return runs[used][1] if used < len(runs) else len(frames) - 1

    def approach(target):
        # 只在前一目标完成后、下一次工艺置高前重选空程到位帧。
        anchored = 'pulse' in target or (i + 1 < len(targets) and 'line' in targets[i + 1])
        start = None
        for k in range(cursor + int(i > 0), next_rise() + 1):
            if not at(k, target):
                start = None
                continue
            if start is not None:
                try:
                    hold_step(k - 1, target)
                except ValueError:
                    # 两帧都在容差内，帧间却未保持。当前帧仍可开始新的一段。
                    start = None
            if start is None:
                start = k
            if not anchored and timestamp(k) - timestamp(start) + 1e-12 >= target.get('dwell', 0):
                return start
        if anchored and start is not None:
            return start
        if not anchored and 'dwell' in target:
            raise ValueError(f'目标 {i} 连续停留不足')
        raise ValueError(f'目标 {i} 位置或姿态未按序到达')

    for i, t in enumerate(targets):
        if 'line' in t:
            previous = targets[i - 1]
            if _continuous(previous, t):
                start, end = cursor, runs[used - 1][2]
            else:
                start, end = interval(t['line'])
                stationary(cursor, start, previous)
            require(at(start, previous), f'目标 {i} 加工起点错误')
            line_error = _line_measure(previous['at'], t['at'])
            progress = error = 0.0
            for k in range(start + 1, end):
                bound, progress = intervals[k - 1].certify(
                    line_error, tol, f'目标 {i} 第 {k} 帧加工直线', progress
                )
                error = max(error, bound)
                if at(k, t):
                    cursor = k
                    break
            else:
                raise ValueError(f'目标 {i} 直线尚未到位就关断 {t["line"]}')
            checks.append(
                {
                    'kind': 'line',
                    'ok': True,
                    'target': i,
                    'signal': t['line'],
                    'start': timestamp(start),
                    'end': timestamp(cursor),
                    'max_error': error,
                }
            )
            arrival = cursor
            if i + 1 == len(targets) or not _continuous(t, targets[i + 1]):
                stationary(cursor, end, t)
                cursor = end
        else:
            arrival = cursor = approach(t)
        checks.append(
            {
                'kind': 'visit',
                'ok': True,
                'target': i,
                't': timestamp(arrival),
                'actual': poses[arrival][:],
            }
        )
        if 'pulse' in t:
            pulse = t['pulse']
            start, end = interval(pulse['signal'])
            stationary(cursor, end, t)
            width = timestamp(end) - timestamp(start)
            require(width + 1e-12 >= pulse['seconds'], f'目标 {i} 脉冲过短')
            checks.append(
                {
                    'kind': 'pulse',
                    'ok': True,
                    'target': i,
                    'signal': pulse['signal'],
                    'start': timestamp(start),
                    'end': timestamp(end),
                    'seconds': width,
                }
            )
            cursor = end
        if 'dwell' in t:
            start = cursor
            stop = next_rise()
            while cursor < stop and timestamp(cursor) - timestamp(start) + 1e-12 < t['dwell']:
                cursor += 1
            require(timestamp(cursor) - timestamp(start) + 1e-12 >= t['dwell'], f'目标 {i} 停留不足')
            stationary(start, cursor, t)
            checks.append(
                {
                    'kind': 'dwell',
                    'ok': True,
                    'target': i,
                    'start': timestamp(start),
                    'end': timestamp(cursor),
                }
            )
    require(used == len(runs), '存在题面以外的工艺脉冲')
    require(at(-1, targets[-1]), '完成信号置位时工具不在最终目标')
    checks.append({'kind': 'done', 'ok': True, 't': timestamp(-1), 'intervals': used})


def independent(spec, trace, plan):
    """用装配核对实测几何和插值。目标、判据、时钟及速度上限全部来自题面。"""
    validate(spec)
    checks = []
    try:
        observed = _observe(spec, trace, Assembly(plan['assembly']), checks)
        _process(spec, *observed, checks)
    except (KeyError, TypeError, IndexError, ValueError, ArithmeticError) as exc:
        issue = {'reason': str(exc) or '原始轨迹字段不完整'}
        checks.append(dict(kind='evidence', ok=False, **issue))
        return {'ok': False, 'first_unmet': issue, 'checks': checks}
    return {'ok': True, 'first_unmet': None, 'checks': checks}
