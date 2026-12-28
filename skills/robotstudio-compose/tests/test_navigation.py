import copy
import importlib.util
import json
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics import navigation


def body(x, y, w, d, kind='box', yaw=0.0, motion=()):
    return dict(kind=kind, pose=[x, y, 0.5, yaw], size=[w, d, 1.0], solid=True, motion=list(motion))


def plan(**objects):
    r = dict(
        kind='mobile',
        pose=[1, 2.5, 0],
        radius=0.3,
        height=0.6,
        speed=0.6,
        turn_rate=1.3,
        wheelbase=0.42,
        wheel_radius=0.09,
        sensors=dict(beams=90, range=8, noise=0.002),
    )
    return dict(
        dt=0.1, timeout=120, seed=42, scene=dict(size=[8, 5], objects=objects), robots={'carrier': r}
    )


def travel(p, start=(1, 2.5, 0), goal=(7, 2.5, 0), t0=0.0, **options):
    return navigation.route(p, 'carrier', list(start), list(goal), t0, options)


@unittest.skipUnless(importlib.util.find_spec('numpy'), '导航仿真需要 NumPy')
class Navigation(unittest.TestCase):
    def check_drive(self, p, result, start, goal, t0):
        r, dt = p['robots']['carrier'], p['dt']
        poses, wheels, scans = (result[k] for k in ('poses', 'wheels', 'scans'))
        self.assertEqual(len(poses), len(wheels))
        self.assertEqual(len(poses) + 1, len(scans))
        self.assertEqual(poses[-1], goal)
        self.assertEqual(scans[0]['t'], t0)
        total = worst = 0.0
        last, pos = (0.0, 0.0), start
        for k, (wheel, nxt, scan) in enumerate(zip(wheels, poses, scans[1:]), 1):
            dl, dr = [(a - b) * r['wheel_radius'] for a, b in zip(wheel, last)]
            ds, da = (dl + dr) / 2, (dr - dl) / r['wheelbase']
            self.assertLessEqual(abs(ds), r['speed'] * dt + 1e-10)
            self.assertLessEqual(abs(da), r['turn_rate'] * dt + 1e-10)
            self.assertAlmostEqual(ds * da, 0.0)
            self.assertAlmostEqual(pos[0] + ds * math.cos(pos[2]), nxt[0])
            self.assertAlmostEqual(pos[1] + ds * math.sin(pos[2]), nxt[1])
            self.assertAlmostEqual(math.remainder(pos[2] + da - nxt[2], math.tau), 0.0)
            self.assertAlmostEqual(scan['t'], t0 + k * dt)
            self.assertEqual(len(scan['ranges']), r['sensors']['beams'])
            total += math.dist(nxt[:2], pos[:2])
            worst = max(worst, math.dist(nxt[:2], scan['pose'][:2]))
            last, pos = wheel, nxt
        self.assertAlmostEqual(total, result['metrics']['distance'])
        self.assertAlmostEqual(worst, result['metrics']['max_error'])
        json.dumps(result, allow_nan=False)

    def test_narrow_door_between_grid_lines_both_searches(self):
        p = plan(south=body(4, 1.18, 0.2, 2.36, 'wall'), north=body(4, 4.045, 0.2, 1.91, 'wall'))
        start, goal = [1, 2.0, 3.12], [7, 2.0, -3.12]
        expanded = {}
        for planner in ('astar', 'dijkstra'):
            with self.subTest(planner=planner):
                out = travel(p, start, goal, 2.7, planner=planner, resolution=0.25)
                self.check_drive(p, out, start, goal, 2.7)
                inside = [y for x, y, _ in out['poses'] if 3.9 < x < 4.1]
                self.assertTrue(inside)
                self.assertTrue(all(2.36 + 0.35 <= y <= 3.09 - 0.35 for y in inside))
                expanded[planner] = out['metrics']['expanded']
        self.assertGreater(expanded['astar'], 0)
        self.assertLess(expanded['astar'], expanded['dijkstra'])
        with self.assertRaisesRegex(ValueError, '静态路径不可达'):
            travel(p, start, goal, margin=0.1)

    def test_thin_rotated_wall_and_full_sweep(self):
        p = plan(blade=body(3.93, 2.5, 0.006, 1.5, 'wall', math.pi / 6))
        p['dt'] = 0.5
        p['robots']['carrier']['speed'] = 4.0
        out = travel(p, resolution=0.5)
        self.assertGreater(out['metrics']['distance'], 6.0)
        c, s = math.cos(math.pi / 6), math.sin(math.pi / 6)
        last = [1, 2.5, 0]
        for pose in out['poses']:
            for i in range(201):
                x, y = [a + (b - a) * i / 200 for a, b in zip(last[:2], pose[:2])]
                dx, dy = x - 3.93, y - 2.5
                self.assertGreaterEqual(
                    math.hypot(
                        max(0, abs(dx * c + dy * s) - 0.003), max(0, abs(dy * c - dx * s) - 0.75)
                    ),
                    0.35 - 1e-9,
                )
            last = pose

    def test_fixed_bases_are_obstacles_other_mobiles_are_external(self):
        p = plan(
            sign=dict(body(3, 2.5, 0.5, 1), pose=[3, 2.5, 2, 0]),
            item=dict(body(4, 2.5, 0.5, 1, 'item'), solid=False),
        )
        p['robots']['other'] = dict(p['robots']['carrier'], pose=[4, 2.5, 0])
        self.assertAlmostEqual(travel(p)['metrics']['distance'], 6.0)
        for kind in ('arm', 'gantry'):
            p['robots']['other']['kind'] = kind
            out = travel(p)
            self.assertGreater(out['metrics']['distance'], 6.0)
            self.assertGreaterEqual(
                min(math.dist(row[:2], (4, 2.5)) for row in out['poses']), 0.65 - 1e-9
            )
            with self.assertRaisesRegex(ValueError, '终点.*other'):
                travel(p, goal=(4, 2.5, 0))

    def test_turn_wrap_and_repeated_goal_use_fresh_wheel_origin(self):
        p = plan()
        start, goal = [2, 2, 3.1], [2, 2, -3.1]
        out = travel(p, start, goal, 9.4)
        self.check_drive(p, out, start, goal, 9.4)
        self.assertEqual(len(out['poses']), 1)
        self.assertLess(out['wheels'][0][0], 0)
        self.assertGreater(out['wheels'][0][1], 0)
        same = travel(p, goal, goal, 9.5)
        self.assertEqual(same['poses'], [goal])
        self.assertEqual(same['wheels'], [[0.0, 0.0]])
        self.assertEqual(same['metrics']['wait_s'], 0)

    def test_beam_orientation_occlusion_and_unseen_space(self):
        p = plan(
            wall=body(3.2, 2.5, 2.0, 0.4, 'wall', math.pi / 2),
            column=body(1, 4, 0.8, 0.8, 'cylinder', 1.74),
        )
        p['robots']['carrier']['sensors'].update(beams=96, noise=0)
        out = travel(p, goal=(1, 2.5, 0))
        scan = out['scans'][0]
        self.assertEqual(scan['angle_min'], 0.0)
        for reading, expected in zip(scan['ranges'][::24], (2.0, 1.1, 1.0, 2.5)):
            self.assertAlmostEqual(reading, expected)
        grid = out['map']
        self.assertEqual(len(grid['data']), grid['width'] * grid['height'])
        row = grid['data'][25 * grid['width'] : 26 * grid['width']]
        self.assertEqual((row[20], row[30], row[45]), (0, 100, -1))
        p['scene']['objects']['hidden'] = body(4.5, 2.5, 0.4, 0.4)
        hidden = travel(p, goal=(1, 2.5, 0))
        self.assertEqual(hidden['scans'], out['scans'])
        self.assertEqual(hidden['map'], grid)
        p['robots']['carrier']['sensors']['range'] = 0.5
        clipped = travel(p, goal=(1, 2.5, 0))
        self.assertEqual(set(clipped['map']['data']), {-1, 0})
        self.assertEqual(clipped['scans'][1]['matches'], 0)

    def test_estimator_corrects_deliberately_biased_encoders_without_truth(self):
        from robotics.laser import Mapper, Sensors

        p = plan()
        r, size = p['robots']['carrier'], p['scene']['size']
        r['sensors']['noise'] = 0.0
        sensor = Sensors(size, r, 5, 0.1)
        mapper = Mapper(size, 0.1, r['pose'], r, 0.1)
        self.assertEqual(set(mapper.export()['data']), {-1})
        ranges = sensor.read([], 0.0, r['pose'], None)[0]
        first = mapper.update(0.0, ranges, [0.0, 0.0], 0.0)
        self.assertEqual(first['matches'], 0)
        # 真实场景和读数不动，仅向建图器送入 40.5 mm 的虚假轮行程。
        for k in range(1, 5):
            scan = mapper.update(k / 10, ranges, [0.45, 0.45] if k == 1 else [0.0, 0.0], 0.0)
            self.assertGreater(scan['matches'], 20)
            self.assertLess(scan['correction'][0], 0)
        self.assertAlmostEqual(scan['odom'][0], 1.0405)
        self.assertLess(abs(scan['pose'][0] - 1), 0.005)

    def test_seeded_sensors_and_scan_replay(self):
        from robotics.laser import Mapper

        p = plan()
        original = copy.deepcopy(p)
        out = travel(p)
        self.assertEqual(p, original)
        self.assertEqual(out, travel(p))
        self.assertGreater(out['metrics']['max_error'], 0.0)
        self.assertLess(out['metrics']['max_error'], out['metrics']['max_odom_error'])
        r = p['robots']['carrier']
        mapper = Mapper(p['scene']['size'], 0.1, r['pose'], r, p['dt'])
        for scan in out['scans']:
            actual = mapper.update(scan['t'], scan['ranges'], scan['encoders'], scan['imu']['yaw_rate'])
            self.assertEqual(actual['pose'], scan['pose'])
        self.assertEqual(mapper.export(), out['map'])
        p['seed'] += 1
        changed = travel(p)
        self.assertEqual(changed['poses'], out['poses'])
        for field in ('ranges', 'imu', 'encoders', 'pose'):
            self.assertNotEqual(changed['scans'][1][field], out['scans'][1][field])

    def test_cross_traffic_brakes_on_lidar_then_resumes_and_depends_on_absolute_time(self):
        motion = [[0, 4, 0.5], [2, 4, 0.5], [5, 4, 2.5], [8, 4, 4.5]]
        p = plan(cart=body(4, 0.5, 0.8, 0.8, 'cylinder', motion=motion))
        out = travel(p)
        self.check_drive(p, out, [1, 2.5, 0], [7, 2.5, 0], 0.0)
        self.assertEqual(out['prior_path'], [[1, 2.5], [7, 2.5]])
        self.assertGreater(out['metrics']['wait_s'], 0.0)
        self.assertGreater(out['metrics']['replans'], 0)
        self.assertEqual(out['metrics']['sweep_stops'], 0)
        self.assertTrue(any(s.get('prediction_s', 0) > 0 for s in out['scans']))
        self.assertIn('resume', [s.get('reaction') for s in out['scans']])
        for k, (scan, pose) in enumerate(zip(out['scans'], out['poses'])):
            if scan.get('reaction') == 'wait':
                self.assertTrue(scan['obstacle_beams'])
                self.assertEqual(out['poses'][k - 1], pose)
            y = 0.5 + min(4.0, max(0.0, ((k + 1) * 0.1 - 2) * 2 / 3))
            self.assertGreaterEqual(math.dist(pose[:2], (4, y)), 0.75 - 1e-9)
        delayed = travel(p, t0=12.0)
        self.assertEqual(delayed['metrics']['wait_s'], 0)
        self.assertEqual(delayed['metrics']['replans'], 0)
        self.assertEqual(delayed['scans'][0]['t'], 12.0)
        self.assertLess(len(delayed['poses']), len(out['poses']))

    def test_no_wait_detour_uses_lidar_and_keeps_static_prior_separate(self):
        motion = [[0, 4, 1], [0.8, 4, 2.5], [60, 4, 2.5]]
        p = plan(cart=body(4, 1, 0.8, 0.8, 'cylinder', motion=motion))
        out = travel(p, max_wait=0.0)
        self.assertEqual(len(out['prior_path']), 2)
        self.assertTrue(any(s.get('reaction') == 'detour' and s['obstacle_beams'] for s in out['scans']))
        self.assertEqual(out['metrics']['wait_s'], 0.0)
        self.assertGreater(out['metrics']['distance'], 6.0)
        self.assertGreaterEqual(min(math.dist(row[:2], (4, 2.5)) for row in out['poses']), 0.75 - 1e-9)

    def test_fast_intraframe_obstacle_reverses_between_two_scans(self):
        for x in (1.78, 1.0):
            motion = [[0, x, 0.5], [4.04, x, 0.5], [4.05, x, 2.5], [4.06, x, 0.5]]
            p = plan(cart=body(x, 0.5, 0.8, 0.8, 'cylinder', motion=motion))
            p['robots']['carrier']['speed'] = 1.0
            p['robots']['carrier']['sensors']['range'] = 0.1
            if x == 1.0:
                with self.assertRaisesRegex(ValueError, '4.*4.1 s.*cart.*扫掠'):
                    travel(p, goal=(2, 2.5, 0), t0=4.0)
            else:
                out = travel(p, goal=(2, 2.5, 0), t0=4.0)
                self.assertEqual(out['metrics']['wait_s'], 0.1)
                self.assertEqual(out['metrics']['scan_stops'], 0)
                self.assertEqual(out['scans'][0]['sweep_blocker'], 'cart')
                self.assertEqual(out['poses'][0], [1, 2.5, 0])

    def test_blocked_wait_timeout_and_invalid_inputs(self):
        p = plan(gate=body(4, 2.5, 0.3, 5, motion=[[0, 4, 2.5], [90, 4, 2.5]]))
        with self.assertRaisesRegex(ValueError, 'max_wait=0.3'):
            travel(p, max_wait=0.3)
        with self.assertRaisesRegex(ValueError, '起点.*gate'):
            travel(p, start=(4, 2.5, 0))
        for field, value in [
            ('resolution', 0),
            ('margin', -1),
            ('max_wait', float('nan')),
            ('planner', 'greedy'),
            ('extra', True),
            ('goal', [1, 1, float('inf')]),
            ('t0', -1),
        ]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                travel(p, **{field: value})
        with self.assertRaisesRegex(ValueError, '边界'):
            travel(p, goal=(7.9, 2.5, 0))
        with self.assertRaisesRegex(ValueError, 'timeout'):
            travel(p, t0=119.9)
        with self.assertRaisesRegex(ValueError, '地图超过'):
            travel(p, resolution=0.00001)
