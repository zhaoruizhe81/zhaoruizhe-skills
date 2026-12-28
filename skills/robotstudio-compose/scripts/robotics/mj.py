"""Self-contained MJCF and prescribed-motion replay of a normalized v2 trace."""

import math
import xml.etree.ElementTree as ET
from bisect import bisect_left, bisect_right

_STEP = 0.01
_TCP_TOL = 1e-5
_AXIS_TOL = 1e-6
_LINE_TOL = 0.001
_LINE_OPS = ('move', 'path', 'scan')
_TIP_RADIUS = 0.005
_BOUNDARIES = ('xmin', 'xmax', 'ymin', 'ymax')


def _values(values, count, field):
    if (
        not isinstance(values, (list, tuple))
        or len(values) != count
        or any(type(v) not in (float, int) or not math.isfinite(v) for v in values)
    ):
        raise ValueError(f'{field} 需要 {count} 个有限数值')
    return values


def _add(parent, tag, **attrs):
    def text(v):
        if isinstance(v, str):
            return v
        if isinstance(v, (tuple, list)):
            return ' '.join(text(n) for n in v)
        if not math.isfinite(v):
            raise ValueError(f'MJCF {tag} 出现非有限数值')
        return format(v, '.16g')

    return ET.SubElement(parent, tag, {k: text(v) for k, v in attrs.items()})


def _visual(parent, shape, size, material, **attrs):
    _add(parent, 'geom', type=shape, size=size, material=material, group=1, **attrs)


def _yaw(obj):
    return math.atan2(obj.xmat[3], obj.xmat[0])


def _room(root, scene):
    w, d = _values(scene['size'], 2, 'scene.size')
    h = scene['height']
    span = max(w, d, h)
    _add(root, 'statistic', center=(w / 2, d / 2, h / 3), extent=span)
    asset = _add(root, 'asset')
    _add(
        asset,
        'texture',
        name='tiles',
        type='2d',
        builtin='checker',
        width=256,
        height=256,
        rgb1=(0.76, 0.80, 0.82),
        rgb2=(0.70, 0.75, 0.78),
        mark='edge',
        markrgb=(0.54, 0.61, 0.65),
    )
    _add(asset, 'material', name='floor', texture='tiles', texrepeat=(1, 1), texuniform='true')
    for name, rgb in [
        ('steel', (0.23, 0.33, 0.39)),
        ('rail', (0.64, 0.74, 0.78)),
        ('rubber', (0.06, 0.09, 0.13)),
        ('safety', (1, 0.62, 0.04)),
        ('mobile', (0.03, 0.56, 0.61)),
        ('arm', (0.94, 0.34, 0.09)),
        ('gantry', (0.13, 0.38, 0.80)),
        ('tool', (0.14, 0.92, 0.70)),
    ]:
        _add(asset, 'material', name=name, rgba=(*rgb, 1), specular=0.35, shininess=0.45)
    world = _add(root, 'worldbody')
    _add(
        world,
        'light',
        name='key',
        pos=(w / 3, d / 4, h + span),
        dir=(0.3, 0.4, -1),
        diffuse=(0.84, 0.83, 0.80),
        type='directional',
    )
    _add(
        world,
        'light',
        name='fill',
        pos=(w, d, h),
        dir=(-0.6, -0.5, -1),
        diffuse=(0.36, 0.43, 0.51),
        castshadow='false',
        type='directional',
    )
    _add(
        world,
        'camera',
        name='overview',
        fovy=48,
        xyaxes=(0.8, 0.6, 0, -0.6, 0.8, 1),
        pos=(w / 2 + 0.9 * span, d / 2 - 1.2 * span, h / 3 + 1.5 * span),
    )
    _add(world, 'camera', name='top', pos=(w / 2, d / 2, h + 1.35 * span), fovy=48)
    _visual(world, 'box', (w / 2, d / 2, 0.025), 'floor', name='floor', pos=(w / 2, d / 2, -0.025))
    # Half-spaces catch even a frame already outside the room. Finite rails mark their edges.
    sides = [
        ((0, d / 2, 0), (1, 0, 0)),
        ((w, d / 2, 0), (-1, 0, 0)),
        ((w / 2, 0, 0), (0, 1, 0)),
        ((w / 2, d, 0), (0, -1, 0)),
    ]
    for name, (pos, normal) in zip(_BOUNDARIES, sides):
        _add(
            world,
            'geom',
            name=f'boundary/{name}',
            type='plane',
            pos=pos,
            zaxis=normal,
            size=(0, 0, 0.05),
            rgba=(0, 0, 0, 0),
            contype=1,
        )
        _visual(
            world,
            'box',
            (0.018, d / 2, 0.035) if normal[0] else (w / 2, 0.018, 0.035),
            'safety',
            pos=pos,
        )
    for name, z, sign in [('zmin', -_TIP_RADIUS, 1), ('zmax', h + _TIP_RADIUS, -1)]:
        _add(
            world,
            'geom',
            name=f'boundary/{name}',
            type='plane',
            pos=(w / 2, d / 2, z),
            zaxis=(0, 0, sign),
            size=(0, 0, 0.05),
            rgba=(0, 0, 0, 0),
            conaffinity=4,
        )
    return world


