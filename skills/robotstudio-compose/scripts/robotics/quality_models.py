"""Surface dose, weld enthalpy, Preston removal and pin seating on the v4 physics clock."""

import math

from planning import require

from .assembly import _fields, _vector, matrix
from .behaviors import name, real
from .limits import delta
from .surface import _beam_hit


def _positive(row, key, maximum=1e9):
    return real(row[key], key, 1e-15, maximum)


def _band(row, key, minimum=1e-15):
    lo, hi = _vector(row[key], 2, key)
    require(minimum <= lo <= hi <= 1e9, f'{key} 上下界无效')
    return lo, hi


def _count(n):
    require(type(n) is int and 1 <= n <= 1024, '每维 cells 需要 1 至 1024 个格子')
    return n


def _gaussian(edges, center, sigma):
    # Exact integral over each bin. Tails outside the region are not redistributed.
    scale = math.sqrt(2) * sigma
    cdf = [0.5 * math.erf((edge - center) / scale) for edge in edges]
    return [b - a for a, b in zip(cdf, cdf[1:])]


def _overlap(edges, center, width):
    left, right = center - width / 2, center + width / 2
    return [max(0, min(b, right) - max(a, left)) / width for a, b in zip(edges, edges[1:])]


class Process:
    params = segment_params = ''
    cells = 1

    def __init__(self, row, experiment):
        _fields(row, '工艺', 'id kind tool workpiece segments ' + self.params)
        self.row, self.id = row, name(row['id'])
        self.tool = name(row['tool'])
        tools = experiment.a.spec['tools']
        require(self.tool in tools, f'工艺工具不存在 {self.tool}')
        self.link = tools[self.tool]['link']
        self.part = row['workpiece']
        fixtures = {f'obstacle/{i}': obj for i, obj in enumerate(experiment.p['obstacles'])}
        require(isinstance(self.part, str) and self.part in fixtures and fixtures[self.part]['kind'] == 'box',
                '工件须为固定箱体 obstacle/序号')
        box = fixtures[self.part]
        frame = matrix(box['pose'])
        self.rotation = frame[:3, :3].T
        self.half = [x / 2 for x in box['size']]
        self.origin = frame[:3, 3] + self.rotation[2] * self.half[2]
        self.dt = experiment.plant.dt
        self.segments = []
        self.expected = self.samples = self.index = 0
        self.stats, self.metrics, self.failure = {}, {}, None
        self.prev = None
        rows = row['segments']
        require(isinstance(rows, list) and 1 <= len(rows) <= 1024, '需要 1 至 1024 个工艺段')
        for seg in rows:
            _fields(seg, '工艺段', 'start end ' + self.segment_params)
            start, end = [self._tick(seg[k]) for k in ('start', 'end')]
            require(start < end and (not self.segments or start >= self.segments[-1][1]),
                    '工艺段须递增、非空且无重叠')
            self.validate_segment(seg)
            self.segments.append((start, end, seg))
            self.expected += end - start
        self.setup(experiment)

    def _tick(self, t):
        tick = round(real(t, '时间', 0, 600) / self.dt)
        require(tick <= 60000 and abs(t - tick * self.dt) <= 1e-12, '工艺段边界须对齐物理步且在预算内')
        return tick

    def _local(self, state):
        world = matrix(state['tools'][self.tool])
        xyz = self.rotation @ (world[:3, 3] - self.origin)
        return xyz.tolist(), (self.rotation @ world[:3, :3]).tolist()

    def _fail(self, code, actual, limit, **where):
        if self.failure is None:
            self.failure = dict(code=code, process=self.id, actual=actual, limit=limit, **where)

    def _check(self, key, x, limit, t):
        metric = self.stats.setdefault(key, dict(minimum=x, maximum=x, min_at=t, max_at=t, failed=0))
        if x < metric['minimum']:
            metric.update(minimum=x, min_at=t)
        if x > metric['maximum']:
            metric.update(maximum=x, max_at=t)
        if not limit[0] <= x <= limit[1]:
            metric['failed'] += 1
            self._fail(key, x, limit, t=t)

    def _inspect(self, key, values, limit):
        failed = [i for i, x in enumerate(values) if not limit[0] <= x <= limit[1]]
        if failed:
            i = failed[0]
            self._fail(key, values[i], limit, cell=i)
        self.metrics[key] = dict(minimum=min(values), maximum=max(values), mean=math.fsum(values) / len(values),
                                 failed_cells=len(failed), coverage=1 - len(failed) / len(values))

    def observe(self, step, state):
        if self.index < len(self.segments) and step > self.segments[self.index][1]:
            self.index += 1
        seg = None
        if self.index < len(self.segments):
            start, _, row = self.segments[self.index]
            if step > start:
                seg = row
                self.samples += 1
        values = self.measure(step, state, seg)
        self.prev = state
        if values is not None:
            values['segment'] = self.index if seg else None
        return values

    def finish(self):
        if self.samples != self.expected:
            self._fail('incomplete_window', self.samples, self.expected)
        field = self.field()
        return (dict(id=self.id, kind=self.row['kind'], ok=self.failure is None, first_unmet=self.failure,
                     samples=self.samples, expected_samples=self.expected, ranges=self.stats, metrics=self.metrics),
                field)


