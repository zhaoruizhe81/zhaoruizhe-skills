"""Read-only v2 checks for free and carried boxes and support after a measured release."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from itertools import combinations, pairwise

from .geometry import center, rotate
from .surface import _clip

_EPS = 1e-8  # metres, as for penetration in the v2 physical replay
_TIP = 0.005
_Z = (0, 0, 1)
_TABLES = {'fixture', 'box', 'cylinder'}


def _lerp(a, b, u):
    return a + u * (b - a)


def _axes(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return (c, s, 0), (-s, c, 0)


@dataclass
class _Body:
    half: tuple
    pose: Callable[[float], tuple] | None  # frame fraction -> (x, y, z, yaw)
    bend: float = 0.0  # bound on |d²point/du²| for every material point
    kind: str = 'box'
    spin: float = 0.0
    turns: tuple = ()

    def radius(self, yaw, axis):
        x, y, z = axis
        a, b, h = self.half
        if self.kind == 'sphere':
            return a
        if self.kind == 'cylinder':
            return a * math.hypot(x, y) + h * abs(z)
        u, v = rotate(x, y, -yaw)
        if self.kind == 'capsule':
            return a + b * abs(u)  # sphere radius plus half the projected centreline
        return a * abs(u) + b * abs(v) + h * abs(z)

    def origin(self, u):
        """Affine part of the centre trajectory, before the rotating offsets."""
        x, y = self.pose(u)[:2]
        for length, angle, delta in self.turns:
            dx, dy = rotate(length, 0, angle + delta * u)
            x -= dx
            y -= dy
        return x, y


def _arm_turns(r, a, b):
    angle, spin = a['pose'][2], 0.0
    for length, start, end in zip(r['links'], a['q'], b['q']):
        angle += start
        spin += math.remainder(end - start, math.tau)
        yield length, angle, spin


def _carried(r, a, b, start, end, yaw, half, kind='box'):
    """Interpolate measured centres plus the deviation of the rotating links from their chords."""
    turns = []
    spin = 0.0
    if r['kind'] == 'arm':
        turns = list(_arm_turns(r, a, b))
        spin = turns[-1][2]
    elif r['kind'] == 'mobile':
        spin = math.remainder(b['pose'][2] - a['pose'][2], math.tau)
        x, y = a['q'][:2]
        turns = [(math.hypot(x, y), a['pose'][2] + math.atan2(y, x), spin)]

    arcs = []
    bend = math.hypot(*half[:2]) * spin**2 if kind == 'box' else 0.0
    for length, angle, delta in turns:
        if delta:
            bend += length * delta**2
            left = rotate(length, 0, angle)
            arcs.append((length, angle, delta, left, rotate(length, 0, angle + delta)))

    def at(u):
        x, y, z = (_lerp(v, w, u) for v, w in zip(start, end))
        for length, angle, delta, left, right in arcs:
            dx, dy = rotate(length, 0, angle + delta * u)
            x += dx - _lerp(left[0], right[0], u)
            y += dy - _lerp(left[1], right[1], u)
        return x, y, z, yaw + spin * u

    return _Body(half, at, bend, kind, spin, tuple(turns))


def _relative(a, b, start, end):
    """Use the carried frame for a turning box, including persistent tangent motion."""

    def offset(u):
        x, y = a.origin(u)
        v, w = b.origin(u)
        return v - x, w - y

    # In this frame each link rotates at its relative rate. The remaining term
    # R(-spin*u) * (v + u*w) has |second derivative| <= spin²*|v+u*w| + 2|spin*w|.
    p, q = offset(start), offset(end)
    bend = max(math.hypot(*p), math.hypot(*q)) * a.spin**2
    bend += 2 * abs(a.spin) * math.dist(p, q) / (end - start)
    for length, _, delta in a.turns + b.turns:
        bend += length * (delta - a.spin)**2
    if b.kind == 'box':
        bend += math.hypot(*b.half[:2]) * (b.spin - a.spin)**2
    elif b.kind == 'capsule':
        bend += b.half[1] * (b.spin - a.spin)**2

    def at(u):
        x, y, z, angle = a.pose(u)
        v, w, h, theta = b.pose(u)
        return (*rotate(v - x, w - y, -angle), h - z, theta - angle)

    return _Body(a.half, lambda u: (0, 0, 0, 0)), _Body(b.half, at, bend, b.kind)


def _link_gap(x, y, angle, extent, half):
    """Closest vector from the XY rectangle to a disjoint horizontal segment."""
    w, d = half[:2]
    c, s = rotate(1, 0, angle)
    candidates = []
    for t in (-extent, extent):
        u, v = x + c * t, y + s * t
        candidates.append((u - min(w, max(-w, u)), v - min(d, max(-d, v))))
    for u, v in ((w, d), (w, -d), (-w, -d), (-w, d)):
        t = min(extent, max(-extent, c * (u - x) + s * (v - y)))
        candidates.append((x + c * t - u, y + s * t - v))
    return min(candidates, key=lambda v: math.hypot(*v))


def _directions(a, b, p, q):
    yield _Z
    yield from _axes(p[3])
    if b.kind == 'box':
        yield from _axes(q[3])
        return
    # The closest corner/edge normal distinguishes a round body from its bounding box.
    x, y = rotate(q[0] - p[0], q[1] - p[1], -p[3])
    z = 0.0 if b.kind == 'cylinder' else q[2] - p[2]
    dx, dy, dz = (v - min(h, max(-h, v)) for v, h in zip((x, y, z), a.half))
    if b.kind == 'capsule':
        dx, dy = _link_gap(x, y, q[3] - p[3], b.half[1], a.half)
    d = math.hypot(dx, dy, dz)
    if d:
        yield (*rotate(dx / d, dy / d, p[3]), dz / d)


def _gaps(a, b, p, q, axis):
    radius = a.radius(p[3], axis) + b.radius(q[3], axis)
    offset = sum((x - y) * n for x, y, n in zip(p, q, axis))
    return radius + offset, radius - offset


def _outside(a, room, p):
    x, y, z, yaw = p
    w, d, h = room.half
    rx = a.radius(yaw, (1, 0, 0))
    ry = a.radius(yaw, (0, 1, 0))
    return max(rx - x, rx + x - 2 * w, ry - y, ry + y - 2 * d), a.half[2] + abs(z - h) - h


def _depth(a, b, u):
    p = a.pose(u)
    if b.kind == 'room':
        return max(_outside(a, b, p))
    q = b.pose(u)
    return min(min(_gaps(a, b, p, q, n)) for n in _directions(a, b, p, q))


def _bounds(a, b, lo, hi):
    """Necessary inequalities for intrusion, in the same order at both endpoints."""
    p, q = a.pose(lo), a.pose(hi)
    # Each projected point is below its chord + K*du²/8. Taking the maximum
    # over material points preserves this bound even when the leading corner changes.
    pad = (a.bend + b.bend) * (hi - lo) ** 2 / 8
    if b.kind == 'room':
        x, z = _outside(a, b, p)
        y, w = _outside(a, b, q)
        yield max(x + pad, z), max(y + pad, w)
        return
    r, s = b.pose(lo), b.pose(hi)
    mid = (lo + hi) / 2
    for n in _directions(a, b, a.pose(mid), b.pose(mid)):
        error = 0.0 if n == _Z else pad
        for left, right in zip(_gaps(a, b, p, r, n), _gaps(a, b, q, s, n)):
            yield left + error, right + error


def _sweep(a, b, start, end):
    """Clip on fixed separating axes, subdividing only unresolved time windows."""
    if a.spin and b.kind != 'room' and start < end:
        a, b = _relative(a, b, start, end)
    stack = [(start, end)]
    witness = None
    for _ in range(32768):
        if not stack:
            return witness
        lo, hi = stack.pop()
        if witness and witness[0] - lo <= 1e-10:
            continue
        left, right = lo, hi
        for v, w in _bounds(a, b, lo, hi):
            if max(v, w) <= _EPS:
                break
            if v <= _EPS:
                left = max(left, _lerp(lo, hi, (_EPS - v) / (w - v)))
            if w <= _EPS:
                right = min(right, _lerp(lo, hi, (_EPS - v) / (w - v)))
            if left > right:
                break
        else:
            if _depth(a, b, left) > _EPS:
                return left, False
            mid = (left + right) / 2
            # An earlier disjoint intrusion may precede a confirmed hit. Search
            # the prefix with the same bounds instead of assuming monotonicity.
            if _depth(a, b, mid) > _EPS:
                witness = (mid, False)
            else:
                if _depth(a, b, right) > _EPS:
                    witness = (right, False)
                stack.append((mid, right))
            if not left < mid < right:
                return witness or (left, True)
            stack.append((left, mid))
    return witness or ((stack[-1][0], True) if stack else None)


def _inside(obj, xy, t):
    x, y = center(obj, t)
    dx, dy = rotate(xy[0] - x, xy[1] - y, -obj['pose'][3])
    w, d = obj['size'][:2]
    if obj['kind'] == 'cylinder':
        return math.hypot(dx, dy) <= w / 2 + _EPS
    return abs(dx) <= w / 2 + _EPS and abs(dy) <= d / 2 + _EPS


def _round_patch(obj, pos, half, yaw, start, end):
    """Angular extremes of a disk clipped to the footprint, in the item's axes."""
    a, b = center(obj, start), center(obj, end)
    # This inner disk stays under the part for the entire translation. At a
    # single instant (or for a fixed cylinder) it is exactly the top disk.
    radius = (obj['size'][0] - math.dist(a, b)) / 2
    x, y = rotate((a[0] + b[0]) / 2 - pos[0], (a[1] + b[1]) / 2 - pos[1], -yaw)
    w, d = half[:2]
    if math.hypot(max(0, abs(x) - w), max(0, abs(y) - d)) >= radius - _EPS:
        return
    # The centre is outside this disk (a direct centre support was checked first).
    distance2 = x * x + y * y
    along = 1 - radius**2 / distance2
    cross = radius * math.sqrt(max(0, along / distance2))
    for sign in (-1, 1):
        u, v = along * x - sign * cross * y, along * y + sign * cross * x
        if abs(u) <= w and abs(v) <= d:
            yield u, v
        for u, v, edge, limit, swap in ((x, y, sign * w, d, False), (y, x, sign * d, w, True)):
            span2 = radius**2 - (edge - u)**2
            if span2 >= 0:
                span = math.sqrt(span2)
                lo, hi = max(-limit, v - span), min(limit, v + span)
                if lo <= hi:
                    for point in (lo, hi):
                        yield (point, edge) if swap else (edge, point)