def _position(obj, t):
    path = obj['motion']
    if not path:
        return obj['pose'][:3]
    i = bisect_right(path, t, key=lambda row: row[0])
    a, b = path[max(0, i - 1)], path[min(i, len(path) - 1)]
    u = (t - a[0]) / (b[0] - a[0]) if a is not b else 0
    return (a[1] + u * (b[1] - a[1]), a[2] + u * (b[2] - a[2]), obj['pose'][2])


def _object(world, oid, obj):
    name = f'object/{oid}'
    item = obj['kind'] == 'item'
    solid = obj['solid'] and not item
    x, y, z = _values(obj['size'], 3, f'{name}.size')
    cylinder = obj['kind'] == 'cylinder'
    color = obj['color']
    try:
        if len(color) != 7 or color[0] != '#':
            raise ValueError
        rgb = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    except (TypeError, ValueError) as exc:
        raise ValueError(f'{name}.color 需要 #RRGGBB') from exc
    body = _add(
        world,
        'body',
        name=name,
        pos=_position(obj, 0),
        euler=(0, 0, obj['pose'][3]),
        mocap='true' if item or obj['motion'] else 'false',
    )
    _add(
        body,
        'geom',
        name=name,
        type='cylinder' if cylinder else 'box',
        size=(x / 2, z / 2) if cylinder else (x / 2, y / 2, z / 2),
        contype=int(solid),
        conaffinity=8 if solid else 0,
        rgba=(*rgb, 1 if solid or item else 0.38),
    )
    return solid


def _home(robot):
    # Joint references make the standalone reset pose useful. Replay always starts from trace q.
    x, y, yaw = robot['pose']
    tx, ty, z = robot['tcp']
    c, s = math.cos(yaw), math.sin(yaw)
    u, v = c * (tx - x) + s * (ty - y), c * (ty - y) - s * (tx - x)
    if robot['kind'] != 'arm':
        return u, v, z
    a, b = robot['links']
    bend = math.acos(max(-1.0, min(1.0, (u * u + v * v - a * a - b * b) / (2 * a * b))))
    return math.atan2(v, u) - math.atan2(b * math.sin(bend), a + b * math.cos(bend)), bend, z


