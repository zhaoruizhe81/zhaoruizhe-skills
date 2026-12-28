import json
import math
import sys
import unittest
from importlib.util import find_spec
from itertools import pairwise
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from robotics import geometry, surface


def settings(**changes):
    return dict(
        {'gap': 0.25, 'width': 0.2, 'overlap': 0.3, 'speed': 0.4, 'direction': 'u', 'cell': 0.03},
        **changes,
    )


def floor(size=(1, 0.2), holes=()):
    return dict(origin=[0, 0, 0], u=[1, 0, 0], v=[0, 1, 0], size=list(size), holes=list(holes))


def frame(t, x, tool=True):
    return dict(t=t, tcp=[x, 0.1, 0.25], tool=tool, axis=[0, 0, -1])


def trace(plane, options, start, dt):
    rows = surface.raster(plane, start, options, dt)
    return [dict(t=0, tcp=start, tool=False)] + [dict(row, t=i * dt) for i, row in enumerate(rows, 1)]


class Interpolation(unittest.TestCase):
    def test_translated_polyline_visits_vertices_without_repeating_start(self):
        start = [1, -1, 0]
        corner = [1.3, -0.6, 0]
        points = surface.polyline(start, [start, corner, corner, [1.3, -0.6, 0.25]], 0.5, 0.2)
        self.assertEqual(len(points), 8)
        self.assertNotIn(start, points)
        self.assertEqual(points[4], corner)
        self.assertEqual(points[-1], [1.3, -0.6, 0.25])
        distances = [math.dist(a, b) for a, b in pairwise([start, *points])]
        for actual, expected in zip(distances, [0.1] * 5 + [0.25 / 3] * 3):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual(surface.polyline(start, [start], 1, 0.1), [])

    def test_major_and_minor_arcs_in_oblique_plane(self):
        center = [2, 3, 1]
        u, v = [0.6, 0.8, 0], [-0.64, 0.48, 0.6]

        def point(t):
            return [p + 0.75 * (a * math.cos(t) + b * math.sin(t)) for p, a, b in zip(center, u, v)]

        for mid, end in ((1.25, 1.5), (-0.1, -0.5), (0.125, 1.75)):
            with self.subTest(mid=mid, end=end):
                a, b, c = point(0), point(mid * math.pi), point(end * math.pi)
                rows = surface.arc(a, b, c, 0.5, 0.1)
                self.assertNotIn(a, rows)
                self.assertIn(b, rows)
                self.assertEqual(rows[-1], c)
                self.assertTrue(all(math.dist(p, q) <= 0.05 + 1e-10 for p, q in pairwise([a, *rows])))
                angles = []
                for p in rows:
                    self.assertAlmostEqual(math.dist(p, center), 0.75)
                    x, y = (sum((w - z) * d for w, z, d in zip(p, center, axis)) for axis in (u, v))
                    self.assertAlmostEqual(math.hypot(x, y), 0.75)
                    angles.append(math.atan2(y if end > 0 else -y, x) % math.tau)
                self.assertTrue(all(a < b for a, b in pairwise(angles)))
                self.assertAlmostEqual(angles[-1], abs(end) * math.pi)

    def test_degenerate_arc_and_invalid_input(self):
        a, b = [0, 0, 0], [1, 0, 0]
        for via in (a, b, [2, 0, 0], [0.5, 1e-12, 0]):
            with self.assertRaisesRegex(ValueError, 'arc'):
                surface.arc(a, via, b, 0.4, 0.1)
        for point in ([1, 2], [math.nan, 0, 0], [True, 0, 0], [10**400, 0, 0]):
            with self.assertRaisesRegex(ValueError, 'points'):
                surface.polyline(a, [point], 0.4, 0.1)
        for speed, dt in ((0, 0.1), (0.1, -1), (math.inf, 1), (1e-300, 1e-300), (1e-8, 0.1)):
            with self.assertRaisesRegex(ValueError, 'speed|dt'):
                surface.polyline(a, [b], speed, dt)
        with self.assertRaisesRegex(ValueError, '展开'):
            surface.arc(a, [0, 1, 0], b, 1e-9, 0.1)

    def test_arc_post_at_coarse_dt_respects_half_mm_sagitta(self):
        # 门审 arc-post 的原始几何，旧轨迹仅用两条弦，两条都避开了弧上的柱体。
        start, via, end = [3, 2, 1], [2, 3, 1], [1, 2, 1]
        post = dict(
            kind='box',
            pose=[2.7071067811865475, 2.7071067811865475, 1, 0],
            size=[0.1, 0.1, 0.2],
            motion=[],
            solid=True,
        )
        for a, b in pairwise([start, via, end]):
            self.assertFalse(geometry.swept(a, b, post, 0, 0, 1))
        points = surface.arc(start, via, end, 1.6, 1)
        self.assertIn(via, points)
        self.assertEqual(points[-1], end)
        blocked = False
        for i, (a, b) in enumerate(pairwise([start, *points])):
            midpoint = [(x + y) / 2 for x, y in zip(a, b)]
            self.assertLessEqual(1 - math.dist(midpoint, [2, 2, 1]), 0.0005)
            self.assertLessEqual(math.dist(a, b), 1.6)
            blocked |= geometry.swept(a, b, post, 0, i, i + 1)
        self.assertTrue(blocked)

    def test_sagitta_large_radius_tiny_circle_and_combined_frame_budget(self):
        # 半径约 1e14 m，直接求 1 - 0.0005/R 会舍入到 1。
        via = [1e6, 0.005, 0]
        rows = surface.arc([0, 0, 0], via, [2e6, 0, 0], 1e7, 1)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[1], via)
        self.assertAlmostEqual(rows[0][1], 0.00375)
        self.assertAlmostEqual(rows[2][1], 0.00375)
        tiny = surface.arc([0.0001, 0, 0], [0, 0.0001, 0], [0, -0.0001, 0], 1, 1)
        self.assertIn([0, 0.0001, 0], tiny)
        self.assertEqual(tiny[-1], [0, -0.0001, 0])
        with self.assertRaisesRegex(ValueError, '弓高'):
            surface.arc([2e7, 0, 0], [0, 2e7, 0], [-2e7, 0, 0], 1e9, 1)