def _bearing(tables, pos, half, yaw, start, end):
    """Certify that the projected centre lies in the convex hull of contact patches."""
    if any(_inside(o, pos, start) and _inside(o, pos, end) for o in tables):
        return True
    if len(tables) < 2:
        return False
    w, d = half[:2]
    corners = [(w, d), (w, -d), (-w, -d), (-w, d)]
    directions = []
    for obj in tables:
        if obj['kind'] == 'cylinder':
            patch = _round_patch(obj, pos, half, yaw, start, end)
            directions.extend(math.atan2(y, x) for x, y in patch)
            continue
        # The intersection at both endpoints stays on this convex top throughout a translation.
        patch = corners
        for t in (start, end):
            x, y = center(obj, t)
            dx, dy = rotate(x - pos[0], y - pos[1], -yaw)
            for (u, v, _), size in zip(_axes(obj['pose'][3] - yaw), obj['size']):
                offset = dx * u + dy * v
                radius = size / 2
                if patch:
                    patch = _clip(patch, u, v, -offset - radius)
                if patch:
                    patch = _clip(patch, -u, -v, offset - radius)
        if len(patch) < 3:
            continue
        area2 = math.fsum(x * q - y * p for (x, y), (p, q) in pairwise(patch + patch[:1]))
        if abs(area2) > _EPS * max(max(axis) - min(axis) for axis in zip(*patch)):
            directions.extend(math.atan2(y, x) for x, y in patch)
    if not directions:
        return False
    # A separating line through the origin exists iff all contacts fit in an open semicircle.
    directions.sort()
    directions.append(directions[0] + math.tau)
    return all(b - a <= math.pi + 1e-12 for a, b in pairwise(directions))


