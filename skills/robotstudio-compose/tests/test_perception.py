"""用刚体场景验证首交点、针孔投影、负载运动和延迟包的采样时间。"""

import json
import math
import sys
import unittest
from pathlib import Path

try:
    import mujoco
    import numpy
except ImportError:
    raise unittest.SkipTest('传感器实测需要 numpy 和 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.assembly import Assembly
from robotics.perception import Bank
from robotics.rigid import Plant


def box(x, y, z, size=0.04):
    return dict(kind='box', pose=[x, y, z, 0, 0, 0], size=[size] * 3)


def scene(*obstacles, loads=None):
    row = load(ROOT / 'examples/servo/align.json')
    row['physics']['loads'] = loads or {}
    return Plant(Assembly(row['assembly']), list(obstacles), row['physics'])


class Geometry(unittest.TestCase):
    def test_perspective_and_local_rotation(self):
        plant = scene(box(0.05, 0.025, 0.28))
        camera = dict(kind='vision', tool='TCP', target='obstacle/0', fovy=math.pi / 2)
        rolled = dict(camera, pose=[0, 0, 0, 0, 0, math.pi / 2], component='v')
        rows = Bank(plant, {'A': camera, 'B': rolled}).sample(plant.state())
        self.assertAlmostEqual(rows['A']['value'], 368)
        self.assertAlmostEqual(rows['A']['projection']['v'], 264)
        self.assertAlmostEqual(rows['B']['projection']['u'], 344)
        self.assertAlmostEqual(rows['B']['value'], 192)
        self.assertAlmostEqual(rows['B']['projection']['depth'], 0.25)
        json.dumps(rows, allow_nan=False)

    def test_first_surface_occludes_both_sensors_even_inside_blind_zone(self):
        plant = scene(box(0, 0, 0.28), box(0, 0, 0.13))
        ray = dict(kind='distance', tool='TCP')
        rows = Bank(plant, {
            'Range': ray, 'Short': dict(ray, range=[0.1, 1]),
            'Target': dict(ray, target='obstacle/0'),
            'Eye': dict(kind='vision', tool='TCP', target='obstacle/0'),
        }).sample(plant.state())
        self.assertAlmostEqual(rows['Range']['value'], 0.08)
        self.assertEqual(rows['Short']['status'], 'out_of_range')
        for key in ('Target', 'Eye'):
            self.assertEqual(rows[key]['status'], 'occluded')
            self.assertEqual(rows[key]['hit'], 'obstacle/1')
            self.assertFalse(rows[key]['valid'])
            self.assertIsNone(rows[key]['value'])
            self.assertNotIn('projection', rows[key])

    def test_miss_behind_outside_image_and_cylinder(self):
        cylinder = dict(kind='cylinder', pose=[0.12, 0, 0.03, 0, 0, 0], size=[0.02, 0.1])
        plant = scene(box(1, 0, 0.28), box(0, 0, -0.28), cylinder)
        rows = Bank(plant, {
            'Wide': dict(kind='vision', tool='TCP', target='obstacle/0'),
            'Behind': dict(kind='vision', tool='TCP', target='obstacle/1'),
            'Miss': dict(kind='distance', tool='TCP'),
            'Right': dict(kind='distance', tool='TCP', pose=[0, 0, 0, 0, math.pi / 2, 0]),
        }).sample(plant.state())
        self.assertEqual(rows['Wide']['status'], 'out_of_view')
        self.assertEqual(rows['Behind']['status'], 'out_of_range')
        self.assertEqual(rows['Miss']['status'], 'no_hit')
        self.assertAlmostEqual(rows['Right']['value'], 0.1)
        self.assertEqual(rows['Right']['hit'], 'obstacle/2')

    def test_free_load_falls_in_front_of_camera(self):
        load = dict(mass=0.1, pose=[0, 0, 0.3, 0, 0, 0], shapes=[box(0, 0, 0)])
        plant = scene(loads={'Part': load})
        sensors = Bank(plant, {
            'Eye': dict(kind='vision', tool='TCP', target='load/Part/0', component='depth'),
            'Ray': dict(kind='distance', tool='TCP'),
        })
        state = plant.state()
        for tick in range(21):
            if tick:
                state = plant.step(state['bias'])
            reading = sensors.sample(state)
            depth = 0.27 - 9.81 * plant.dt**2 * tick * (tick + 1) / 2
            self.assertAlmostEqual(reading['Eye']['value'], depth, places=10)
            self.assertAlmostEqual(reading['Ray']['value'], depth - 0.02, places=10)
            self.assertEqual(reading['Ray']['hit'], 'load/Part/0')


class Acquisition(unittest.TestCase):
    def test_delay_stuck_noise_replay_and_independent_streams(self):
        plant = scene()
        sensor = dict(kind='position', axis='Lift', delay=2, noise=0.01, seed=17)
        faults = [dict(kind='stuck', start=2, steps=2), dict(kind='drop', start=4, steps=1)]
        bank = Bank(plant, {'X': dict(sensor, faults=faults)})
        control = Bank(plant, {'Other': sensor, 'X': sensor, 'Y': dict(sensor, seed=18)})
        replay = Bank(plant, {'X': dict(sensor, faults=faults)})
        rows, baseline = [], []
        state = plant.state()
        for _ in range(9):
            packet = bank.sample(state)['X']
            self.assertEqual(packet, replay.sample(state)['X'])
            rows.append(packet)
            baseline.append(control.sample(state))
            state = plant.step(state['bias'])
        self.assertEqual([r['status'] for r in rows],
                         ['warming', 'warming', 'ok', 'ok', 'stuck', 'stuck', 'drop', 'ok', 'ok'])
        self.assertAlmostEqual(rows[2]['age'], 0.002)
        self.assertEqual(rows[2], baseline[2]['X'])
        self.assertNotEqual(rows[2]['value'], baseline[2]['Other']['value'])
        self.assertNotEqual(rows[2]['value'], baseline[2]['Y']['value'])
        self.assertEqual(rows[5]['seq'], 1)
        self.assertAlmostEqual(rows[5]['age'], 0.004)
        self.assertEqual(rows[5]['value'], rows[3]['value'])
        self.assertFalse(rows[5]['valid'])
        self.assertIsNone(rows[6]['value'])
        self.assertEqual(rows[7], baseline[7]['X'])

    def test_reject_malformed_sensor_and_unknown_references(self):
        plant = scene(box(0, 0, 0.2))
        camera = dict(kind='vision', target='obstacle/0')
        bad = dict(kind='stuck', start=0, steps=3)
        for row in [None, dict(kind='other'), dict(kind='torque', axis='Lift'),
                    dict(kind='force', axis='Typo'), dict(camera, target='Typo'),
                    dict(camera, tool='Typo'), dict(camera, noise=-1), dict(camera, size=[10, 0]),
                    dict(camera, component='x'), dict(camera, delay=True), dict(camera, fovy=math.pi),
                    dict(camera, seed=1.5), dict(camera, range=[1, 0]), dict(camera, pose=[0] * 3),
                    dict(camera, faults=[bad, bad]), dict(camera, faults=[dict(bad, kind='typo')]),
                    dict(camera, required=1), dict(camera, axis='Lift'), dict(camera, bias=math.nan)]:
            with self.subTest(row=row), self.assertRaises(ValueError):
                Bank(plant, {'A': row})