@unittest.skipUnless(find_spec('numpy'), '剂量复算需要 NumPy')
class Raster(unittest.TestCase):
    def test_wall_ceiling_and_oblique_with_overlapping_openings(self):
        bases = [
            ([1, 0, 0], [0, 0, 1], [0, 1, 0]),
            ([0, 1, 0], [1, 0, 0], [0, 0, 1]),
            ([0.6, 0.8, 0], [-0.64, 0.48, 0.6], [-0.48, 0.36, -0.8]),
        ]
        holes = [[0.12, 0, 0.18, 0.45], [0.21, 0.24, 0.22, 0.28], [0.67, 0.2, 0.16, 0.23]]
        area = 0.72 - 0.18 * 0.45 - 0.22 * 0.28 + 0.09 * 0.21 - 0.16 * 0.23
        start = [2.8, 1, 2.3]
        for u, v, axis in bases:
            plane = dict(origin=[2, 1, 0.2], u=u, v=v, size=[1, 0.72], holes=holes)
            for direction in ('u', 'v'):
                with self.subTest(axis=axis, direction=direction):
                    options = settings(direction=direction)
                    samples = trace(plane, options, start, 0.1)
                    self.assertFalse(samples[1]['tool'])
                    self.assertFalse(samples[-1]['tool'])
                    self.assertEqual(samples[-2]['tcp'], samples[-1]['tcp'])
                    length = 0
                    for a, b in pairwise(samples):
                        step = math.dist(a['tcp'], b['tcp'])
                        self.assertLessEqual(step, 0.04 + 1e-9)
                        length += step
                        self.assertLess(math.dist(b['axis'], axis), 1e-10)
                        if b['tool']:
                            delta = [p - q for p, q in zip(b['tcp'], plane['origin'])]
                            x, y, gap = (sum(p * q for p, q in zip(delta, d)) for d in (u, v, axis))
                            self.assertAlmostEqual(gap, -0.25)
                            self.assertFalse(
                                any(i <= x <= i + w and j <= y <= j + h for i, j, w, h in holes)
                            )
                    result = surface.assess(plane, samples, options)
                    self.assertAlmostEqual(result['area'], area)
                    self.assertEqual(result['outside'], 0)
                    self.assertEqual(result['coverage'], 1)
                    self.assertGreater(result['uniformity'], 0.65)
                    self.assertAlmostEqual(result['path_m'], length)
                    self.assertEqual(len(result['grid']), len(result['v_edges']) - 1)
                    for row, (lo, hi) in zip(result['grid'], pairwise(result['v_edges'])):
                        self.assertEqual(len(row), len(result['u_edges']) - 1)
                        for value, (left, right) in zip(row, pairwise(result['u_edges'])):
                            x, y = (left + right) / 2, (lo + hi) / 2
                            inside = any(i < x < i + w and j < y < j + h for i, j, w, h in holes)
                            self.assertEqual(value == -1, inside)
                    json.dumps([samples, result], allow_nan=False)

    def test_serpentine_pitch_and_accumulated_dose(self):
        plane = floor([1, 0.6])
        doses = []
        for overlap, count in ((0, 3), (0.5, 6)):
            options = settings(overlap=overlap)
            rows = trace(plane, options, [0, 0, 0.25], 0.1)
            runs = [(a['tcp'], b['tcp']) for a, b in pairwise(rows) if b['tool'] and not a['tool']]
            self.assertEqual(len(runs), count)
            for i, (a, b) in enumerate(runs):
                self.assertAlmostEqual(a[1], (i + 0.5) * 0.6 / count)
                self.assertEqual(b[0] > a[0], i % 2 == 0)
            doses.append(surface.assess(plane, rows, options)['mean_dose'])
        self.assertGreater(doses[1], 1.8 * doses[0])

    def test_invalid_surface_and_bounded_expansions(self):
        start = [0, 0, 0]
        for key, value in (
            ('u', [0, 1, 0]),
            ('v', [0, 2, 0]),
            ('origin', [0, math.inf, 0]),
            ('size', [0, 2]),
            ('holes', [[0.9, 0, 0.2, 0.1]]),
            ('holes', [[0, 0, 1, 0.2]]),
            ('holes', [[0, 0, 0.2, 0.2]] * 257),
        ):
            with self.assertRaisesRegex(ValueError, 'surface'):
                surface.raster(dict(floor(), **{key: value}), start, settings(), 0.1)
        for key, value in (
            ('gap', 0),
            ('width', 1e-12),
            ('direction', 'x'),
            ('overlap', 1),
            ('overlap', -0.1),
            ('cell', math.nan),
            ('speed', 1e-20),
        ):
            with self.assertRaisesRegex(ValueError, 'settings|speed'):
                surface.raster(floor(), start, settings(**{key: value}), 0.1)
        with self.assertRaisesRegex(ValueError, 'cell'):
            surface.assess(floor(), [frame(0, 0, False)], settings(cell=1e-6))


