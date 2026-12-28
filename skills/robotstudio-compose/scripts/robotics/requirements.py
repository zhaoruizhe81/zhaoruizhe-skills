"""Freeze cited, bounded requirements before planning and test them against a replayed v2 run."""

import json
import math
import re
import subprocess
import zipfile
from itertools import pairwise

from planning import unique

from . import geometry, surface
from . import project as bundles
from .catalog import (
    BOOL,
    ID,
    KINDS,
    LENGTH,
    SPEED,
    TIME,
    XYZ,
    enum,
    names,
    number,
    seq,
    vec,
)
from .catalog import obj as schema_object
from .model import need, normalize
from .requirement_coverage import assess_coverage

# No expressions, paths into the candidate, or user-supplied operators.
TOL = number(0, 1000)
INDEX = number(1, 100000, integer=True)
POSE = {'robot': ID, 'at': XYZ, 'tolerance': TOL, 'yaw_error': number(0, math.pi)}
FIELDS = {
    'duration': {'maximum': TIME},
    'scene': {'size': vec(2, 0.1, 1000)},
    'fleet': {'robots': names(enum(*KINDS), 1, 32)},
    'solid': {
        'object': ID,
        'shape': enum('box', 'cylinder'),
        'pose': vec(4),
        'size': vec(3, 0.0001),
        'motion': seq(XYZ),
    },
    'item': {'item': ID, 'when': enum('start', 'end'), 'at': XYZ, 'tolerance': TOL},
    'release': {'item': ID, 'index': INDEX, 'at': XYZ, 'tolerance': TOL},
    'release_deadline': {'item': ID, 'index': INDEX, 'maximum': TIME},
    'position': {'robot': ID, 'at': XYZ, 'tolerance': TOL},
    'signal': {'signal': ID, 'value': BOOL},
    'base': dict(**POSE, when=enum('start', 'end')),
    'stationary': dict(**POSE, window=vec(2, 0, 86400)),
    'navigation': {'robot': ID, 'max_distance': TOL, 'max_error': TOL, 'min_scans': INDEX},
    'vehicle': {'robot': ID, 'radius': LENGTH, 'max_speed': SPEED},
    'samples': {
        'robot': ID,
        'target': ID,
        'windows': seq(vec(2, 0, 86400), 1),
        'min_range': LENGTH,
        'max_noise': number(0, 0.2),
    },
    'delta': {
        'robot': ID,
        'first': INDEX,
        'second': INDEX,
        'expected': number(-1000, 1000),
        'tolerance': TOL,
    },
    'switches': {'robot': ID, 'threshold': LENGTH, 'values': seq(BOOL, 1)},
    'surface': {
        'surface': ID,
        'origin': XYZ,
        'u': vec(3, -1, 1),
        'v': vec(3, -1, 1),
        'size': vec(2, 0.001),
        'holes': seq(vec(4, 0)),
    },
    'coverage': {
        'surface': ID,
        'robot': ID,
        'max_width': LENGTH,
        'max_cell': number(0.002, 1),
        'minimum': number(0, 1),
    },
    'clearance': {'surface': ID, 'robot': ID, 'waiting': ID, 'signal': ID, 'minimum': TOL},
    'rounded_path': {
        'surface': ID,
        'robot': ID,
        'signal': ID,
        'inset': TOL,
        'radius': LENGTH,
        'height': TOL,
        'max_error': TOL,
        'max_seam': TOL,
        'max_speed': SPEED,
    },
}
META = {
    'id': ID,
    'kind': {'type': 'string'},
    'line': INDEX,
    'source': {'type': 'string', 'minLength': 1},
}
GEOMETRY = ('origin', 'u', 'v', 'size', 'holes')


def _json(text):
    data = json.loads(text.removeprefix('\ufeff'), object_pairs_hook=unique)
    json.dumps(data, allow_nan=False)
    return data