class Grid:
    def _grid(self):
        x0, y0, x1, y1 = _vector(self.row['region_m'], 4, 'region_m')
        w, h = self.half[:2]
        require(-w <= x0 < x1 <= w and -h <= y0 < y1 <= h, '检验区域须在工件上表面内')
        cells = self.row['cells']
        require(isinstance(cells, list) and len(cells) == 2, 'cells 需要两个维度')
        nx, ny = map(_count, cells)
        self.cells = nx * ny
        require(self.cells <= 65536, '工艺网格超过 65536 格')
        dx, dy = (x1 - x0) / nx, (y1 - y0) / ny
        require(min(dx, dy) >= 1e-9, '检验网格太小')
        self.area = dx * dy
        self.x = [x0 + i * dx for i in range(nx + 1)]
        self.y = [y0 + i * dy for i in range(ny + 1)]
        self.volumes = [[0.0] * nx for _ in range(ny)]

    def _deposit(self, volume, xs, ys):
        for row, fy in zip(self.volumes, ys):
            if fy:
                for i, fx in enumerate(xs):
                    row[i] += volume * fx * fy

    def _map(self, key):
        values = [[v * 1e6 / self.area for v in row] for row in self.volumes]
        self._inspect(key, [x for row in values for x in row], self.row[key])
        self.metrics['region_mm3'] = math.fsum(math.fsum(row) for row in self.volumes) * 1e9
        return dict(x_edges_m=self.x, y_edges_m=self.y, **{key: values})


class Beam(Process):
    def setup(self, experiment):
        _band(self.row, 'gap_m')
        real(self.row['tilt_rad'], 'tilt_rad', 0, 1.4)
        self.assembly = experiment.a
        self.solids = []
        self.last_step, self.last_spot = -1, None
        self.metrics['missed_steps'] = 0

        def add(key, parent, shape):
            size = shape['size']
            cylinder = shape['kind'] == 'cylinder'
            half = [size[0], size[0], size[1] / 2] if cylinder else [v / 2 for v in size]
            self.solids.append((key, parent, matrix(shape['pose']), half, cylinder))

        for i, obj in enumerate(experiment.p['obstacles']):
            if f'obstacle/{i}' != self.part:
                add(f'obstacle/{i}', None, obj)
        for link in self.assembly.spec['links']:
            for i, obj in enumerate(link['shapes']):
                add(f"shape/{link['id']}/{i}", link['id'], obj)
        for key, load in experiment.physics.get('loads', {}).items():
            for i, obj in enumerate(load['shapes']):
                add(f'load/{key}/{i}', key, obj)

    def _blocked(self, state, distance):
        # Test the open centre ray at the measured configuration, including other tooling.
        q = [state['q'][k] for k in self.assembly.names]
        frames = self.assembly._forward(q, self.assembly._links)
        frames.update({k: matrix(v) for k, v in state['loads'].items()})
        tool = matrix(state['tools'][self.tool])
        epsilon = min(1e-8, distance / 4)
        direction = -tool[:3, 2]
        origin = tool[:3, 3] + epsilon * direction
        reach = (distance - 2 * epsilon,) * 2
        for key, parent, offset, half, cylinder in self.solids:
            frame = frames[parent] @ offset if parent else offset
            local = frame[:3, :3].T
            p = (local @ (origin - frame[:3, 3])).tolist()
            if _beam_hit(p, p, (local @ direction).tolist(), reach, half, cylinder) is not None:
                self._fail('occlusion', key, 'clear', t=state['t'])
                return True
        return False

    def _spot(self, state):
        (x, y, gap), rot = self._local(state)
        cosine = max(-1, min(1, rot[2][2]))
        tilt = math.acos(cosine)
        self._check('gap_m', gap, self.row['gap_m'], state['t'])
        self._check('tilt_rad', tilt, [0, self.row['tilt_rad']], state['t'])
        lo, hi = self.row['gap_m']
        if not lo <= gap <= hi or tilt > self.row['tilt_rad']:
            return None
        distance = gap / cosine
        if self._blocked(state, distance):
            return None
        return x - rot[0][2] * distance, y - rot[1][2] * distance, distance, cosine

    def measure(self, step, state, seg):
        if seg is None:
            return None
        supply = self.supply(seg)
        left = self.last_spot if self.last_step == step - 1 else self._spot(self.prev)
        right = self._spot(state)
        self.last_step, self.last_spot = step, right
        if not left or not right:
            self.metrics['missed_steps'] += 1
            return dict(spot_m=None)
        x, y, distance, cosine = [(a + b) / 2 for a, b in zip(left, right)]
        sigma = self.row.get('sigma_m') or distance * self.row['spread']
        shift = math.dist(left[:2], right[:2])
        if shift > sigma / 2:
            self._fail('spot_step_m', shift, sigma / 2, t=state['t'])
        values = self.integrate(step, supply, x, y, sigma, cosine)
        return dict(spot_m=[x, y], distance_m=distance, sigma_m=sigma, **values)