@unittest.skipUnless(find_spec('numpy'), '剂量复算需要 NumPy')
class RawTrace(unittest.TestCase):
    def test_swept_disk_integrates_elapsed_time_independent_of_frame_density(self):
        # 直径 0.2 m，速度 0.4 m/s。每个中心都恰好在有效喷幅内 0.5 秒。
        for n in (1, 4, 25):
            rows = [frame(i * 2.5 / n, i / n, i > 0) for i in range(n + 1)]
            report = surface.assess(floor(), rows, settings(cell=0.2, direction='v', overlap=0.8))
            self.assertEqual(report['outside'], 0)
            self.assertEqual(report['coverage'], 1)
            self.assertAlmostEqual(report['uniformity'], 1)
            self.assertAlmostEqual(report['path_m'], 1)
            self.assertEqual(len(report['grid'][0]), 5)
            for value in report['grid'][0]:
                self.assertAlmostEqual(value, 0.5)

    def test_dwell_and_missed_area_have_analytic_uniformity(self):
        rows = [frame(0, 0.1, False), frame(1, 0.1), frame(2, 0.3, False), frame(3, 0.3), frame(4, 0.3)]
        report = surface.assess(floor([0.6, 0.2]), rows, settings(cell=0.2))
        self.assertEqual(report['grid'], [[1, 2, 0]])
        self.assertAlmostEqual(report['area'], 0.12)
        self.assertAlmostEqual(report['coverage'], 2 / 3)
        self.assertAlmostEqual(report['missed_area'], 0.04)
        self.assertAlmostEqual(report['uniformity'], 0.6)

    def test_opening_narrower_than_step_and_cell(self):
        plane = floor(holes=[[0.494, 0, 0.012, 0.2]])
        options = settings(cell=0.2)
        rows = [frame(0, 0.4, False), frame(0.5, 0.6)]
        report = surface.assess(plane, rows, options)
        self.assertEqual(report['outside'], 1)
        self.assertEqual(report['coverage'], 0)
        self.assertAlmostEqual(report['area'], 0.988 * 0.2)
        self.assertIn(-1, report['grid'][0])
        rows = trace(plane, options, [0, 0.05, 0.25], 0.5)
        self.assertEqual(surface.assess(plane, rows, options)['outside'], 0)
        crossings = [b for a, b in pairwise(rows) if (a['tcp'][0] - 0.5) * (b['tcp'][0] - 0.5) < 0]
        self.assertEqual(len(crossings), 2)
        self.assertFalse(any(b['tool'] for b in crossings))
        crossings[0]['tool'] = True
        self.assertEqual(surface.assess(plane, rows, options)['outside'], 1)

    def test_aligned_hole_does_not_create_roundoff_cells(self):
        plane = floor([1, 1], [[0.3, 0.3, 0.3, 0.3]])
        report = surface.assess(plane, [frame(0, 0.1, False)], settings(cell=0.1))
        self.assertAlmostEqual(report['area'], 0.91)
        self.assertEqual(len(report['grid']), 10)
        self.assertTrue(all(len(row) == 10 for row in report['grid']))
        self.assertEqual(sum(row.count(-1) for row in report['grid']), 9)

    def test_diagonal_only_rejected_when_the_segment_reaches_an_opening(self):
        plane = floor([1, 1], [[0.4, 0.4, 0.2, 0.2]])
        options = settings(speed=2)
        for end, outside in (([0.65, 0, 0.25], 0), ([0.8, 0, 0.25], 1), ([0.5, 0.5, 0.25], 1)):
            rows = [dict(frame(0, 0, False), tcp=[0, 0.8, 0.25]), dict(frame(1, 0), tcp=end)]
            report = surface.assess(plane, rows, options)
            self.assertEqual(report['outside'], outside)
            self.assertEqual(report['coverage'] > 0, outside == 0)

    def test_invalid_projection_axis_and_overspeed_get_no_dose(self):
        for change in (
            dict(tcp=[-0.01, 0.1, 0.25]),
            dict(tcp=[0.1, 0.1, 0.26]),
            dict(tcp=[0.1, 0.1, -0.25]),
            dict(axis=[1, 0, 0]),
            dict(axis=[0, 0, 1]),
            dict(axis=[0, 0, 0]),
            dict(axis=[0.001, 0, -0.9999995]),
            dict(tcp=[0.19, 0.1, 0.25]),
        ):
            rows = [frame(0, 0.1, False), dict(frame(0.1, 0.1), **change)]
            report = surface.assess(floor(), rows, settings())
            self.assertEqual(report['outside'], 1)
            self.assertEqual(report['coverage'], 0)
            self.assertEqual(report['uniformity'], 0)

    def test_no_reconstruction_after_deletion_or_disabled_tool(self):
        rows = [frame(i * 0.1, i * 0.04, i > 0) for i in range(26)]
        options = settings(cell=0.02)
        del rows[5:18]
        report = surface.assess(floor(), rows, options)
        self.assertEqual(report['gaps'], 1)
        self.assertEqual(report['outside'], 1)
        self.assertLess(report['coverage'], 0.7)
        retimed = [dict(f, t=i * 0.1) for i, f in enumerate(rows)]
        self.assertEqual(surface.assess(floor(), retimed, options)['outside'], 1)
        disabled = [dict(f, tool=False) for f in retimed]
        report = surface.assess(floor(), disabled, options)
        self.assertEqual(report['coverage'], 0)
        self.assertAlmostEqual(report['missed_area'], 0.2)

    def test_malformed_evidence(self):
        for key, value in (
            ('t', math.inf),
            ('t', 0),
            ('t', -1),
            ('tcp', [0, 0, math.nan]),
            ('tool', 1),
            ('axis', [0, math.inf, 0]),
            ('axis', None),
        ):
            with self.assertRaisesRegex(ValueError, rf'samples\[1\].{key}'):
                surface.assess(
                    floor(), [frame(0, 0, False), dict(frame(0.1, 0), **{key: value})], settings()
                )
        with self.assertRaisesRegex(ValueError, 'samples'):
            surface.assess(floor(), [], settings())


