"""三轴结构、空程、控制和工艺参数共用预算，按原题复核。"""

import json
import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from planning import load

if find_spec('numpy'):
    from robotics import controller, machine, synthesis


def narrow(**changes):
    task = {
        'version': 1,
        'name': 'ProbeHold',
        'workspace': {'min': [-1, -1, 0], 'max': [1, 1, 1]},
        'targets': [{'at': [0.2] * 3, 'pulse': {'signal': 'Measure', 'seconds': 0.15}, 'dwell': 0.1}],
        'speed': {'linear': 0.2, 'tcp': 0.1, 'angular': 1.2},
        'dt': 0.05,
        'cycle': 0.5,
        'budget': 128,
    }
    return {**task, **changes}


def example(key='optimize'):
    return load(ROOT / 'examples' / 'synthesis' / f'{key}.json')


def solve(spec, backend='kinematic'):
    return synthesis.design(spec, lambda p: machine.evaluate_candidate(spec, p, backend))


def replay(spec, plan):
    a, p = controller.prepare(plan, {})
    trace = controller.execute(a, p)
    return trace, synthesis.independent(spec, trace, p)


@unittest.skipUnless(find_spec('numpy'), '三轴搜索需要 NumPy')
class Optimization(unittest.TestCase):
    def winner(self, search):
        self.assertTrue(search['ok'], search['first_unmet'])
        rows = search['candidates']
        best = min((r['score']['total'], i) for i, r in enumerate(rows) if r['ok'])[1]
        self.assertEqual(best, search['selected'])
        self.assertEqual([i for i, r in enumerate(rows) if r['decision'] == 'selected'], [best])
        return rows[best]

    def check_accounting(self, search):
        self.assertEqual(search, json.loads(json.dumps(search, allow_nan=False)))
        rows, details = search['candidates'], search['optimization']
        structures, profiles = details['structures'], details['profiles']
        self.assertLessEqual(len(rows), search['budget'])
        self.assertEqual(search['evaluated'], sum(row['evaluated'] for row in rows))
        self.assertEqual(details['combinations'], len(structures) * len(profiles))
        self.assertEqual(details['pruned'], sum(s['pruned'] for s in structures))
        self.assertEqual(search['available'], details['combinations'] - details['pruned'])
        self.assertEqual(details['remaining'], search['available'] - len(rows))
        self.assertEqual(search['complete'], details['remaining'] == 0)
        for index, structure in enumerate(structures):
            tested = [r['profile'] for r in rows if r['structure'] == index]
            self.assertEqual(tested, list(range(structure['tried'])))
        for row in rows:
            structure = structures[row['structure']]
            for key in ('topology', 'base', 'route'):
                self.assertEqual(row[key], structure[key])
            if not row['ok']:
                self.assertIsNone(row['score'])
                self.assertTrue(row['first_unmet'])
            if not row['evaluated']:
                self.assertIsNone(row['plan'])
                self.assertEqual(structure['pruned'], len(profiles) - 1)

    def test_narrow_recovers_without_changing_task_machine_or_checks(self):
        spec = narrow()
        search = solve(spec)
        self.assertEqual(spec, narrow())
        self.check_accounting(search)
        self.assertEqual(search['optimization']['strategy'], 'pulse_recovery')
        self.assertEqual((search['available'], search['evaluated'], search['selected']), (43, 42, 22))
        self.assertTrue(search['complete'])
        rows = search['candidates']
        self.assertFalse(any(r['ok'] for r in rows[:22]))
        self.assertEqual(rows[0]['first_unmet']['action']['signal'], 'CycleDone')
        plan = self.winner(search)['plan']
        expected = deepcopy(rows[0]['plan'])
        expected['program']['Process'][2]['seconds'] = 0.10
        self.assertEqual(plan, expected)
        trace, proof = replay(spec, plan)
        self.assertTrue(proof['ok'], proof)
        checks = {c['kind']: c for c in proof['checks']}
        self.assertEqual((checks['pulse']['start'], checks['pulse']['end']), (0.20, 0.35))
        self.assertEqual((checks['dwell']['start'], checks['dwell']['end']), (0.35, 0.45))
        self.assertEqual(checks['done']['t'], 0.50)
        trace['frames'][6]['signals']['Measure'] = False
        failed = synthesis.independent(spec, trace, plan)
        self.assertIn('脉冲过短', failed['first_unmet']['reason'])

    def test_budget_exhaustion_and_finite_search_preserve_all_diagnostics(self):
        old = solve(narrow(cycle=0.55, budget=1))
        self.assertNotIn('optimization', old)
        self.assertEqual(self.winner(old)['duration'], 0.55)
        short = solve(narrow(budget=22))
        self.check_accounting(short)
        self.assertEqual(short['first_unmet']['reason'], 'budget_exhausted')
        self.assertEqual(short['optimization']['remaining'], 21)
        short['optimization']['profiles'][1]['speed_factor'] = 0.5
        retry = solve(narrow(budget=23))
        self.assertEqual(self.winner(retry)['duration'], 0.50)
        self.assertEqual(retry['optimization']['remaining'], 20)
        late = solve(narrow(cycle=0.45))
        self.check_accounting(late)
        self.assertEqual(late['first_unmet']['reason'], 'no_solution')
        self.assertIsNone(late['selected'])
        self.assertTrue(late['complete'])

    def test_one_tick_and_uneven_pulses_use_the_observed_falling_edge(self):
        spec = narrow(cycle=3, budget=1, optimization={})
        spec['targets'] = [
            {'at': [x, 0.2, 0.2], 'pulse': {'signal': 'Measure', 'seconds': width}, 'dwell': 0.051}
            for x, width in ((0.2, 1e-6), (0.22, 0.05), (0.24, 0.151))
        ]
        plan = self.winner(solve(spec))['plan']
        self.assertTrue(all(s.get('seconds', 1) > 0 for s in plan['program']['Process']))
        trace, proof = replay(spec, plan)
        self.assertTrue(proof['ok'], proof)
        pulses = [round(c['seconds'], 8) for c in proof['checks'] if c['kind'] == 'pulse']
        self.assertEqual(pulses, [0.05, 0.05, 0.20])
        dwell = [round(c['end'] - c['start'], 8) for c in proof['checks'] if c['kind'] == 'dwell']
        self.assertEqual(dwell, [0.10] * 3)
        spec['targets'][1]['dwell'] = 0.15
        self.assertFalse(synthesis.independent(spec, trace, plan)['ok'])

    def test_weights_change_real_speed_edges_dwell_and_duration(self):
        options = {
            'speed_factors': [0.5, 1],
            'settle_ticks': [0, 1],
            'pulse_extra_ticks': [0, 2],
            'dwell_extra_ticks': [0, 1],
            'weights': {'time': 1},
        }
        spec = narrow(cycle=2, budget=4, optimization=options)
        fast = self.winner(solve(spec))
        options['weights'] = {'time': 1, 'speed': 1, 'settle': 1, 'pulse': 1, 'dwell': 1}
        result = solve(spec)
        self.check_accounting(result)
        slow = self.winner(result)
        self.assertEqual(fast['plan']['assembly'], slow['plan']['assembly'])
        self.assertEqual(fast['plan']['checks'], slow['plan']['checks'])
        self.assertEqual(fast['duration'], 0.50)
        self.assertEqual(slow['duration'], 0.80)
        steps = slow['plan']['program']['Process']
        self.assertEqual(steps[0]['speed'], 0.05)
        self.assertEqual([round(s['seconds'], 8) for s in steps if s['op'] == 'delay'], [0.05, 0.2, 0.15])
        _, proof = replay(spec, slow['plan'])
        self.assertTrue(proof['ok'], proof)
        self.assertAlmostEqual(next(c['seconds'] for c in proof['checks'] if c['kind'] == 'pulse'), 0.25)
        self.assertEqual(slow['score']['total'], 0.90)

    def test_settle_only_before_rising_edges_with_uninterrupted_lines(self):
        spec = example('strip')
        spec.pop('obstacles')
        spec.update(optimization={'settle_ticks': [2]}, budget=1)
        plan = self.winner(solve(spec))['plan']
        steps = plan['program']['Process']
        self.assertEqual([s.get('value') for s in steps if s.get('signal') == 'Dispense'], [True, False])
        for index, step in enumerate(steps):
            if step.get('value') and step['signal'] != 'CycleDone':
                self.assertEqual(steps[index - 1], {'op': 'delay', 'seconds': 0.1})
        _, proof = replay(spec, plan)
        self.assertTrue(proof['ok'], proof)
        self.assertEqual(sum(c['kind'] == 'line' for c in proof['checks']), 2)

    def test_retraction_changes_limits_without_relaxing_resources(self):
        opts = {'retract_extra': [0, 0.02], 'pulse_extra_ticks': [0], 'weights': {'retract': 1}}
        spec = narrow(optimization=opts, cycle=2, budget=2)
        result = solve(spec)
        original, raised = result['candidates']
        self.assertEqual(self.winner(result), raised)
        self.assertAlmostEqual(raised['metrics']['stroke'] - original['metrics']['stroke'], 0.02)
        self.assertGreater(raised['duration'], original['duration'])
        spec['resources'] = {'stroke': 0.02}
        limited = solve(spec)
        self.assertEqual(self.winner(limited)['duration'], original['duration'])
        self.assertEqual(limited['candidates'][1]['first_unmet']['key'], 'stroke')
        self.assertEqual(limited['evaluated'], 1)

    def test_static_pruning_is_separate_from_unsampled_profiles(self):
        spec = example('impossible')
        spec['optimization'] = {'sections': [0.006, 0.009], 'speed_factors': [0.5, 1]}
        result = synthesis.design(spec, self.fail)
        self.check_accounting(result)
        self.assertEqual(result['first_unmet']['reason'], 'no_solution')
        self.assertEqual(result['optimization']['pruned'], 180)
        failures = [r['first_unmet'] for r in result['candidates']]
        self.assertEqual(sum(f.get('key') == 'stroke' for f in failures), 59)
        pivot = next(f for f in failures if f['reason'] == 'pivot_clearance')
        self.assertLess(pivot['actual'], pivot['minimum'])
        spec['budget'] = 3
        stopped = synthesis.design(spec, self.fail)
        self.check_accounting(stopped)
        self.assertEqual(stopped['first_unmet']['reason'], 'budget_exhausted')
        self.assertFalse(stopped['complete'])

    def test_polar_detours_include_vias_in_unwrapped_joint_limits(self):
        spec = example()
        spec.update(optimization={'sections': [0.008], 'pulse_extra_ticks': [0]}, budget=8, cycle=8)
        spec.pop('resources')
        for t in spec['targets']:
            t.pop('yaw')
        result = solve(spec)
        self.check_accounting(result)
        polar = [
            r for r in result['candidates'] if r['topology'] == 'RPP' and r['route'].startswith('side_')
        ]
        self.assertEqual({r['route'] for r in polar}, {'side_min', 'side_max'})
        for r in polar:
            self.assertTrue(r['ok'], r['first_unmet'])
            trace, proof = replay(spec, r['plan'])
            self.assertTrue(proof['ok'], proof)
            turns = [f['q'][0] for f in trace['frames']]
            self.assertGreater(max(turns) - min(turns), math.pi)
            self.assertAlmostEqual(r['metrics']['sweep'], max(turns) - min(turns) + 0.02)
            self.assertEqual(sum(c['kind'] == 'visit' for c in proof['checks']), len(spec['targets']))

    def test_dynamic_failure_does_not_prune_other_control_profiles(self):
        spec = narrow(cycle=2, optimization={'speed_factors': [1, 0.5], 'pulse_extra_ticks': [0]})

        def evaluate(plan):
            if plan['program']['Process'][0]['speed'] > 0.05:
                return {
                    'ok': False,
                    'duration': None,
                    'first_unmet': {'reason': 'contact'},
                    'controller_failure': {'reason': 'timeout'},
                }
            return machine.evaluate_candidate(spec, plan, 'kinematic')

        result = synthesis.design(spec, evaluate)
        self.check_accounting(result)
        self.assertTrue(result['complete'])
        self.assertEqual(self.winner(result)['profile'], 1)
        self.assertEqual(result['candidates'][0]['controller_failure']['reason'], 'timeout')
        self.assertEqual(result['candidates'][0]['first_unmet']['reason'], 'contact')

    def test_options_do_not_override_process_requirements(self):
        for options in (
            None,
            [],
            {'cycle': 5},
            {'speed_factors': [1.01]},
            {'speed_factors': [0]},
            {'sections': [0.005]},
            {'sections': [0.016]},
            {'lift_extra': [-0.1]},
            {'retract_extra': [math.inf]},
            {'settle_ticks': [1.0]},
            {'dwell_extra_ticks': [False]},
            {'pulse_extra_ticks': [-1]},
            {'speed_factors': [1, 1.0]},
            {'pulse_extra_ticks': []},
            {'settle_ticks': [0, 1, 2, 3, 4]},
            {'weights': {'time': 0}},
            {'weights': {'time': -1}},
            {'weights': {'speed': math.nan}},
            {'weights': {'tolerance': 1}},
        ):
            with self.subTest(options=options), self.assertRaisesRegex(ValueError, 'optimization'):
                synthesis.design(narrow(optimization=options), self.fail)
        for key in ('pulse_extra_ticks', 'settle_ticks', 'dwell_extra_ticks'):
            spec = narrow(targets=[{'at': [0.2] * 3}], optimization={key: [1]})
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                synthesis.design(spec, self.fail)

    @unittest.skipUnless(find_spec('mujoco'), '绕障回归需要整机接触复算')
    def test_section_and_route_jointly_change_the_feasible_set(self):
        spec = example()
        result = solve(spec, 'mujoco')
        self.assertEqual(spec, example())
        self.check_accounting(result)
        best = self.winner(result)
        details = result['optimization']
        self.assertEqual(best['route'], 'side_min')
        self.assertEqual(details['structures'][best['structure']]['section'], 0.008)
        self.assertEqual(best['duration'], 2.30)
        self.assertLess(min(r['duration'] for r in result['candidates'] if r['ok']), best['duration'])
        self.assertTrue(details['remaining'])
        lifts = set()
        for row in result['candidates']:
            geom = details['structures'][row['structure']]
            if row['route'] == 'lift' and row['ok']:
                lifts.add(geom['lift_extra'])
            if row['route'] == 'side_min' and geom['section'] == 0.006 and row['evaluated']:
                self.assertEqual(row['first_unmet']['code'], 'contact')
            if not row['evaluated']:
                continue
            steps = row['plan']['program']['Process']
            self.assertEqual(
                [s['target'] for s in steps if s['op'] == 'line'], [spec['targets'][-1]['at']]
            )
            self.assertTrue(all(s.get('speed', 0) <= spec['speed']['tcp'] for s in steps))
            if row['ok']:
                total = sum(w * row['score'][k] for k, w in details['weights'].items())
                self.assertAlmostEqual(row['score']['total'], total)
        self.assertEqual(lifts, {0, 0.02})
        _, proof = replay(spec, best['plan'])
        self.assertTrue(proof['ok'], proof)
