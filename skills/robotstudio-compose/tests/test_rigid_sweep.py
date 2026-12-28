import json
import math
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

try:
    import mujoco
    import numpy as np
except ImportError:
    raise unittest.SkipTest('刚体扫掠实测需要 MuJoCo 和 NumPy')

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from robotics import rigid_sweep
from robotics.assembly import Assembly
from robotics.rigid import Plant


def box(x=0, y=0, z=0, size=(0.002, 0.002, 0.002)):
    return dict(kind='box', pose=[x, y, z, 0, 0, 0], size=list(size))


def pin(x=0, y=0, tilt=0):
    return dict(kind='cylinder', pose=[x, y, 0, 0, tilt, 0], size=[0.0002, 0.001])


def link(name, shape, parent='base', joint='prismatic', **options):
    row = dict(id=name, parent=parent, joint=joint, origin=[0] * 6, shapes=[shape])
    if joint != 'fixed':
        axis = [0, 0, 1] if joint == 'revolute' else [1, 0, 0]
        row.update(axis=axis, limits=[-10, 10], speed=1000)
    return dict(row, **options)


def load(*shapes, x=0, z=0):
    return dict(pose=[x, 0, z, 0, 0, 0], mass=1, shapes=list(shapes))


def rig(rows, obstacles=(), **options):
    a = Assembly(dict(links=rows, tools={'Probe': dict(link=rows[-1]['id'], pose=[0] * 6)}))
    spec = dict(dt=0.01, gravity=[0, 0, 0], links={k: dict(mass=1) for k in a.names},
                motors={k: dict(limit=100) for k in a.names})
    spec.update(options)
    plant = Plant(a, list(obstacles), spec)
    return plant, rigid_sweep.Sweep(plant, spec)


def arc(offset=0, tilt=0):
    angle = 0.317
    r = 0.2 + offset
    stop = box(r * math.cos(angle), r * math.sin(angle), size=[0.0002] * 3)
    rows = [link('Stand', stop, joint='fixed'),
            link('Turn', box(), 'Stand', 'revolute'),
            link('Tip', pin(tilt=tilt), 'Turn', 'fixed', origin=[0.2, 0, 0, 0, 0, 0])]
    plant, sweep = rig(rows)
    plant.data.qvel[0] = 120
    return plant, sweep