def _mobile(world, name, robot):
    x, y, yaw = robot['pose']
    origin = _add(world, 'body', name=name + 'origin', pos=(x, y, 0))
    _add(origin, 'inertial', pos=(0, 0, 0), mass=1, diaginertia=(0.01, 0.01, 0.01))
    _add(origin, 'joint', name=name + 'x', type='slide', axis=(1, 0, 0), ref=x)
    _add(origin, 'joint', name=name + 'y', type='slide', axis=(0, 1, 0), ref=y)
    base = _add(origin, 'body', name=name + 'base', euler=(0, 0, yaw))
    _add(base, 'joint', name=name + 'yaw', type='hinge', axis=(0, 0, 1), ref=yaw)
    r = robot['wheel_radius']
    for side, sign in [('left', 1), ('right', -1)]:
        wheel = _add(base, 'body', name=name + side, pos=(0, sign * robot['wheelbase'] / 2, r))
        _add(wheel, 'joint', name=name + side, type='hinge', axis=(0, 1, 0))
        _visual(wheel, 'cylinder', (r, 0.28 * r), 'rubber', zaxis=(0, 1, 0))
        _visual(wheel, 'box', (0.78 * r, 0.29 * r, 0.10 * r), 'safety')
    return base


def _robot(world, rid, robot):
    name = f'robot/{rid}/'
    kind = robot['kind']
    x, y, yaw = robot['pose']
    r, h = robot['radius'], robot['height']
    if kind == 'mobile':
        base = _mobile(world, name, robot)
    elif kind in ('gantry', 'arm'):
        base = _add(world, 'body', name=name + 'base', pos=(x, y, 0), euler=(0, 0, yaw))
    else:
        raise ValueError(f'robots.{rid}.kind 未知类型 {kind!r}')
    _add(
        base,
        'geom',
        name=name + 'base',
        type='cylinder',
        size=(r, h / 2),
        pos=(0, 0, h / 2),
        contype=2,
        conaffinity=3,
        rgba=(0, 0, 0, 0),
    )
    _visual(base, 'cylinder', (0.87 * r, 0.34 * h), 'steel', pos=(0, 0, 0.49 * h))
    _visual(base, 'cylinder', (0.91 * r, 0.085 * h), kind, pos=(0, 0, 0.915 * h))
    _visual(base, 'box', (0.23 * r, 0.07 * r, 0.018 * h), 'safety', pos=(0.7 * r, 0, h))
    q1, q2, z = _home(robot)
    width = min(0.045, 0.16 * r)
    if kind == 'arm':
        a, b = robot['links']
        parent = base
        for axis, offset, angle, length in [('q1', 0, q1, a), ('q2', a, q2, b)]:
            parent = _add(parent, 'body', name=name + axis, pos=(offset, 0, 0), euler=(0, 0, angle))
            _add(parent, 'joint', name=name + axis, type='hinge', axis=(0, 0, 1), ref=angle)
            # Only solid scene objects accept bit 8, excluding all robot geometry.
            _add(
                parent,
                'geom',
                name=name + 'link' + axis[1],
                type='capsule',
                size=width,
                material=kind,
                contype=8,
                fromto=(0, 0, h, length, 0, h),
            )
            _visual(parent, 'cylinder', (1.4 * width, 1.25 * width), 'steel', pos=(0, 0, h))
            h += width
        mount = _add(parent, 'body', name=name + 'wrist', pos=(b, 0, 0))
    else:
        reach = robot['reach']
        _visual(base, 'box', (reach, width, width), 'rail', pos=(0, 0, h))
        carriage = _add(base, 'body', name=name + 'q1', pos=(q1, 0, 0))
        _add(carriage, 'joint', name=name + 'q1', type='slide', axis=(1, 0, 0), ref=q1)
        _visual(carriage, 'box', (width, reach, width), kind, pos=(0, 0, h + width))
        mount = _add(carriage, 'body', name=name + 'q2', pos=(0, q2, 0))
        _add(mount, 'joint', name=name + 'q2', type='slide', axis=(0, 1, 0), ref=q2)
    low, high = robot['z_range']
    _visual(mount, 'cylinder', (width, 1.6 * width), 'steel', pos=(0, 0, h))
    _visual(mount, 'cylinder', (0.46 * width, (high - low) / 2), 'rail', pos=(0, 0, (high + low) / 2))
    tool = _add(mount, 'body', name=name + 'tool', pos=(0, 0, z))
    _add(tool, 'joint', name=name + 'z', type='slide', axis=(0, 0, 1), ref=z)
    _visual(tool, 'cylinder', (1.15 * width, width), 'tool', pos=(0, 0, 1.35 * width))
    # Obstacles (1), bases (2), and other tips (4). Only the own base is excluded below.
    _add(
        tool,
        'geom',
        name=name + 'tcp',
        type='sphere',
        size=_TIP_RADIUS,
        contype=4,
        conaffinity=7,
        rgba=(0, 0, 0, 0),
    )
    _add(tool, 'site', name=name + 'tcp', type='sphere', size=0.012, rgba=(1, 0.19, 0.06, 1))


