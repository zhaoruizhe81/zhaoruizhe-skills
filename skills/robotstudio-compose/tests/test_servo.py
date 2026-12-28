"""以真实 Plant 回馈逐物理步验证伺服、纠偏、接触和保护，单步故障独立留证。"""

import json
import math
import sys
import unittest
from pathlib import Path

try:
    import mujoco
    import numpy
except ImportError:
    raise unittest.SkipTest('伺服实测需要 numpy 和 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.assembly import Assembly
from robotics.rigid import Plant
from robotics.servo import Loop


def example(case):
    return load(ROOT / 'examples' / 'servo' / f'{case}.json')


def build(row):
    a = Assembly(row['assembly'])
    plant = Plant(a, row['obstacles'], row['physics'])
    loop = Loop(plant, list(reversed(a.names)), row['servo'], row['sensors'])
    return plant, loop


def trial(row):
    plant, loop = build(row)
    state, trace = plant.state(), []
    for _ in range(row['steps']):
        out = loop.step(state, row['targets'])
        trace.append(out)
        if out['failure']:
            break
        state = plant.step(out['efforts'])
        if state['failure']:
            raise AssertionError(state['failure'])
    return state, trace


class Tracking(unittest.TestCase):
    def test_mass_scaled_slide_and_small_inertia_hinge_at_full_speed(self):
        row = example('align')
        row.update(servo={}, sensors={'Moment': dict(kind='torque', axis='Wrist')}, obstacles=[])
        links = row['assembly']['links']
        links.append(dict(links[0], id='Wrist', parent='Lift', joint='revolute',
                          origin=[0, 0, 0.1, 0, 0, 0], speed=2, limits=[-1, 1]))
        row['physics']['links']['Wrist'] = {'mass': 0.01}
        row['physics']['motors']['Wrist'] = {'limit': 0.1}
        plant, loop = build(row)
        state, peak = plant.state(), 0.0
        for i in range(400):
            target = dict(Lift=min(i, 160) * 0.0005, Wrist=-min(i, 160) * 0.002)
            before = plant.data.qpos.tolist(), plant.data.qvel.tolist(), plant.data.time
            out = loop.step(state, target)
            self.assertEqual(before, (plant.data.qpos.tolist(), plant.data.qvel.tolist(), plant.data.time))
            self.assertIsNone(out['failure'])
            self.assertEqual(out['samples']['Moment']['value'], state['effort']['Wrist'])
            peak = max(peak, abs(out['samples']['Moment']['value']))
            self.assertLessEqual(abs(out['efforts']['Lift']), 12)
            if i == 1:
                self.assertTrue(out['axes']['Lift']['saturated'])
            state = plant.step(out['efforts'])
            self.assertIsNone(state['failure'])
        self.assertGreater(peak, 0.0001)
        self.assertAlmostEqual(state['q']['Lift'], 0.08, places=8)
        self.assertAlmostEqual(state['q']['Wrist'], -0.32, places=8)
        self.assertAlmostEqual(state['effort']['Lift'], 0.21 * 9.81, places=8)

    def test_pid_integrates_only_when_not_pushing_into_saturation(self):
        row = example('press')
        row['servo']['axes']['Jaw'] = dict(kp=100, kd=0, ki=100, limit=0.15, i_limit=0.02)
        plant, loop = build(row)
        out = loop.step(plant.state(), {'Jaw': 0.004})
        self.assertEqual(out['efforts']['Jaw'], 0.15)
        self.assertEqual(out['axes']['Jaw']['integral'], 0)
        s = plant.step(out['efforts'])
        out = loop.step(s, {'Jaw': s['q']['Jaw'] + 0.0001})
        self.assertAlmostEqual(out['axes']['Jaw']['integral'], 1e-5)
        self.assertAlmostEqual(out['efforts']['Jaw'], 0.01001)
        out = loop.step(plant.step(out['efforts']), {'Jaw': -0.004})
        self.assertEqual(out['efforts']['Jaw'], -0.15)

    def test_visual_alignment_follows_moved_target_and_rate_limit(self):
        row = example('align')
        row['assembly']['links'][0]['axis'] = [1, 0, 0]
        row['sensors'] = {'Camera': dict(row['sensors']['Camera'], component='u')}
        rule = row['servo']['corrections'][0]
        rule.update(sensor='Camera', target=320, gain=0.01)
        row['steps'] = 650
        for x in (0.015, -0.015):
            row['obstacles'][0]['pose'][0] = x
            state, trace = trial(row)
            self.assertIsNone(trace[-1]['failure'])
            self.assertAlmostEqual(trace[-1]['samples']['Camera']['value'], 320, delta=0.002)
            self.assertAlmostEqual(state['q']['Lift'], x, delta=1e-6)
            offsets = [0] + [o['corrected']['Lift'] for o in trace]
            self.assertLessEqual(max(abs(x - y) for x, y in zip(offsets, offsets[1:])), 0.000100001)
        rule.update(mode='proportional', limit=0.001)
        row['steps'] = 20
        self.assertEqual(trial(row)[1][-1]['corrected']['Lift'], -0.001)


class Contact(unittest.TestCase):
    def test_force_feedback_and_biased_measurement_change_physical_reaction(self):
        row = example('press')
        for bias in (0, 0.5):
            row['sensors']['Contact']['bias'] = bias
            state, trace = trial(row)
            self.assertIsNone(trace[-1]['failure'])
            self.assertEqual(trace[0]['samples']['Contact']['value'], bias)
            self.assertTrue(state['contacts'])
            self.assertAlmostEqual(state['force']['Jaw'], -3 - bias, delta=0.002)
            self.assertAlmostEqual(trace[-1]['samples']['Motor']['value'], 3 + bias, delta=0.002)
            self.assertAlmostEqual(trace[-1]['samples']['Contact']['value'], -3, delta=0.002)

    def test_impedance_physical_and_virtual_inertia_at_same_wall(self):
        row = example('press')
        row['targets']['Jaw'] = 0.012
        spring = dict(mode='impedance', stiffness=500, damping=20)
        for options, first in [({}, 6), (dict(inertia=0.3, sensor='Contact'), 4)]:
            row['servo']['axes']['Jaw'] = dict(spring, **options)
            state, trace = trial(row)
            self.assertIsNone(trace[-1]['failure'])
            self.assertAlmostEqual(trace[0]['efforts']['Jaw'], first)
            self.assertAlmostEqual(state['force']['Jaw'], -3, delta=0.003)
            self.assertAlmostEqual(state['force']['Jaw'], 500 * (state['q']['Jaw'] - 0.012), places=7)

    def test_force_search_stops_without_a_wall(self):
        row = example('press')
        row['obstacles'] = []
        row['physics']['allow'] = []
        row['servo']['axes']['Jaw']['travel'] = 0.002
        state, trace = trial(row)
        self.assertEqual(trace[-1]['failure']['code'], 'force_travel')
        self.assertEqual(trace[-1]['efforts']['Jaw'], 0)
        self.assertGreater(state['q']['Jaw'], 0.002)
        self.assertLess(state['q']['Jaw'], 0.0022)

    def test_last_step_travel_is_read_only_and_next_step_latches_same_failure(self):
        row = example('press')
        row['servo']['axes']['Jaw']['travel'] = 1e-5
        plant, loop = build(row)
        out = loop.step(plant.state(), row['targets'])
        self.assertIsNone(out['failure'])
        state = plant.step(out['efforts'])
        self.assertIsNone(state['failure'])
        self.assertAlmostEqual(state['q']['Jaw'], 18.18e-6, places=12)
        expected = dict(code='force_travel', reason='Jaw 力控超过允许搜索行程', axis='Jaw',
                        t=0.001, actual=state['q']['Jaw'], limit=1e-5)
        for _ in range(2):
            self.assertEqual(loop.check_travel(state, out['targets']), expected)
            self.assertEqual(loop.bank.tick, 1)
            self.assertEqual(loop.last_t, 0)
            self.assertIsNone(loop.failure)
            self.assertEqual(loop.recovery, out['recovery'])
            self.assertEqual(loop.axes['Jaw'].integral, out['axes']['Jaw']['integral'])
        self.assertIsNone(loop.check_travel(state, state['q']))
        stopped = loop.step(state, row['targets'])
        self.assertEqual(stopped['failure'], expected)
        self.assertEqual(stopped['efforts'], {'Jaw': 0.0})
        self.assertEqual(stopped['recovery']['state'], 'stopped')
        self.assertEqual(loop.step(state, state['q'])['failure'], expected)

    def test_travel_uses_absolute_offset_and_allows_exact_limit(self):
        row = example('press')
        plant, loop = build(row)
        limit = row['servo']['axes']['Jaw']['travel']
        state = plant.state()
        for sign in (-1, 1):
            self.assertIsNone(loop.check_travel(state, {'Jaw': sign * limit}))
            outside = math.nextafter(limit, math.inf)
            failure = loop.check_travel(state, {'Jaw': sign * outside})
            self.assertEqual((failure['actual'], failure['limit']), (outside, limit))
        row['servo']['axes']['Jaw'] = dict(mode='impedance', stiffness=500, damping=20)
        plant, loop = build(row)
        self.assertIsNone(loop.check_travel(plant.state(), {'Jaw': 0.02}))


class Supervision(unittest.TestCase):
    def test_delayed_distance_hold_recovery_and_replay(self):
        row = example('align')
        state, trace = trial(row)
        self.assertEqual((state, trace), trial(row))
        json.dumps(trace, allow_nan=False)
        self.assertTrue(trace[0]['recovering'])
        self.assertEqual(trace[0]['recovery']['state'], 'warming')
        self.assertEqual(trace[2]['recovery']['attempts'], 0)
        self.assertTrue(trace[121]['samples']['Gap']['valid'])
        self.assertEqual(trace[122]['samples']['Gap']['seq'], 120)
        self.assertEqual(trace[122]['corrected'], trace[124]['corrected'])
        self.assertEqual(trace[124]['axes']['Lift']['mode'], 'hold')
        self.assertEqual(trace[124]['recovery'], dict(state='recovering', attempts=1, steps=3))
        self.assertFalse(trace[125]['recovering'])
        self.assertIn('recovered', [e['code'] for e in trace[125]['events']])
        self.assertIsNone(trace[-1]['failure'])
        self.assertAlmostEqual(state['q']['Lift'], 0.03, delta=1e-5)
        self.assertAlmostEqual(trace[-1]['samples']['Gap']['value'], 0.2, delta=1e-4)

    def test_terminal_hold_timeout_and_attempt_budget(self):
        row = example('align')
        row['steps'] = 124
        end = trial(row)[1][-1]
        self.assertTrue(end['recovering'])
        self.assertIsNone(end['failure'])
        row['steps'] = 200
        row['servo']['recovery']['steps'] = 2
        end = trial(row)[1][-1]
        self.assertEqual(end['failure']['code'], 'recovery_timeout')
        self.assertAlmostEqual(end['failure']['t'], 0.124)
        row['servo']['recovery']['steps'] = 3
        row['sensors']['Gap']['faults'].append(dict(kind='stuck', start=130, steps=1))
        end = trial(row)[1][-1]
        self.assertEqual(end['failure']['code'], 'recovery_limit')
        self.assertAlmostEqual(end['failure']['t'], 0.132)
        self.assertEqual(end['efforts'], {'Lift': 0.0})

    def test_stale_feedback_stops_and_diagnosis_only_may_drop(self):
        row = example('press')
        row['sensors']['Motor'].update(required=False, faults=[dict(kind='drop', start=0, steps=3)])
        row['sensors']['Contact'].update(delay=1, max_age=0.0005)
        plant, loop = build(row)
        start = loop.step(plant.state(), row['targets'])
        self.assertIsNone(start['failure'])
        self.assertEqual(start['samples']['Motor']['status'], 'drop')
        end = loop.step(plant.step(start['efforts']), row['targets'])
        self.assertEqual(end['samples']['Contact']['status'], 'stale')
        self.assertEqual(end['failure']['sensors'], ['Contact'])
        self.assertEqual(end['failure']['code'], 'sensor_failure')
        self.assertFalse(loop.recovering)
        self.assertEqual(loop.step(plant.state(), row['targets'])['failure'], end['failure'])
        self.assertEqual(end['efforts']['Jaw'], 0)

    def test_invalid_measurement_clock_and_plant_fault_latch(self):
        for case in ('servo_input', 'clock', 'contact'):
            plant, loop = build(example('press'))
            state = plant.state()
            if case == 'clock':
                loop.step(state, {'Jaw': 0})
            elif case == 'contact':
                state['failure'] = dict(code='contact', reason='碰撞', t=0, a='Jaw', b='obstacle/0')
            else:
                state['q']['Jaw'] = math.inf
            out = loop.step(state, {'Jaw': 0})
            self.assertEqual(out['failure']['code'], case)
            self.assertEqual(out['efforts'], {'Jaw': 0.0})
            json.dumps(out, allow_nan=False)

    def test_reject_bad_bindings_and_gains_before_motion(self):
        row = example('press')
        plant, _ = build(row)
        force = row['servo']['axes']['Jaw']
        for config in [dict(mode='other'), dict(limit=0), dict(kd=True), dict(kp=math.inf),
                       dict(force, sensor='Motor'), dict(force, sensor='Missing'), dict(force, travel=-1),
                       dict(mode='impedance', stiffness=1, damping=1, inertia=0.2)]:
            with self.subTest(config=config), self.assertRaises(ValueError):
                Loop(plant, ['Jaw'], {'axes': {'Jaw': config}}, row['sensors'])
        row['sensors']['Contact']['required'] = False
        with self.assertRaisesRegex(ValueError, 'required'):
            build(row)
        row = example('align')
        row['servo']['corrections'][0]['rate'] = 0
        with self.assertRaisesRegex(ValueError, 'rate'):
            build(row)
