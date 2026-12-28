"""从未指定机构的需求搜索 v3 装配，用原始观测和反例复核。"""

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
    from robotics import assembly_audit, controller, machine, synthesis
    from robotics.assembly import Assembly, pose


def example(key):
    return load(ROOT / 'examples' / 'synthesis' / f'{key}.json')


def solve(spec, backend='kinematic'):
    return synthesis.design(spec, lambda p: machine.evaluate_candidate(spec, p, backend))


def replay(plan):
    a, p = controller.prepare(plan, {})
    trace = controller.execute(a, p)
    return trace, assembly_audit.inspect(a, p, trace)


def probe_request(**operations):
    return {
        'version': 1,
        'name': 'ProbeHold',
        'workspace': {'min': [-1, -1, 0], 'max': [1, 1, 1]},
        'targets': [{'at': [0.2, 0.2, 0.2], **operations}],
        'speed': {'linear': 0.2, 'tcp': 0.1, 'angular': 1.2},
        'dt': 0.05,
        'cycle': 4,
        'budget': 1,
    }


def observations(a, dt, path, signal=None, high=()):
    """按给定关节帧取正解，独立于控制器是否已改为自动放慢不合格的动作。"""
    frames = []
    for i, q in enumerate(path):
        signals = {'CycleDone': i == len(path) - 1}
        if signal:
            signals[signal] = i in high
        tools = {'Probe': pose(a.fk(q)[1]['Probe'])}
        frames.append({'t': i * dt, 'q': q[:], 'signals': signals, 'tools': tools})
    return {'dt': dt, 'frames': frames}