def xml(p):
    """Build deterministic, asset-free MJCF using only normalized plan data."""
    root = ET.Element('mujoco', model='robotics-v2')
    _add(root, 'compiler', angle='radian')
    options = _add(root, 'option', gravity=(0, 0, 0), timestep=min(p['dt'], _STEP), integrator='Euler')
    # MuJoCo 3.17 native CCD can drop cylinder pairs with exactly coincident centers.
    _add(options, 'flag', nativeccd='disable')
    _add(_add(root, 'default'), 'geom', contype=0, conaffinity=0)
    world = _room(root, p['scene'])
    solids = [f'boundary/{edge}' for edge in _BOUNDARIES]
    for oid, obj in sorted(p['scene']['objects'].items()):
        if _object(world, oid, obj):
            solids.append(f'object/{oid}')
    contact = _add(root, 'contact')
    for rid, robot in sorted(p['robots'].items()):
        _robot(world, rid, robot)
        base = f'robot/{rid}/base'
        _add(contact, 'exclude', body1=base, body2=f'robot/{rid}/tool')
        # MuJoCo skips pairs with no degrees of freedom, including fixed vs mocap.
        if robot['kind'] != 'mobile':
            for other in solids:
                _add(contact, 'pair', geom1=base, geom2=other)
            solids.append(base)
    ET.indent(root)
    return ET.tostring(root, encoding='unicode') + '\n'


def _times(start, end, knots, *, midpoint=False):
    """Include motion keyframes even for excursions shorter than one integration step."""
    stops = knots[bisect_right(knots, start) : bisect_left(knots, end)]
    if midpoint:
        mid = (start + end) / 2
        if not any(abs(t - mid) < 1e-12 for t in stops):
            stops.insert(bisect_left(stops, mid), mid)
    for stop in [*stops, end]:
        n = max(1, math.ceil((stop - start) / _STEP - 1e-10))
        for i in range(1, n):
            yield start + (stop - start) * i / n
        yield stop
        start = stop


def _contacts(model, data, t, active, records):
    # One record per uninterrupted geom pair, even on a multi-point contact manifold.
    current = {}
    for c in data.contact:
        if c.dist >= -1e-8:
            continue
        key = tuple(sorted((model.geom(c.geom1).name, model.geom(c.geom2).name), reverse=True))
        if key not in current:
            if key in active:
                current[key] = active[key]
            else:
                names = [g if g.startswith('boundary/') else g.split('/')[1] for g in key]
                current[key] = dict(t=t, objects=names, geoms=list(key), distance=0.0)
                records.append(current[key])
        row = current[key]
        row['end'] = t
        if c.dist < row['distance']:
            row.update(distance=float(c.dist), deepest_t=t, point=c.pos.tolist())
    return current


