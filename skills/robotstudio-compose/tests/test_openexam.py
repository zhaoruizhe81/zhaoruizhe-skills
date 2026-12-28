import json
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples/openexam'
sys.path.insert(0, str(ROOT / 'scripts'))

if not (find_spec('numpy') and find_spec('mujoco')):
    raise unittest.SkipTest('开放题实测需要 NumPy 和 MuJoCo')

from planning import load
from robotics import openexam, openexam_checks, openexam_contract, trials, trials_checks
from robotics.project import encode, sha


class OpenExam(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.lock, self.sub, self.out = (self.root / name for name in ('lock', 'sub', 'out'))
        self.sub.mkdir()
        self.brief = (EX / 'calibration.md').read_bytes()
        self.rules = load(EX / 'calibration.json')
        self.plan = load(EX / 'submissions/calibration/0/plan.json')

    def freeze(self, keys=('calibration',)):
        (self.root / 'text.md').write_bytes(self.brief)
        (self.root / 'rules.json').write_bytes(encode(self.rules))
        request = [dict(id=key, brief='text.md', rules='rules.json') for key in keys]
        path = self.root / 'suite.json'
        path.write_bytes(encode(dict(version=1, cases=request)))
        self.pin = openexam.freeze(path, self.lock)['fingerprint']

    def submit(self, data, i=0, key='calibration'):
        path = self.sub / key / str(i) / 'plan.json'
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else encode(data))
        return path

    def run_exam(self):
        return openexam.run(self.lock, self.sub, self.out, fingerprint=self.pin)

    def audit(self):
        return openexam.audit(self.lock, self.sub, self.out, fingerprint=self.pin)

    def test_no_scaffold_and_separate_negative_tree(self):
        self.pin = openexam.freeze(EX / 'suite.json', self.lock)['fingerprint']
        self.assertEqual(sha((self.lock / 'lock.json').read_bytes()), self.pin)
        public = self.lock / 'public/calibration'
        self.assertEqual([p.name for p in public.iterdir()], ['brief.md'])
        self.assertEqual((public / 'brief.md').read_bytes(), self.brief)
        self.sub = EX / 'submissions'
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        scenarios = result['cases'][0]['attempts'][0]['trials']
        self.assertEqual([r['id'] for r in scenarios], ['public-000', 'hidden-000', 'hidden-001'])
        self.assertEqual([r['checks'][5]['actual']['samples'] for r in scenarios], [20, 20, 20])
        for i, row in enumerate(self.rules['requirements']):
            self.assertEqual(scenarios[0]['checks'][i]['quote'], row['quote'])
        self.assertEqual(load(self.out / 'calibration/0/hidden-000/plan.json')['physics']['links']['Lift_1']['mass'], 0.36)
        delayed = load(self.out / 'calibration/0/hidden-001/plan.json')
        self.assertEqual(delayed['samples'][0]['tick'], 4)
        self.assertEqual(delayed['physics'], self.plan['physics'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))
        self.out, self.sub = self.root / 'negative', EX / 'negative'
        result = self.run_exam()
        scenarios = result['cases'][0]['attempts'][0]['trials']
        self.assertEqual([r['status'] for r in scenarios], ['passed', 'passed', 'requirements_failed'])
        self.assertEqual(scenarios[-1]['project_status'], 'verified')
        self.assertEqual(scenarios[-1]['first_unmet']['check']['kind'], 'axis_interlock')
        self.assertEqual(scenarios[-1]['first_unmet']['worst_at'], 0.04)
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_calibration_checks_world_motion_and_initial_tool_position(self):
        self.freeze()
        horizontal = deepcopy(self.plan)
        horizontal['mechanism']['assembly']['links'][0]['axis'] = [1, 0, 0]
        self.submit(horizontal)
        self.plan['mechanism']['assembly']['tools']['Center']['pose'][2] += 0.0001
        self.submit(self.plan, 1)
        result = self.run_exam()
        lateral, shifted = result['cases'][0]['attempts']
        for attempt, kind in ((lateral, 'hold'), (shifted, 'start')):
            self.assertEqual(len(attempt['trials']), 3)
            for t in attempt['trials']:
                self.assertEqual((t['project_status'], t['status']), ('verified', 'requirements_failed'))
                self.assertEqual([r['check']['kind'] for r in t['checks'] if not r['ok']], [kind])
                self.assertEqual(t['first_unmet']['check']['tool'], 'Center')
        self.assertAlmostEqual(lateral['trials'][0]['first_unmet']['actual'], 0.02 * 2**0.5, places=6)
        self.assertEqual(shifted['trials'][0]['first_unmet']['worst_at'], 0)
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_mount_allows_fixed_descendants_but_not_a_second_moving_axis(self):
        self.freeze()
        split = deepcopy(self.plan)
        a = split['mechanism']['assembly']
        vertical = dict(a['links'][0], id='StageZ')
        a['links'].append(vertical)
        a['links'][0].update(axis=[1, 0, 0], origin=[0.12, 0, 0.07, 0, 0, 0])
        a['tools']['Center']['link'] = 'StageZ'
        split['mechanism']['program']['Index'][1]['to']['StageZ'] = 0.02
        split['physics']['motors']['StageZ'] = {'limit': 30}
        split['physics']['links']['StageZ'] = {'mass': 0.05}
        self.submit(split)
        free = deepcopy(self.rules)
        del free['admission']['mounts']
        contract = openexam_contract.compile_rules(self.brief, encode(free))
        self.assertEqual(len(openexam_contract.prepare(contract, encode(split), self.root)), 3)
        vertical['parent'] = 'Lift_1'
        self.submit(split, 1)
        a = self.plan['mechanism']['assembly']
        for key, parent in [('Bracket', 'Lift_1'), ('Probe', 'Bracket')]:
            shape = dict(kind='box', size=[0.001] * 3, pose=[0] * 6)
            a['links'].append(dict(id=key, joint='fixed', parent=parent, origin=[0] * 6, shapes=[shape]))
        a['tools']['Center']['link'] = 'Probe'
        self.submit(self.plan, 2)
        result = self.run_exam()
        for draft in result['cases'][0]['attempts'][:2]:
            self.assertEqual((draft['status'], draft['trials']), ('invalid_submission', []))
            self.assertRegex(draft['first_unmet']['reason'], 'Center.*Lift_1.*StageZ')
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_mounts_only_name_declared_measurement_ports_and_links(self):
        for mounts in ([], {'Center': 'Unmentioned'}, {'Expose': 'Lift_1'}, {'Center': 'Center'},
                       {'Lift_1': 'Center'}, {'Center': ['Lift_1']}):
            self.rules['admission']['mounts'] = mounts
            with self.subTest(mounts=mounts), self.assertRaises(ValueError):
                self.freeze()
            self.assertFalse(self.lock.exists())

    def test_cross_zero_motion_uses_exact_scan_endpoint(self):
        self.plan['mechanism']['assembly']['links'][0]['home'] = 0.02
        self.plan['mechanism']['program']['Index'][1]['to']['Lift_1'] = -0.000001
        checks = [dict(kind='start', tool='Center', target=[0, 0, 0.096], tolerance=1e-5),
                  dict(kind='hold', tool='Center', target=[0, 0, 0.075999], tolerance=0.0002, seconds=0.03)]
        self.rules['requirements'] = [dict(quote=self.brief.decode(), check=c) for c in checks]
        self.freeze()
        self.submit(self.plan)
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_missing_and_invalid_first_draft_remain_in_denominator(self):
        self.freeze(('calibration', 'unanswered', 'empty'))
        self.submit(b'{"version":4,"version":3}')
        self.submit(self.plan, 1)
        (self.sub / 'empty/0').mkdir(parents=True)
        result = self.run_exam()
        self.assertEqual([result[k] for k in ('total', 'missing', 'missing_first', 'first', 'final', 'revisions')],
                         [3, 2, 2, 0, 1, 1])
        self.assertEqual(result['final_rate'], 1 / 3)
        self.assertEqual(result['cases'][0]['attempts'][0]['status'], 'invalid_submission')
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_manual_scope_distinct_from_mechanical_result(self):
        self.brief += '换片过程应安静。'.encode()
        with self.assertRaisesRegex(ValueError, '未引用'):
            self.freeze()
        self.assertFalse(self.lock.exists())
        self.rules['unquantified'].append(dict(quote='换片过程应安静。', reason='原题缺少声压级与测点'))
        self.freeze()
        self.submit(self.plan)
        result = self.run_exam()
        self.assertEqual((result['status'], result['ok'], result['final']), ('pending_review', False, 1))
        self.assertEqual(result['pending_review'], ['calibration'])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_invalid_exam_stops_before_issuing_any_files(self):
        valid = self.rules
        for field, patch in (
            ('requirements', [dict(quote='不存在的原文', check=dict(kind='stroke', joint='Lift_1', minimum=0.1))]),
            ('requirements', [dict(quote=self.brief.decode(), check=dict(kind='axis', joint='Lift_1', value=0, tolerance=1))]),
            ('requirements', [dict(quote=self.brief.decode(), check=dict(kind='stroke', joint='Lift', minimum=0.1))]),
            ('requirements', [dict(quote=self.brief.decode(), check=dict(kind='unsupported', axis='Lift_1'))]),
            ('requirements', [dict(quote=self.brief.decode(), check=dict(kind='stroke', joint='Lift_1', minimum=True))]),
            ('requirements', valid['requirements'] + [dict(quote=self.brief.decode(), check=dict(
                kind='axis', joint='Lift_1', value=0.1, tolerance=0.001))]),
            ('public', []), ('hidden', []), ('hidden', valid['hidden'][:1]),
            ('hidden', valid['hidden'][:1] * 2), ('hidden', [valid['public'][0], valid['hidden'][0]]),
            ('admission', dict(control_dt=0.0115, inputs=valid['admission']['inputs'])),
            ('admission', dict(control_dt=0.01, inputs={'Permti': valid['admission']['inputs']['Permit']})),
            ('version', True), ('unquantified', [{'quote': '试题', 'reason': ''}]),
        ):
            self.rules = dict(valid, **{field: patch})
            with self.subTest(field=field, patch=patch), self.assertRaises(ValueError):
                self.freeze()
            self.assertFalse(self.lock.exists())

    def test_hidden_may_not_add_or_replace_the_assignment(self):
        changes = [dict(program={}), dict(admission={}), dict(checks=[]),
                   dict(physics=dict(gravity=[1, True, 0])), dict(physics=dict(gravity=[0, 0])),
                   dict(physics=dict(dt=0.01)), dict(physics=dict(links={'Lift_1': dict(mass=-0.3)})),
                   dict(physics=dict(links={'Lift_1': dict(friction=0.1)})),
                   dict(physics=dict(links={'Lift_2': dict(mass=0.15)})),
                   dict(physics=dict(motors={'Lift_1': dict(limit=100)}))]
        packet = dict(signal='Permit', value=True, seq=1, t=0.04)
        changes.extend(dict(samples=[dict(tick=4, samples=[dict(packet, **update)])]) for update in
                       ({'signal': 'Permti'}, {'value': 1}, {'t': 0.041}, {'seq': False}, {'other': 3}))
        for change in changes:
            self.rules['hidden'][1] = change
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.freeze()
            self.assertFalse(self.lock.exists())

    def test_stimuli_are_distinct_by_arrival_time_freshness_raw_value_and_environment(self):
        base = self.rules['public'][0]['samples'][0]
        permit = base['samples'][0]
        self.rules['hidden'] = [dict(samples=[dict(tick=1, samples=[dict(permit, seq=i)])]) for i in (2, 3)]
        with self.assertRaisesRegex(ValueError, 'hidden-000.*public-000.*工况重复'):
            self.freeze()
        self.brief += '另测模拟输入 Bias。'.encode()
        self.rules['requirements'][0]['quote'] = self.brief.decode()
        self.rules['admission']['inputs']['Bias'] = dict(source='analog', initial=0, threshold=1, max_age=1)
        analog = dict(signal='Bias', seq=3, t=0.01, value=0.2)
        base['samples'].append(analog)

        def variant(tick=1, seq=1, **reading):
            return dict(samples=[dict(tick=tick, samples=[dict(analog, **reading), dict(permit, seq=seq)])])

        self.rules['hidden'] = [variant(), variant(2)]
        with self.assertRaisesRegex(ValueError, '工况重复'):
            self.freeze()
        self.rules['public'].append(variant(seq=98))
        with self.assertRaisesRegex(ValueError, 'public-001.*public-000'):
            self.freeze()
        self.rules['public'].pop()
        self.rules['hidden'] = [variant(2), variant(2, seq=19)]
        with self.assertRaisesRegex(ValueError, 'hidden-001.*hidden-000'):
            self.freeze()
        self.rules['hidden'] = [variant(), variant(seq=True)]
        with self.assertRaisesRegex(ValueError, '采样无效'):
            self.freeze()
        self.assertFalse(self.lock.exists())
        self.rules['hidden'] = [variant(2), variant(t=0.005), variant(value=0.3),
                                dict(variant(seq=77), physics=dict(gravity=[0, 0, -9.7]))]
        self.freeze()
        saved = load(self.lock / 'private/calibration/contract.json')['scenarios']
        self.assertEqual(len(saved), 5)
        self.assertEqual(saved['hidden-003']['samples'], variant(seq=77)['samples'])

    def test_externally_impossible_requirements_are_paper_errors(self):
        original = deepcopy(self.rules)
        self.rules['admission']['inputs']['Permit']['max_age'] = 0.05
        with self.assertRaisesRegex(ValueError, '超时'):
            self.freeze()
        self.rules = original
        window = original['requirements'][5]['check']
        for check in (dict(kind='signal', signal='Permit', value=True),
                      dict(kind='signal', signal='Expose', value=True),
                      dict(window, minimum=-0.3, maximum=-0.1),
                      dict(window, start=0.2201, end=0.2205), dict(window, end=0.301)):
            self.rules['requirements'].append(dict(quote=self.brief.decode(), check=check))
            with self.subTest(check=check), self.assertRaises(ValueError):
                self.freeze()
            self.rules['requirements'].pop()
            self.assertFalse(self.lock.exists())

    def test_nested_partial_and_adjacent_windows_use_physical_samples(self):
        rows = self.rules['requirements']
        w = rows[5]['check']
        incompatible = dict(w, minimum=0, maximum=0.001)
        for change in (dict(incompatible, start=0.225, end=0.235),
                       dict(incompatible, start=0.239, end=0.255),
                       dict(incompatible, start=0.215, end=0.221),
                       dict(incompatible, start=0.269, end=0.27),
                       dict(w, metric='effort', minimum=-32, maximum=-31)):
            rows.append(dict(rows[5], check=change))
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, '冲突'):
                self.freeze()
            self.assertFalse(self.lock.exists())
            rows.pop()
        rows.append(dict(rows[5], check=dict(w, start=0.23, minimum=w['maximum'], maximum=0.03)))
        rows.append(dict(rows[5], check=dict(incompatible, start=0.24, end=0.26)))
        self.freeze()
        self.assertNotIn('window_overlaps', load(self.lock / 'lock.json')['cases'][0])

    def test_contact_pair_order_and_which_metric_is_measured(self):
        self.brief += 'Lift_1 接触 Pad。'.encode()
        rows = self.rules['requirements']
        normal = dict(kind='window', metric='normal', a='Lift_1', b='Pad', minimum=2, maximum=3,
                      start=0.1, end=0.2)
        rows.append(dict(quote=self.brief.decode(), check=normal))
        other = dict(normal, a='Pad', b='Lift_1', start=0.15, end=0.23, minimum=1, maximum=1)
        for metric in ('normal', 'gap'):
            rows.append(dict(quote=self.brief.decode(), check=dict(other, metric=metric)))
            with self.subTest(metric=metric), self.assertRaisesRegex(ValueError, '冲突'):
                self.freeze()
            rows.pop()
        rows.append(dict(quote=self.brief.decode(), check=dict(other, metric='gap', minimum=0, maximum=0)))
        self.freeze()

    def test_unfixed_step_rejects_only_guaranteed_common_samples(self):
        del self.rules['public'][0]['physics']['dt']
        rows = self.rules['requirements']
        w = rows[5]['check']
        for start, end in ((0.225, 0.226), (0.23, 0.25), (0.219, 0.241)):
            other = dict(w, start=start, end=end, minimum=0, maximum=0.001)
            rows.append(dict(rows[5], check=other))
            with self.subTest(start=start, end=end), self.assertRaisesRegex(ValueError, '必有共同采样'):
                self.freeze()
            rows.pop()
            self.assertFalse(self.lock.exists())

    def test_overlap_between_steps_is_reported_when_step_is_free_and_passes_replay(self):
        self.rules['hidden'] = [dict(physics=dict(links={'Lift_1': dict(mass=x)})) for x in (0.32, 0.36)]
        rows = self.rules['requirements']
        first = len(rows)
        for start, end, lo, hi in ((0.0245, 0.0256, 0.00064, 0.00068), (0.0255, 0.0265, 0.00084, 0.00088)):
            quote = f'Lift_1 在 ({start},{end}] 秒各步末的位移为 {lo} 至 {hi} 米。'
            self.brief += quote.encode()
            rows.append(dict(quote=quote, check=dict(rows[5]['check'], start=start, end=end, minimum=lo, maximum=hi)))
        fixed = openexam_contract.compile_rules(self.brief, encode(self.rules))
        self.assertNotIn('window_overlaps', fixed)
        self.rules['public'][0]['physics']['dt'] = 0.0001
        with self.assertRaisesRegex(ValueError, '冲突'):
            self.freeze()
        del self.rules['public'][0]['physics']['dt']
        sentence = '积分步长 0.001 秒。'
        self.brief = self.brief.replace(sentence.encode(), b'')
        rows[5]['quote'] = rows[5]['quote'].replace(sentence, '')
        self.freeze()
        expected = [dict(requirements=[first, first + 1], start=0.0255, end=0.0256)]
        self.assertEqual(load(self.lock / 'lock.json')['cases'][0]['window_overlaps'], expected)
        self.assertEqual(load(self.lock / 'private/calibration/contract.json')['window_overlaps'], expected)
        self.submit(self.plan)
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        self.assertEqual(result['cases'][0]['window_overlaps'], expected)
        for trial in result['cases'][0]['attempts'][0]['trials']:
            samples = [row['actual'] for row in trial['checks'][first:first + 2]]
            self.assertEqual([s['samples'] for s in samples], [1, 1])
            self.assertEqual([s['minimum_at'] for s in samples], [i * self.plan['physics']['dt'] for i in (25, 26)])
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_pulse_counts_full_high_ticks_low_edges_and_expiring_inputs(self):
        rows = self.rules['requirements']
        pulse = rows[3]['check']
        for count, minimum in ((1, 0.31), (1, 0.3), (2, 0.141), (11, 0.011), (16, 0.001)):
            pulse.update(count=count, minimum=minimum)
            with self.subTest(count=count, minimum=minimum), self.assertRaisesRegex(ValueError, '完整脉冲'):
                self.freeze()
            self.assertFalse(self.lock.exists())
        pulse.update(count=10, minimum=0.011)
        rows.append(dict(rows[3], check=dict(pulse, count=9)))
        with self.assertRaisesRegex(ValueError, '次数冲突'):
            self.freeze()
        rows.pop()
        self.rules['admission']['inputs']['Permit']['max_age'] = 0.25
        with self.assertRaisesRegex(ValueError, '超时'):
            self.freeze()
        self.rules['admission']['inputs']['Permit']['max_age'] = 1
        self.freeze()
        program = self.plan['mechanism']['program']
        flash = program['Index'][-3:]
        flash[1]['seconds'] = 0.01
        program['Index'] = program['Index'][:-3]
        program['Flash'] = [dict(op='repeat', count=10, steps=flash)]
        self.submit(self.plan)
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        for trial in result['cases'][0]['attempts'][0]['trials']:
            self.assertEqual(trial['duration'], 0.30)
            self.assertEqual(len(trial['checks'][3]['actual']), 10)

    def test_pulse_without_specified_clock_still_needs_rising_and_falling_edges(self):
        del self.rules['admission']
        self.rules['public'] = [dict(physics=dict(links={'Lift_1': dict(mass=0.25)}))]
        self.rules['hidden'] = [dict(physics=dict(links={'Lift_1': dict(mass=x)})) for x in (0.32, 0.36)]
        pulse = self.rules['requirements'][3]['check']
        for x in (0.31, 0.30):
            pulse['minimum'] = x
            with self.subTest(minimum=x), self.assertRaisesRegex(ValueError, '完整脉冲'):
                self.freeze()
        pulse['minimum'] = 0.299
        self.freeze()

    def test_entire_scan_must_fit_and_external_interlock_level_must_occur(self):
        self.rules['requirements'][4]['check']['maximum'] = 0.249
        self.rules['requirements'][5]['check']['end'] = 0.245
        with self.assertRaisesRegex(ValueError, '工艺窗口超出'):
            self.freeze()
        self.rules['requirements'][5]['check']['end'] = 0.24
        self.rules['hidden'][1]['samples'] = [dict(tick=0, samples=[dict(signal='Permit', seq=1, t=0, value=True)])]
        with self.assertRaisesRegex(ValueError, 'hidden-001.*Permit'):
            self.freeze()
        self.assertFalse(self.lock.exists())

    def test_tool_load_and_axis_see_actual_states_across_all_variants(self):
        self.brief = ('测点 Center 从高度 0.076 升至 0.096 米，独立试块 Blank 在失重工况下保持原位。'
                      '升降轴 Lift_1 收到 Permit 后从零升到 0.02 米，行程至少 0.019 米。').encode()
        checks = [dict(kind='start', tool='Center', target=[0, 0, 0.076], tolerance=1e-5),
                  dict(kind='hold', tool='Center', target=[0, 0, 0.096], tolerance=0.0002, seconds=0.03),
                  dict(kind='stroke', joint='Lift_1', minimum=0.019),
                  dict(kind='axis_visits', joint='Lift_1', values=[0, 0.02], tolerance=0.0002),
                  dict(kind='load_start', load='Blank', target=[0.2, 0, 0.05], tolerance=1e-6),
                  dict(kind='load_hold', load='Blank', target=[0.2, 0, 0.05], tolerance=1e-6, seconds=0.1)]
        self.rules['requirements'] = [dict(quote=self.brief.decode(), check=c) for c in checks]
        shape = dict(kind='box', size=[0.01] * 3, pose=[0] * 6)
        load_spec = dict(mass=0.1, pose=[0.2, 0, 0.05, 0, 0, 0], friction=0.4, shapes=[shape])
        self.plan['physics'].update(gravity=[0, 0, 0], loads={'Blank': load_spec})
        self.rules['public'][0]['physics'].update(gravity=[0, 0, 0], loads={'Blank': load_spec})
        self.rules['hidden'] = [dict(physics=dict(loads={'Blank': dict(mass=0.2)})),
                                dict(physics=dict(loads={'Blank': dict(friction=0.0)}))]
        self.freeze()
        self.submit(self.plan)
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        actual = result['cases'][0]['attempts'][0]['trials'][0]['checks']
        self.assertGreaterEqual(actual[2]['actual'], 0.019)
        self.assertEqual(len(actual[3]['actual']), 2)
        self.assertEqual(actual[4]['actual'], 0)
        test = self.out / 'calibration/0/hidden-000/plan.json'
        self.assertEqual(load(test)['physics']['loads']['Blank']['mass'], 0.2)
        self.assertEqual(load(test.parent.parent / 'hidden-001/plan.json')['physics']['loads']['Blank']['friction'], 0)

    def test_answer_cannot_substitute_physics_ports_or_self_report(self):
        self.freeze(('calibration', 'ports', 'limits'))
        p = self.plan
        self.submit(dict(p, physics=dict(p['physics'], gravity=[0, 0, 0])))
        self.submit(dict(p, samples=[]), 1)
        self.submit(dict(p, checks=[dict(kind='made_up', actual=0.02)]), 2)
        self.submit(dict(p, mechanism={'path': 'cell.json', 'sha256': 'f' * 64}), key='ports')
        spoof = deepcopy(p)
        mech = spoof['mechanism']
        mech['inputs']['Expose'] = dict(source='joint', joint='Lift_1', value=0, tolerance=0.001)
        mech['program']['Index'] = mech['program']['Index'][:3]
        self.submit(spoof, 1, 'ports')
        self.submit(dict(p, mechanism=dict(p['mechanism'], modules=[dict(path='../fake.json')])), 2, 'ports')
        self.submit(dict(p, physics=dict(p['physics'], motors={'Lift_1': {'limit': 31}})), key='limits')
        high = deepcopy(p)
        high['mechanism']['assembly']['links'][0]['speed'] = 0.3
        self.submit(high, 1, 'limits')
        self.submit(dict(p, samples=[dict(tick=1, samples=[dict(signal='Permit', value=1, seq=1, t=0.01)])]), 2, 'limits')
        result = self.run_exam()
        for case in result['cases']:
            for draft in case['attempts']:
                self.assertEqual((draft['status'], draft['trials']), ('invalid_submission', []))
        self.assertEqual(self.audit(), dict(result, reproduced=True))

    def test_initial_position_cannot_masquerade_as_a_completed_stroke(self):
        self.freeze()
        mech = self.plan['mechanism']
        mech['assembly']['links'][0]['home'] = 0.02
        mech['program']['Index'][1] = dict(op='delay', seconds=0.1)
        self.submit(self.plan)
        first = self.run_exam()['cases'][0]['attempts'][0]['trials'][0]
        self.assertEqual((first['project_status'], first['status']), ('verified', 'requirements_failed'))
        self.assertEqual(first['first_unmet']['check']['kind'], 'axis_start')
        self.assertTrue(first['checks'][2]['ok'])

    def test_contact_duration_counts_only_consecutive_physical_intervals(self):
        for dt, runs, seconds, longest, actual, ok in (
            (0.001, [(25, 125)], 0.1, (25, 125), 0.1, True),
            (0.001, [(26, 126)], 0.1, (26, 126), 0.1, True),
            (0.001, [(26, 125)], 0.1, (26, 125), 0.099, False),
            (0.001, [(25, 75), (77, 126)], 0.1, (25, 75), 0.05, False),
            (0.001, [(25, 75), (77, 177)], 0.1, (77, 177), 0.1, True),
            (0.001, [(26, 126)], 0.10000000000000002, (26, 126), 0.1, False),
            (0.0025, [(0, 40)], 0.1, (0, 40), 0.1, True),
            # 31 intervals last 0.0999999999999999992 s, rounded to 0.1 only in the report.
            (0.0032258064516129032, [(1, 32)], 0.1, (1, 32), 0.1, False),
        ):
            with self.subTest(dt=dt, runs=runs, seconds=seconds):
                check = dict(kind='contact', a='Jaw', b='Part', minimum=1, seconds=seconds)
                row = dict(check=check, actual=None)
                duration = 180 * dt
                for step in range(181):
                    touching = any(lo <= step <= hi for lo, hi in runs)
                    state = dict(t=step * dt, contacts=[dict(a='Jaw', b='Part', normal=1)] if touching else [])
                    openexam_checks._observe(row, state, {}, {}, step % 10 == 0, duration, step)
                self.assertEqual(openexam_checks._finish(row, duration, dt),
                                 dict(check=check, actual=actual, interval=[i * dt for i in longest], ok=ok))

    def test_real_contact_and_independent_signed_window(self):
        plan = load(ROOT / 'examples/coupled/press.json')
        plan['physics']['links']['Jaw']['friction'] = 0.5
        self.brief = 'Jaw 须压住 obstacle/0，末段 0.10 秒法向力 3 牛，容差 0.01 牛。'.encode()
        checks = [dict(kind='contact', a='Jaw', b='obstacle/0', minimum=2.9, seconds=0.1),
                  dict(kind='window', metric='normal', a='Jaw', b='obstacle/0', minimum=2.99, maximum=3.01,
                       start=0.55, end=0.65),
                  dict(kind='window', metric='force', axis='Jaw', minimum=-3.01, maximum=-2.99, start=0.55, end=0.65),
                  dict(kind='window', metric='gap', a='Jaw', b='obstacle/0', minimum=0, maximum=0, start=0.55, end=0.65)]
        scenarios = [dict(physics=dict(links={'Jaw': dict(friction=mu)})) for mu in (0.5, 0.3, 0.4)]
        self.rules = dict(version=1, domain='压紧', unquantified=[], public=scenarios[:1], hidden=scenarios[1:],
                          requirements=[dict(quote=self.brief.decode(), check=c) for c in checks])
        self.freeze()
        self.submit(plan)
        result = self.run_exam()
        self.assertTrue(result['ok'], result['cases'][0]['first_unmet'])
        test = result['cases'][0]['attempts'][0]['trials'][0]
        self.assertEqual(test['checks'][2]['actual']['samples'], 100)
        self.assertLess(test['checks'][2]['actual']['maximum'], 0)
        records = self.out / 'calibration/0/public-000/records'
        lines = (records / 'steps.jsonl').read_bytes().splitlines()
        inside = json.loads(lines[589])
        inside['state']['contacts'] = []
        lines[589] = encode(inside)
        (records / 'steps.jsonl').write_bytes(b'\n'.join(lines) + b'\n')
        mutated = openexam_checks.measure(self.rules['requirements'], plan, records, load(records / 'result.json'))
        self.assertEqual(mutated[1]['actual']['failed'], 1)
        self.assertEqual(mutated[3]['actual']['failed'], 1)
        self.assertFalse(self.audit()['reproduced'])

    def test_external_pin_and_exact_replay_inputs(self):
        self.freeze()
        path = self.submit(self.plan)
        with self.assertRaisesRegex(ValueError, '指纹'):
            openexam.run(self.lock, self.sub, self.out, fingerprint='0' * 64)
        with self.assertRaisesRegex(ValueError, '版本'):
            trials.run(self.lock, self.sub, self.out, fingerprint=self.pin)
        changed = self.lock / 'private/calibration/rules.json'
        raw = changed.read_bytes()
        changed.write_bytes(raw + b' ')
        with self.assertRaisesRegex(ValueError, '冻结字节'):
            self.run_exam()
        self.assertFalse(self.out.exists())
        changed.write_bytes(raw)
        self.assertTrue(self.run_exam()['ok'])
        for path in (self.out / 'exam.json', self.lock / 'public/calibration/brief.md', path):
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            self.assertFalse(self.audit()['reproduced'])
            path.write_bytes(original)
        self.assertTrue(self.audit()['reproduced'])

    def test_ulp_boundary_and_independent_min_max(self):
        window = dict(kind='window', metric='tracking', axis='X', start=0.3, end=0.6, minimum=0.1, maximum=0.1)
        row = dict(check=window, actual=dict(samples=0, failed=0))
        for i in range(7):
            state = dict(t=i * 0.1, q={'X': 0.2 if i > 3 else -0.8})
            trials_checks._observe(row, state, {}, {}, {'X': 0.3}, state['t'])
        result = trials_checks._finish(row, state, None)
        self.assertTrue(result['ok'])
        self.assertEqual(result['actual']['samples'], 3)
        self.assertEqual(result['actual']['minimum'], 0.1)

    def test_minimal_stroke_only_contract_has_no_implicit_design(self):
        brief = '相机升降轴 Z_1 的行程至少 0.04 米。'.encode()
        rules = dict(version=1, domain='相机定位', unquantified=[],
                     requirements=[dict(quote=brief.decode(), check=dict(kind='stroke', joint='Z_1', minimum=0.04))],
                     public=[dict(physics=dict(gravity=[0, 0, -9.81]))],
                     hidden=[dict(physics=dict(gravity=[0, 0, g])) for g in (-9.7, -9.9)])
        contract = openexam_contract.compile_rules(brief, encode(rules))
        self.assertEqual(contract['admission'], {})
        self.assertEqual(len(contract['scenarios']), 3)