class Spray(Grid, Beam):
    params = 'region_m cells gap_m tilt_rad transfer solids spread dry_um'
    segment_params = 'flow_ml_s'

    def validate_segment(self, seg):
        real(seg['flow_ml_s'], 'flow_ml_s', 0, 1e6)

    def setup(self, experiment):
        super().setup(experiment)
        self._grid()
        for key in ('transfer', 'solids', 'spread'):
            _positive(self.row, key, 1)
        _band(self.row, 'dry_um')
        self.metrics.update(sprayed_ml=0.0, transferred_dry_mm3=0.0)

    def supply(self, seg):
        self.metrics['sprayed_ml'] += seg['flow_ml_s'] * self.dt
        return seg['flow_ml_s']

    def integrate(self, step, flow, x, y, sigma, cosine):
        dry = flow * self.dt * 1e-6 * self.row['transfer'] * self.row['solids'] * cosine
        self.metrics['transferred_dry_mm3'] += dry * 1e9
        self._deposit(dry, _gaussian(self.x, x, sigma), _gaussian(self.y, y, sigma))
        return dict(flow_ml_s=flow, dry_mm3=dry * 1e9)

    def field(self):
        return self._map('dry_um')


class Weld(Beam):
    params = ('seam_m cells gap_m tilt_rad efficiency sigma_m width_m section_mm2 density_kg_m3 '
              'specific_heat_J_kgK initial_K melt_K latent_J_kg tau_s heat_J_mm fusion_min')
    segment_params = 'voltage_V current_A'

    def validate_segment(self, seg):
        real(seg['voltage_V'], 'voltage_V', 0, 1e5)
        real(seg['current_A'], 'current_A', 0, 1e6)

    def setup(self, experiment):
        super().setup(experiment)
        r = self.row
        for key in ('sigma_m', 'width_m', 'section_mm2', 'density_kg_m3', 'specific_heat_J_kgK',
                    'initial_K', 'melt_K', 'latent_J_kg', 'tau_s'):
            _positive(r, key)
        require(r['melt_K'] > r['initial_K'], '熔点须高于初温')
        _positive(r, 'efficiency', 1)
        _positive(r, 'fusion_min', 1)
        _band(r, 'heat_J_mm')
        self.cells = n = _count(r['cells'])
        self.x, self.y, x1, y1 = _vector(r['seam_m'], 4, 'seam_m')
        length = math.hypot(x1 - self.x, y1 - self.y)
        require(length >= n * 1e-9, '焊缝过短')
        self.u, self.v = (x1 - self.x) / length, (y1 - self.y) / length
        half = r['width_m'] / 2
        require(max(abs(self.x), abs(x1)) + abs(self.v) * half <= self.half[0] and
                max(abs(self.y), abs(y1)) + abs(self.u) * half <= self.half[1], '焊缝带超出工件')
        self.dx = length / n
        self.edges = [i * self.dx for i in range(n + 1)]
        self.energy, self.stored, self.peak, self.when = [[0.0] * n for _ in range(4)]
        self.last_heat = 0
        self.metrics.update(arc_J=0.0, input_J=0.0)

    def supply(self, seg):
        arc = seg['voltage_V'] * seg['current_A']
        self.metrics['arc_J'] += arc * self.dt
        return arc

    def integrate(self, step, arc, x, y, sigma, cosine):
        r = self.row
        along = (x - self.x) * self.u + (y - self.y) * self.v
        cross = (y - self.y) * self.u - (x - self.x) * self.v
        half = r['width_m'] / 2
        captured = _gaussian([-half, half], cross, sigma)[0]
        power = arc * r['efficiency'] * cosine
        self.metrics['input_J'] += power * self.dt
        # Off periods cool the same section. Constant power during the last step only.
        tau = r['tau_s']
        decay = math.exp(-(step - self.last_heat) * self.dt / tau)
        gain = -tau * math.expm1(-self.dt / tau)
        self.last_heat = step
        for i, weight in enumerate(_gaussian(self.edges, along, sigma)):
            local = power * weight * captured
            self.energy[i] += local * self.dt
            self.stored[i] = self.stored[i] * decay + local * gain
            if self.stored[i] > self.peak[i]:
                self.peak[i] = self.stored[i]
                self.when[i] = step * self.dt
        return dict(along_m=along, cross_m=cross, input_W=power)

    def field(self):
        r = self.row
        mass = self.dx * r['section_mm2'] * 1e-6 * r['density_kg_m3']
        sensible = r['specific_heat_J_kgK'] * (r['melt_K'] - r['initial_K'])
        heat = [e / (self.dx * 1000) for e in self.energy]
        fusion = [max(0.0, min(1.0, (e / mass - sensible) / r['latent_J_kg'])) for e in self.peak]
        self._inspect('heat_J_mm', heat, r['heat_J_mm'])
        self._inspect('fusion', fusion, [r['fusion_min'], 1])
        self.metrics.update(seam_J=math.fsum(self.energy), mass_per_cell_kg=mass,
                            unfused_mm=self.metrics['fusion']['failed_cells'] * self.dx * 1000)
        return dict(s_edges_m=self.edges, heat_J_mm=heat, peak_J=self.peak, peak_at_s=self.when,
                    fusion=fusion)


