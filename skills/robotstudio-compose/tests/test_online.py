"""逐步对照原参考、可见标量、实际下发参考和刚体积分结果。"""

import json
import math
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

try:
    import mujoco
    import numpy as np
except ImportError:
    raise unittest.SkipTest('在线规划实测需要 numpy 与 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT)]
from examples.online.probe import cases, pulse
from planning import load
from robotics import coupled
from robotics.online_path import Window
from robotics.project import put

PLANS = ROOT / 'examples/online'


def crossing():
    return load(PLANS / 'crossing.json')


def execute(spec):
    experiment = coupled.Experiment(spec, PLANS)
    rows = []
    result = experiment.execute(lambda b: rows.append(json.loads(b)))
    return result, rows


def separation(row, part='Part'):
    state = row['state']
    return math.dist(state['tools']['Tip'][:2], state['loads'][part][:2]) - 0.022


class Archive(unittest.TestCase):
    def replay(self, name):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'run'
            plan = PLANS / f'{name}.json'
            if not plan.exists():
                plan = Path(folder) / f'{name}.json'
                put(plan, dict(cases())[name])
            result = coupled.run(plan, out)
            self.assertEqual(coupled.audit(plan, out), dict(result, reproduced=True))
            with (out / 'steps.jsonl').open('rb') as fp:
                trace = [json.loads(line) for line in fp]
            stop = out / 'stop.json'
            return result, trace, load(stop) if stop.exists() else None

    def test_crossing_predicts_before_contact_and_rejoins_after_the_line(self):
        result, rows, stop = self.replay('crossing')
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertIsNone(stop)
        self.assertTrue(result['sweep']['ok'])
        self.assertEqual(result['sweep']['steps'], len(rows) - 1)
        self.assertGreater(min(map(separation, rows)), 0.007)
        self.assertLess(rows[-1]['state']['loads']['Part'][1], -0.1)
        self.assertGreater(max(r['state']['q']['Cross'] for r in rows), 0.009)
        self.assertAlmostEqual(rows[-1]['state']['q']['Rail'], 0.3, delta=0.0001)
        line = next(m for m in result['motion'] if m['op'] == 'line')
        self.assertTrue(line['ok'])
        self.assertLess(line['tool']['peak'], 0.0015)
        self.assertLess(rows[line['end']]['state']['q']['Rail'], 0.28)

        previous = [0, 0]
        turns = []
        for before, after in zip(rows, rows[1:]):
            cmd, state = after['command'], after['state']
            info = cmd['online']
            self.assertEqual(cmd['t'], before['state']['t'])
            self.assertEqual(info['measured'], before['state']['tools']['Tip'][:2])
            self.assertEqual(info['start'], previous)
            self.assertEqual(cmd['targets']['Cross'], 0.0)
            actual = state['tools']['Tip'][:2]
            next_ref = [cmd['corrected'][k] for k in ('Rail', 'Cross')]
            self.assertLessEqual(math.dist(next_ref, previous), 0.00032000001)
            self.assertLess(math.dist(actual, next_ref), 0.0015)
            self.assertEqual(cmd['efforts'], state['effort'])
            if cmd['recovering']:
                self.assertEqual(next_ref, previous)
            else:
                path = info['path']
                for a, b, v in zip(previous, next_ref, path['velocity']):
                    self.assertAlmostEqual(a + v * 0.001, b)
                if info['mode'] == 'detour':
                    self.assertLess(path['direct']['margin'], 0)
                    self.assertGreaterEqual(path['selected']['margin'], 0)
                    self.assertGreater(path['candidates'], 2)
                    turns.append(path)
            previous = next_ref
        self.assertGreater(len(turns), 50)
        self.assertGreater(len({tuple(p['velocity']) for p in turns}), 5)
        self.assertGreater(turns[0]['direct']['at'], 0.05)

        commands = [row['command'] for row in rows[1:]]
        faulty = commands[182]
        self.assertEqual(faulty['samples']['U']['seq'], 180)
        self.assertEqual(faulty['samples']['U']['status'], 'ok')
        self.assertTrue(faulty['samples']['U']['valid'])
        self.assertEqual(faulty['online']['diagnosis']['code'], 'vision_jump')
        # 真值投影未移位，反投影必须使用当时收到的三个带噪标量。
        u, v, depth = [faulty['samples'][key]['value'] for key in ('U', 'V', 'Depth')]
        f = 240 / math.tan(math.pi / 6)
        observed = [(u - 320) * depth / f + 0.14, (v - 240) * depth / f, depth - 0.65]
        self.assertLess(math.dist(observed, faulty['online']['tracks']['Part']['xyz']), 1e-12)
        self.assertGreater(math.dist(observed, rows[180]['state']['loads']['Part'][:3]), 0.05)
        self.assertTrue(all(c['recovering'] for c in commands[182:196]))
        self.assertEqual([c['online']['healthy'] for c in commands[194:197]], [1, 2, 3])
        self.assertFalse(commands[196]['recovering'])
        self.assertEqual(commands[196]['online']['resolved']['code'], 'vision_jump')
        self.assertIn('recovered', [e['code'] for e in commands[196]['events']])

    def test_without_replanning_same_physical_setup_hits_the_part(self):
        result, rows, stop = self.replay('straight')
        self.assertIsNone(stop)
        self.assertEqual(result['first_unmet']['code'], 'contact')
        self.assertEqual(set(result['first_unmet']['geoms']), {'shape/Cross/0', 'load/Part/0'})
        self.assertFalse(result['sweep']['ok'])
        self.assertEqual(rows[-1]['state']['failure']['code'], 'contact')
        self.assertTrue(all('online' not in r['command'] for r in rows[1:]))

    def test_persistent_silent_fault_and_saturated_drive_stop_before_next_step(self):
        for case, cause in [('persistent', 'vision_jump'), ('weak', 'tracking_error')]:
            with self.subTest(case=case):
                result, rows, stop = self.replay(case)
                self.assertEqual(stop['failure'], result['first_unmet'])
                self.assertEqual(stop['failure']['code'], 'recovery_timeout')
                self.assertEqual(stop['online']['diagnosis']['code'], cause)
                self.assertEqual(stop['recovery']['steps'], 35)
                self.assertEqual(stop['efforts'], dict(Rail=0, Cross=0))
                self.assertEqual(stop['t'], rows[-1]['state']['t'])
                self.assertTrue(all(r['command']['recovering'] for r in rows[-35:]))
                self.assertFalse(rows[-36]['command']['recovering'])
                if case == 'weak':
                    self.assertTrue(rows[-36]['command']['axes']['Rail']['saturated'])
                    self.assertLess(rows[-1]['state']['q']['Rail'], 0.00001)
                else:
                    self.assertEqual(result['steps'], 217)
                    self.assertTrue(stop['samples']['U']['valid'])

    def test_follow_rotated_slides_during_delay_with_actual_three_axis_motion(self):
        result, rows, stop = self.replay('follow')
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertIsNone(stop)
        axes = {a['axis']: a for m in result['motion'] for a in m['axes']}
        self.assertEqual(set(axes), {'Rail', 'Cross', 'Lift'})
        for key, axis in axes.items():
            self.assertGreater(axis['measured'], 0.015)
            peak = max(abs(r['state']['q'][key] - r['command']['corrected'][key]) for r in rows[1:])
            self.assertAlmostEqual(axis['peak'], peak)
        for r in rows[-100:]:
            state, cmd = r['state'], r['command']
            self.assertEqual(cmd['targets'], dict(Rail=0, Cross=0, Lift=0))
            x, y, z = state['loads']['Part'][:3]
            self.assertLess(math.dist([x, y, z + 0.06], state['tools']['Tip'][:3]), 0.0001)
        idle, no_motion = execute(dict(cases())['idle'])
        self.assertFalse(idle['ok'])
        self.assertGreater(math.dist(no_motion[-1]['state']['tools']['Tip'][:3],
                                     rows[-1]['state']['tools']['Tip'][:3]), 0.09)


class Disturbance(unittest.TestCase):
    def test_unannounced_opposite_force_has_identical_prefix_until_delayed_reading(self):
        runs = []
        for force in (0.126, -0.126):
            rows = []
            result = pulse(force, write=lambda b: rows.append(json.loads(b)))
            self.assertTrue(result['ok'], result['first_unmet'])
            self.assertGreater(result['min_gap'], 0.007)
            self.assertTrue(result['sweep']['ok'])
            runs.append(rows)
        pairs = list(zip(*runs))
        self.assertNotEqual(pairs[291][0]['state']['loads'], pairs[291][1]['state']['loads'])
        for left, right in pairs[1:294]:
            self.assertEqual(left['command'], right['command'])
        left, right = (row['command'] for row in pairs[294])
        self.assertEqual(left['samples']['V']['seq'], 291)
        self.assertNotEqual(left['samples']['V']['value'], right['samples']['V']['value'])
        self.assertGreater(max(row['state']['q']['Cross'] for row in runs[1]), 0.015)
        self.assertLess(min(row['state']['q']['Cross'] for row in runs[0]), -0.015)
        self.assertTrue(all(a['command']['targets'] == b['command']['targets'] for a, b in pairs[1:]))
        self.assertTrue(any(a['command']['corrected'] != b['command']['corrected'] for a, b in pairs[294:]))

    def test_mechanical_disturbance_recovers_only_after_position_error_shrinks(self):
        rows = []
        result = pulse(-18, rail=True, write=lambda b: rows.append(json.loads(b)))
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(result['recovery']['attempts'], 1)
        hold = [r['command'] for r in rows[1:] if r['command']['recovery']['state'] == 'recovering']
        self.assertEqual(hold[0]['online']['diagnosis']['code'], 'tracking_error')
        self.assertGreater(hold[0]['online']['error'], 0.0015)
        self.assertLess(hold[-1]['online']['error'], 0.00075)
        self.assertEqual(len({c['corrected']['Rail'] for c in hold}), 1)
        self.assertGreater(result['final']['Rail'], 0.299)

    def test_two_visible_moving_obstacles_and_reversed_gravity(self):
        raw = crossing()
        other = deepcopy(raw['physics']['loads']['Part'])
        other['pose'][:2] = [0.236, 0.121]
        raw['physics']['loads']['Other'] = other
        for key in ('U', 'V', 'Depth'):
            raw['sensors']['B' + key] = dict(raw['sensors'][key], target='load/Other/0', faults=[])
        raw['servo']['online']['obstacles']['Other'] = dict(channels=['BU', 'BV', 'BDepth'],
                                                           clearance=0.029, max_speed=0.75)
        result, rows = execute(raw)
        self.assertTrue(result['ok'], result['first_unmet'])
        threats = {e['direct']['obstacle'] for e in result['events'] if e.get('mode') == 'detour'}
        self.assertEqual(threats, {'Part', 'Other'})
        for part in threats:
            self.assertGreater(min(separation(r, part) for r in rows), 0.007)
        reverse, rows = execute(dict(cases())['reverse'])
        self.assertTrue(reverse['ok'], reverse['first_unmet'])
        self.assertLess(min(r['state']['q']['Cross'] for r in rows), -0.009)

    def test_blocked_workspace_and_early_end_do_not_pass(self):
        variants = dict(cases())
        blocked, _ = execute(variants['blocked'])
        self.assertEqual(blocked['first_unmet']['code'], 'recovery_timeout')
        self.assertIn(blocked['first_unmet']['diagnosis']['code'], ('no_progress', 'blocked'))
        self.assertTrue(blocked['sweep']['ok'])
        early, _ = execute(variants['early'])
        self.assertEqual(early['first_unmet']['code'], 'online_incomplete')
        self.assertGreater(early['first_unmet']['actual'], 0.04)
        self.assertTrue(all(m['ok'] for m in early['motion']))


class Boundaries(unittest.TestCase):
    def test_three_dimensional_interior_minimum_and_motion_after_arrival(self):
        planner = Window(0.001, [(-0.2, 0.2)] * 3, 1, 0.1)
        zero, goal = np.zeros(3), np.array([0.1, 0, 0])
        point = np.array([0.05, 0, 0])
        step, path = planner.route(zero, zero, goal, [('Mid', point, zero, 0.01)])
        self.assertEqual(path['kind'], 'detour')
        self.assertAlmostEqual(path['direct']['at'], 0.05)
        self.assertAlmostEqual(path['direct']['margin'], -0.01)
        self.assertGreater(np.linalg.norm(step[1:]), 0)
        # 20 ms 已到点，80 ms 时障碍才穿过终点。只检查移动段会漏掉。
        position, rate = np.array([0.02, 0, 0.08]), np.array([0, 0, -1])
        step, path = planner.route(zero, zero, goal / 5, [('Late', position, rate, 0.008)])
        self.assertEqual(path['kind'], 'detour')
        self.assertAlmostEqual(path['direct']['at'], 0.08)
        self.assertAlmostEqual(path['direct']['margin'], -0.008)
        self.assertGreaterEqual(path['selected']['margin'], 0)

    def test_lost_channel_requalifies_and_does_not_reset_the_attempt_budget(self):
        raw = crossing()
        raw['servo']['recovery'] = dict(steps=12, attempts=1)
        raw['sensors']['U']['faults'] = [dict(kind='drop', start=4, steps=2),
                                         dict(kind='stuck', start=7, steps=1),
                                         dict(kind='drop', start=14, steps=1)]
        exp = coupled.Experiment(raw, PLANS)
        state = exp.plant.state()
        commands = []
        for _ in range(17):
            cmd = exp.loop.step(state, dict(Rail=0, Cross=0))
            commands.append(cmd)
            if cmd['failure']:
                break
            state = exp.plant.step(cmd['efforts'])
        self.assertEqual(commands[6]['online']['diagnosis']['code'], 'sensor_drop')
        self.assertEqual(commands[8]['online']['healthy'], 1)
        self.assertEqual(commands[9]['online']['diagnosis']['code'], 'sensor_stuck')
        self.assertEqual(commands[9]['recovery']['steps'], 4)
        self.assertTrue(commands[11]['recovering'])
        self.assertFalse(commands[12]['recovering'])
        self.assertEqual(commands[16]['failure']['code'], 'recovery_limit')
        again = exp.loop.step(state, dict(Rail=0.2, Cross=0))
        self.assertEqual(again['failure'], commands[16]['failure'])
        self.assertEqual(again['efforts'], dict(Rail=0, Cross=0))
        self.assertEqual(exp.loop.bank.tick, 17)

    def test_outside_view_unreachable_tracking_and_stale_data(self):
        for code in ['sensor_out_of_view', 'unreachable', 'vision_bounds', 'sensor_stale']:
            with self.subTest(code=code):
                raw = load(PLANS / 'follow.json')
                raw['servo'].pop('recovery')
                if code == 'sensor_out_of_view':
                    raw['physics']['loads']['Part']['pose'][0] = 1
                elif code == 'unreachable':
                    raw['servo']['online']['target']['offset'][0] = 1
                elif code == 'vision_bounds':
                    raw['sensors']['Depth']['bias'] = -1
                else:
                    raw['sensors']['Depth']['max_age'] = 0.001
                result, rows = execute(raw)
                self.assertEqual(result['first_unmet']['diagnosis']['code'], code)
                self.assertEqual(result['steps'], 2)
                self.assertTrue(all(r['command']['recovering'] for r in rows[1:]))

    def test_initial_calibration_bias_cannot_be_inferred_from_subsequent_innovations(self):
        raw = crossing()
        raw['sensors']['V']['bias'] = 60
        result, _ = execute(raw)
        self.assertEqual(result['first_unmet']['code'], 'contact')
        self.assertFalse(result['sweep']['ok'])

    def test_reject_invalid_camera_group_chain_and_unbounded_parameters(self):
        for field, value in [('tool', 'Missing'), ('axes', ['Rail', 'Rail']), ('axes', ['Rail']),
                             ('speed', 0.6), ('horizon', 0.0001), ('innovation', 0), ('confirm', True),
                             ('obstacles', {}), ('tracking', -1), ('tolerance', 0)]:
            raw = crossing()
            raw['servo']['online'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                coupled.validate(raw, PLANS)
        for extra in [dict(pose=[0] * 6), dict(delay=3), dict(component='depth'), dict(required=False),
                      dict(faults=[dict(kind='offset', start=10, steps=1)]),
                      dict(faults=[dict(kind='drop', start=10, steps=1, value=1)])]:
            raw = crossing()
            raw['sensors']['U'].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                coupled.validate(raw, PLANS)
        raw = crossing()
        raw['mechanism']['assembly']['links'][1]['axis'] = [1, 0, 0]
        with self.assertRaisesRegex(ValueError, '正交'):
            coupled.validate(raw, PLANS)
        raw = crossing()
        raw['servo']['corrections'] = [dict(axis='Rail', sensor='U', target=320, gain=1, limit=1, rate=1)]
        with self.assertRaisesRegex(ValueError, 'corrections'):
            coupled.validate(raw, PLANS)