def _inline(text, line):
    """Only whole lines with the reserved prefix participate in automatic extraction."""
    key = r'([A-Za-z][A-Za-z0-9_-]{0,47})'
    num = r'(-?[0-9]+(?:\.[0-9]+)?)'
    point = rf'\(\s*{num}\s*,\s*{num}\s*,\s*{num}\s*\)\s*米，误差≤\s*{num}\s*米'
    tag = re.fullmatch(rf'验收\s+{key}\s*[：:]\s*(.+?)。?', text)
    need(tag, f'第 {line} 行验收条款缺少编号或内容')
    rid, clause = tag.groups()
    base = {'id': rid, 'line': line, 'source': text}
    if m := re.fullmatch(rf'总时长≤\s*{num}\s*秒', clause):
        return dict(base, kind='duration', maximum=float(m[1]))
    if m := re.fullmatch(rf'信号\s+{key}\s+末态为([真假])', clause):
        return dict(base, kind='signal', signal=m[1], value=m[2] == '真')
    if m := re.fullmatch(rf'工件\s+{key}\s+第\s*([0-9]+)\s*次释放时间≤\s*{num}\s*秒', clause):
        return dict(base, kind='release_deadline', item=m[1], index=int(m[2]), maximum=float(m[3]))
    if m := re.fullmatch(
        rf'工件\s+{key}\s+(初始|最终|第\s*([0-9]+)\s*次释放)中心\s*{point}', clause
    ):
        base.update(item=m[1], at=list(map(float, m.group(4, 5, 6))), tolerance=float(m[7]))
        if m[3]:
            return dict(base, kind='release', index=int(m[3]))
        return dict(base, kind='item', when='start' if m[2] == '初始' else 'end')
    if m := re.fullmatch(rf'机器人\s+{key}\s+最终末端\s*{point}', clause):
        return dict(
            base,
            kind='position',
            robot=m[1],
            at=list(map(float, m.group(2, 3, 4))),
            tolerance=float(m[5]),
        )
    stationary = (
        rf'机器人\s+{key}\s+在\s*{num}～{num}\s*秒静止于\s*\(\s*{num}\s*,\s*{num}\s*\)\s*米，'
        rf'偏航\s*{num}\s*弧度，位置误差≤\s*{num}\s*米，偏航误差≤\s*{num}\s*弧度'
    )
    if m := re.fullmatch(stationary, clause):
        return dict(
            base,
            kind='stationary',
            robot=m[1],
            window=[float(m[2]), float(m[3])],
            at=list(map(float, m.group(4, 5, 6))),
            tolerance=float(m[7]),
            yaw_error=float(m[8]),
        )
    if m := re.fullmatch(
        rf'机器人\s+{key}\s+第\s*([0-9]+)\s*次减第\s*([0-9]+)\s*次读数为\s*{num}±{num}\s*米', clause
    ):
        return dict(
            base,
            kind='delta',
            robot=m[1],
            first=int(m[2]),
            second=int(m[3]),
            expected=float(m[4]),
            tolerance=float(m[5]),
        )
    raise ValueError(f'第 {line} 行未知验收条款 {clause[:120]}')


def _validate(rows):
    from jsonschema import Draft202012Validator

    need(1 <= len(rows) <= 256, '须有 1 至 256 项可执行要求，请使用受控条款或 --rules')
    ids, planes = set(), {}
    for row in rows:
        need(isinstance(row, dict) and isinstance(row.get('kind'), str), '要求须有 kind')
        kind = row['kind']
        need(kind in FIELDS, f'未知要求类型 {kind}')
        fields = {**META, **FIELDS[kind]}
        required = [k for k in fields if k != 'window']
        for error in Draft202012Validator(schema_object(fields, required)).iter_errors(row):
            raise ValueError(f'{kind} {error.json_path} {error.message[:250]}')
        rid = row['id']
        need(rid not in ids, f'要求编号重复 {rid}')
        ids.add(rid)
        for k in ('line', 'first', 'second', 'index', 'min_scans'):
            if k in row:
                need(type(row[k]) is int, f'{rid}.{k} 须为整数')
        if kind == 'solid':
            motion = row['motion']
            need(
                not motion
                or (
                    len(motion) >= 2
                    and motion[0] == [0, *row['pose'][:2]]
                    and all(b[0] > a[0] for a, b in pairwise(motion))
                ),
                f'{rid} 实体运动起点或时间错误',
            )
            need(
                row['shape'] != 'cylinder' or row['size'][0] == row['size'][1],
                f'{rid} 圆柱直径不符',
            )
        elif kind == 'samples':
            prev = -1
            for low, high in row['windows']:
                need(prev < low <= high, f'{rid} 采样时窗须按序且互不相交')
                prev = high
        elif kind == 'delta':
            need(row['first'] != row['second'], f'{rid} 需两个不同的读数序号')
        elif kind == 'stationary' and 'window' in row:
            need(row['window'][0] < row['window'][1], f'{rid} 静止区间须有正时长')
        elif kind == 'surface':
            key = row['surface']
            need(key not in planes, f'{rid} 重复定义加工面 {key}')
            plane = planes[key] = {k: row[k] for k in GEOMETRY}
            u, v = plane['u'], plane['v']
            need(
                max(abs(math.hypot(*a) - 1) for a in (u, v)) < 1e-7
                and abs(sum(x * y for x, y in zip(u, v))) < 1e-7,
                f'{rid} 加工面轴须正交归一',
            )
            w, h = plane['size']
            for x, y, dx, dy in plane['holes']:
                need(
                    min(dx, dy) > 0 and x + dx <= w + 1e-8 and y + dy <= h + 1e-8,
                    f'{rid} 开口尺寸错误或越界',
                )
    for row in rows:
        if row['kind'] in ('coverage', 'clearance', 'rounded_path'):
            need(row['surface'] in planes, f'{row["id"]} 需要独立的 surface 要求')
            if row['kind'] == 'rounded_path':
                need(
                    2 * (row['inset'] + row['radius']) < min(planes[row['surface']]['size']),
                    f'{row["id"]} 圆角矩形越界或退化',
                )
    return planes


