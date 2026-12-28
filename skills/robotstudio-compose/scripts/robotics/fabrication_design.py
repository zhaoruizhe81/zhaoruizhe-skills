"""固定轴传动的准静态初选。材料和车间表是本模型的保守情景假设。"""

import math

from planning import require

from .behaviors import real
from .fabrication_assembly import Layout
from .fabrication_geometry import (ALPHA, FLANK, PI, TAU, Wheel, belt_path, circle, drawing,
                                   involute, profile_overlap, thread_radius)
from .topology_model import fields


MATERIALS = {
    'C45_normalized': dict(yield_mpa=310, bending_mpa=145, hertz_mpa=620, modulus_mpa=206000, nu=.3),
    '42CrMo4_QT': dict(yield_mpa=650, bending_mpa=260, hertz_mpa=920, modulus_mpa=210000, nu=.3),
}
SHOPS = {
    'turn_hob': dict(min_band_um=12, center_mm=.025, tooth_mm=.035, max_blank_mm=240, min_land_mm=.5),
    'finish_grind': dict(min_band_um=5, center_mm=.01, tooth_mm=.012, max_blank_mm=320, min_land_mm=.25),
}
BELT = dict(modulus_mpa=380, allowable_mpa=16, friction=.32, density_kg_m3=1150, length_tol_mm=.6)
NUT = dict(material='bronze', pressure_mpa=12, pv_mpa_m_s=1.8, friction=.12)
# 轴径上界、平键宽高、轴槽深度（mm）。
KEYS = [(10, 3, 3, 1.8), (12, 4, 4, 2.5), (17, 5, 5, 3), (22, 6, 6, 3.5),
        (30, 8, 7, 4), (38, 10, 8, 5), (44, 12, 8, 5), (50, 14, 9, 5.5)]
MODULES = (.5, .8, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8)


def _pair(data, label, lo=-10000., hi=10000., ordered=True):
    require(isinstance(data, list) and len(data) == 2, f'{label} 需要两个数')
    a, b = [real(x, label, lo, hi) for x in data]
    require(not ordered or a < b, f'{label} 需要递增的上下限')
    return a, b


def _stages(spec, model, rows):
    """按输出轴绑定全部原始边，等速比不代表相同齿数、轮径或导程。"""
    raw = {r['output']: r for r in spec['transmissions']}
    require(isinstance(rows, dict) and rows and rows.keys() == raw.keys(), 'stages 须逐轴覆盖全部传动')
    for dst, design in rows.items():
        edge = raw[dst]
        kind = edge['kind']
        common = 'input kind '
        if kind == 'gear':
            fields(design, common + 'teeth module_mm width_mm z_mm backlash_mm', 'clocking_deg', dst)
            require(not edge.get('internal'), '仅支持外啮合标准直齿轮')
            require(design['teeth'] == edge['teeth'] and
                    all(type(n) is int and 8 <= n <= 160 for n in design['teeth']),
                    f'{dst} 齿数须逐个匹配原图且在 8~160 内')
            m = real(design['module_mm'], 'module_mm', .5, 8)
            real(design['backlash_mm'], 'backlash_mm', 0, .4 * m)
            real(design.get('clocking_deg', 0), 'clocking_deg', -180, 180)
        elif kind == 'belt':
            fields(design, common + 'radii_mm crossed face_mm width_mm thickness_mm free_mm z_mm', label=dst)
            radii = _pair(design['radii_mm'], 'radii_mm', 5, 500, False)
            require(design['crossed'] is edge.get('crossed', False) and
                    all(abs(a - 1000 * b) < 1e-8 for a, b in zip(radii, edge['radii'])),
                    f'{dst} 带轮节圆或交叉方向与原图不符')
            real(design['face_mm'], 'face_mm', 2, 160)
            real(design['thickness_mm'], 'thickness_mm', .2, 5)
            real(design['free_mm'], 'free_mm', 20, 10000)
        else:
            fields(design, common + 'lead_mm left_hand major_mm starts threads_mm nut_mm self_lock', label=dst)
            lead = real(design['lead_mm'], 'lead_mm', .5, 80)
            require(design['left_hand'] is edge.get('left_hand', False) and
                    abs(lead - edge['lead'] * 1000) < 1e-8, f'{dst} 导程或旋向与原图不符')
            require(type(design['starts']) is int and 1 <= design['starts'] <= 6 and
                    type(design['self_lock']) is bool, '头数须为 1~6 的整数，自锁要求为布尔值')
            _pair(design['threads_mm'], 'threads_mm')
            real(design['major_mm'], 'major_mm', 6, 100)
            real(design['nut_mm'], 'nut_mm', 2, 250)
            require(lead / design['starts'] < .65 * design['major_mm'], '螺距过大，超出梯形螺纹模型')
        if kind != 'screw':
            real(design['z_mm'], 'z_mm', -10000, 10000)
            real(design['width_mm'], 'width_mm', 2, 160)
        require(design['input'] == edge['input'] and design['kind'] == kind, f'{dst} 传动类型或输入轴不符')
    involved = set(raw) | {s['input'] for s in raw.values()}
    require(involved == model.axes.keys(), '工程中的每个活动轴均须进入传动校核')
    return raw