class RigidSweep(unittest.TestCase):
    def crossing(self, plant, sweep, efforts):
        self.assertEqual(plant.state()['contacts'], [])
        state = plant.step(efforts)
        self.assertIsNone(state['failure'])
        self.assertEqual(state['contacts'], [])
        before = {k: getattr(plant.data, k).copy() for k in
                  ('qpos', 'qvel', 'qacc', 'qacc_warmstart', 'ctrl', 'geom_xpos', 'geom_xmat')}
        hit = sweep.advance()
        self.assertEqual(plant.state(), state)
        for key, value in before.items():
            np.testing.assert_array_equal(getattr(plant.data, key), value)
        self.assertEqual(sweep.summary()['first_unmet'], hit)
        json.dumps(sweep.summary(), allow_nan=False)
        if hit:
            self.assertLess(state['t'] - plant.dt, hit['t'])
            self.assertLess(hit['t'], state['t'])
            self.assertLessEqual(hit['interval'][0], hit['t'])
            self.assertLessEqual(hit['t'], hit['interval'][1])
        return hit

    def test_motor_passes_thin_stop_off_midpoint_after_one_clear_step(self):
        foil = box(size=[0.00005, 0.002, 0.002])
        for parent in (False, True):
            with self.subTest(parent=parent):
                stop = dict(foil, pose=[0.01317, 0, 0, 0, 0, 0])
                rows = [link('Bed', stop if parent else box(2), joint='fixed'),
                        link('Slide', foil, 'Bed')]
                plant, sweep = rig(rows, [] if parent else [stop])
                self.assertIsNone(self.crossing(plant, sweep, {'Slide': 100}))
                hit = self.crossing(plant, sweep, {'Slide': 0})
                self.assertEqual(hit['code'], 'contact')
                self.assertEqual(hit['method'], 'continuous_sat')
                self.assertEqual({hit['a'], hit['b']}, {'Slide', 'Bed' if parent else 'obstacle/0'})
                self.assertAlmostEqual(hit['t'], 0.01317)
                self.assertAlmostEqual(hit['depth'], 0.00005)
                hit['geoms'].clear()
                self.assertEqual(len(sweep.advance()['geoms']), 2)
                self.assertEqual(sweep.summary()['steps'], 2)

    def test_allow_is_pair_specific_and_depth_still_limited(self):
        for limit, y, expected in [(None, 0, 'penetration'), (None, 0.0015, None),
                                   (0.002, 0, None), (0.00199999, 0, 'penetration'),
                                   (0, 0.0015, 'penetration')]:
            with self.subTest(limit=limit, y=y):
                opts = {} if limit is None else {'max_penetration': limit}
                plant, sweep = rig([link('X', box())], [box(0.003, y)], allow=[['X', 'obstacle/0']], **opts)
                hit = self.crossing(plant, sweep, {'X': 100})
                self.assertEqual(hit and hit['code'], expected)
                if expected:
                    self.assertTrue(hit['allowed'])
                    self.assertEqual(hit['limit'], 0.001 if limit is None else limit)
                    self.assertGreater(hit['depth'], hit['limit'])
        plant, sweep = rig([link('X', box())], [box(3), box(0.003, 0.00199)],
                           allow=[['obstacle/0', 'X']])
        hit = self.crossing(plant, sweep, {'X': 100})
        self.assertEqual(hit['code'], 'contact')
        self.assertIn('obstacle/1', hit['geoms'])

    def test_initial_static_obstacle_and_welded_groups(self):
        rows = [link('Post', pin(), joint='fixed'), link('Slide', box(2)),
                link('Bracket', box(2), 'Slide', 'fixed')]
        for opts, code in [({}, 'contact'), ({'allow': [['Post', 'obstacle/0']],
                                             'max_penetration': 0.0003}, 'penetration')]:
            plant, sweep = rig(rows, [pin()], **opts)
            hit = sweep.summary()['first_unmet']
            self.assertEqual((hit['t'], hit['code']), (0, code))
            self.assertAlmostEqual(hit['depth'], 0.0004)
            self.assertEqual(sweep.advance(), hit)
        # 两个障碍彼此重合，同一刚体的 Slide 和 Bracket 也彼此重合。
        plant, sweep = rig(rows, [pin(1), pin(1)])
        self.assertEqual(sweep.summary()['candidate_pairs'], 8)
        self.assertIsNone(self.crossing(plant, sweep, {'Slide': 100}))

    def test_moving_free_loads_cross_each_other(self):
        for gap in [0, 0.00042]:
            plant, sweep = rig([link('Park', box(3))], loads={
                'A': load(pin()), 'B': load(pin(y=gap), x=0.0063)})
            self.assertEqual((plant.model.nq, plant.model.nv), (15, 13))
            plant.data.qvel[[1, 7]] = [1, -1]
            hit = self.crossing(plant, sweep, {'Park': 0})
            if gap:
                self.assertIsNone(hit)
            else:
                self.assertEqual(hit['code'], 'contact')
                self.assertEqual(set(hit['geoms']), {'load/A/0', 'load/B/0'})
                self.assertAlmostEqual(hit['t'], 0.00315, delta=0.0002)

    def test_fixed_descendant_sweeps_an_arc_with_tilted_or_parallel_pin(self):
        for tilt in [0, 0.61]:
            plant, sweep = arc(tilt=tilt)
            hit = self.crossing(plant, sweep, {'Turn': 0})
            self.assertEqual(hit['code'], 'contact')
            self.assertEqual(set(hit['geoms']), {'shape/Stand/0', 'shape/Tip/0'})
            self.assertAlmostEqual(hit['t'], 0.317 / 120, delta=3e-5)
            plant, sweep = arc(offset=-0.002, tilt=tilt)
            self.assertIsNone(self.crossing(plant, sweep, {'Turn': 0}))
            self.assertGreater(sweep.summary()['samples'], 0)

    def test_extension_during_rotation_uses_actual_coupled_displacement(self):
        rows = [link('Elbow', box(), joint='revolute'), link('Extend', box(0.2), 'Elbow', home=0.06)]
        efforts = {'Elbow': 0, 'Extend': 0}
        trial, _ = rig(rows)
        trial.data.qvel[:] = [70, 2]
        end = trial.step(efforts)['q']
        # 先用无障碍积分确定两轴实际末态。转动引起伸长，直接用步首速度会漏掉此挡块。
        u = 0.173
        angle = u * end['Elbow']
        radius = 0.2 + (1 - u) * 0.06 + u * end['Extend']
        stop = box(radius * math.cos(angle), radius * math.sin(angle), size=[0.0001] * 3)
        plant, sweep = rig(rows, [stop])
        plant.data.qvel[:] = [70, 2]
        hit = self.crossing(plant, sweep, efforts)
        self.assertEqual(hit['code'], 'contact')
        self.assertIn('shape/Extend/0', hit['geoms'])
        self.assertAlmostEqual(hit['t'], u * plant.dt, delta=0.00006)

    def test_allowed_zero_depth_face_turning_about_its_normal(self):
        for free in (False, True):
            with self.subTest(free=free):
                row = link('Turn', box(3) if free else box(), joint='revolute')
                loads = {'Part': load(box())} if free else {}
                pair = ['obstacle/0', 'Part' if free else 'Turn']
                plant, sweep = rig([row], [box(z=0.002)], loads=loads, allow=[pair], max_penetration=0)
                plant.data.qvel[-1] = 120
                state = plant.step({'Turn': 0})
                self.assertIsNone(state['failure'])
                self.assertIsNone(sweep.advance())
                self.assertEqual(sweep.summary()['samples'], 0)

    def test_free_load_quaternion_and_full_turn_with_equal_endpoint_orientations(self):
        angle = 0.419
        stop = box(0.1 * math.cos(angle), 0.1 * math.sin(angle), size=[0.0002] * 3)
        for rotation in [2.2, math.tau]:
            # 对称负载的质心在自由关节原点，端部绕局部 z 轴旋转。
            rotor = load(box(-0.1, size=[0.0002] * 3), box(0.1, size=[0.0002] * 3))
            plant, sweep = rig([link('Park', box(3))], [stop], loads={'Rotor': rotor})
            plant.data.qvel[-1] = rotation / plant.dt
            hit = self.crossing(plant, sweep, {'Park': 0})
            self.assertEqual(hit['code'], 'contact')
            self.assertIn('load/Rotor/1', hit['geoms'])
            self.assertAlmostEqual(hit['t'], plant.dt * angle / rotation, delta=1.2e-5)

    def test_unproven_intervals_and_missing_steps_fail_closed(self):
        for key in ['_MAX_DEPTH', '_MAX_NODES']:
            plant, sweep = arc()
            plant.step({'Turn': 0})
            with patch.object(rigid_sweep, key, 0):
                hit = sweep.advance()
            self.assertEqual(hit['code'], 'ccd_unresolved')
            self.assertEqual(hit['interval'], [0, plant.dt])
            self.assertNotIn('depth', hit)
        plant, sweep = rig([link('X', box())], [box(2)])
        plant.step({'X': 0})
        plant.step({'X': 0})
        self.assertEqual(sweep.advance()['code'], 'ccd_unresolved')
        plant, sweep = rig([link('X', box())])
        plant.step({'X': 0})
        plant.data.qpos[0] = math.nan
        self.assertEqual(sweep.advance()['code'], 'ccd_unresolved')
        json.dumps(sweep.summary(), allow_nan=False)
        plant, sweep = rig([link('X', box(2))], loads={'Part': load(box())})
        plant.step({'X': 0})
        plant.data.qpos[-4:] = 0
        self.assertEqual(sweep.advance()['code'], 'ccd_unresolved')

    def test_thousands_of_real_steps_with_allowed_resting_contact(self):
        ground = box(z=-0.01, size=[2, 2, 0.02])
        cargo = load(box(size=[0.04] * 3), z=0.02)
        plant, sweep = rig([link('Park', box(3))], [ground], dt=0.001, gravity=[0, 0, -9.81],
                           loads={'Cargo': cargo}, allow=[['Cargo', 'obstacle/0']])
        for _ in range(3000):
            state = plant.step({'Park': 0})
            self.assertIsNone(state['failure'])
            self.assertIsNone(sweep.advance())
        self.assertTrue(state['contacts'])
        self.assertTrue(sweep.summary()['ok'])
        self.assertEqual(sweep.summary()['steps'], 3000)
        self.assertEqual(sweep.summary()['samples'], 0)