def _compile(source, rules_text):
    lines = source.decode('utf-8-sig').splitlines()
    inline = {
        i: _inline(s.strip(), i)
        for i, s in enumerate(lines, 1)
        if re.match(r'^\s*验收(?:\s|[：:]|$)', s)
    }
    rows = list(inline.values())
    digest = bundles.sha(source)
    if rules_text is not None:
        need(isinstance(rules_text, str), '规则原文缺失')
        rules = _json(rules_text)
        need(
            isinstance(rules, dict)
            and set(rules)
            in ({'version', 'requirements'}, {'version', 'requirements', 'brief_sha256'})
            and type(rules['version']) is int
            and rules['version'] == 1
            and isinstance(rules['requirements'], list)
            and rules['requirements'],
            '要求文件须为 version=1 且包含非空 requirements 列表',
        )
        need(rules.get('brief_sha256', digest) == digest, '规则与题面指纹不符')
        rows.extend(rules['requirements'])
    planes = _validate(rows)
    spans = [[] for _ in lines]
    for r in rows:
        n, quote = r['line'], r['source']
        need(
            n <= len(lines)
            and quote.strip()
            and lines[n - 1].find(quote) == lines[n - 1].rfind(quote) >= 0,
            f'{r["id"]} 的原文出处在第 {n} 行缺失或不唯一',
        )
        start = lines[n - 1].index(quote)
        spans[n - 1].append((start, start + len(quote), r))
    gaps = []
    for n, (line, ranges) in enumerate(zip(lines, spans), 1):
        if re.match(r'^\s*#+\s', line):
            continue
        cursor = 0
        for left, right in sorted((a, b) for a, b, _ in ranges) + [(len(line), len(line))]:
            text = line[cursor:left].strip(' \t。；，、！？')
            if text:
                gaps.append({'line': n, 'text': text})
            cursor = max(cursor, right)
    compiled = bundles.sha(bundles.encode(rows))
    body = {
        'version': 1,
        'brief_sha256': digest,
        'rules_text': rules_text,
        'rules_sha256': bundles.sha(rules_text.encode()) if rules_text is not None else compiled,
        'compiled_sha256': compiled,
        'requirements': rows,
        'uncovered': gaps,
    }
    contract = dict(body, fingerprint=bundles.sha(bundles.encode(body)))
    return contract, planes, assess_coverage(lines, rows, inline, spans, gaps)