class _Replay:
    def __init__(self, mj, model, p):
        self.mj = mj
        self.model = model
        self.data = mj.MjData(model)
        self.axes = {}
        self.rotary = []
        self.inner_radii = {}
        self.arm_substeps = dict(
            count=0, max_deviation=0.0, tolerance=_LINE_TOL, peak=None, first_unreachable=None
        )
        for rid, robot in sorted(p['robots'].items()):
            labels = ['q1', 'q2', 'z']
            if robot['kind'] == 'mobile':
                labels += ['x', 'y', 'yaw', 'left', 'right']
            indices = [int(model.joint(f'robot/{rid}/{label}').qposadr[0]) for label in labels]
            self.axes[rid] = indices
            if robot['kind'] == 'arm':
                self.rotary.extend(indices[:2])
                self.inner_radii[rid] = abs(robot['links'][0] - robot['links'][1])
            elif robot['kind'] == 'mobile':
                self.rotary.append(indices[5])
        objects = p['scene']['objects']
        self.moving = {oid: obj for oid, obj in objects.items() if obj['motion']}
        self.items = {oid for oid, obj in objects.items() if obj['kind'] == 'item'}
        self.holders = {}
        self.grip_yaw = {}
        self.held_items = dict(
            substeps=0, endpoints=0, max_substep_error=0.0, max_endpoint_error=0.0, worst_endpoint=None
        )
        self.mocap = {
            oid: int(model.body(f'object/{oid}').mocapid[0]) for oid in self.moving.keys() | self.items
        }
        self.knots = sorted({row[0] for o in self.moving.values() for row in o['motion']})
        self.steps = 0
        self.contacts = []
        self.active = {}

    def target(self, frame, index):
        field = f'frames[{index}]'
        if not isinstance(frame, dict) or not isinstance(frame.get('robots'), dict):
            raise ValueError(f'{field}.robots 需要机器人记录')
        _values([frame.get('t')], 1, field + '.t')
        if frame['robots'].keys() != self.axes.keys():
            raise ValueError(f'{field}.robots 与规划不一致')
        if not isinstance(frame.get('items', {}), dict) or frame.get('items', {}).keys() != self.items:
            raise ValueError(f'{field}.items 与规划不一致')
        for oid in self.items:
            _values(frame['items'][oid], 3, f'{field}.items.{oid}')
        q = self.data.qpos.copy()
        for rid, indices in self.axes.items():
            row = frame['robots'][rid]
            prefix = f'{field}.robots.{rid}'
            if not isinstance(row, dict):
                raise ValueError(f'{prefix} 需要位姿记录')
            _values(row.get('tcp'), 3, prefix + '.tcp')
            pose = _values(row.get('pose'), 3, prefix + '.pose')
            q[indices[:3]] = _values(row.get('q'), 3, prefix + '.q')
            if len(indices) > 3:
                q[indices[3:6]] = pose
                q[indices[6:]] = _values(row.get('wheels'), 2, prefix + '.wheels')
        if index:
            for j in self.rotary:
                q[j] = self.data.qpos[j] + math.remainder(q[j] - self.data.qpos[j], math.tau)
        return q

    def place_items(self, frame, endpoint):
        """Use physical sites between frames, and unmodified evidence at frame times."""
        d = self.data
        active = self.holders
        if endpoint:
            next_holders = {}
            for rid in self.axes:
                oid = frame['robots'][rid].get('held')
                if oid is None:
                    continue
                if (
                    not isinstance(oid, str)
                    or oid not in self.items
                    or oid in next_holders
                    or self.holders.get(oid, rid) != rid
                ):
                    raise ValueError(f't={frame["t"]} robots.{rid}.held 物料缺失或重复夹持 {oid!r}')
                next_holders[oid] = rid
            # Include the outgoing holder to check the release snapshot too.
            active = self.holders | next_holders
            for oid in self.items:
                d.mocap_pos[self.mocap[oid]] = frame['items'][oid]
        if active:
            self.mj.mj_kinematics(self.model, d)
            for oid, rid in active.items():
                idx = self.mocap[oid]
                site = d.site(f'robot/{rid}/tcp')
                if oid not in self.holders:
                    self.grip_yaw[oid] = _yaw(d.body(f'object/{oid}')) - _yaw(site)
                if not endpoint:
                    d.mocap_pos[idx] = site.xpos
                half = (_yaw(site) + self.grip_yaw[oid]) / 2
                d.mocap_quat[idx] = (math.cos(half), 0, 0, math.sin(half))
        if endpoint:
            self.holders = next_holders
        return active

    def observe(self, t, prev, frame):
        d = self.data
        endpoint = t == frame['t']
        for oid, obj in self.moving.items():
            d.mocap_pos[self.mocap[oid]] = _position(obj, t)
        active = self.place_items(frame, endpoint)
        self.mj.mj_forward(self.model, d)
        self.active = _contacts(self.model, d, t, self.active, self.contacts)
        report = self.held_items
        for oid, rid in active.items():
            item = d.body(f'object/{oid}').xpos.tolist()
            tcp = d.site(f'robot/{rid}/tcp').xpos.tolist()
            error = math.dist(item, tcp)
            if endpoint:
                report['endpoints'] += 1
                if report['worst_endpoint'] is None or error > report['max_endpoint_error']:
                    report['max_endpoint_error'] = error
                    report['worst_endpoint'] = dict(t=t, robot=rid, item=oid, xyz=item, tcp=tcp)
            else:
                report['substeps'] += 1
                report['max_substep_error'] = max(report['max_substep_error'], error)
        if self.inner_radii and not endpoint:
            self.check_arm_substep(t, prev, frame)

    def check_arm_substep(self, t, prev, frame):
        # Compare only Cartesian linear segments. A chord would misrepresent an arc.
        report = self.arm_substeps
        u = (t - prev['t']) / (frame['t'] - prev['t'])
        for rid, inner in self.inner_radii.items():
            row = frame['robots'][rid]
            if row.get('op') not in _LINE_OPS:
                continue
            start = prev['robots'][rid]['tcp']
            reference = [a + u * (b - a) for a, b in zip(start, row['tcp'])]
            site = self.data.site(f'robot/{rid}/tcp').xpos.tolist()
            base = self.data.body(f'robot/{rid}/base').xpos
            radius = math.dist(reference[:2], base[:2])
            deviation = math.dist(site, reference)
            report['count'] += 1
            peak = report['peak'] is None or deviation > report['max_deviation']
            missed = radius < inner - 1e-8 and report['first_unreachable'] is None
            if peak or missed:
                point = dict(
                    t=t,
                    robot=rid,
                    step=row.get('step'),
                    op=row['op'],
                    reference=reference,
                    tcp=site,
                    deviation=deviation,
                    radius=radius,
                    inner_radius=inner,
                )
                oid = prev['robots'][rid].get('held')
                if oid is not None:
                    point.update(item=oid, item_xyz=self.data.body(f'object/{oid}').xpos.tolist())
                if peak:
                    report.update(max_deviation=deviation, peak=point)
                if missed:
                    report['first_unreachable'] = point

    def advance(self, prev, frame, target):
        m, d, mj = self.model, self.data, self.mj
        start, end = prev['t'], frame['t']
        # All joints are scalar. Prescribe velocities, cancel bias and leave contact
        # impulses out of the integration so a crash cannot displace later samples.
        d.qvel[:] = (target - d.qpos) / (end - start)
        last = start
        flags = m.opt.disableflags
        linear = any(frame['robots'][rid].get('op') in _LINE_OPS for rid in self.inner_radii)
        for t in _times(start, end, self.knots, midpoint=linear):
            m.opt.timestep = t - last
            m.opt.disableflags = flags | mj.mjtDisableBit.mjDSBL_CONTACT
            mj.mj_step1(m, d)
            d.qfrc_applied[:] = d.qfrc_bias
            mj.mj_step2(m, d)
            m.opt.disableflags = flags
            self.observe(t, prev, frame)
            self.steps += 1
            last = t

    def sample(self, frame, target):
        d = self.data
        robots = {}
        for rid, indices in self.axes.items():
            row = frame['robots'][rid]
            base = d.body(f'robot/{rid}/base')
            yaw = _yaw(base)
            pose = [*base.xpos[:2].tolist(), yaw]
            tcp = d.site(f'robot/{rid}/tcp').xpos.tolist()
            q = d.qpos[indices].tolist()
            joint_error = max(abs(a - b) for a, b in zip(q, target[indices].tolist()))
            pose_error = max(
                math.dist(pose[:2], row['pose'][:2]), abs(math.remainder(yaw - row['pose'][2], math.tau))
            )
            robots[rid] = dict(
                q=q[:3],
                pose=pose,
                wheels=q[6:],
                tcp=tcp,
                joint_error=joint_error,
                pose_error=pose_error,
                tcp_error=math.dist(tcp, row['tcp']),
            )
        items = {oid: d.body(f'object/{oid}').xpos.tolist() for oid in sorted(self.items)}
        item_yaw = {oid: _yaw(d.body(f'object/{oid}')) for oid in items}
        return dict(
            t=frame['t'], engine_time=float(d.time), robots=robots, items=items, item_yaw=item_yaw
        )


