import json
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples/trials'
sys.path.insert(0, str(ROOT / 'scripts'))

if not (find_spec('numpy') and find_spec('mujoco')):
    raise unittest.SkipTest('闭环验收需要 NumPy 和 MuJoCo')

from planning import load
from robotics import morphology, trials, trials_checks
from robotics.project import encode, sha


def measurement(trial, kind):
    return next(row for row in trial['checks'] if row['check']['kind'] == kind)


class Trials(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.lock, self.out, self.sub = (self.root / k for k in ('lock', 'out', 'sub'))
        self.sub.mkdir()
        self.plan = load(EX / 'press.json')
        self.hidden = load(EX / 'press-hidden.json')[:1]
        self.good = (EX / 'submissions/press/1/plan.json').read_bytes()

    def freeze(self, **changes):
        row = dict(id='press', plan='base.json', hidden='hidden.json', editable=['servo', 'program'])
        row.update(changes)
        (self.root / 'base.json').write_bytes(encode(self.plan))
        (self.root / 'hidden.json').write_bytes(encode(self.hidden))
        suite = self.root / 'suite.json'
        suite.write_bytes(encode(dict(version=1, cases=[row])))
        self.pin = trials.freeze(suite, self.lock)['fingerprint']

    def submit(self, data, i=0):
        path = self.sub / 'press' / str(i) / 'plan.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else encode(data))
        return path

    def score(self):
        return trials.run(self.lock, self.sub, self.out, fingerprint=self.pin)

    def audit(self):
        return trials.audit(self.lock, self.sub, self.out, fingerprint=self.pin)

    def test_all_drafts_original_bytes_and_measured_failures(self):
        self.pin = trials.freeze(EX / 'suite.json', self.lock)['fingerprint']
        self.assertEqual(self.pin, sha((self.lock / 'lock.json').read_bytes()))
        self.assertEqual((self.lock / 'private/press/plan.json').read_bytes(), (EX / 'press.json').read_bytes())
        question = load(self.lock / 'public/press/plan.json')
        self.assertNotIn('servo', question)
        self.assertNotIn('program', question['mechanism'])
        self.assertNotIn('faults', question['sensors']['Enc'])
        self.assertEqual(question['bindings'], {'Seated': 'Enc'})
        self.sub = EX / 'submissions'
        result = self.score()
        self.assertTrue(result['ok'])
        self.assertEqual([result[k] for k in ('total', 'first', 'final', 'revisions')], [2, 1, 2, 1])
        self.assertEqual([result[k] for k in ('negative_total', 'negative_rejected')], [2, 2])
        first, final = result['cases'][0]['attempts']
        self.assertEqual([r['ok'] for r in first['trials']], [True, False, True])
        failed = first['trials'][1]
        self.assertEqual(failed['first_unmet']['code'], 'sensor_failure')
        folder = self.out / 'press/0/test-001/records'
        last = json.loads((folder / 'steps.jsonl').read_bytes().splitlines()[-1])['state']
        self.assertEqual(measurement(failed, 'axis')['actual'], last['q']['Ram'])
        self.assertGreater(last['t'], load(folder / 'actual.json')[-1]['t'])
        self.assertTrue(all(t['ok'] for t in final['trials']))
        self.assertEqual(measurement(final['trials'][1], 'sensor')['actual'], dict(warming=2, drop=3))
        scans = load(self.out / 'press/1/test-001/records/scans.json')['frames']
        self.assertEqual([f['inputs']['Seated']['seq'] for f in scans[4:7]], [17, 17, 27])
        self.assertEqual(load(self.out / 'press/1/test-002/plan.json')['physics']['links']['Ram']['mass'], 0.42)
        early, idle = result['negatives']
        self.assertFalse(measurement(early['trials'][0], 'interlock')['ok'])
        self.assertTrue(measurement(early['trials'][0], 'axis')['ok'])
        self.assertEqual(measurement(idle['trials'][0], 'axis')['actual'], 0.0)
        cmd = load(self.out / 'index/negative-0/base/records/scans.json')['frames'][-1]['q']
        self.assertEqual(cmd, [0.1])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_missing_and_invalid_do_not_become_solutions(self):
        self.pin = trials.freeze(EX / 'suite.json', self.lock)['fingerprint']
        bad = json.loads(self.good)
        bad['servo']['axes'] = {'Ram': {'limit': 19}}
        path = self.submit(bad)
        self.submit(dict(json.loads(self.good), bindings={}), 1)
        self.submit(dict(json.loads(self.good), physics={}, checks=[]), 2)
        result = self.score()
        self.assertFalse(result['ok'])
        self.assertEqual(result['outcomes'], dict(invalid_submission=1, missing=1))
        self.assertEqual((result['first'], result['final'], result['missing_first']), (0, 0, 1))
        for row in result['cases'][0]['attempts']:
            self.assertEqual((row['status'], row['trials']), ('invalid_submission', []))
        self.assertIn('冻结限值', result['cases'][0]['attempts'][0]['first_unmet']['reason'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))
        path.write_bytes(path.read_bytes() + b'\n')
        self.assertFalse(self.audit()['reproduced'])

    def test_invalid_json_missing_program_and_foreign_paths(self):
        self.freeze()
        self.submit(b'{"servo":{},"servo":{}}')
        self.submit(dict(servo={}), 1)
        self.submit(dict(json.loads(self.good), modules=[{'path': '../evil.json'}]), 2)
        result = self.score()
        self.assertEqual([r['status'] for r in result['cases'][0]['attempts']], ['invalid_submission'] * 3)
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_lock_pin_source_substitution_and_link(self):
        self.freeze()
        with self.assertRaisesRegex(ValueError, '指纹'):
            trials.run(self.lock, self.sub, self.out, fingerprint='f' * 64)
        path = self.submit(self.good)
        (path.parent / 'extra').symlink_to(path)
        with self.assertRaisesRegex(ValueError, '链接'):
            self.score()
        secret = self.lock / 'private/press/hidden.json'
        secret.write_bytes(secret.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, '冻结字节'):
            self.score()

    def test_external_dependencies_and_bad_hidden_changes_are_not_frozen(self):
        for hidden in ([], [{}], self.hidden * 2, [{'physics': {'motors': {'Ram': {'limit': 100}}}}],
                       [{'bindings': {}}], [{'sensors': {'Enc': {'required': False}}}],
                       [{'samples': [dict(tick=0, samples=[dict(signal='Seated', seq=1, t=0, value=1)])]}]):
            with self.subTest(hidden=hidden), self.assertRaises(ValueError):
                self.hidden = hidden
                self.freeze()
        self.hidden = load(EX / 'press-hidden.json')
        self.plan['mechanism']['modules'] = [dict(path='untrusted.json', sha256='')]
        with self.assertRaisesRegex(ValueError, '自包含'):
            self.freeze()
        self.plan['mechanism'] = dict(path='../untrusted.json', sha256='')
        with self.assertRaisesRegex(ValueError, '自包含'):
            self.freeze()

    def test_substep_interlock_and_binding_are_independently_read(self):
        self.freeze()
        self.submit(self.good)
        self.assertTrue(self.score()['ok'])
        folder = self.out / 'press/0/base/records'
        plan, proof = load(folder.parent / 'plan.json'), load(folder / 'result.json')
        actual = load(folder / 'actual.json')
        high = next(i for i, f in enumerate(actual) if f['signals']['Ready'])
        path = folder / 'steps.jsonl'
        lines = path.read_bytes().splitlines()
        i = high * proof['stride'] + 1
        middle = json.loads(lines[i])
        middle['state']['tools']['Face'][0] = 0
        lines[i] = encode(middle)
        path.write_bytes(b'\n'.join(lines) + b'\n')
        scans = load(folder / 'scans.json')
        scans['frames'][2]['inputs']['Seated']['seq'] += 1
        (folder / 'scans.json').write_bytes(encode(scans))
        bad = [r for r in trials_checks.measure(plan, folder, proof) if not r['ok']]
        self.assertEqual([r['check']['kind'] for r in bad], ['interlock', 'binding'])
        self.assertEqual(bad[0]['worst_at'], middle['state']['t'])
        self.assertFalse(self.audit()['reproduced'])

    def test_invalid_public_and_hidden_inputs_fail_before_lock(self):
        original = load(EX / 'press.json')
        event = dict(signal='Locked', seq=1, t=0.01, value=False)
        packet = dict(tick=1, samples=[event])
        cases = [[dict(tick=2, samples=[dict(event, **patch)])] for patch in (
            {'signal': 'Lokced'}, {'signal': 'Ready'}, {'signal': 'Seated'}, {'signal': []},
            {'value': 0}, {'seq': True}, {'seq': -1}, {'t': 0.021}, {'t': True}, {'extra': False})]
        cases.extend((
            [dict(packet, tick=51)], [dict(packet, tick=True)], [dict(packet, samples=[])],
            [dict(packet, samples=[event, event])], [dict(packet, samples=[{'signal': 'Locked'}])],
            [packet, dict(tick=3, samples=[dict(event, seq=2, t=0.009)])],
            [packet, dict(tick=2, samples=[dict(event, t=0.02)])],
            [packet, packet], [dict(packet, tick=3), packet],
        ))
        for hidden in (False, True):
            for rows in cases:
                self.plan = original if hidden else dict(original, samples=rows)
                self.hidden = [dict(samples=rows)] if hidden else load(EX / 'press-hidden.json')[:1]
                with self.subTest(hidden=hidden, rows=rows), self.assertRaises(ValueError):
                    self.freeze()
                self.assertFalse(self.lock.exists())

    def test_duplicate_stimuli_ignore_only_sequence_and_order_after_validation(self):
        self.plan['mechanism']['inputs']['Ref'] = dict(source='analog', initial=0, threshold=1, max_age=1)
        packet = self.plan['samples'][0]
        locked = packet['samples'][0]
        analog = dict(signal='Ref', seq=2, t=0.01, value=0.2)
        packet['samples'].append(analog)
        changed = dict(locked, seq=19)
        for items in ([changed, analog], [analog, locked], [analog, changed]):
            self.hidden = [dict(samples=[dict(tick=1, samples=items)])]
            with self.subTest(items=items), self.assertRaisesRegex(ValueError, '工况重复'):
                self.freeze()
            self.assertFalse(self.lock.exists())
        self.hidden = [dict(samples=[dict(tick=2, samples=[locked, analog])]),
                       dict(samples=[dict(tick=2, samples=[analog, changed])])]
        with self.assertRaisesRegex(ValueError, '隐藏工况 2 与 隐藏工况 1'):
            self.freeze()
        self.hidden = [dict(samples=[dict(tick=1, samples=[dict(locked, seq=True), analog])])]
        with self.assertRaisesRegex(ValueError, '采样无效'):
            self.freeze()
        self.assertFalse(self.lock.exists())

        self.hidden = [dict(samples=[dict(tick=2, samples=[analog, changed])]),
                       dict(samples=[dict(tick=1, samples=[dict(analog, t=0.005), changed])]),
                       dict(samples=[dict(tick=1, samples=[dict(analog, value=0.3), changed])]),
                       dict(samples=[packet], sensors={'Enc': dict(delay=1)}),
                       dict(samples=[dict(tick=1, samples=[analog, changed])],
                            physics=dict(links={'Ram': dict(mass=0.2)}))]
        self.freeze()
        self.assertEqual(load(self.lock / 'private/press/hidden.json'), self.hidden)

    def test_age_gaps_analog_types_and_physical_time_budget(self):
        self.plan['mechanism']['inputs']['Ref'] = dict(source='analog', initial=0, threshold=1, max_age=0.015)
        for tick, stamp, x in ((1, 0.01, True), (2, 0, 1), (3, 0.03, 1)):
            self.hidden = [dict(samples=[dict(tick=tick, samples=[dict(signal='Ref', seq=0, t=stamp, value=x)])])]
            with self.subTest(hidden=self.hidden), self.assertRaises(ValueError):
                self.freeze()
        del self.plan['mechanism']['inputs']['Ref']
        for change in (dict(delay=251), dict(delay=3, max_age=0.001),
                       dict(delay=2, faults=[dict(start=246, steps=3, kind='drop')]),
                       dict(faults=[dict(start=246, steps=5, kind='stuck')]),
                       dict(faults=[dict(start=0, steps=True, kind='drop')])):
            self.hidden = [dict(sensors={'Enc': change})]
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.freeze()
        self.plan['mechanism']['timeout'] = 200
        self.hidden = [dict(samples=[dict(tick=12001, samples=[dict(signal='Locked', seq=1, t=0.01, value=False)])])]
        with self.assertRaisesRegex(ValueError, '物理步数'):
            self.freeze()
        self.assertFalse(self.lock.exists())

    def test_physics_configuration_and_initial_contact_are_paper_errors(self):
        for change in (dict(links={'Bad': dict(mass=0.5)}), dict(links={'Ram': dict(mass=True)}),
                       dict(motors={'Ram': dict(damping=-1)}), dict(links={'Ram': dict(friction=1e-15)})):
            self.hidden = [dict(physics=change)]
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.freeze()
        shape = dict(kind='box', size=[0.01] * 3, pose=[0] * 6)
        self.plan['physics']['loads'] = {'Blank': dict(mass=0.01, pose=[0.1, 0, 0.1, 0, 0, 0], shapes=[shape])}
        self.hidden = [dict(physics=dict(loads={'Blank': dict(pose=[0, 0, 0.1, 0, 0, 0])}))]
        with self.assertRaisesRegex(ValueError, '初态'):
            self.freeze()
        self.assertFalse(self.lock.exists())

    def test_offset_delivery_and_window_coverage(self):
        self.hidden = [dict(sensors={'Enc': dict(delay=1, faults=[dict(start=2, steps=3, kind='offset', value=0.001)])})]
        window = dict(kind='window', metric='position', axis='Ram', start=0.0025, end=0.018,
                      minimum=0, maximum=0)
        self.plan['checks'].append(window)
        self.freeze()
        self.submit(self.good)
        result = self.score()
        actual = result['cases'][0]['attempts'][0]['trials'][1]
        self.assertTrue(result['ok'], actual['first_unmet'])
        self.assertEqual(measurement(actual, 'sensor')['actual'], {'warming': 1, 'offset': 3})
        self.assertEqual(measurement(actual, 'window')['actual']['samples'], 8)
        self.assertTrue(self.audit()['reproduced'])

    def test_tracking_window_alone_requires_frozen_reference(self):
        self.plan['mechanism']['checks'] = [dict(kind='duration', maximum=0.35)]
        self.plan['checks'] = [dict(kind='window', metric='tracking', axis='Ram', start=0, end=0.1,
                                    minimum=0, maximum=0.01)]
        with self.assertRaisesRegex(ValueError, '实测任务'):
            self.freeze()
        self.assertFalse(self.lock.exists())
        self.freeze(editable=['servo'])

    def test_visits_ignore_substeps_but_windows_measure_them(self):
        self.freeze()
        self.submit(self.good)
        self.assertTrue(self.score()['ok'])
        folder = self.out / 'press/0/base/records'
        plan, proof = load(folder.parent / 'plan.json'), load(folder / 'result.json')
        path = folder / 'steps.jsonl'
        lines = path.read_bytes().splitlines()
        middle = json.loads(lines[1])
        middle['state']['tools']['Face'][0] = 0.9
        middle['state']['q']['Ram'] = 0.9
        lines[1] = encode(middle)
        path.write_bytes(b'\n'.join(lines) + b'\n')
        point = dict(kind='visits', tool='Face', targets=[[0.9, 0, 0.1]], tolerance=1e-6)
        window = dict(kind='window', metric='position', axis='Ram', minimum=0, maximum=0.1,
                      start=0, end=proof['dt'])
        checks = [point, window, dict(window, end=0.001), dict(window, end=proof['duration'] + 1)]
        rows = trials_checks.measure(plan, folder, proof, checks=checks)
        self.assertFalse(any(r['ok'] for r in rows[:4]))
        self.assertEqual(rows[0]['actual'], [])
        self.assertEqual(rows[1]['actual']['first_unmet'], {'t': proof['dt'], 'value': 0.9})
        self.assertEqual(rows[2]['actual']['samples'], 0)
        self.assertFalse(rows[3]['actual']['complete'])

    def test_skipping_a_fault_is_not_a_pass_even_when_project_succeeds(self):
        self.hidden[0]['sensors']['Enc']['faults'][0]['start'] = 200
        self.freeze()
        self.submit(self.good)
        result = self.score()
        probe = result['cases'][0]['attempts'][0]['trials'][1]
        self.assertEqual((probe['project_status'], probe['status']), ('verified', 'requirements_failed'))
        self.assertFalse(result['ok'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))
        (self.out / 'trial.json').write_bytes(b'{}')
        self.assertFalse(self.audit()['reproduced'])

    def test_early_motion_on_late_unlock_fails_at_the_actual_tool(self):
        self.hidden = load(EX / 'press-hidden.json')[1:]
        self.freeze()
        timed = json.loads(self.good)
        timed['program']['Advance'][0] = dict(op='delay', seconds=0.02)
        self.submit(timed)
        result = self.score()
        base, probe = result['cases'][0]['attempts'][0]['trials']
        self.assertTrue(base['ok'])
        self.assertFalse(probe['ok'])
        self.assertEqual(probe['first_unmet']['check']['signal'], 'Locked')
        self.assertTrue(measurement(probe, 'axis')['ok'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_frozen_program_load_pose_and_force_window(self):
        block = dict(kind='box', size=[0.02] * 3, pose=[0] * 6)
        load_spec = dict(mass=0.1, shapes=[block], pose=[0.24, 0, 0.1, 0, 0, 0])
        self.plan['physics'].update(gravity=[0, 0, 0], loads={'Part': load_spec})
        self.plan['checks'].extend([
            dict(kind='at', tool='Face', target=[0.024, 0, 0.1], tolerance=0.0003),
            dict(kind='visits', tool='Face', targets=[[0, 0, 0.1], [0.024, 0, 0.1]], tolerance=0.0003),
            dict(kind='force', axis='Ram', value=0, seconds=0.04, tolerance=0.01),
            dict(kind='load', load='Part', target=[0.24, 0, 0.1], tolerance=0.001),
        ])
        self.hidden = [dict(physics=dict(loads={'Part': dict(pose=[0.243, 0, 0.1, 0, 0, 0])}))]
        self.freeze(editable=['servo'])
        self.assertNotIn('program', load(self.lock / 'public/press/plan.json')['mechanism'])
        self.submit(dict(servo={}))
        result = self.score()
        base, probe = result['cases'][0]['attempts'][0]['trials']
        self.assertTrue(base['ok'])
        self.assertEqual([r['check']['kind'] for r in probe['checks'] if not r['ok']], ['load'])
        self.assertAlmostEqual(measurement(probe, 'load')['actual'], 0.003)
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_a_passing_negative_control_invalidates_the_exam(self):
        (self.root / 'control.json').write_bytes(self.good)
        self.freeze(negative=['control.json'])
        self.submit(self.good)
        result = self.score()
        self.assertEqual((result['status'], result['ok']), ('negative_failed', False))
        self.assertEqual((result['first'], result['final'], result['negative_rejected']), (1, 1, 0))
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_morphology_selected_once_per_issue_and_once_per_audit(self):
        self.plan = dict(version=4, servo={}, checks=[dict(kind='axis', joint='Motor', value=0.05,
                                                        tolerance=0.001)],
                         physics=dict(dt=0.002, motors={'Motor': dict(limit=2, armature=0.001)}),
                         morphology=dict(version=1, name='OneAxis', dt=0.01, motor=[0, 0, 0], budget=1,
                                         drive=dict(law='smooth', points=[[0, 0], [0.1, 0.05], [0.18, 0.05]]),
                                         targets=[dict(tool='Out', poses=[[0, 0, 0, x] for x in (0, .05, .05)])],
                                         resources=dict(joints=1, angular=2, linear=1),
                                         margin=dict(angular=0.01), catalog={}))
        self.hidden = [dict(physics=dict(links={'Motor': dict(mass=0.25)}))]
        with patch.object(morphology, '_search', wraps=morphology._search) as search:
            self.freeze(editable=['servo'])
            self.submit(dict(servo={}))
            result = self.score()
            self.assertTrue(result['ok'])
            self.assertEqual(search.call_count, 1)
            chosen = load(self.lock / 'private/press/topology.json')
            self.assertEqual(load(self.out / 'press/0/test-001/plan.json')['topology'], chosen)
            self.assertEqual(self.audit(), dict(result, reproduced=True))
            self.assertEqual(search.call_count, 2)