def freeze(brief, out, rules=None):
    """Use only original inputs. Keep exact sidecar bytes (as UTF-8 text) for later recompilation."""
    data, _, coverage = _compile(
        brief.read_bytes(), rules.read_bytes().decode() if rules is not None else None
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    bundles.put(out, data)
    return dict(
        ok=True,
        status='frozen',
        contract=str(out),
        **{k: v for k, v in data.items() if k not in ('rules_text', 'uncovered')},
        **coverage,
    )


def _intersection(obj, t, origin, direction):
    """Analytic horizontal ray against the solid at sample time, independent of depth()."""
    x, y, z = origin
    cx, cy = geometry.center(obj, t)
    hx, hy, hz = (s / 2 for s in obj['size'])
    if abs(z - obj['pose'][2]) > hz:
        return None
    if obj['kind'] == 'cylinder':
        dx, dy = direction
        along = (cx - x) * dx + (cy - y) * dy
        disc = hx**2 - ((cx - x) * dy - (cy - y) * dx) ** 2
        if disc < 0 or along + math.sqrt(disc) < 0:
            return None
        return max(0.0, along - math.sqrt(disc))
    yaw = -obj['pose'][3]
    local = geometry.rotate(x - cx, y - cy, yaw)
    enter, leave = 0.0, math.inf
    for a, d, half in zip(local, geometry.rotate(*direction, yaw), (hx, hy)):
        if abs(d) < 1e-12:
            if abs(a) > half:
                return None
        else:
            near, far = sorted(((-half - a) / d, (half - a) / d))
            enter, leave = max(enter, near), min(leave, far)
    return enter if enter <= leave else None


def _ray(plan, frame, sample):
    robot = sample['robot']
    x, y, yaw = frame['robots'][robot]['pose']
    beam = math.cos(yaw), math.sin(yaw)
    origin = x, y, plan['robots'][robot]['height'] / 2
    scene = plan['scene']
    limit = plan['robots'][robot]['sensors']['range']
    hits = [(limit, '@range')]
    for pos, d, size in zip(origin, beam, scene['size']):
        if abs(d) > 1e-12:
            hits.append((((size if d > 0 else 0) - pos) / d, '@boundary'))
    for key, obj in scene['objects'].items():
        if obj['solid']:
            distance = _intersection(obj, frame['t'], origin, beam)
            if distance is not None:
                hits.append((distance, key))
    depth = min(hits)[0]
    first = sorted(key for distance, key in hits if distance <= depth + 1e-8)
    return {
        't': frame['t'],
        'targets': first,
        'depth': sample['depth'],
        'geometric_depth': depth,
        'consistent': sample['hit'] and abs(depth - sample['depth']) <= max(1e-6, limit / 2**24),
    }


def _base(r, states):
    ref = states[0]
    pos = ref['pose']
    xy_error = max(math.dist(s['pose'][:2], r['at'][:2]) for s in states)
    yaw_error = max(abs(geometry.angle(s['pose'][2] - r['at'][2])) for s in states)
    travel = max(math.dist(s['pose'][:2], pos[:2]) for s in states)
    turn = max(abs(geometry.angle(s['pose'][2] - pos[2])) for s in states)
    wheel = max(math.dist(s['wheels'], ref['wheels']) for s in states)
    ok = xy_error <= r['tolerance'] + 1e-9 and yaw_error <= r['yaw_error'] + 1e-9
    return ok and max(travel, turn, wheel) <= 1e-8, {
        'pose': pos,
        'frames': len(states),
        'position_error': xy_error,
        'yaw_error': yaw_error,
        'max_drift': travel,
        'max_rotation': turn,
        'max_wheel_change': wheel,
    }


def _command(plan, step):
    task, n = step.split('/')
    return plan['tasks'][task]['steps'][int(n) - 1]


def _switches(r, rows, frames, plan):
    actual = []
    for row in rows:
        cmd = _command(plan, row['step'])
        sig = cmd.get('signal')
        i = round(row['t'] / plan['dt'])
        actual.append(
            {
                'signal': sig,
                'threshold': cmd.get('distance', 0.5),
                'switch': row['switch'],
                'calculated': row['hit'] and row['depth'] <= r['threshold'],
                'observed': frames[i + 1]['signals'].get(sig),
                'final': frames[-1]['signals'].get(sig),
            }
        )
    ok = len(actual) == len(r['values']) == len({a['signal'] for a in actual}) and all(
        a['threshold'] == r['threshold']
        and a['calculated'] == a['switch'] == a['observed'] == a['final'] == expected
        for a, expected in zip(actual, r['values'])
    )
    return ok, actual


def _mobile(r, plan, tr):
    kind, robot = r['kind'], r['robot']
    device = plan['robots'][robot]
    frames = tr['frames']
    dt = plan['dt']
    if kind in ('vehicle', 'navigation'):
        need(device['kind'] == 'mobile', f'{robot} 并非移动底盘')
        poses = [row['robots'][robot]['pose'] for row in frames]
        lengths = [math.dist(a[:2], b[:2]) for a, b in pairwise(poses)]
        if kind == 'vehicle':
            peak = max(lengths) / dt
            ok = (
                abs(device['radius'] - r['radius']) < 1e-8
                and device['speed'] <= r['max_speed']
                and peak <= r['max_speed'] + 1e-8
            )
            return ok, {'radius': device['radius'], 'speed': device['speed'], 'peak': peak}
        errors = [
            math.dist(scan['pose'][:2], poses[round(scan['t'] / dt)][:2])
            for nav in tr['navigation']
            if nav['robot'] == robot
            for scan in nav['scans']
        ]
        length, error = sum(lengths), max(errors, default=None)
        ok = (
            len(errors) >= r['min_scans']
            and error <= r['max_error'] + 1e-9
            and length <= r['max_distance'] + 1e-9
        )
        return ok, {'scans': len(errors), 'max_error': error, 'distance': length}
    samples = [row for row in tr['samples'] if row['robot'] == robot]
    if kind == 'samples':
        sensors = device['sensors']
        need(
            len(samples) == len(r['windows']),
            f'要求 {len(r["windows"])} 次采样，实测 {len(samples)} 次',
        )
        hits = [_ray(plan, frames[round(s['t'] / dt)], s) for s in samples]
        ok = (
            sensors['range'] >= r['min_range']
            and sensors['noise'] <= r['max_noise']
            and all(
                low <= hit['t'] <= high and hit['targets'] == [r['target']] and hit['consistent']
                for hit, (low, high) in zip(hits, r['windows'])
            )
        )
        return ok, {'range': sensors['range'], 'noise': sensors['noise'], 'readings': hits}
    if kind == 'switches':
        return _switches(r, samples, frames, plan)
    if kind == 'delta':
        need(max(r['first'], r['second']) <= len(samples), '缺少指定序号的测距读数')
        a, b = (samples[r[key] - 1] for key in ('first', 'second'))
        delta = a['depth'] - b['depth']
        error = abs(delta - r['expected'])
        return a['hit'] and b['hit'] and error <= r['tolerance'] + 1e-9, {
            'times': [a['t'], b['t']],
            'depths': [a['depth'], b['depth']],
            'delta': delta,
            'error': error,
        }
    if kind == 'base':
        return _base(r, [frames[0 if r['when'] == 'start' else -1]['robots'][robot]])
    if 'window' in r:
        start, end = r['window']
        need(end <= frames[-1]['t'], '仿真轨迹未覆盖整个静止区间')
    else:
        need(len(samples) >= 2, '未指定静止区间时需要至少两次采样')
        start, end = samples[0]['t'], samples[-1]['t']
    # Include both bracketing frames when a boundary lies between ticks.
    first = max(i for i, f in enumerate(frames) if f['t'] <= start)
    last = next(i for i, f in enumerate(frames) if f['t'] >= end)
    states = [f['robots'][robot] for f in frames[first : last + 1]]
    ok, actual = _base(r, states)
    joints = max(math.dist(s['q'], states[0]['q']) for s in states)
    tcp = max(math.dist(s['tcp'], states[0]['tcp']) for s in states)
    travel = sum(math.dist(a['tcp'], b['tcp']) for a, b in pairwise(states))
    return ok and max(joints, tcp) <= 1e-8, dict(
        actual,
        interval=[frames[first]['t'], frames[last]['t']],
        max_joint_change=joints,
        max_tcp_change=tcp,
        tcp_distance=travel,
    )


def _coverage(r, plane, tr, dt):
    rows = [s for s in tr['processes'] if s['surface'] == r['surface'] and s['robot'] == r['robot']]
    need(rows, '指定设备未加工该面')
    actual = []
    for s in rows:
        a, b = (round(s[k] / dt) for k in ('start', 'end'))
        samples = [dict(f['robots'][r['robot']], t=f['t']) for f in tr['frames'][a : b + 1]]
        settings = s['settings']
        # Evaluate the actual tool segments in the frozen reference plane and grid.
        stats = surface.assess(plane, samples, dict(settings, cell=r['max_cell']))
        actual.append(
            {
                'step': s['step'],
                'width': settings['width'],
                'cell': settings['cell'],
                'area': stats['area'],
                'outside': stats['outside'],
                'coverage': stats['coverage'],
            }
        )
    ok = all(
        a['width'] <= r['max_width']
        and a['cell'] <= r['max_cell']
        and not a['outside']
        and a['coverage'] >= r['minimum']
        for a in actual
    )
    return ok, actual


def _cross(a, b):
    return tuple(a[i - 2] * b[i - 1] - a[i - 1] * b[i - 2] for i in range(3))


def _local(plane, tcp):
    delta = [x - a for x, a in zip(tcp, plane['origin'])]
    u, v = plane['u'], plane['v']
    return tuple(sum(a * b for a, b in zip(delta, axis)) for axis in (u, v, _cross(u, v)))


def _box_distance(dx, dy):
    """Signed distance given the two signed axis offsets from a rectangle's edges."""
    return math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0)


