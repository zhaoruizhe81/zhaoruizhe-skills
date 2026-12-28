"""RobotStudio 6.08 pallet/spray arms. Public coordinates are world mm and degrees."""

from math import (
    acos,
    atan2,
    ceil,
    cos,
    degrees,
    dist,
    floor,
    hypot,
    isfinite,
    pi,
    radians,
    sin,
)

from compile_plan import poses, size

# Shoulder height/radius, upper arm, forearm, elbow offset, wrist to flange (mm).
# Active MOC.cfg bounds, rounded to nominal degrees. See references/abb.md.
_MODELS = {
    'Robots/IRB6700_200_260__04': (
        (780, 320, 1125, 1142.5, 200, 200),
        ((-170, 170), (-65, 85), (-180, 70), (-300, 300), (-130, 130), (-360, 360)),
    ),
    'Robots/IRB2600_12_165_C_01': (
        (445, 150, 700, 795, 115, 85),
        ((-180, 180), (-95, 155), (-180, 75), (-400, 400), (-120, 120), (-400, 400)),
    ),
}


def tcp_frame(p, role):
    """Return flange-relative X, Z (mm) and Y tilt (deg) for the supported tools."""
    c = p['controllers'][role]
    tool = size(p, c['tool'])
    tcp = p['layout'][c['tool']]['tcp']
    if role == 'pick' and isinstance(tool, list) and tcp == tool[2]:
        return 0, tcp, 0
    if role == 'spray' and tool == 'Tools/ECCO_70AS__03' and tcp == 'library':
        return 59, 204 + p['layout'][c['tool']].get('spacer_mm', 0), 60
    return None


def expected_tcp(p, role):
    frame = tcp_frame(p, role)
    if frame is None:
        return None
    x, z, tilt = frame
    half = radians(tilt) / 2
    return dict(xyz_mm=[x, 0, z], quat=[cos(half), 0, sin(half), 0])


def same_tcp(given, wanted):
    # Opposite unit quaternions encode the same rotation.
    quat = given['quat']
    return (
        dist(given['xyz_mm'], wanted['xyz_mm']) <= 0.0001
        and min(dist(wanted['quat'], q) for q in (quat, [-v for v in quat])) <= 1e-6
    )


def arm(p, role):
    """Bind a normalized planning.read_plan result, or return None for unknown equipment."""
    c = p['controllers'].get(role)
    if not c:
        return None
    robot = size(p, c['robot'])
    if not isinstance(robot, str) or robot not in _MODELS:
        return None
    offset = tcp_frame(p, role)
    if offset is None:
        return None
    return _Arm(poses(p)[c['robot']], *_MODELS[robot], offset)


def _ry(a):
    c, s = cos(a), sin(a)
    return [[c, 0, s], [0, 1, 0], [-s, 0, c]]


def _rz(a):
    c, s = cos(a), sin(a)
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def _mul(a, b):
    x, y, z = b
    return [[u * x[k] + v * y[k] + w * z[k] for k in range(3)] for u, v, w in a]


def _translate(point, rotation, dx, dz):
    return [v + dx * row[0] + dz * row[2] for v, row in zip(point, rotation)]


def _check(values, count):
    if (
        not isinstance(values, (list, tuple))
        or len(values) != count
        or not all(type(v) in (int, float) and isfinite(v) for v in values)
    ):
        raise ValueError(f'需要 {count} 个有限数值')


def _turns(angle, lo, hi):
    """Equivalent angles inside a closed interval, allowing roundoff at its ends."""
    first = ceil((lo - angle - 1e-8) / 360)
    last = floor((hi - angle + 1e-8) / 360)
    for k in range(first, last + 1):
        yield min(hi, max(lo, angle + 360 * k))


def _nearest(angles, limits, seed):
    result = []
    for angle, bounds, ref in zip(angles, limits, seed):
        q = min(_turns(degrees(angle), *bounds), key=lambda x: abs(x - ref), default=None)
        if q is None:
            return None
        result.append(q)
    return result


def _wrists(m, limits, seed):
    # Rz(4) Ry(5) Rz(6). The sum stays well conditioned near 5 = 0.
    total = atan2(m[1][0] - m[0][1], m[0][0] + m[1][1])
    s = hypot(m[0][2], m[1][2])
    if s < 1e-12:
        if m[2][2] < 0:  # Both models exclude 5 = +/-180.
            return
        (lo4, hi4), _, (lo6, hi6) = limits
        for t in _turns(degrees(total), lo4 + lo6, hi4 + hi6):
            lo, hi = max(lo4, t - hi6), min(hi4, t - lo6)
            q4 = min(hi, max(lo, (t + seed[0] - seed[2]) / 2))
            yield [q4, 0, min(hi6, max(lo6, t - q4))]
        return
    d, e = atan2(m[1][2], m[0][2]), atan2(s, m[2][2])
    for roll, bend in ((d, e), (d + pi, -e)):
        wrist = _nearest((roll, bend, total - roll), limits, seed)
        if wrist:
            yield wrist