class Contact(Process):
    def _face(self, experiment, kind):
        require(any(set(pair) == {self.link, self.part} for pair in experiment.physics.get('allow', [])),
                '工具连杆与工件须为许可接触对')
        shapes = next(r['shapes'] for r in experiment.a.spec['links'] if r['id'] == self.link)
        require(len(shapes) == 1 and shapes[0]['kind'] == kind, f'工具连杆需要单个 {kind} 实体')
        shape = shapes[0]
        tcp = matrix(experiment.a.spec['tools'][self.tool]['pose'])
        face = matrix(shape['pose'])
        face[:3, 3] -= face[:3, 2] * (shape['size'][-1] / 2)
        require(abs(face - tcp).max() <= 1e-9, 'TCP 须与实体底面中心及坐标轴一致')
        self.metrics.update(zero_force_steps=0, detached_steps=0, impulse_Ns=0.0)
        return shape['size']

    def _reaction(self, state, seg):
        # force acts on b. Remove shear and count only compression against the top face.
        force = 0.0
        count = 0
        for point in state['contacts']:
            if {point['a'], point['b']} != {self.part, self.link}:
                continue
            sign = 1 if point['b'] == self.link else -1
            normal = [f - g for f, g in zip(point['force'], point['friction'])]
            projected = sign * math.fsum(f * a for f, a in zip(normal, self.rotation[2]))
            force += max(0.0, projected)
            count += 1
        if seg:
            self._check('force_N', force, seg['force_N'], state['t'])
            self.metrics['zero_force_steps'] += int(force == 0)
            self.metrics['detached_steps'] += int(count == 0)
            self.metrics['impulse_Ns'] += force * self.dt
        return force