class Occlusion(unittest.TestCase):
    @unittest.skipUnless(find_spec('numpy'), '剂量复算需要 NumPy')
    def test_screen_blocks_first_spray_even_with_full_grid_coverage(self):
        panel = dict(floor([1, 1]), origin=[2, 1.5, 0.5])
        screen = dict(kind='box', pose=[2.5, 2, 0.7, 0], size=[1.4, 1.4, 0.1])
        options = settings(gap=0.4, width=0.3, speed=1, cell=0.02)
        rows = trace(panel, options, [2, 1.6, 0.9], 0.1)
        self.assertEqual(surface.assess(panel, rows, options)['coverage'], 1)
        hit = surface.occlusion(dict(objects={'screen': screen}), panel, rows, options)
        self.assertEqual(hit['object'], 'screen')
        self.assertEqual(hit['sample'], 2)
        self.assertEqual(hit['interval'], [0.1, 0.2])
        self.assertAlmostEqual(hit['t'], 0.1)
        self.assertAlmostEqual(hit['distance'], 0.15)
        self.assertLess(math.dist(hit['point'], [2, 1.6, 0.75]), 1e-10)
        json.dumps(hit, allow_nan=False)
        screen['solid'] = False
        self.assertIsNone(surface.occlusion(dict(objects={'screen': screen}), panel, rows, options))

    def test_interior_north_wall_flush_with_target_is_clear(self):
        source = Path(__file__).resolve().parents[1] / 'examples/platform/interior.json'
        plan = json.loads(source.read_text(encoding='utf-8'))
        plane = plan['surfaces']['facade']
        step = next(s for s in plan['tasks']['coat']['steps'] if s['op'] == 'scan')
        options = {k: step.get(k, default) for k, default in settings().items()}
        rows = trace(plane, options, [7.9, 5.8, 0.55], plan['dt'])
        for row in rows:
            row['t'] += 25.6
        self.assertIsNone(surface.occlusion(plan['scene'], plane, rows, options))
        # 同一实体向喷嘴方向凸出 0.1 mm 就必须命中，不能整面排除墙体。
        plan['scene']['objects']['north']['pose'][1] -= 0.0001
        hit = surface.occlusion(plan['scene'], plane, rows, options)
        self.assertEqual(hit['object'], 'north')
        self.assertAlmostEqual(hit['distance'], 0.2599)

    def test_between_samples_rotated_box_and_nearest_of_simultaneous_hits(self):
        rows = [frame(0, 0.1, False), frame(1, 0.4)]
        far = dict(kind='fixture', pose=[0.25, 0.1, 0.05, math.pi / 4], size=[0.2, 0.02, 0.02])
        near = dict(far, pose=[0.25, 0.1, 0.16, math.pi / 4])
        later = dict(far, pose=[0.36, 0.1, 0.2, 0], size=[0.02, 0.02, 0.02])
        scene = dict(objects=dict(later=later, far=far, near=near))
        hit = surface.occlusion(scene, floor(), rows, settings())
        self.assertEqual(hit['object'], 'near')
        self.assertAlmostEqual(hit['t'], (0.15 - 0.01 * math.sqrt(2)) / 0.3)
        self.assertAlmostEqual(hit['distance'], 0.08)
        rows[1]['tool'] = False
        self.assertIsNone(surface.occlusion(scene, floor(), rows, settings()))

    def test_moving_shutter_reverses_inside_a_single_absolute_time_interval(self):
        rows = [frame(10, 0.2, False), frame(11, 0.2)]
        shutter = dict(
            kind='obstacle',
            pose=[0, 0.1, 0.15, 0],
            size=[0.002, 0.05, 0.02],
            motion=[[0, 0, 0.1], [10, 0, 0.1], [10.2, 0.4, 0.1], [10.3, 0, 0.1], [11, 0, 0.1]],
        )
        scene = dict(objects={'shutter': shutter})
        hit = surface.occlusion(scene, floor(), rows, settings())
        self.assertEqual(hit['object'], 'shutter')
        self.assertAlmostEqual(hit['t'], 10.0995)
        self.assertAlmostEqual(hit['distance'], 0.09)
        shutter['motion'][2][1] = 0.19
        self.assertIsNone(surface.occlusion(scene, floor(), rows, settings()))

    def test_cylinder_tangent_inside_oblique_wall_sweep(self):
        plane = dict(floor(), u=[0.6, 0.8, 0], v=[0, 0, 1])
        rows = [
            dict(t=i, tcp=[0.6 * x + 0.2, 0.8 * x - 0.15, 0.1], axis=[-0.8, 0.6, 0], tool=bool(i))
            for i, x in enumerate((0.1, 0.4))
        ]
        cylinder = dict(kind='cylinder', pose=[0.25, 0.125, 0.1, 0], size=[0.04, 0.04, 0.05])
        hit = surface.occlusion(dict(objects={'pin': cylinder}), plane, rows, settings())
        self.assertAlmostEqual(hit['t'], (0.25 - 0.02 - 0.1) / 0.3)
        self.assertAlmostEqual(hit['distance'], 0.125)
        self.assertLess(math.dist(hit['point'], [0.238, 0.109, 0.1]), 1e-9)

    def test_tilted_ray_cylinder_must_overlap_xy_and_z_at_same_depth(self):
        plane = dict(floor(), v=[0, 0.8, 0.6])
        rows = [dict(t=i, tcp=[0.1, -0.15, 0.2], axis=[0, 0.6, -0.8], tool=bool(i)) for i in range(2)]
        pin = dict(kind='cylinder', pose=[0.1, -0.12, 0.04, 0], size=[0.04, 0.04, 0.02])
        scene = dict(objects={'pin': pin})
        self.assertIsNone(surface.occlusion(scene, plane, rows, settings()))
        pin['pose'][2] = 0.16
        self.assertAlmostEqual(surface.occlusion(scene, plane, rows, settings())['distance'], 0.0375)

    def test_malformed_motion_and_missing_recorded_axis(self):
        obj = dict(kind='box', pose=[0, 0.1, 0.125, 0], size=[0.01, 0.01, 0.02])
        rows = [frame(0, 0.1, False), frame(1, 0.1)]
        for motion in ([[0, 0, 0], [0, 1, 1]], [[0, 0, math.nan]], [[0, 1, 2]] * 257):
            with self.assertRaisesRegex(ValueError, 'motion'):
                surface.occlusion(
                    dict(objects={'pin': dict(obj, motion=motion)}), floor(), rows, settings()
                )
        del rows[1]['axis']
        with self.assertRaisesRegex(ValueError, r'samples\[1\].axis'):
            surface.occlusion(dict(objects={}), floor(), rows, settings())