def _clearance(r, plane, tr, plan):
    signal, robot, waiting = r['signal'], r['robot'], r['waiting']
    w, h = plane['size']

    def clearance(frame, name):
        x, y, _ = _local(plane, frame['robots'][name]['tcp'])
        return _box_distance(max(-x, x - w), max(-y, y - h))

    frames = tr['frames']
    clear = next((i for i, f in enumerate(frames) if f['signals'][signal]), None)
    need(clear, '放行信号初始为真或从未置位')
    end = max(
        (s['end'] for s in tr['processes'] if s['surface'] == r['surface'] and s['robot'] == robot),
        default=None,
    )
    need(end is not None, '未找到指定加工记录')
    # The controller reads the preceding frame and commits the signal in the next one.
    retreat = min(clearance(f, robot) for f in frames[clear - 1 : clear + 1])
    gap = min(clearance(f, waiting) for f in frames[: clear + 1])
    head_outside, waiting_outside = retreat > 1e-9, gap > 1e-9

    def targets(name, op):
        state = frames[clear]['robots'][name]
        if state['op'] != op:
            return False
        cmd = _command(plan, state['step'])
        return cmd['signal'] == signal and cmd['value']

    wait = targets(waiting, 'wait')
    issued = targets(robot, 'set')
    ok = (
        issued
        and wait
        and frames[clear - 1]['t'] >= end
        and head_outside
        and waiting_outside
        and retreat + 1e-9 >= r['minimum']
    )
    return ok, {
        'clear': frames[clear]['t'],
        'scan_end': end,
        'issued': issued,
        'waiting': wait,
        'head_outside': head_outside,
        'waiting_outside': waiting_outside,
        'retreat': retreat,
        'min_clearance': gap,
    }