def evaluate(p, trace, xml_text):
    """Recompute FK and contacts from a recorded trace. Never load caller-supplied MJCF."""
    generated = xml(p)
    if type(xml_text) is not str or xml_text != generated:
        raise ValueError('xml_text 与当前规划生成的 MJCF 不一致')
    frames = trace.get('frames') if isinstance(trace, dict) else None
    if not isinstance(frames, list) or not frames or not p['robots']:
        raise ValueError('MuJoCo 复算需要非空 frames 和 robots')
    try:
        import mujoco as mj
    except ImportError as exc:
        raise ValueError('MuJoCo 后端需要安装 mujoco') from exc
    replay = _Replay(mj, mj.MjModel.from_xml_string(generated), p)
    samples = []
    for i, frame in enumerate(frames):
        target = replay.target(frame, i)
        if i == 0:
            if frame['t'] != 0:
                raise ValueError('frames[0].t 必须为 0')
            replay.data.qpos[:] = target
            replay.observe(0, frame, frame)
        else:
            if frame['t'] <= frames[i - 1]['t']:
                raise ValueError(f'frames[{i}].t 必须严格递增')
            if abs(frame['t'] - i * p['dt']) > 1e-7:
                raise ValueError(f'frames[{i}].t 偏离规划节拍 dt')
            replay.advance(frames[i - 1], frame, target)
        if abs(replay.data.time - frame['t']) > 1e-7 or any(replay.data.warning.number):
            raise ValueError(f'frames[{i}] MuJoCo 积分时间异常或引擎警告')
        samples.append(replay.sample(frame, target))
    errors = {
        key: max(r[key] for s in samples for r in s['robots'].values())
        for key in ('tcp_error', 'pose_error', 'joint_error')
    }
    ok = (
        not replay.contacts
        and replay.arm_substeps['first_unreachable'] is None
        and replay.arm_substeps['max_deviation'] <= _LINE_TOL + 1e-12
        and replay.held_items['max_substep_error'] <= _TCP_TOL
        and replay.held_items['max_endpoint_error'] <= _TCP_TOL
        and errors['tcp_error'] <= _TCP_TOL
        and max(errors['pose_error'], errors['joint_error']) <= _AXIS_TOL
    )
    return dict(
        ok=ok,
        engine='MuJoCo',
        version=mj.__version__,
        drive='prescribed_velocity',
        frames=len(samples),
        steps=replay.steps,
        samples=samples,
        contacts=replay.contacts,
        arm_substeps=replay.arm_substeps,
        held_items=replay.held_items,
        max_tcp_error=errors['tcp_error'],
        max_joint_error=errors['joint_error'],
        max_pose_error=errors['pose_error'],
        tcp_tolerance=_TCP_TOL,
        axis_tolerance=_AXIS_TOL,
    )