def _support(tables, pos, half, yaw, start, end):
    bottom = pos[2] - half[2]
    if abs(bottom) <= _EPS:
        return None
    candidates = []
    for obj in tables.values():
        if abs(obj['pose'][2] + obj['size'][2] / 2 - bottom) <= _EPS:
            if not obj['motion'] and _inside(obj, pos, start):
                return None
            candidates.append(obj)
    cuts = sorted({t for o in candidates for t, _, _ in o['motion'] if start < t < end})
    for lo, hi in pairwise([start, *cuts, end]):
        stack = [(lo, hi)]
        remaining = 4096
        while stack:
            a, b = stack.pop()
            if _bearing(candidates, pos, half, yaw, a, b):
                continue
            mid = (a + b) / 2
            for t in (a, mid, b):
                if _bearing(candidates, pos, half, yaw, t, t):
                    continue
                below = [(0.0, 'ground')]
                for name, obj in tables.items():
                    top = obj['pose'][2] + obj['size'][2] / 2
                    if top < bottom and _inside(obj, pos, t):
                        below.append((top, name))
                height, obstacle = max(below)
                return dict(
                    code='unsupported_release',
                    detail='释放后物料底面中心缺少同高支撑',
                    t=t,
                    obstacle=obstacle,
                    bottom_z=bottom,
                    support_z=height,
                    gap=bottom - height,
                )
            remaining -= 1
            if remaining == 0 or not a < mid < b:
                return dict(
                    code='payload_uncertain',
                    detail='移动支承交接区间分辨率不足',
                    t=a,
                    obstacle='support',
                    interval=[a, b],
                )
            stack.extend(((mid, b), (a, mid)))
    return None