class Grind(Grid, Contact):
    params = 'region_m cells preston_Pa_inv removal_um'
    segment_params = 'belt_m_s force_N'

    def validate_segment(self, seg):
        real(seg['belt_m_s'], 'belt_m_s', -500, 500)
        _band(seg, 'force_N')

    def setup(self, experiment):
        self._grid()
        self.width, self.height, _ = self._face(experiment, 'box')
        _positive(self.row, 'preston_Pa_inv', 1)
        _band(self.row, 'removal_um')
        self.metrics.update(removed_mm3=0.0, sliding_m=0.0)

    def _center(self, state):
        (x, y, _), rot = self._local(state)
        if min(rot[i][i] for i in range(3)) < 1 - 1e-9:
            self._fail('pad_alignment', rot, 'parallel', t=state['t'])
        if abs(x) + self.width / 2 > self.half[0] or abs(y) + self.height / 2 > self.half[1]:
            self._fail('pad_overhang', [x, y], self.half[:2], t=state['t'])
        return x, y

    def measure(self, step, state, seg):
        if not seg:
            return None
        force = self._reaction(state, seg)
        x0, y0 = self._center(self.prev)
        x1, y1 = self._center(state)
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        slide = math.hypot(x1 - x0 + self.dt * seg['belt_m_s'], y1 - y0)
        swept = math.hypot(x1 - x0, y1 - y0)
        if swept > min(self.width, self.height) / 2:
            self._fail('pad_step_m', swept, min(self.width, self.height) / 2, t=state['t'])
        volume = self.row['preston_Pa_inv'] * force * slide
        self._deposit(volume, _overlap(self.x, x, self.width), _overlap(self.y, y, self.height))
        self.metrics['removed_mm3'] += volume * 1e9
        self.metrics['sliding_m'] += slide
        return dict(center_m=[x, y], force_N=force, pressure_Pa=force / (self.width * self.height),
                    relative_m_s=slide / self.dt, removed_mm3=volume * 1e9)

    def field(self):
        return self._map('removal_um')


class Assembly(Contact):
    params = 'mouth_m pin_m bore_m clearance_m depth_m peak_N'
    segment_params = 'force_N'

    def validate_segment(self, seg):
        _band(seg, 'force_N')

    def setup(self, experiment):
        radius, length = self._face(experiment, 'cylinder')
        r = self.row
        self.x, self.y, self.z = _vector(r['mouth_m'], 3, 'mouth_m')
        lo, hi = _band(r, 'pin_m')
        inner, outer = _band(r, 'bore_m')
        require(lo <= 2 * radius <= hi, '销径公差须包含实体直径')
        require(0 < self.z < length and abs(self.x) + outer / 2 <= self.half[0] and
                abs(self.y) + outer / 2 <= self.half[1], '孔口超出底座或孔深超出销长')
        _positive(r, 'peak_N')
        _band(r, 'depth_m')
        limits = _band(r, 'clearance_m', 0)
        self.clearance = [float(delta(inner, hi)), float(delta(outer, lo))]
        self.metrics.update(clearance_m=self.clearance, hold_depth_m=None)
        if self.clearance[0] < limits[0] or self.clearance[1] > limits[1]:
            self._fail('clearance_m', self.clearance, list(limits))
        self.pin_radius, self.bore_radius = hi / 2, inner / 2

    def measure(self, step, state, seg):
        t = state['t']
        force = self._reaction(state, seg)
        self._check('peak_N', force, [0, self.row['peak_N']], t)
        (x, y, z), rot = self._local(state)
        dx, dy, depth = x - self.x, y - self.y, self.z - z
        if not step and depth > 1e-12:
            self._fail('already_inserted', depth, 0, t=t)
        margin = None
        if depth >= 0:
            cosine = rot[2][2]
            if cosine <= 0:
                self._fail('pin_direction', cosine, 'positive', t=t)
            else:
                # Bound the tilted pin's section by its semi-major radius at both ends.
                entry = math.hypot(dx + depth * rot[0][2] / cosine, dy + depth * rot[1][2] / cosine)
                margin = self.bore_radius - self.pin_radius / cosine - max(entry, math.hypot(dx, dy))
                self._check('radial_margin_m', margin, [0, self.bore_radius], t)
        if seg:
            self._check('depth_m', depth, self.row['depth_m'], t)
            self.metrics['hold_depth_m'] = depth
        return dict(depth_m=depth, force_N=force, radial_margin_m=margin)

    def field(self):
        return dict(clearance_m=self.clearance, **self.stats)


def processes(specs, experiment):
    types = dict(spray=Spray, weld=Weld, grind=Grind, assembly=Assembly)
    models = {}
    budget = 0
    for row in specs:
        kind = row.get('kind')
        require(isinstance(kind, str) and kind in types, f'未知工艺 {kind}')
        model = types[kind](row, experiment)
        require(model.id not in models, '工艺 ID 重复')
        models[model.id] = model
        budget += model.expected * model.cells
        require(budget <= 50_000_000, '工艺段累计超过 5000 万格步')
    return list(models.values())