class _Arm:
    def __init__(self, base, geometry, limits, tool):
        self.base = base[:3]
        self.yaw = radians(base[3])
        self.height, self.radius, self.upper, self.forearm, self.offset, self.wrist = geometry
        self.limits = list(limits)
        self.home = [0, 0, 0, 0, 30, 0]
        self.tx, self.tz, tilt = tool
        self.tool = _ry(radians(tilt))
        # Ry(pi) times the inverse tool rotation, exact zeros for the suction tool.
        self.goal = _mul([[-1, 0, 0], [0, 1, 0], [0, 0, -1]], _ry(-radians(tilt)))

    def _flange(self, q):
        _check(q, 6)
        a, b, c, d, e, f = map(radians, q)
        heading = self.yaw + a
        arm_rotation = _mul(_rz(heading), _ry(b + c + pi / 2))
        wrist_rotation = _mul(_mul(_rz(d), _ry(e)), _rz(f))
        return heading, b, b + c, _mul(arm_rotation, wrist_rotation)

    def rotation(self, q):
        """World TCP rotation, three rows, acting on column vectors."""
        return _mul(self._flange(q)[-1], self.tool)

    def links(self, q):
        """World centreline from the base to the TCP, including the flange."""
        heading, b, bc, rotation = self._flange(q)
        x, y, z = self.base
        u, v = cos(heading), sin(heading)

        def point(radius, height):
            return [x + u * radius, y + v * radius, z + self.height + height]

        points = [self.base[:], point(0, 0), point(self.radius, 0)]
        r, h = self.radius + self.upper * sin(b), self.upper * cos(b)
        points.append(point(r, h))
        r, h = r + self.offset * sin(bc), h + self.offset * cos(bc)
        points.append(point(r, h))
        centre = point(r + self.forearm * cos(bc), h - self.forearm * sin(bc))
        flange = _translate(centre, rotation, 0, self.wrist)
        return points + [centre, flange, _translate(flange, rotation, self.tx, self.tz)]

    def forward(self, q):
        return self.links(q)[-1]

    def _headings(self, x, y, seed):
        if hypot(x, y) > 1e-9:
            a = atan2(y, x)
            return (a, a + pi)
        # On axis 1 any heading works geometrically. cos(q5) is affine in
        # cos(heading), so its extrema are at the stops or at 0 / pi.
        lo, hi = self.limits[0]
        return (self.yaw + radians(seed[0]), self.yaw + radians(lo), self.yaw + radians(hi), 0, pi)

    def inverse(self, xyz, seed=None):
        """Solve world TCP Ry(pi) and prefer the branch nearest seed (default home)."""
        seed = self.home if seed is None else seed
        _check(xyz, 3)
        _check(seed, 6)
        centre = _translate(xyz, self.goal, -self.tx, -self.tz - self.wrist)
        x, y, z = (v - b for v, b in zip(centre, self.base))
        z -= self.height
        length = hypot(self.forearm, self.offset)
        alpha = atan2(self.forearm, self.offset)
        solutions = []
        reachable = False
        for heading in self._headings(x, y, seed):
            r = x * cos(heading) + y * sin(heading) - self.radius
            cosine = (r * r + z * z - self.upper**2 - length**2) / (2 * self.upper * length)
            if abs(cosine) > 1 + 1e-12:
                continue
            reachable = True
            elbow = acos(max(-1, min(1, cosine)))
            for angle in (elbow, -elbow):
                b = atan2(r, z) - atan2(length * sin(angle), self.upper + length * cos(angle))
                c = angle - alpha
                axes = _nearest((heading - self.yaw, b, c), self.limits[:3], seed[:3])
                if not axes:
                    continue
                local = _mul(_ry(-b - c - pi / 2), _mul(_rz(-heading), self.goal))
                for wrist in _wrists(local, self.limits[3:], seed[3:]):
                    solutions.append(axes + wrist)
        if not solutions:
            reason = '所有解均超出关节限位' if reachable else '腕心超出连杆工作空间'
            raise ValueError(f'世界 TCP {xyz} 不可达，{reason}')
        return min(solutions, key=lambda q: dist(q, seed))