def _holders(frame):
    return {s['held']: rid for rid, s in frame['robots'].items() if s['held']}


def _pickups(frames):
    """Index each measured pickup by the beginning of the preceding free interval."""
    free_since, pickups = {}, {}
    for i, (prev, now) in enumerate(pairwise(frames), 1):
        for rid, state in now['robots'].items():
            old, new = prev['robots'][rid]['held'], state['held']
            if old != new:
                if old:
                    free_since[old] = i
                if new:
                    pickups.setdefault(free_since.get(new, 0), []).append((i, rid, new))
    return pickups


def _tip(robot, a, b):
    return _carried(robot, a, b, a['tcp'], b['tcp'], 0, (_TIP,) * 3, 'sphere')


def _tip_gap(tcp, pos, half, yaw):
    x, y, z = (v - w for v, w in zip(tcp, pos))
    local = (*rotate(x, y, -yaw), z)
    return math.hypot(*(max(0, abs(v) - h) for v, h in zip(local, half))) - _TIP


def _tip_exit(tip, pos, half, yaw):
    """Find the first separation on a curved departure, even if it ends back inside."""
    def gap(u):
        return _tip_gap(tip.pose(u), pos, half, yaw)

    stack = [(0.0, 1.0, gap(0), gap(1))]
    for _ in range(32768):
        if not stack:
            return None
        a, b, left, right = stack.pop()
        if left >= -_EPS / 2:
            return a
        # Distance to a convex box is convex along the chord and 1-Lipschitz.
        if max(left, right) + tip.bend * (b - a)**2 / 8 < 0:
            continue
        mid = (a + b) / 2
        if not a < mid < b:
            return b
        value = gap(mid)
        stack.extend(((mid, b, value, right), (a, mid, left, value)))
    # Never extend an exemption over an unresolved interval.
    return stack[-1][0] if stack else None


def _tip_contact(contact, frames, index, direction, rid, robot, key, half, yaw, parked=False):
    """Trim the TCP test to the part outside a continuous pickup or withdrawal."""
    pos = frames[index]['items'][key]
    while 0 <= index + direction < len(frames):
        other = index + direction
        a, b = (frames[j]['robots'][rid] for j in (index, other))
        if a['held'] or b['held'] or a['tool'] or b['tool'] or key in _holders(frames[other]):
            break
        if _tip_gap(a['tcp'], pos, half, yaw) >= -_EPS:
            break
        delta = [v - w for v, w in zip(a['tcp'], pos)]
        travel = [v - w for v, w in zip(b['tcp'], a['tcp'])]
        if parked and (math.hypot(*delta) > 0.001 or math.hypot(*travel) > _EPS):
            break
        if math.hypot(*delta) > 0.001 and sum(v * w for v, w in zip(delta, travel)) < -_EPS**2:
            break
        slot = (max(index, other), rid, key)
        # A straight chord can leave the convex contact region only once. A
        # turning tool can leave and penetrate again in the same controller tick.
        tip = _tip(robot, a, b)
        if tip.bend:
            exit_at = _tip_exit(tip, pos, half, yaw)
            if exit_at is not None:
                lo, hi = contact.get(slot, (0.0, 1.0))
                contact[slot] = (max(lo, exit_at), hi) if direction > 0 else (lo, min(hi, 1 - exit_at))
                break
        contact[slot] = (1.0, 0.0)
        index = other