@unittest.skipUnless(find_spec('numpy'), 'v3 运动学依赖 NumPy')
class Synthesis(unittest.TestCase):
    def selected(self, result):
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        rows, index = result['candidates'], result['selected']
        self.assertIs(type(index), int)
        self.assertLessEqual(len(rows), result['budget'])
        self.assertEqual(result['evaluated'], sum(r['evaluated'] for r in rows))
        self.assertEqual([i for i, r in enumerate(rows) if r['decision'] == 'selected'], [index])
        best = min((r['score']['total'], i) for i, r in enumerate(rows) if r['ok'])
        self.assertEqual(index, best[1])
        return rows[index]

    def test_both_families_keep_original_caps_criteria_and_real_geometry(self):
        for key, topology in [('sector', 'RPP'), ('strip', 'XYZ')]:
            spec = example(key)
            result = solve(spec)
            row = self.selected(result)
            self.assertEqual(spec, example(key))
            self.assertEqual(row['topology'], topology)
            self.assertEqual({r['topology'] for r in result['candidates']}, {'XYZ', 'RPP'})
            self.assertGreater(len({tuple(r['base']) for r in result['candidates']}), 4)
            self.assertLess(row['duration'], spec['cycle'] * 0.75)
            for candidate in result['candidates']:
                if not candidate['ok']:
                    self.assertTrue(candidate['first_unmet'])
                if not candidate['evaluated']:
                    self.assertIsNone(candidate['plan'])
                    continue
                plan = candidate['plan']
                self.assertEqual(plan['version'], 3)
                self.assertEqual(plan['timeout'], spec['cycle'])
                self.assertEqual(plan['obstacles'], spec.get('obstacles', []))
                visits = next(c for c in plan['checks'] if c['kind'] == 'visits')
                self.assertEqual(visits['targets'], [t['at'] for t in spec['targets']])
                self.assertEqual(visits['tolerance'], spec['tolerance'])
                for step in plan['program']['Process']:
                    if step['op'] in ('move', 'line'):
                        self.assertEqual(step['speed'], spec['speed']['tcp'])
                a = Assembly(plan['assembly'])
                self.assertEqual(a.home, [0, 0, 0])
                self.assertEqual(a.spec['links'][0]['joint'], 'fixed')
                self.assertLess(a.spec['tools']['Probe']['pose'][2], 0)
                for link in a.spec['links']:
                    self.assertGreater(min(min(s['size']) for s in link['shapes']), 0.001)
                    if link['joint'] != 'fixed':
                        speed = 'linear' if link['joint'] == 'prismatic' else 'angular'
                        self.assertEqual(link['speed'], spec['speed'][speed])
                        self.assertLessEqual(link['limits'][0], 0)
                        self.assertGreaterEqual(link['limits'][1], 0)
                for key2, cap in spec['resources'].items():
                    self.assertLessEqual(candidate['metrics'][key2], cap)
            trace, verdict = replay(row['plan'])
            self.assertTrue(verdict['ok'], verdict)
            self.assertTrue(synthesis.independent(spec, trace, row['plan'])['ok'])
            for axis in zip(*(f['q'] for f in trace['frames'])):
                self.assertGreater(max(axis) - min(axis), 0.001)

    def test_strip_obstacle_changes_route_with_one_continuous_output(self):
        spec = example('strip')
        spec['budget'] = 2
        blocked = solve(spec)
        self.assertIn('障碍', blocked['candidates'][0]['first_unmet']['reason'])
        row = self.selected(blocked)
        self.assertEqual(row['route'], 'lift')
        steps = row['plan']['program']['Process']
        self.assertEqual([s['value'] for s in steps if s.get('signal') == 'Dispense'], [True, False])
        self.assertEqual(sum(s['op'] == 'line' for s in steps), 2)
        del spec['obstacles']
        direct = self.selected(solve(spec))
        self.assertEqual(direct['route'], 'direct')
        self.assertLess(direct['duration'], row['duration'])
        self.assertLess(direct['metrics']['height'], row['metrics']['height'])

    @unittest.skipUnless(find_spec('mujoco'), '整机碰撞复算依赖 MuJoCo')
    def test_real_substep_contact_changes_choice(self):
        for key in ('strip', 'sector'):
            spec = example(key)
            spec['budget'] = 2
            result = solve(spec, 'mujoco')
            row = self.selected(result)
            if key == 'strip':
                failure = result['candidates'][0]['first_unmet']
                self.assertEqual(failure['code'], 'contact')
                self.assertIn('obstacle/0', failure['geoms'])
                self.assertEqual(row['route'], 'lift')
            else:
                self.assertEqual(row['topology'], 'RPP')

    def test_unseen_circle_without_yaw_and_pure_translation_resource(self):
        for x, y, radius in [(-0.33, 0.12, 0.21), (0.52, -0.15, 0.36)]:
            targets = [
                {'at': [x + radius * math.cos(t), y + radius * math.sin(t), 0.22]}
                for t in (2.36, 2.82, 3.29, 3.84)
            ]
            spec = {
                'version': 1,
                'name': 'NewTask',
                'workspace': {'min': [-1, -1, 0], 'max': [1, 1, 0.7]},
                'targets': targets,
                'cycle': 8,
                'speed': {'tcp': 0.24, 'linear': 0.3, 'angular': 1.6},
                'resources': {'stroke': 0.06, 'travel': 0.085},
                'budget': 6,
            }
            polar = self.selected(solve(spec))
            self.assertEqual(polar['topology'], 'RPP')
            self.assertLess(math.dist(polar['base'][:2], [x, y]), 1e-7)
            self.assertLess(polar['metrics']['sweep'], 1.51)
            self.assertLess(polar['metrics']['stroke'], 0.05)
            spec['resources'] = {'sweep': 0}
            cart = self.selected(solve(spec))
            self.assertEqual(cart['topology'], 'XYZ')
            self.assertGreater(cart['metrics']['stroke'], polar['metrics']['stroke'])

    def test_polar_axis_inferred_with_unknown_tool_clocking(self):
        spec = example('sector')
        spec['budget'] = 4
        for t in spec['targets']:
            t['yaw'] += 0.73
        row = self.selected(solve(spec))
        self.assertEqual(row['topology'], 'RPP')
        self.assertLess(math.dist(row['base'][:2], [0.48, 0.42]), 1e-7)
        self.assertAlmostEqual(row['plan']['assembly']['tools']['Probe']['pose'][5], 0.73, places=6)

    def test_moving_polar_line_needs_chord_interior_radius(self):
        spec = example('sector')
        spec['budget'] = 2
        spec['targets'] = [spec['targets'][0], spec['targets'][2]]
        spec['targets'][1]['line'] = 'ArcChord'
        row = self.selected(solve(spec))
        a = Assembly(row['plan']['assembly'])
        self.assertLess(a.limits[1][0], -0.049)
        trace, verdict = replay(row['plan'])
        self.assertTrue(verdict['ok'], verdict)
        frames = [f for f in trace['frames'] if f['signals']['ArcChord']]
        self.assertLess(min(f['q'][1] for f in frames), -0.048)
        self.assertTrue(all(abs(f['tools']['Probe'][0] - 0.68) < 1e-5 for f in frames))
        self.assertAlmostEqual(pose(a.fk(a.home)[1]['Probe'])[2], 0.21 + 0.012)

    def polar_model(self, spec):
        # 只借用几何搜索构造装配，不把此回调视作运动通过证据。
        search = synthesis.design(spec, lambda _: {'ok': True, 'duration': 1, 'first_unmet': None})
        row = self.selected(search)
        self.assertEqual(row['topology'], 'RPP')
        return row['plan']

    def test_instantaneous_peak_on_accelerating_and_contracting_radius(self):
        spec = example('sector')
        spec.pop('resources')
        spec.update(
            targets=[
                {'at': [0.55, 0.45, 0.2], 'yaw': 0},
                {'at': [0.589119064056981, 0.744514844682764, 0.2], 'yaw': 1},
            ],
            speed={'angular': 5, 'linear': 1, 'tcp': 1.52},
            dt=0.25,
            budget=2,
        )
        for reverse in (False, True):
            if reverse:
                spec['targets'].reverse()
            plan = self.polar_model(spec)
            a, p = controller.prepare(plan, {})
            left, right = [a.ik('Probe', t['at']) for t in spec['targets']]
            tr = observations(a, spec['dt'], [a.home, left, right, right])
            chord = math.dist(*(t['at'] for t in spec['targets'])) / spec['dt']
            self.assertLess(chord, spec['speed']['tcp'])
            for candidate in (plan, p):
                candidate.update(program={}, checks=[], timeout=600)
                for link in candidate['assembly']['links'][1:]:
                    link['speed'] = 100
                failed = synthesis.independent(spec, tr, candidate)
                self.assertFalse(failed['ok'])
                self.assertIn('tcp', failed['first_unmet']['reason'])
            middle = [(x + y) / 2 for x, y in zip(left, right)]
            slower = observations(a, spec['dt'], [a.home, left, middle, right, right])
            proof = synthesis.independent(spec, slower, p)
            self.assertTrue(proof['ok'], proof)
            self.assertAlmostEqual(proof['checks'][0]['peaks']['tcp'], 1.6124778595788594 / 2, places=8)

    def test_source_line_tolerance_between_on_target_frames(self):
        spec = example('sector')
        spec.update(targets=spec['targets'][:2], tolerance=1e-5, dt=0.1, budget=2)
        first, last = spec['targets']
        first.pop('pulse')
        last.pop('dwell')
        last['line'] = 'Paint'
        plan = self.polar_model(spec)
        a, p = controller.prepare(plan, {})
        points = [[u + (v - u) * k / 10 for u, v in zip(first['at'], last['at'])] for k in range(11)]
        qs = [a.ik('Probe', xyz) for xyz in points]
        trace = observations(a, 0.1, [a.home, qs[0], *qs, qs[-1], qs[-1]], 'Paint', range(2, 13))
        for frame, target in zip(trace['frames'][2:13], points):
            self.assertLess(math.dist(frame['tools']['Probe'][:3], target), 1e-8)
        for candidate in (plan, p):
            candidate['checks'] = []
            failed = synthesis.independent(spec, trace, candidate)
            self.assertFalse(failed['ok'])
            self.assertIn('加工直线', failed['first_unmet']['reason'])
        proof = synthesis.independent({**spec, 'tolerance': 0.0002}, trace, p)
        self.assertTrue(proof['ok'], proof)
        bound = next(c['max_error'] for c in proof['checks'] if c['kind'] == 'line')
        self.assertGreater(bound, 0.00016)
        self.assertLessEqual(bound, 0.0002)

    def test_complete_turns_hidden_at_both_endpoints_and_midpoint(self):
        plan = self.polar_model({**example('sector'), 'budget': 2})
        plan['assembly']['links'][1]['limits'] = [-0.01, 4 * math.pi + 0.01]
        spec = {
            'version': 1,
            'name': 'Turns',
            'workspace': {'min': [-2, -2, 0], 'max': [2, 2, 1]},
            'speed': {'angular': 60, 'linear': 1, 'tcp': 20},
            'dt': 0.25,
            'cycle': 5,
        }
        left, right = [0, 0, 0], [4 * math.pi, 0, 0]
        for on_axis in (False, True):
            if on_axis:
                plan['assembly']['links'][2]['origin'][0] = 0
            a = Assembly(plan['assembly'])
            start = pose(a.fk(left)[1]['Probe'])
            target = {'at': start[:3], 'pulse': {'signal': 'Hold', 'seconds': 0.25}}
            if on_axis:
                target['yaw'] = start[5]
            spec['targets'] = [target]
            for high in ([1], [1, 2]):
                trace = observations(a, 0.25, [left, left, right, right, right], 'Hold', high)
                result = synthesis.independent(spec, trace, plan)
                self.assertFalse(result['ok'])
                self.assertIn('保持偏航' if on_axis else '保持位置', result['first_unmet']['reason'])
            # 同一转动发生在空程中时，只有转动结束后的连续区间可以计入到位和停留。
            path = [left, left, right, right, right]
            before = observations(a, 0.25, path, 'Hold', [3])
            proof = synthesis.independent(spec, before, plan)
            self.assertTrue(proof['ok'], proof)
            self.assertEqual(proof['checks'][1]['t'], 0.5)
            dwell = dict(spec, targets=[{k: v for k, v in target.items() if k != 'pulse'}])
            dwell['targets'][0]['dwell'] = 0.5
            proof = synthesis.independent(dwell, observations(a, 0.25, path), plan)
            self.assertTrue(proof['ok'], proof)
            self.assertEqual(proof['checks'][2]['start'], 0.5)
            self.assertFalse(synthesis.independent(dwell, observations(a, 0.25, path[:-1]), plan)['ok'])
            if on_axis:
                target.pop('yaw')
                self.assertTrue(synthesis.independent(spec, trace, plan)['ok'])
            else:
                right_slide = [4 * math.pi, 0.01, 0]
                end = pose(a.fk(right_slide)[1]['Probe'])
                spec['targets'] = [{'at': start[:3]}, {'at': end[:3], 'line': 'Paint'}]
                trace = observations(
                    a, 0.25, [left, left, right_slide, right_slide, right_slide], 'Paint', [1, 2]
                )
                failed = synthesis.independent(spec, trace, plan)
                self.assertIn('加工直线', failed['first_unmet']['reason'])

    def test_budget_exhaustion_is_distinct_from_finite_infeasibility(self):
        spec = example('sector')
        spec['budget'] = 1
        result = synthesis.design(spec, self.fail)
        self.assertFalse(result['ok'])
        self.assertIsNone(result['selected'])
        self.assertFalse(result['complete'])
        self.assertEqual(result['first_unmet']['reason'], 'budget_exhausted')
        self.assertEqual(len(result['candidates']), 1)
        spec['budget'] = 2
        self.assertEqual(self.selected(solve(spec))['topology'], 'RPP')
        result = synthesis.design(example('impossible'), self.fail)
        self.assertTrue(result['complete'])
        self.assertIsNone(result['selected'])
        self.assertEqual(result['first_unmet']['reason'], 'no_solution')
        self.assertEqual(len(result['candidates']), result['available'])
        self.assertTrue(all(c['first_unmet']['key'] == 'stroke' for c in result['candidates']))
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))

    def test_selection_preserves_failure_and_uses_measured_duration(self):
        spec = example('strip')
        spec.pop('obstacles')
        spec['budget'] = 8
        seen = []

        def evaluate(plan):
            seen.append(plan['assembly']['base'])
            plan['checks'].clear()
            duration = [None, 2, 1, 12][len(seen) - 1]
            return {
                'ok': duration is not None,
                'duration': duration,
                'first_unmet': None if duration is not None else {'reason': 'blocked'},
            }

        result = synthesis.design(spec, evaluate)
        row = self.selected(result)
        self.assertEqual(row['duration'], 1)
        self.assertEqual(len(seen), result['evaluated'])
        self.assertTrue(row['plan']['checks'])
        tried = [c for c in result['candidates'] if c['evaluated']]
        self.assertEqual(
            [c['decision'] for c in tried], ['rejected', 'outscored', 'selected', 'rejected']
        )
        self.assertEqual(tried[0]['first_unmet']['reason'], 'blocked')
        self.assertEqual(tried[-1]['first_unmet']['reason'], 'cycle')

    def test_independent_disregards_plan_checks_events_and_lax_program(self):
        spec = example('strip')
        spec['budget'] = 2
        plan = self.selected(solve(spec))['plan']
        trace, _ = replay(plan)
        raw = {k: trace[k] for k in ('dt', 'frames')}
        plan.update(checks=[], timeout=3600, program={})
        for link in plan['assembly']['links'][1:]:
            link['speed'] = 99
        proof = synthesis.independent(spec, raw, plan)
        self.assertTrue(proof['ok'], proof)
        self.assertEqual(sum(c['kind'] == 'visit' for c in proof['checks']), 4)
        self.assertEqual(sum(c['kind'] == 'line' for c in proof['checks']), 2)
        active = [i for i, f in enumerate(raw['frames']) if f['signals']['Dispense']]
        pulse = [i for i, f in enumerate(raw['frames']) if f['signals']['Inspect']]
        for fault in (
            'gap',
            'cut',
            'early',
            'extra',
            'clock',
            'missing',
            'done',
            'lateral',
            'speed',
            'joint',
            'nan',
            'yaw',
            'late',
            'dwell',
            'visit',
            'obstacle',
        ):
            with self.subTest(fault=fault):
                altered, demand = deepcopy(raw), deepcopy(spec)
                f = altered['frames']
                if fault == 'gap':
                    f[active[4]]['signals']['Dispense'] = False
                elif fault == 'cut':
                    for k in pulse[-2:]:
                        f[k]['signals']['Inspect'] = False
                elif fault == 'early':
                    f[pulse[0] - 2]['signals']['Inspect'] = True
                    f[pulse[0] - 1]['signals']['Inspect'] = True
                elif fault == 'extra':
                    f[1]['signals']['Inspect'] = True
                elif fault == 'clock':
                    del f[10]
                elif fault == 'missing':
                    del f[3]['tools']['Probe']
                elif fault == 'done':
                    f[-2]['signals']['CycleDone'] = True
                elif fault == 'lateral':
                    f[active[5]]['tools']['Probe'][1] += 0.0008
                    demand['speed']['tcp'] = 0.28
                elif fault == 'speed':
                    demand['speed']['tcp'] = 0.1
                elif fault == 'joint':
                    f[3]['q'][0] += 0.2
                elif fault == 'nan':
                    f[-1]['tools']['Probe'][1] = math.nan
                elif fault == 'yaw':
                    f[pulse[2]]['tools']['Probe'][5] = 0.01
                elif fault == 'late':
                    demand['cycle'] = f[-1]['t'] - 0.01
                elif fault == 'dwell':
                    demand['targets'][0]['dwell'] = 0.3
                elif fault == 'visit':
                    demand['targets'][2]['at'][1] += 0.01
                elif fault == 'obstacle':
                    demand['obstacles'][0]['pose'] = [0.57, 0.28, 0.24, 0.1, 0.3, 0.4]
                fail = synthesis.independent(demand, altered, plan)
                self.assertFalse(fail['ok'], fail)
                self.assertTrue(fail['first_unmet']['reason'])
                json.dumps(fail, allow_nan=False)

    def test_single_target_starts_retracted_and_executes_pulse_then_dwell(self):
        spec = example('sector')
        spec.update(
            targets=[
                {'at': [0.46, 0.52, 0], 'pulse': {'signal': 'Touch', 'seconds': 0.18}, 'dwell': 0.21}
            ],
            budget=1,
        )
        row = self.selected(solve(spec))
        trace, verdict = replay(row['plan'])
        self.assertTrue(verdict['ok'], verdict)
        self.assertGreater(trace['frames'][0]['tools']['Probe'][2], 0.01)
        self.assertAlmostEqual(trace['frames'][-1]['tools']['Probe'][2], 0)
        spec['targets'][0]['dwell'] = 0.5
        self.assertFalse(synthesis.independent(spec, trace, row['plan'])['ok'])

    def preposition(self, spec, speed=0.04):
        plan = self.selected(solve(spec))['plan']
        steps = plan['program']['Process']
        steps.insert(0, dict(steps[0], target=[0.2, 0.2, 0.198], speed=speed))
        trace, verdict = replay(plan)
        self.assertTrue(verdict['ok'], verdict)
        return plan, trace

    def test_arrival_uses_the_process_window_after_a_pass_through(self):
        for pulse in (True, False):
            spec = probe_request(dwell=0.10)
            if pulse:
                spec['targets'][0]['pulse'] = {'signal': 'Measure', 'seconds': 0.15}
            for speed, arrival in ((0.04, 0.40), (0.056, 0.30)):
                with self.subTest(speed=speed, pulse=pulse):
                    plan, trace = self.preposition(spec, speed)
                    _, p = controller.prepare(plan, {})
                    raw = {'dt': trace['dt'], 'frames': trace['frames']}
                    proof = synthesis.independent(spec, raw, p)
                    self.assertTrue(proof['ok'], proof)
                    checks = {c['kind']: c for c in proof['checks']}
                    self.assertEqual(checks['visit']['t'], arrival)
                    if pulse:
                        self.assertAlmostEqual(checks['pulse']['start'], arrival + 0.05)
                        self.assertAlmostEqual(checks['pulse']['end'], arrival + 0.25)
                    start = arrival + (0.25 if pulse else 0)
                    self.assertAlmostEqual(checks['dwell']['start'], start)
                    self.assertAlmostEqual(checks['dwell']['end'], start + 0.10)

    def test_pulse_edges_and_following_dwell_cannot_be_reselected(self):
        spec = probe_request(pulse={'signal': 'Measure', 'seconds': 0.15}, dwell=0.1)
        plan, trace = self.preposition(spec)
        a = Assembly(plan['assembly'])
        path = [f['q'] for f in trace['frames']]
        # 下降沿后留足再次到位的时间，验证中断后补做仍会失败。
        path.extend([path[-1]] * 5)
        high = [i for i, f in enumerate(trace['frames']) if f['signals']['Measure']]
        rise, fall = high[0], high[-1] + 1
        baseline = observations(a, 0.05, path, 'Measure', high)
        self.assertTrue(synthesis.independent(spec, baseline, plan)['ok'])
        for k in (rise, rise + 1, fall - 1, fall, fall + 1, fall + 2):
            with self.subTest(off_target_frame=k):
                moved = path[:]
                moved[k] = path[7]
                raw = observations(a, 0.05, moved, 'Measure', high)
                proof = synthesis.independent(spec, raw, plan)
                self.assertFalse(proof['ok'], proof)
        for wrong in ([6, *high], high[:2], [*high, 17, 18, 19]):
            raw = observations(a, 0.05, path, 'Measure', wrong)
            self.assertFalse(synthesis.independent(spec, raw, plan)['ok'])

    def test_dwell_must_fit_before_next_signal_and_cannot_sum_fragments(self):
        spec = probe_request(dwell=0.1)
        plan, trace = self.preposition(spec)
        a = Assembly(plan['assembly'])
        q = [f['q'] for f in trace['frames']]
        # 6~7、9~10 各停一帧，中间离位 2 毫米。第二段到第 11 帧才足 0.1 秒。
        split = [*q[:7], q[6], q[7], q[8], q[8]]
        self.assertFalse(synthesis.independent(spec, observations(a, 0.05, split), plan)['ok'])
        spec['targets'].append({'at': [0.2] * 3, 'pulse': {'signal': 'Measure', 'seconds': 0.15}})
        path = split + [q[8]] * 9
        for rise, ok in ((10, False), (11, False), (12, True)):
            with self.subTest(rise=rise):
                raw = observations(a, 0.05, path, 'Measure', range(rise, rise + 3))
                proof = synthesis.independent(spec, raw, plan)
                self.assertEqual(proof['ok'], ok, proof)

    def test_line_must_start_at_the_settled_point_and_keep_its_endpoint(self):
        spec = probe_request(dwell=0.1)
        spec['speed']['tcp'] = 0.12  # 偏线 2 毫米的反例仍满足速度上限。
        spec['targets'].append({'at': [0.22, 0.2, 0.2], 'line': 'Seal', 'dwell': 0.1})
        plan, trace = self.preposition(spec)
        no_dwell = deepcopy(spec)
        del no_dwell['targets'][0]['dwell']
        for demand in (spec, no_dwell):
            proof = synthesis.independent(demand, trace, plan)
            self.assertTrue(proof['ok'], proof)
            self.assertEqual(proof['checks'][1]['t'], 0.4)
        a = Assembly(plan['assembly'])
        path = [f['q'] for f in trace['frames']]
        high = [i for i, f in enumerate(trace['frames']) if f['signals']['Seal']]
        for k in (high[0] - 1, high[0], high[0] + 1, high[-1], high[-1] + 1):
            with self.subTest(off_target_frame=k):
                moved = path[:]
                moved[k] = [*path[k][:2], path[7][2]]
                raw = observations(a, 0.05, moved, 'Seal', high)
                failed = synthesis.independent(spec, raw, plan)
                self.assertEqual(failed['checks'][0]['kind'], 'motion', failed)
                self.assertFalse(failed['ok'], failed)

    def test_reserved_hold_input_rejected_before_candidate_evaluation(self):
        for signal in ('RSQ_Hold', 'rsq_hold', 'RSQ_HOLD', 'rSq_hOlD', 'cYcLeDoNe'):
            for kind in ('pulse', 'line'):
                with self.subTest(signal=signal, kind=kind):
                    spec = probe_request()
                    if kind == 'pulse':
                        spec['targets'][0]['pulse'] = {'signal': signal, 'seconds': 0.1}
                    else:
                        spec['targets'].append({'at': [0.22, 0.2, 0.2], 'line': signal})
                    with self.assertRaisesRegex(ValueError, signal):
                        synthesis.validate(spec)
                    with self.assertRaisesRegex(ValueError, signal):
                        synthesis.design(spec, self.fail)
        allowed = probe_request(pulse={'signal': 'RSQ_Hold2', 'seconds': 0.1})
        self.assertTrue(synthesis.validate(allowed)['ok'])

    def test_strict_requirements_and_resource_bounds(self):
        for edit in (
            {'topology': 'XYZ'},
            {'version': True},
            {'budget': 1.0},
            {'budget': 0},
            {'dt': False},
            {'cycle': math.inf},
            {'name': 'bad-key'},
            {'targets': []},
            {'resources': {'axes': 2}},
            {'resources': {'volume': -1}},
            {'speed': {'tcp': 1}},
            {'obstacles': [{'kind': 'box', 'pose': [0] * 6, 'size': [True, 1, 1]}]},
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                synthesis.validate({**example('strip'), **edit})
        for edit in (
            {'at': [0.2, True, 0]},
            {'yaw': math.nan},
            {'line': 'BadStart'},
            {'pulse': {'signal': 'CycleDone', 'seconds': 0.1}},
            {'dwell': -1},
            {'pulse': {'signal': 'inspect', 'seconds': 0.3}},
            {'tolerance': 1},
        ):
            spec = example('strip')
            spec['targets'][0].update(edit)
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                synthesis.validate(spec)
        for field in ('height', 'volume', 'travel'):
            spec = example('strip')
            spec.update(budget=1, resources={field: 0.0001})
            result = synthesis.design(spec, self.fail)
            self.assertEqual(result['candidates'][0]['first_unmet']['key'], field)
        spec = example('sector')
        spec['workspace']['max'][2] = 0.29
        spec['budget'] = 2
        self.assertEqual(
            synthesis.design(spec, self.fail)['candidates'][1]['first_unmet']['reason'], 'workspace'
        )