def _arc_geometry(points, direction):
    """Recover the spatial circumcircle from three observed points of one arc step."""
    start = points[0]
    a = [x - y for x, y in zip(points[len(points) // 2], start)]
    b = [x - y for x, y in zip(points[-1], start)]
    normal = _cross(a, b)
    area = math.hypot(*normal)
    aa, bb = math.hypot(*a) ** 2, math.hypot(*b) ** 2
    if area <= 1e-10 * max(aa, bb):
        return None
    # Intersect the two perpendicular bisectors in the measured plane.
    offset = [
        (aa * u + bb * v) / (2 * area**2) for u, v in zip(_cross(b, normal), _cross(normal, a))
    ]
    center = [p + d for p, d in zip(start, offset)]
    tilt = math.atan2(math.hypot(*normal[:2]), direction * normal[2])
    return center, math.hypot(*offset), tilt


def _corner(points, spans, quadrant, core, radius, direction):
    """Check contiguous arc steps from one theoretical tangent point to the other."""
    sx, sy = quadrant
    cx, cy = sx * core[0], sy * core[1]
    entry, exit_ = (cx + sx * radius, cy, 0), (cx, cy + sy * radius, 0)
    if sx * sy != direction:
        entry, exit_ = exit_, entry
    result = {'quadrant': [sx, sy], 'arcs': len(spans), 'ok': False}
    if not spans:
        return result

    # An otherwise contiguous corner may straddle the valve seam.
    eps = 1e-6
    spans.sort(key=lambda span: math.dist(points[span[0]], entry))
    connected = all(
        b == c or (b == len(points) - 1 and c == 0 and math.dist(points[b], points[c]) <= eps)
        for (_, b), (c, _) in pairwise(spans)
    )
    endpoint_error = max(
        math.dist(points[spans[0][0]], entry), math.dist(points[spans[-1][1]], exit_)
    )
    center_error = radius_error = normal_error = point_error = sweep = 0.0
    forward = True
    for a, b in spans:
        arc = points[a : b + 1]
        circle = _arc_geometry(arc, direction)
        if circle is None:
            return dict(result, detail='圆弧缺少三个非共线实测点')
        center, measured_radius, tilt = circle
        center_error = max(center_error, math.dist(center, (cx, cy, 0)))
        radius_error = max(radius_error, abs(measured_radius - radius))
        normal_error = max(normal_error, tilt)
        angles = []
        for x, y, z in arc:
            dx, dy = x - cx, y - cy
            point_error = max(point_error, math.hypot(math.hypot(dx, dy) - radius, z))
            angles.append(math.atan2(dy, dx))
        for before, after in pairwise(angles):
            delta = geometry.angle(after - before)
            forward = forward and delta * direction > 0
            sweep += delta
    result.update(
        connected=connected,
        endpoint_error=endpoint_error,
        center_error=center_error,
        radius_error=radius_error,
        normal_error=normal_error,
        point_error=point_error,
        forward=forward,
        sweep=sweep,
        ok=connected
        and forward
        and max(endpoint_error, center_error, radius_error, point_error) <= eps
        and normal_error <= eps
        and abs(sweep - direction * math.pi / 2) <= eps,
    )
    return result


def _rounded_path(r, plane, frames):
    active = [i for i, f in enumerate(frames) if f['signals'][r['signal']]]
    need(
        len(active) >= 3
        and active[0] > 0
        and active[-1] < len(frames) - 1
        and active[-1] - active[0] + 1 == len(active),
        '须有一个完整连续的开阀区间',
    )
    half_x, half_y = (a / 2 for a in plane['size'])
    radius = r['radius']
    core_x, core_y = (a - r['inset'] - radius for a in (half_x, half_y))
    points, local, angles, errors = [], [], [], []
    arcs = {}
    for j, i in enumerate(active):
        state = frames[i]['robots'][r['robot']]
        x, y, h = _local(plane, state['tcp'])
        x, y = x - half_x, y - half_y
        offset = _box_distance(abs(x) - core_x, abs(y) - core_y) - radius
        errors.append(math.hypot(offset, h - r['height']))
        points.append(state['tcp'])
        local.append((x, y, h - r['height']))
        angles.append(math.atan2(y, x))
        if j and state['op'] == 'arc':
            # A step labels the destination frame. Include its starting TCP as well.
            arcs.setdefault(state['step'], [j - 1, j])[1] = j
    lengths = [math.dist(a, b) for a, b in pairwise(points)]
    speed = max(
        d / (frames[b]['t'] - frames[a]['t']) for d, (a, b) in zip(lengths, pairwise(active))
    )
    rotations = [geometry.angle(b - a) for a, b in pairwise(angles)]
    turns = (sum(rotations) + geometry.angle(angles[0] - angles[-1])) / math.tau
    seam = math.dist(points[0], points[-1])
    direction = 1 if turns >= 0 else -1
    groups = {(1, -1): [], (1, 1): [], (-1, 1): [], (-1, -1): []}
    for a, b in arcs.values():
        x, y, _ = local[(a + b) // 2]
        groups[1 if x > 0 else -1, 1 if y > 0 else -1].append((a, b))
    details = [
        _corner(local, spans, quadrant, (core_x, core_y), radius, direction)
        for quadrant, spans in groups.items()
    ]
    corners = sum(row['ok'] for row in details)
    ok = (
        corners == 4
        and abs(abs(turns) - 1) <= 1e-8
        and all(a * turns >= -1e-9 for a in rotations)
        and max(errors) <= r['max_error'] + 1e-9
        and seam <= r['max_seam'] + 1e-9
        and speed <= r['max_speed'] + 1e-8
    )
    return ok, {
        'points': len(points),
        'corners': corners,
        'arcs': len(arcs),
        'corner_checks': details,
        'turns': turns,
        'length': sum(lengths),
        'max_error': max(errors),
        'seam': seam,
        'peak_speed': speed,
    }


def _release_frame(frames, item, index):
    count = 0
    for before, after in pairwise(frames):
        if any(
            state['held'] == item and after['robots'][rid]['held'] is None
            for rid, state in before['robots'].items()
        ):
            count += 1
            if count == index:
                return after
    raise ValueError(f'工件 {item} 仅发现 {count} 次释放，需要第 {index} 次')


def _measure(r, plan, tr, planes):
    kind = r['kind']
    frames = tr['frames']
    if kind == 'duration':
        return frames[-1]['t'] <= r['maximum'], frames[-1]['t']
    if kind == 'release_deadline':
        frame = _release_frame(frames, r['item'], r['index'])
        t = frame['t']
        return t <= r['maximum'], {'t': t, 'at': frame['items'][r['item']]}
    if kind == 'signal':
        actual = frames[-1]['signals'][r['signal']]
        return actual == r['value'], actual
    if kind == 'fleet':
        actual = {k: v['kind'] for k, v in plan['robots'].items()}
        return actual == r['robots'], actual
    if kind == 'scene':
        actual = plan['scene']['size']
        return math.dist(actual, r['size']) <= 1e-8, actual
    if kind == 'solid':
        obj = plan['scene']['objects'][r['object']]
        shape = 'cylinder' if obj['kind'] == 'cylinder' else 'box'
        ok = (
            obj['solid']
            and r['shape'] == shape
            and math.dist(obj['pose'], r['pose']) < 1e-7
            and math.dist(obj['size'], r['size']) < 1e-7
            and len(obj['motion']) == len(r['motion'])
            and all(math.dist(a, b) < 1e-7 for a, b in zip(obj['motion'], r['motion']))
        )
        return ok, {
            'shape': shape,
            'solid': obj['solid'],
            'pose': obj['pose'],
            'size': obj['size'],
            'motion': obj['motion'],
        }
    if kind in ('position', 'item', 'release'):
        frame = frames[-1]
        if kind == 'position':
            point = frame['robots'][r['robot']]['tcp']
        else:
            item = r['item']
            if kind == 'release':
                frame = _release_frame(frames, item, r['index'])
            elif r['when'] == 'start':
                frame = frames[0]
            point = frame['items'][item]
        error = math.dist(point, r['at'])
        return error <= r['tolerance'] + 1e-9, {'t': frame['t'], 'at': point, 'error': error}
    if kind == 'surface':
        s = plan['surfaces'][r['surface']]
        ok = (
            all(math.dist(s[k], r[k]) < 1e-7 for k in GEOMETRY if k != 'holes')
            and len(s['holes']) == len(r['holes'])
            and all(math.dist(a, b) < 1e-7 for a, b in zip(sorted(s['holes']), sorted(r['holes'])))
        )
        return ok, {k: s[k] for k in GEOMETRY}
    if kind == 'coverage':
        return _coverage(r, planes[r['surface']], tr, plan['dt'])
    if kind == 'clearance':
        return _clearance(r, planes[r['surface']], tr, plan)
    if kind == 'rounded_path':
        return _rounded_path(r, planes[r['surface']], frames)
    return _mobile(r, plan, tr)


def _replay(source, raw, path):
    # audit_path stages ZIPs privately. Bind the trace read afterwards to the same bundle.
    directory = path.is_dir()
    anchor = path / 'run.json' if directory else path
    before = bundles.file_digest(anchor)
    audit = bundles.audit_path(source, raw, path)
    need(audit['reproduced'], '工程未完成重放')
    if not audit['ok']:
        return audit, None, None, None
    attempt = len(audit['attempts']) - 1
    key = f'pass-{attempt}/trace.json'
    if directory:
        manifest = anchor.read_bytes()
        trace = (path / key).read_bytes()
    else:
        with zipfile.ZipFile(path) as z:
            manifest = z.read('run.json')
            trace = z.read(key)
    need(bundles.file_digest(anchor) == before, '复验期间工程清单或归档发生变化')
    digest = bundles.sha(trace)
    need(_json(manifest.decode())['files'][key] == digest, '重放后原始轨迹发生变化')
    return audit, normalize(raw, attempt), json.loads(trace), digest


def judge(brief, contract, plan, project, *, fingerprint=None):
    """Recompile, replay the original project, then measure against the external requirements."""
    source = brief.read_bytes()
    frozen = contract.read_bytes()
    result = {
        'ok': False,
        'reproduced': False,
        'plan_ok': None,
        'results': [],
        'uncovered': [],
        'brief_sha256': bundles.sha(source),
        'fingerprint': None,
    }
    try:
        saved = _json(frozen.decode())
        need(
            isinstance(saved, dict) and saved.get('brief_sha256') == result['brief_sha256'],
            '原题指纹不符',
        )
        expected, planes, coverage = _compile(source, saved.get('rules_text'))
        need(bundles.encode(expected) == bundles.encode(saved), '冻结要求与原文重编结果或指纹不符')
        if fingerprint is not None:
            need(expected['fingerprint'] == fingerprint.lower(), '冻结要求不符，未匹配外部留存指纹')
    except ValueError as exc:
        return dict(
            result, status='invalid_contract', first_unmet={'code': 'contract', 'detail': str(exc)}
        )
    result.update(coverage)
    for key in ('fingerprint', 'rules_sha256', 'compiled_sha256'):
        result[key] = expected[key]
    plan_bytes = plan.read_bytes()
    raw = _json(plan_bytes.decode())
    need(isinstance(raw, dict) and raw.get('version') == 2, '题面验收需要 version=2 规划')
    result['plan_sha256'] = bundles.sha(plan_bytes)
    try:
        audit, resolved, tr, digest = _replay(plan_bytes, raw, project)
    except (
        ValueError,
        KeyError,
        TypeError,
        IndexError,
        AttributeError,
        OSError,
        ArithmeticError,
        RuntimeError,
        zipfile.BadZipFile,
        subprocess.SubprocessError,
    ) as exc:
        return dict(
            result, status='unreproduced', first_unmet={'code': 'audit', 'detail': str(exc)}
        )
    result.update(
        reproduced=True,
        plan_ok=audit['ok'],
        backend=audit['backend'],
        attempt=len(audit['attempts']) - 1,
        trace_sha256=digest,
    )
    if not audit['ok']:
        return dict(
            result, status='project_failed', first_unmet=audit['attempts'][-1]['first_unmet']
        )
    for row in expected['requirements']:
        check = {k: row[k] for k in META}
        check['expected'] = {k: v for k, v in row.items() if k not in META}
        try:
            ok, actual = _measure(row, resolved, tr, planes)
            check.update(ok=ok, actual=actual)
        except (ValueError, KeyError) as exc:
            check.update(
                ok=False, detail=f'对象或记录缺失 {exc}' if isinstance(exc, KeyError) else str(exc)
            )
        result['results'].append(check)
    failed = next((row for row in result['results'] if not row['ok']), None)
    if failed:
        return dict(
            result,
            status='requirements_failed',
            first_unmet=dict(
                failed,
                code='requirement',
                detail=failed.get('detail', f'未满足题面要求 {failed["id"]}'),
            ),
        )
    issues = result['coverage']['issues']
    if issues:
        return dict(result, status='requirements_review', first_unmet=issues[0])
    status = 'requirements_passed' if result['scope_complete'] else 'covered_passed'
    return dict(result, ok=True, status=status)