def _links(r, prev, now):
    x, y = prev['pose'][:2]
    radius = min(0.045, 0.16 * r['radius'])
    chain = []
    for j, (length, angle, spin) in enumerate(_arm_turns(r, prev, now)):
        z = r['height'] + j * radius
        turns = (*chain, (length / 2, angle, spin))

        def at(u, turns=turns, angle=angle, spin=spin, z=z):
            px, py = x, y
            for length, theta, delta in turns:
                dx, dy = rotate(length, 0, theta + delta * u)
                px += dx
                py += dy
            return px, py, z, angle + spin * u

        chain.append((length, angle, spin))
        bend = sum(size * delta**2 for size, _, delta in chain)
        yield f'link{j+1}', _Body((radius, length / 2, radius), at, bend, 'capsule', spin, turns)


def _machine(r, prev, now):
    h = r['height'] / 2
    radius = r['radius']

    def base(u):
        x, y = (_lerp(a, b, u) for a, b in zip(prev['pose'][:2], now['pose'][:2]))
        return x, y, h, 0

    yield 'base', _Body((radius, radius, h), base, kind='cylinder')
    yield 'tcp', _tip(r, prev, now)
    if r['kind'] == 'arm':
        yield from _links(r, prev, now)


def _segments(obj, half, t0, t1, start):
    """Keep every motion knot, including reversals shorter than a controller tick."""
    kind = 'cylinder' if obj['kind'] == 'cylinder' else 'box'
    if not obj['motion'] or t0 == t1:
        pose = (*center(obj, t0), *obj['pose'][2:])
        yield _Body(half, lambda u: pose, kind=kind), start, 1.0
        return
    cuts = [t for t, _, _ in obj['motion'] if t0 < t < t1] if start == 0 else []
    for lo, hi in pairwise([t0 if start == 0 else t1, *cuts, t1]):
        left, right = (lo - t0) / (t1 - t0), (hi - t0) / (t1 - t0)
        p, q = center(obj, lo), center(obj, hi)

        def at(u, a=left, b=right, p=p, q=q):
            ratio = (u - a) / (b - a) if a < b else 1.0
            return (_lerp(p[0], q[0], ratio), _lerp(p[1], q[1], ratio), *obj['pose'][2:])

        yield _Body(half, at, kind=kind), left, right