class Design:
    def __init__(self, data, spec, model, trace):
        self.rows = data['stages']
        self.raw = _stages(spec, model, self.rows)
        self.shafts = data['shafts']
        axes = {k for k, e in model.axes.items() if e.kind == 'revolute'}
        require(isinstance(self.shafts, dict) and self.shafts.keys() == axes, 'shafts 须覆盖全部转轴')
        for key, s in self.shafts.items():
            fields(s, 'diameter_mm supports_mm shaft_um bore_um', label=key)
            real(s['diameter_mm'], key, 8, 50)
            _pair(s['supports_mm'], 'supports_mm')
            for field in ('shaft_um', 'bore_um'):
                _pair(s[field], field, -200, 200)
        self.loads = data['loads']
        leaves = self.rows.keys() - {s['input'] for s in self.rows.values()}
        require(isinstance(self.loads, dict) and self.loads.keys() == leaves, 'loads 须覆盖所有末端输出')
        self.factor = real(data['service_factor'], 'service_factor', 1., 5.)
        self.sf = real(data['min_safety'], 'min_safety', 1.1, 10.)
        self.hours = real(data['hours'], 'hours', 1, 100000)
        self.demand = {key: 0. for key in model.axes}
        for key, load in self.loads.items():
            unit = 'force_n' if self.rows[key]['kind'] == 'screw' else 'torque_nm'
            fields(load, unit, label=key)
            value = real(load[unit], unit, .001, 1e6)
            self.demand[key] = value * self.factor * (1 if unit == 'force_n' else 1000)
        for field, catalog in (('material', MATERIALS), ('process', SHOPS)):
            require(isinstance(data[field], str) and data[field] in catalog, f'{field} 需从 {list(catalog)} 选取')
        self.steel, self.shop = MATERIALS[data['material']], SHOPS[data['process']]
        self.layout = Layout(model, trace, self.shafts)
        self.frames, self.dt = trace['frames'], trace['dt']
        self.results, self.issues, self.safeties = {}, [], []
        self.fits, self.threaded = {}, {}
        self.forces = {k: [] for k in self.shafts}
        self.motion = {}
        for key, edge in model.axes.items():
            q = [self.layout.value(row, key) for row in self.frames]
            changes = [abs(b - a) for a, b in zip(q, q[1:])]
            self.motion[key] = dict(range=[min(q), max(q)], travel=sum(changes), peak=max(changes) / self.dt,
                                    units='m' if edge.kind == 'prismatic' else 'rad')
            self.check(max(q) - min(q) > 1e-10, 'motion.stationary', key, [min(q), max(q)], '> 1e-10')

    def check(self, ok, code, key, value, limit):
        if not ok:
            self.issues.append(dict(code=code, component=key, actual=value, limit=limit))

    def stress(self, code, key, value, allowed):
        factor = allowed / value if value > 0 else None
        record = dict(component=key, code=code, actual=value, allowable=allowed, factor=factor)
        self.safeties.append(record)
        if factor is not None:
            self.check(factor >= self.sf, code, key, factor, self.sf)

    def _fit(self, key, s):
        sl, sh = s['shaft_um']
        bl, bh = s['bore_um']
        fit = [bl - sh, bh - sl]
        self.check(fit[0] >= 4 and fit[1] <= 55, 'fit.clearance', key, fit, [4, 55])
        self.check(min(sh - sl, bh - bl) >= self.shop['min_band_um'], 'shop.precision', key,
                   min(sh - sl, bh - bl), self.shop['min_band_um'])
        _, w, h, depth = next(row for row in KEYS if row[0] >= s['diameter_mm'])
        return dict(clearance_um=fit, eccentricity_mm=max(0., fit[1]) / 2000,
                    key_mm=[w, h, depth], shaft_min_mm=s['diameter_mm'] + sl / 1000)

    def _key(self, dst, axis, torque, z, face, radius, load):
        info, s = self.fits[axis], self.shafts[axis]
        w, h, depth = info['key_mm']
        d = info['shaft_min_mm']
        wall = radius - (s['diameter_mm'] + s['bore_um'][1] / 1000) / 2 - (h - depth)
        length = face - w
        key = f'{dst}/{axis}'
        self.check(wall >= 2.5, 'shop.rim', key, wall, 2.5)
        self.check(length >= w, 'shop.key_length', key, length, w)
        self.check(2 * radius <= self.shop['max_blank_mm'], 'shop.blank', key, 2 * radius,
                   self.shop['max_blank_mm'])
        if length > 0:
            force = 2 * torque / d
            self.stress('key.shear_mpa', key, force / (w * length), self.steel['yield_mpa'] / math.sqrt(3))
            self.stress('key.bearing_mpa', key, force / ((h - depth) * length), self.steel['yield_mpa'])
        self.forces[axis].append(dict(stage=dst, z_mm=z, face_mm=face, radial_n=load, axial_n=0))
        return dict(axis=axis, rim_mm=wall, effective_key_mm=length)

    def _motion(self, dst, gain):
        src = self.rows[dst]['input']
        off = self.raw[dst].get('offset', 0)
        error = max(abs(self.layout.value(f, dst) - off - gain * self.layout.value(f, src))
                    for f in self.frames)
        self.check(error < 1e-10, 'motion.ratio', dst, error, 1e-10)
        return dict(input=src, kind=self.rows[dst]['kind'], gain=gain, offset=off, error=error,
                    output_load=self.demand[dst], drawing=[], notes=[])

    def _spacing(self, axes):
        a, b = (self.layout.centers[k] for k in axes)
        delta = self.shop['center_mm'] + sum(self.fits[k]['eccentricity_mm'] for k in axes)
        return a, b, abs(a - b), delta

    def _wheels(self, dst, report, radii, pitches, contours, widths, z):
        keys = []
        for i, axis in enumerate((report['input'], dst)):
            key = dst + ('.driver' if i == 0 else '.driven')
            keys.append(key)
            path = contours[i]
            self.layout.wheel(key, axis, pitches[i], radii[i], z, widths[i], path)
            c = self.layout.centers[axis]
            for outline, color in ((path, ['#92d4d6', '#ffce84'][i]),
                                   (circle(self.shafts[axis]['diameter_mm'] / 2), 'white')):
                report['drawing'].append(([c + v for v in outline + outline[:1]], color, '#165268'))
        return keys

    def gear(self, dst, d):
        n, m = d['teeth'], d['module_mm']
        width, z, backlash = d['width_mm'], d['z_mm'], d['backlash_mm']
        axes = [d['input'], dst]
        a, b, distance, delta = self._spacing(axes)
        pair = [Wheel(k, m, backlash) for k in n]
        nominal = sum(w.pitch for w in pair)
        base = sum(w.base for w in pair)
        pitch = PI * m * math.cos(ALPHA)
        gain = -n[0] / n[1]
        report = self._motion(dst, gain)
        self.check(m in MODULES, 'shop.module', dst, m, list(MODULES))
        self.check(4 <= width / m <= 14, 'shop.face', dst, width / m, [4, 14])
        minimum = math.ceil(2 / math.sin(ALPHA) ** 2)
        self.check(min(n) >= minimum, 'gear.undercut', dst, n, minimum)
        self.check(abs(nominal - distance) <= self.shop['center_mm'], 'gear.center', dst,
                   distance, [nominal - self.shop['center_mm'], nominal + self.shop['center_mm']])
        self.check(distance - delta > base, 'gear.base', dst, distance - delta, base)
        for w, axis in zip(pair, axes):
            self.check(w.top_land >= self.shop['min_land_mm'], 'shop.tip_land', axis, w.top_land,
                       self.shop['min_land_mm'])
            self.check(2 * w.tip <= self.shop['max_blank_mm'], 'shop.blank', axis, 2 * w.tip,
                       self.shop['max_blank_mm'])
        limits = []
        for sign in (-1, 1):
            c = distance + sign * delta
            if c <= base:
                continue
            alpha = math.acos(base / c)
            line = c * math.sin(alpha)
            ratio = (sum(w.roll for w in pair) - line) / pitch
            gap = (backlash + sign * 2 * self.shop['tooth_mm']) * c / nominal
            gap += 2 * c * (involute(alpha) - involute(ALPHA))
            tooth_clear = min(c - u.tip - v.root for u, v in (pair, pair[::-1]))
            overlap = min(line - u.roll - v.start for u, v in (pair, pair[::-1]))
            limits.append(dict(center_mm=c, working_pressure_deg=math.degrees(alpha),
                               contact_ratio=ratio, backlash_mm=gap, tip_clearance_mm=tooth_clear,
                               roll_margin_mm=overlap))
        clock = math.radians(d.get('clocking_deg', 0))
        if limits:
            lo, hi = limits[0], limits[-1]
            self.check(hi['contact_ratio'] >= 1.2, 'gear.contact_ratio', dst, hi['contact_ratio'], 1.2)
            self.check(lo['tip_clearance_mm'] >= .1 * m, 'gear.tip_clearance', dst,
                       lo['tip_clearance_mm'], .1 * m)
            self.check(lo['roll_margin_mm'] >= 0, 'gear.interference', dst, lo['roll_margin_mm'], 0)
            shift = abs(math.remainder(clock, TAU / n[1])) * pair[1].pitch * lo['center_mm'] / nominal
            self.check(lo['backlash_mm'] / 2 > shift and hi['backlash_mm'] <= .25 * m,
                       'gear.backlash', dst, [lo['backlash_mm'], hi['backlash_mm']], [2 * shift, .25 * m])
        depth, phase = profile_overlap(pair, distance, clock)
        self.check(depth < 1e-6, 'gear.profile', dst, depth, 1e-6)
        angle = math.atan2((b - a).imag, (b - a).real)
        first = self.frames[0]
        phases = [angle + self.layout.value(first, axes[0]),
                  angle + PI + PI / n[1] + self.layout.value(first, dst) - report['offset'] + clock]
        outlines = [w.outline(p) for w, p in zip(pair, phases)]
        ids = self._wheels(dst, report, [w.tip for w in pair], [w.pitch for w in pair], outlines,
                           [width] * 2, z)
        self.layout.mate(*ids, 'involute_mesh')
        torque = self.demand[dst] * abs(gain) / .97
        force = torque / pair[0].pitch
        normal = force / math.cos(ALPHA)
        keys = []
        for w, axis, t in zip(pair, axes, (torque, self.demand[dst])):
            keys.append(self._key(dst, axis, t, z, width, w.root, normal))
            lewis = .484 - 2.87 / w.teeth
            self.stress('gear.bending_mpa', axis, force / (width * m * lewis), self.steel['bending_mpa'])
        eq_r = math.sin(ALPHA) / sum(1 / w.pitch for w in pair)
        eq_e = self.steel['modulus_mpa'] / (2 * (1 - self.steel['nu'] ** 2))
        hertz = math.sqrt(normal * eq_e / (PI * width * eq_r))
        self.stress('gear.hertz_mpa', dst, hertz, self.steel['hertz_mpa'])
        report.update(input_nmm=torque, keys=keys, tangential_n=force, normal_n=normal,
                      center_mm=distance, nominal_mm=nominal, base_pitch_mm=pitch, limits=limits,
                      minimum_teeth=minimum, phase_rad=phases, wheels=[w.dimensions() for w in pair],
                      profile_probe=dict(rolls=48, depth_mm=depth, worst=phase),
                      notes=[f'外啮合  {n[0]} / {n[1]} 齿', f'模数 {m:g}    压力角 20°',
                             f'中心距 {distance:.3f}    齿宽 {width:g}', f'节圆切向力 {force:.2f} N',
                             f'节点评估接触压强 {hertz:.1f} MPa'])
        return report

    def belt(self, dst, d):
        axes = [d['input'], dst]
        r, crossed = d['radii_mm'], d['crossed']
        width, face, z, t = (d[k] for k in ('width_mm', 'face_mm', 'z_mm', 'thickness_mm'))
        gain = (-1 if crossed else 1) * r[0] / r[1]
        report = self._motion(dst, gain)
        torque = self.demand[dst] * abs(gain) / .95
        report.update(input_nmm=torque)
        a, b, distance, delta = self._spacing(axes)
        path = belt_path(a, b, r, crossed)
        self.check(distance - delta > sum(r) + t, 'belt.center', dst, distance - delta, sum(r) + t)
        self.check(face >= width + 2, 'belt.face', dst, face, width + 2)
        self.check(min(r) >= t * 20, 'belt.bend', dst, min(r), t * 20)
        if not path or distance - delta <= abs(r[0] + (1 if crossed else -1) * r[1]):
            report.update(path=None, center_mm=distance, notes=['带轮无法建立公切线'])
            return report
        paths = [belt_path(0j, complex(distance + s * delta), r, crossed) for s in (-1, 1)]
        lengths = [p['length_mm'] for p in paths]
        area = width * t
        strains = [lengths[i] / (d['free_mm'] - sign * BELT['length_tol_mm']) - 1
                   for i, sign in enumerate((-1, 1))]
        preload = [BELT['modulus_mpa'] * area * v for v in strains]
        force = torque / r[0]
        speed = self.motion[axes[0]]['peak'] * r[0] / 1000
        centrifugal = BELT['density_kg_m3'] * area * 1e-6 * speed ** 2
        slack = preload[0] - force / 2
        tight = preload[1] + force / 2 + centrifugal
        wrap = min(min(p['wrap_rad']) for p in paths)
        capacity = max(0., 2 * preload[0] * math.tanh(BELT['friction'] * wrap / 2))
        self.check(slack > 0, 'belt.slack', dst, slack, 0)
        self.check(wrap >= 2 * PI / 3, 'belt.wrap', dst, wrap, 2 * PI / 3)
        self.stress('belt.traction_n', dst, force, capacity)
        self.stress('belt.tension_mpa', dst, max(tight, 0.) / area, BELT['allowable_mpa'])
        keys = [self._key(dst, axis, trq, z, face, radius - t / 2, max(0., 2 * (preload[1] + centrifugal)))
                for axis, trq, radius in zip(axes, [torque, self.demand[dst]], r)]
        ids = self._wheels(dst, report, [x + t / 2 for x in r], r, [circle(x - t / 2) for x in r],
                           [face] * 2, z)
        self.layout.mesh.belt(dst + '.belt', path, (a, b), r, crossed, z, width, t)
        for i, ends in enumerate(path['tangents_mm']):
            p, q = [complex(*v) for v in ends]
            key = f'{dst}.span{i}'
            self.layout.add(key, p, t / 2, z - width / 2, z + width / 2, end=q)
            for wheel in ids:
                self.layout.mate(key, wheel, 'belt_wrap')
            report['drawing'].append(([p, q], 'none', '#253447'))
        report.update(path=path, center_mm=distance, lengths_mm=lengths, keys=keys, speed_m_s=speed,
                      min_wrap_rad=wrap, traction_limit_n=capacity,
                      tension_difference_n=force, preload_n=preload, slack_min_n=slack, tight_max_n=tight,
                      notes=['交叉平带' if crossed else '开口平带', f'中心距 {distance:.2f}',
                             f'节线长 {path["length_mm"]:.2f}', f'最小包角 {math.degrees(wrap):.2f}°',
                             f'最大紧边拉力 {tight:.2f} N'])
        return report

    def screw(self, dst, d):
        src, lead, major, count = d['input'], d['lead_mm'], d['major_mm'], d['starts']
        require(src not in self.threaded, '一根轴只支持一段螺纹')
        lo, hi = self.threaded[src] = d['threads_mm']
        layout, length = self.layout, d['nut_mm']
        a, b = layout.centers[src], layout.centers[dst]
        gain = (-1 if d['left_hand'] else 1) * lead / (1000 * TAU)
        report = self._motion(dst, gain)
        pitch = lead / count
        relief = .25 if pitch <= 5 else .5
        minor, mean = major - pitch - 2 * relief, major - pitch / 2
        land = pitch / 2 - (pitch / 2 + 2 * relief) * math.tan(FLANK)
        self.check(abs(a - b) < 1e-6, 'screw.coaxial', dst, abs(a - b), 1e-6)
        self.check(minor >= self.shafts[src]['diameter_mm'], 'screw.journal', dst, minor,
                   self.shafts[src]['diameter_mm'])
        self.check(pitch in (1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12), 'shop.pitch', dst, pitch, 'Tr pitch')
        self.check(land >= self.shop['min_land_mm'], 'shop.thread_land', dst, land, self.shop['min_land_mm'])
        self.check(length >= 4 * pitch, 'screw.engagement', dst, length, 4 * pitch)
        q = [layout.heights[dst] + 1000 * layout.value(frame, dst) for frame in self.frames]
        margins = [min(z - length / 2 - lo, hi - z - length / 2) for z in q]
        worst = margins.index(min(margins))
        self.check(margins[worst] >= pitch, 'screw.overrun', dst,
                   dict(margin_mm=margins[worst], t=self.frames[worst]['t']), pitch)
        force = self.demand[dst]
        slope = lead / (PI * mean)
        friction = NUT['friction'] / math.cos(FLANK)
        torque = force * mean / 2 * (slope + friction) / (1 - slope * friction)
        self.check(not d['self_lock'] or slope < friction, 'screw.backdrive', dst, slope, friction)
        velocity = self.motion[src]['peak'] * math.hypot(mean / 2, lead / TAU) / 1000
        area = PI * minor ** 2 / 4
        stress = math.hypot(force / area, math.sqrt(3) * 16 * torque / (PI * minor ** 3))
        self.stress('screw.core_mpa', dst, stress, self.steel['yield_mpa'])
        start, stop = self.shafts[src]['supports_mm']
        self.check(start < lo and hi < stop, 'screw.support', dst, [lo, hi], [start, stop])
        diameter = min(minor, self.fits[src]['shaft_min_mm'])
        buckling = PI ** 2 * self.steel['modulus_mpa'] * (PI * diameter ** 4 / 64) / (stop - start) ** 2
        self.stress('screw.buckling_n', dst, force, buckling)
        if length > pitch:
            pressure = force / (PI * mean * .5 * (length - pitch))
            self.stress('nut.pressure_mpa', dst, pressure, NUT['pressure_mpa'])
            self.stress('nut.pv_mpa_m_s', dst, pressure * velocity, NUT['pv_mpa_m_s'])
        self.forces[src].append(dict(stage=dst, z_mm=(lo + hi) / 2, face_mm=hi - lo, radial_n=0, axial_n=force))
        outside = .8 * major
        thread, nut, shaft = dst + '.thread', dst + '.nut', src + '.shaft'
        layout.nuts[dst] = src, nut, outside, length
        layout.add(thread, a, major / 2, lo, hi)
        layout.add(nut, b, outside, layout.heights[dst] - length / 2,
                   layout.heights[dst] + length / 2, slide=dst)
        layout.mate(thread, nut, 'sliding_thread')
        layout.mate(thread, shaft, 'integral_thread')
        layout.mate(nut, shaft, 'sliding_thread')
        phase = layout.value(self.frames[0], src)
        layout.mesh.thread(thread, a, lo, hi, major, minor, pitch, count, d['left_hand'], phase)
        layout.mesh.extrude(nut, b, q[0] - length / 2, q[0] + length / 2, circle(outside), major / 2 + .1)
        # 螺纹过轴线剖面，用轴向相位切出两侧可见牙形。
        steps = math.ceil((hi - lo) * 24 / pitch)
        profile = []
        for side in (1, -1):
            for i in range(steps + 1):
                z = lo + (hi - lo) * i / steps if side == 1 else hi - (hi - lo) * i / steps
                r = thread_radius(major, minor, pitch, count, d['left_hand'], phase, z - lo,
                                  PI if side < 0 else 0.)
                profile.append(complex(z, side * r))
        curves = [(profile + profile[:1], '#92d4d6', '#165268')]
        for sign in (-1, 1):
            contour = [complex(q[0] + k * length / 2, sign * v)
                       for k, v in ((-1, outside), (1, outside), (1, major / 2), (-1, major / 2))]
            curves.append((contour + contour[:1], '#ffce84', '#165268'))
        report.update(input_nmm=torque, pitch_mm=pitch, minor_mm=minor, pitch_diameter_mm=mean,
                      helix_deg=math.degrees(math.atan(slope)), self_locking=slope < friction,
                      efficiency=force * lead / (TAU * torque), radial_offset_mm=abs(a - b),
                      nut_center_mm=[min(q), max(q)], margin_mm=margins[worst], worst_s=self.frames[worst]['t'],
                      drawing=curves, notes=[f'梯形丝杠  {count} 头', f'导程 {lead:g}    螺距 {pitch:g}',
                      f'小径 {minor:g}    螺母长 {length:g}', f'最小行程余量 {margins[worst]:.2f}',
                      f'轴向力 {force:.1f} N'])
        return report

    def _shaft(self, key, s):
        fit, forces = self.fits[key], self.forces[key]
        start, stop = s['supports_mm']
        span = stop - start
        diameter = s['diameter_mm']
        radius, center = diameter / 2, self.layout.centers[key]
        shaft = key + '.shaft'
        # 两端支承的径向外载用绝对值叠加，避免相位未知时假设反力相消。
        left, right, bending, axial = 0., 0., 0., 0.
        for row in forces:
            u = (row['z_mm'] - start) / span
            self.check(min(u, 1 - u) * span >= row['face_mm'] / 2, 'shaft.support', key,
                       row['z_mm'], [start, stop])
            left += abs(1 - u) * row['radial_n']
            right += abs(u) * row['radial_n']
            bending += abs(u * (1 - u)) * span * row['radial_n']
            axial += row['axial_n']
        d = fit['shaft_min_mm'] - fit['key_mm'][2]
        normal = 32 * bending / (PI * d ** 3) + 4 * axial / (PI * d ** 2)
        shear = 16 * self.demand[key] / (PI * d ** 3)
        self.stress('shaft.von_mises_mpa', key, math.hypot(normal, math.sqrt(3) * shear), self.steel['yield_mpa'])
        # 预选一组深沟球支承，目录用轴径简化分组。右端定位支承单独承担轴向载荷。
        cap, outside, width = next(row[1:] for row in ((12, 5100, 32, 10), (17, 9500, 40, 12),
                                   (25, 14000, 52, 15), (35, 25000, 72, 17),
                                   (50, 35000, 90, 20)) if row[0] >= diameter)
        equivalent = max(left, right + 1.6 * axial)
        rev_h = self.motion[key]['travel'] * 3600 / (TAU * self.frames[-1]['t'])
        life = (cap / equivalent) ** 3 * 1e6 / rev_h if equivalent > 0 and rev_h > 0 else None
        self.check(life is None or life >= self.hours, 'bearing.life_h', key, life, self.hours)
        self.layout.add(shaft, center, radius, start - width / 2, stop + width / 2)
        for end, z in zip(('left', 'right'), (start, stop)):
            bearing = f'{key}.{end}'
            self.layout.add(bearing, center, outside / 2, z - width / 2, z + width / 2)
            self.layout.mate(bearing, shaft, 'bearing_journal')
            self.layout.mesh.extrude(bearing, center, z - width / 2, z + width / 2, circle(outside / 2), radius)
        ranges = [(start - width / 2, stop + width / 2)]
        if key in self.threaded:
            lo, hi = self.threaded[key]
            ranges = [(ranges[0][0], lo), (hi, ranges[0][1])]
        for i, (lo, hi) in enumerate(ranges):
            if hi > lo:
                self.layout.mesh.extrude(f'{shaft}{i}', center, lo, hi, circle(radius))
        return dict(**fit, reactions_n=[left, right], axial_n=axial, bending_nmm=bending,
                    torque_nmm=self.demand[key], radial_loads=forces, capacity_n=cap,
                    bearing_load_n=equivalent, travel_rev_h=rev_h, life_h=life)

    def compute(self):
        self.fits = {k: self._fit(k, s) for k, s in sorted(self.shafts.items())}
        # 原图已判无环。每个轴收齐下游各支路折回的力矩再计算父级。
        pending = dict(self.rows)
        while pending:
            ready = sorted(pending.keys() - {d['input'] for d in pending.values()})
            require(ready, '传动链成环')
            for dst in ready:
                d = pending.pop(dst)
                method = {'screw': self.screw, 'belt': self.belt, 'gear': self.gear}[d['kind']]
                report = self.results[dst] = method(dst, d)
                self.demand[d['input']] += report['input_nmm']
        shafts = {k: self._shaft(k, s) for k, s in sorted(self.shafts.items())}
        assembly = self.layout.inspect(.2)
        for clash in assembly['conflicts']:
            a, b = clash['pair']
            crossing = a.endswith('.span0') and b == a[:-1] + '1'
            self.check(False, 'belt.crossing' if crossing else 'assembly.clearance',
                       '/'.join(clash['pair']), clash, assembly['minimum_mm'])
        picture = drawing(self.results)
        for row in self.results.values():
            row.pop('drawing')
            row.pop('notes')
        report = dict(material=self.steel, shop=self.shop, belt=BELT, nut=NUT, motion=self.motion,
                      stages=self.results, shafts=shafts, stresses=self.safeties, issues=self.issues)
        return report, assembly, self.layout.mesh.export(), picture
