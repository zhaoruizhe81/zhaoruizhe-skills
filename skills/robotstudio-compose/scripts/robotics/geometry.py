"""World geometry, planar mechanisms, and continuous relative-motion tests."""

import math


def rotate(x, y, yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return x * c - y * s, x * s + y * c


def transform(frame, xyz):
    x, y = rotate(*xyz[:2], frame[3])
    return [x + frame[0], y + frame[1], xyz[2] + frame[2]]


def offset(pose, tcp):
    return [*rotate(tcp[0] - pose[0], tcp[1] - pose[1], -pose[2]), tcp[2]]


def mount(pose, xyz):
    return transform([*pose[:2], 0, pose[2]], xyz)


def angle(a):
    return math.atan2(math.sin(a), math.cos(a))


def joints(robot, pose, tcp):
    x, y, z = offset(pose, tcp)
    lo, hi = robot['z_range']
    if not lo - 1e-8 <= z <= hi + 1e-8 or math.hypot(x, y) > robot['reach'] + 1e-8:
        raise ValueError(f'末端超出行程 {tcp}，半径上限 {robot["reach"]} 高度 {lo}..{hi}')
    if robot['kind'] != 'arm':
        return [x, y, z]
    a, b = robot['links']
    cos_b = (x * x + y * y - a * a - b * b) / (2 * a * b)
    if abs(cos_b) > 1 + 1e-8:
        raise ValueError(f'末端落入二连杆不可达区 {tcp}')
    elbow = math.acos(max(-1.0, min(1.0, cos_b)))
    return [math.atan2(y, x) - math.atan2(b * math.sin(elbow), a + b * math.cos(elbow)), elbow, z]


def forward(robot, pose, q):
    if robot['kind'] != 'arm':
        return mount(pose, q)
    a, b = robot['links']
    u, v, z = q
    return mount(pose, [a * math.cos(u) + b * math.cos(u + v), a * math.sin(u) + b * math.sin(u + v), z])


def refine_arm(robot, pose, start, path, budget):
    """Bisect a Cartesian segment until its joint interpolation stays within 1 mm."""
    a, b = robot['links']
    result = []

    def add(left, q0, row, level):
        right = row['tcp']
        q1 = joints(robot, pose, right)
        du = angle(q1[0] - q0[0])
        dv = du + q1[1] - q0[1]
        # Chord error for each rotating link is bounded by length * angle² / 8.
        if (a * du**2 + b * dv**2) / 8 > 0.00095:
            if level >= 20:
                raise ValueError('直线路径经过二连杆奇异点，请调整途经点')
            mid = [(x + y) / 2 for x, y in zip(left, right)]
            qm = add(left, q0, dict(row, tcp=mid), level + 1)
            return add(mid, qm, row, level + 1)
        if len(result) >= budget:
            raise ValueError('加密关节插补后超过仿真时限')
        result.append(row)
        return q1

    q = joints(robot, pose, start)
    for row in path:
        q = add(start, q, row, 0)
        start = row['tcp']
    return result


def center(o, t):
    points = o['motion']
    if not points:
        return o['pose'][:2]
    if t <= points[0][0]:
        return points[0][1:]
    for a, b in zip(points, points[1:]):
        if t <= b[0]:
            f = (t - a[0]) / (b[0] - a[0])
            return [a[j] + f * (b[j] - a[j]) for j in (1, 2)]
    return points[-1][1:]


def segment_distance(a, b):
    delta = [y - x for x, y in zip(a, b)]
    u = min(1, max(0, -sum(x * d for x, d in zip(a, delta)) / (sum(d * d for d in delta) or 1)))
    return math.hypot(*(x + u * d for x, d in zip(a, delta)))


def cylinder_hit(a, b, radius, half_height):
    # The closest horizontal approach must occur inside the same vertical interval.
    dz = b[2] - a[2]
    if abs(dz) < 1e-12:
        return abs(a[2]) <= half_height and segment_distance(a[:2], b[:2]) <= radius
    lo, hi = sorted(((-half_height - a[2]) / dz, (half_height - a[2]) / dz))
    lo, hi = max(0, lo), min(1, hi)

    def point(t):
        return [a[i] + (b[i] - a[i]) * t for i in (0, 1)]

    return lo <= hi and segment_distance(point(lo), point(hi)) <= radius


def hits_box(a, b, extents):
    lo, hi = 0.0, 1.0
    for x, y, h in zip(a, b, extents):
        if abs(y - x) < 1e-12:
            if abs(x) > h:
                return False
        else:
            entry, exit_at = sorted(((-h - x) / (y - x), (h - x) / (y - x)))
            lo, hi = max(lo, entry), min(hi, exit_at)
            if lo > hi:
                return False
    return True


def swept(a, b, o, radius, t0, t1):
    """Test a point/circular base against a translated OBB, splitting at keyframes."""
    hx, hy, hz = (d / 2 for d in o['size'])

    def local(t):
        f = (t - t0) / (t1 - t0 or 1)
        x, y, z = (v + (w - v) * f for v, w in zip(a, b))
        ox, oy = center(o, t)
        return [*rotate(x - ox, y - oy, -o['pose'][3]), z - o['pose'][2]]

    start = local(t0)
    for t in [at for at, _, _ in o['motion'] if t0 < at < t1] + [t1]:
        end = local(t)
        if o['kind'] == 'cylinder':
            if cylinder_hit(start, end, hx + radius, hz):
                return True
        elif hits_box(start, end, [hx + radius, hy, hz]) or hits_box(start, end, [hx, hy + radius, hz]):
            return True
        elif radius and hits_box(start[2:], end[2:], [hz]):
            for x in (-hx, hx):
                for y in (-hy, hy):
                    if (
                        segment_distance([start[0] - x, start[1] - y], [end[0] - x, end[1] - y])
                        <= radius
                    ):
                        return True
        start = end
    return False


def arm_contact(r, a, b, obj, t0, t1):
    """Test each horizontal arm capsule against an obstacle at interpolated poses."""
    radius = min(0.045, 0.16 * r['radius'])
    height = r['height']
    z = obj['pose'][2]
    if z + obj['size'][2] / 2 < height - radius or z - obj['size'][2] / 2 > height + 2 * radius:
        return False
    x, y, yaw = a['pose']
    first, second = r['links']
    u, v = a['q'][:2]
    du, dv = b['q'][0] - u, b['q'][1] - v
    travel = first * abs(du) + second * abs(du + dv)
    times = [t0] + [at for at, _, _ in obj['motion'] if t0 < at < t1] + [t1]
    obstacle = dict(obj, motion=[], size=[*obj['size'][:2], obj['size'][2] + 2 * radius])
    for left, right in zip(times, times[1:]):
        motion = math.dist(center(obj, left), center(obj, right))
        count = max(1, math.ceil((travel + motion) / radius))
        if count > 4096:
            raise ValueError('单帧连杆扫掠过大，请缩短 dt')
        for i in range(count + 1):
            at = left + (right - left) * i / count
            ratio = (at - t0) / (t1 - t0 or 1)
            obstacle['pose'] = [*center(obj, at), z, obj['pose'][3]]
            theta = yaw + u + du * ratio
            start = [x, y]
            for direction, length, h in (
                (theta, first, height),
                (theta + v + dv * ratio, second, height + radius),
            ):
                end = [start[0] + length * math.cos(direction), start[1] + length * math.sin(direction)]
                if swept([*start, h], [*end, h], obstacle, radius, 0, 1):
                    return True
                start = end
    return False


def collision(p, prev, now):
    w, h = p['scene']['size']
    others = []
    for rid, r in p['robots'].items():
        a, b = (f['robots'][rid] for f in (prev, now))
        x, y = b['pose'][:2]
        rad = r['radius']
        tx, ty, tz = b['tcp']
        if (
            min(x, y, w - x, h - y) < rad
            or min(tx, ty, tz, w - tx, h - ty, p['scene']['height'] - tz) < -1e-8
        ):
            return [rid, 'boundary']
        if r['kind'] == 'arm' and b['op'] != 'arc':
            inner = abs(r['links'][0] - r['links'][1])
            if (
                segment_distance(offset(a['pose'], a['tcp'])[:2], offset(b['pose'], b['tcp'])[:2])
                < inner - 1e-8
            ):
                return [rid, 'unreachable']
        for other, oa, ob, rr in others:
            if (
                segment_distance(
                    [a['pose'][j] - oa['pose'][j] for j in (0, 1)],
                    [x - ob['pose'][0], y - ob['pose'][1]],
                )
                <= rad + rr['radius']
            ):
                return [rid, other]
            if (
                segment_distance(
                    *[[x - y for x, y in zip(s['tcp'], o['tcp'])] for s, o in ((a, oa), (b, ob))]
                )
                <= 0.01
            ):
                return [rid, other, 'tcp-tcp']
            for base, pairs in ((r, ((a, oa), (b, ob))), (rr, ((oa, a), (ob, b)))):
                half_height = base['height'] / 2
                rel = [
                    [s['tcp'][0] - o['pose'][0], s['tcp'][1] - o['pose'][1], s['tcp'][2] - half_height]
                    for o, s in pairs
                ]
                if cylinder_hit(*rel, base['radius'] + 0.005, half_height + 0.005):
                    return [rid, other, 'tcp-base']
        others.append((rid, a, b, r))
        for key, obj in p['scene']['objects'].items():
            if not obj['solid']:
                continue
            z = obj['pose'][2]
            if z - obj['size'][2] / 2 < r['height'] and z + obj['size'][2] / 2 > 0:
                if swept([*a['pose'][:2], z], [x, y, z], obj, rad, prev['t'], now['t']):
                    return [rid, key, 'base']
            if swept(a['tcp'], b['tcp'], obj, 0, prev['t'], now['t']):
                return [rid, key, 'tcp']
            if r['kind'] == 'arm' and arm_contact(r, a, b, obj, prev['t'], now['t']):
                return [rid, key, 'link']
    return None


def depth(p, rid, frame):
    """One centre ray at half the base height. Report clipped range in metres."""
    r = p['robots'][rid]
    x, y, theta = frame['robots'][rid]['pose']
    z = r['height'] / 2
    limit = r['sensors']['range']
    dx, dy = rotate(1, 0, theta)
    for v, d, edge in zip([x, y], [dx, dy], p['scene']['size']):
        if abs(d) > 1e-10:
            limit = min(limit, ((edge if d > 0 else 0) - v) / d)
    for o in p['scene']['objects'].values():
        if not o['solid']:
            continue

        def hit(s, obj=o):
            return swept([x, y, z], [x + dx * s, y + dy * s, z], obj, 0, frame['t'], frame['t'] + 1e-12)

        if hit(limit):
            left = 0.0
            for _ in range(25):
                m = (left + limit) / 2
                if hit(m):
                    limit = m
                else:
                    left = m
    return limit