def assess(p, tr):
    """Return the first independently witnessed payload issue, leaving the input untouched."""
    if not p['items'] or not tr['frames']:
        return []
    scene = p['scene']
    objects = scene['objects']
    solids = {k: o for k, o in objects.items() if o['solid']}
    moving = {k: o for k, o in solids.items() if o['motion']}
    tables = {k: o for k, o in solids.items() if o['kind'] in _TABLES}
    room = _Body(tuple(d / 2 for d in [*scene['size'], scene['height']]), None, kind='room')
    half = {k: tuple(d / 2 for d in o['size']) for k, o in objects.items()}
    yaw = {k: objects[k]['pose'][3] for k in p['items']}
    frames = tr['frames']
    pickups = _pickups(frames)
    contact = {}
    released = {}

    def allow_tip(index, direction, rid, key, parked=False):
        _tip_contact(
            contact, frames, index, direction, rid, p['robots'][rid], key, half[key], yaw[key], parked,
        )

    def assess_interval(i, prev, now):
        """Keep times, geometry and witnesses local to one pair of measured frames."""
        old, new = _holders(prev), _holders(now)
        t0, t1 = prev['t'], now['t']
        for end, rid, key in pickups.get(i - 1, ()):
            contact[end, rid, key] = (1.0, 0.0)
            allow_tip(end - 1, -1, rid, key)
        bodies = {}
        for key, pos in prev['items'].items():
            if key in old:
                rid = old[key]
                bodies[key] = _carried(
                    p['robots'][rid], prev['robots'][rid], now['robots'][rid],
                    pos, now['items'][key], yaw[key], half[key],
                )
            else:
                bodies[key] = _Body(half[key], lambda u, pose=(*pos, yaw[key]): pose)
        machines = {
            rid: tuple(_machine(r, prev['robots'][rid], now['robots'][rid]))
            for rid, r in p['robots'].items()
        }
        issues = []

        def collide(key, context, name, other, start=0.0, end=1.0, **extra):
            hit = _sweep(bodies[key], other, start, end)
            if hit is not None:
                u, uncertain = hit
                x, y, z, theta = bodies[key].pose(u)
                if uncertain:
                    extra['interval'] = [_lerp(t0, t1, start), _lerp(t0, t1, end)]
                issue = dict(
                    code='payload_uncertain' if uncertain else 'payload_collision',
                    detail='物料扫掠区间分辨率不足' if uncertain else f'物料 {key} 与 {name} 穿插',
                    t=_lerp(t0, t1, u),
                    item=key,
                    obstacle=name,
                    at=[x, y, z],
                    yaw=math.remainder(theta, math.tau),
                    **context,
                    **extra,
                )
                issues.append(issue)

        def check_objects(key, context, start, moving_only=False):
            if not moving_only:
                collide(key, context, 'boundary', room, start)
            for name, obj in (moving if moving_only else solids).items():
                for solid, a, b in _segments(obj, half[name], t0, t1, start):
                    collide(key, context, name, solid, a, b)

        def support(key, context, pos, start):
            issue = _support(tables, pos, half[key], yaw[key], start, t1)
            if issue:
                issues.append(dict(issue, item=key, at=list(pos), yaw=yaw[key], **context))

        def check_machines(key, context, start, holder=None):
            for rid, components in machines.items():
                step = now['robots'][rid]['step'] or 'initial'
                for component, other in components:
                    actor = context or dict(robot=rid, step=step)
                    lo, hi = start, 1.0
                    if rid == holder and component != 'base':
                        if component == 'tcp' or key in new:
                            continue
                        # Resume checking the releasing arm at the instant of
                        # release, including when this is the last recorded pose.
                        lo = 1.0
                        actor = dict(actor, released_at=t1)
                    if component == 'tcp' and holder is None:
                        lo, hi = contact.pop((i, rid, key), (lo, hi))
                        if lo >= hi:
                            continue
                    collide(key, actor, rid, other, lo, hi, component=component, obstacle_step=step)

        # An item is still a physical obstacle while it has no gripper, including
        # before the first pickup, after the final release, and between owners.
        free = sorted(bodies.keys() - old.keys())
        if i == 1:
            # A pair at rest can only change separation when one is gripped.
            for key, name in combinations(free, 2):
                collide(key, dict(robot=None, step='initial'), name, bodies[name], end=0.0)
        for key in free:
            context = released.get(key)
            check_machines(key, context, 0.0)
            check_objects(key, context or dict(robot=None, step='initial'), 0.0, moving_only=i > 1)
            if context and moving:
                support(key, context, prev['items'][key], t0)

        # A grip changes ownership only at its endpoint. Its sub-millimetre snap
        # must not move the free part backwards through the preceding interval.
        for holders, start in ((old, 0.0), ({k: new[k] for k in new.keys() - old.keys()}, 1.0)):
            if start:
                # All simultaneous snaps must be committed before comparing any pair.
                for key in holders:
                    released.pop(key, None)
                    pose = (*now['items'][key], yaw[key])
                    bodies[key] = _Body(half[key], lambda u, pose=pose: pose)
            for key in sorted(holders):
                rid = holders[key]
                context = dict(robot=rid, step=now['robots'][rid]['step'])
                check_objects(key, context, start)
                for name, other in bodies.items():
                    if name == key or (name in holders and name > key):
                        continue
                    owner = (new if start else old).get(name)
                    collide(key, context, name, other, start, other_robot=owner)
                check_machines(key, context, start, rid)
                yaw[key] = math.remainder(bodies[key].pose(1.0)[3], math.tau)
                if key not in new:
                    drop = dict(context, released_at=t1)
                    support(key, drop, now['items'][key], t1)
                    released[key] = drop
                    allow_tip(i, 1, rid, key)
        return issues

    # A failed coordination prefix can end with another gripper still parked
    # at its initial pick centre. Only the unchanged, inactive TCP is exempt.
    failure = tr.get('failure')
    if isinstance(failure, dict) and failure.get('code') in ('occupied', 'release_empty', 'grip_miss'):
        for key in p['items']:
            for rid in p['robots']:
                allow_tip(0, 1, rid, key, parked=True)

    # A controller stopped at initialization still supplies one measured pose.
    intervals = pairwise(frames) if len(frames) > 1 else zip(frames, frames)
    for i, (prev, now) in enumerate(intervals, 1):
        issues = assess_interval(i, prev, now)
        if issues:
            return [min(issues, key=lambda row: (row['t'], row['code'], row['item'], row['obstacle']))]
    return []
