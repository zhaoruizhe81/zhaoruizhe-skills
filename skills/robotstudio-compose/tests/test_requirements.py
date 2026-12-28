"""External requirements must survive a candidate that awards itself a pass."""

import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'platform'
BRIEFS = EXAMPLES / 'briefs'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import project
from robotics.requirements import _clearance, _corner, freeze, judge


class Requirements(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.brief = self.root / 'brief.md'
        self.contract = self.root / 'contract.json'
        self.rules = self.root / 'rules.json'
        self.plan = self.root / 'input.json'

    def example(self, name):
        if name == 'transfer':
            self.brief = BRIEFS / 'transfer-requirements.md'
            freeze(self.brief, self.contract)
        else:
            self.brief = BRIEFS / f'{name}.md'
            freeze(self.brief, self.contract, BRIEFS / f'{name}-requirements.json')
        return load(EXAMPLES / f'{name}.json')

    def candidate(self, raw, name='run', retry=False, passed=True):
        data = project.encode(raw)
        self.plan.write_bytes(data)
        folder = self.root / name
        report = project.run(raw, data, folder, 'kinematic', retry=retry)
        self.assertEqual(report['ok'], passed, report['verdict']['issues'])
        return folder

    def assess(self, project_path):
        return judge(self.brief, self.contract, self.plan, project_path)

    def bind(self, text, rows, name='contract'):
        self.brief.write_text(text, encoding='utf-8')
        self.contract = self.root / f'{name}.json'
        self.rules.write_bytes(project.encode({'version': 1, 'requirements': rows}))
        return freeze(self.brief, self.contract, self.rules)

    def test_historical_contract_fingerprints_and_manual_checks(self):
        expected = {
            'airport': '1d1cc7e8e6916ea8ee2be6c82ef1a1a0a09d248eb629a1381d143468f0109164',
            'gasket': '59310a8933c8d51233221ac258500040358e741ef24948ff46dfb2a24fcf814b',
            'transfer': 'd5e4d180134790c4ee6869b02b4bbfb8b9c89d4c975687adcdfe382823675ae4',
        }
        for name, fp in expected.items():
            with self.subTest(name=name):
                self.contract = self.root / f'{name}.json'
                self.example(name)
                data = load(self.contract)
                self.assertEqual(data['fingerprint'], fp)
                self.assertNotIn('coverage', data)
                self.assertEqual(data['uncovered'][-1]['line'], 10 if name == 'transfer' else 9)
        p19 = BRIEFS / 'p19'
        for name, fp in load(p19 / 'lock.json')['fingerprints'].items():
            with self.subTest(name=name):
                report = freeze(
                    p19 / f'{name}.md', self.root / f'{name}.json', p19 / f'{name}.json'
                )
                self.assertEqual(report['fingerprint'], fp)
                self.assertFalse(report['scope_complete'])
                self.assertTrue(report['coverage']['manual'])
                self.assertFalse(report['coverage']['issues'])

    def test_whole_citation_does_not_cover_second_release(self):
        text = '转运总时长不超过20秒，且必须在10秒内完成第二次释放。'
        cycle = {'id': 'cycle', 'line': 1, 'source': text, 'kind': 'duration', 'maximum': 20}
        frozen = self.bind(text, [cycle])
        self.assertEqual(load(self.contract)['uncovered'], [])
        self.assertEqual(frozen['coverage']['citation_gaps'], [])
        self.assertEqual(frozen['uncovered'], [{'line': 1, 'text': '10秒内完成第二次释放'}])
        duration, release = frozen['coverage']['atoms']
        self.assertEqual(duration['covered_by'], ['cycle'])
        self.assertEqual(release['cited_by'], ['cycle'])
        self.assertEqual(release['covered_by'], [])
        self.assertEqual(release['expected'], {'index': 2, 'maximum': 10})
        bundle = self.candidate(load(EXAMPLES / 'transfer.json')) / 'project.zip'
        result = judge(
            self.brief, self.contract, self.plan, bundle, fingerprint=frozen['fingerprint']
        )
        self.assertTrue(result['reproduced'] and result['plan_ok'])
        self.assertFalse(result['ok'] or result['scope_complete'])
        self.assertEqual(result['results'][0]['actual'], 14.95)
        self.assertEqual(result['coverage'], frozen['coverage'])
        self.assertEqual(result['status'], 'requirements_review')
        self.assertEqual(result['first_unmet']['code'], 'condition_missing')
        self.assertEqual(result['first_unmet']['column'], 17)

    def test_release_deadline_measures_completion_independently_of_duration(self):
        text = '转运总时长不超过20秒，且必须在10秒内完成第二次释放。'
        cycle = {'id': 'cycle', 'line': 1, 'source': text, 'kind': 'duration', 'maximum': 20}
        release = dict(cycle, id='drop', kind='release_deadline', item='part', index=2, maximum=10)
        report = self.bind(text, [cycle, release])
        self.assertTrue(report['scope_complete'])
        self.assertEqual(report['coverage']['atoms'][1]['covered_by'], ['drop'])
        raw = load(EXAMPLES / 'transfer.json')
        failed = self.assess(self.candidate(raw) / 'project.zip')
        self.assertEqual(failed['status'], 'requirements_failed')
        self.assertEqual(failed['first_unmet']['id'], 'drop')
        self.assertEqual(failed['first_unmet']['actual']['t'], 14.95)
        self.assertTrue(failed['results'][0]['ok'])
        for robot in raw['robots'].values():
            robot['speed'] = 1
        raw['tasks']['unload']['steps'].append({'op': 'delay', 'seconds': 4})
        passed = self.assess(self.candidate(raw, 'early'))
        self.assertEqual(passed['status'], 'requirements_passed')
        self.assertEqual(passed['results'][1]['actual']['t'], 8.5)
        self.assertEqual(passed['results'][0]['actual'], 12.5)

    def test_deadline_boundary_ordinal_and_absent_release(self):
        self.brief.write_text(
            '验收 early：工件 part 第 1 次释放时间≤5.75 秒。\n'
            '验收 exact：工件 part 第 2 次释放时间≤14.95 秒。\n'
            '验收 startOnly：工件 part 第 2 次释放时间≤14.90 秒。\n'
            '验收 missing：工件 part 第 3 次释放时间≤20 秒。\n'
            '验收 other：工件 another 第 1 次释放时间≤20 秒。',
            encoding='utf-8',
        )
        frozen = freeze(self.brief, self.contract)
        self.assertTrue(frozen['scope_complete'])
        out = self.assess(self.candidate(load(EXAMPLES / 'transfer.json')))
        self.assertEqual([r['ok'] for r in out['results']], [True, True, False, False, False])
        self.assertEqual(out['first_unmet']['actual']['t'], 14.95)
        self.assertIn('仅发现 2 次释放', out['results'][3]['detail'])
        self.assertIn('仅发现 0 次释放', out['results'][4]['detail'])

    def test_separate_quotes_and_unreferenced_deadline(self):
        text = '总用时不超过 20 秒，且必须在 10 秒内完成第 2 次释放。'
        cycle = {
            'id': 't',
            'line': 1,
            'kind': 'duration',
            'maximum': 20,
            'source': '总用时不超过 20 秒',
        }
        drop = dict(
            cycle,
            id='d',
            kind='release_deadline',
            source='10 秒内完成第 2 次释放',
            item='part',
            index=2,
            maximum=10,
        )
        missing = self.bind(text, [cycle])
        self.assertEqual(missing['coverage']['issues'][0]['cited_by'], [])
        complete = self.bind(text, [cycle, drop], 'split')
        self.assertTrue(complete['scope_complete'])
        self.assertFalse(complete['uncovered'])
        self.assertEqual(complete['coverage']['citation_gaps'], [{'line': 1, 'text': '且必须在'}])
        for edit in ({'maximum': 0}, {'maximum': True}, {'index': 0}, {'index': 1.5}, {'item': ''}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.bind(text, [cycle, dict(drop, **edit)], 'bad')
            self.assertFalse(self.contract.exists())

    def test_wrong_or_unrelated_rules_cannot_replace_deadlines(self):
        text = '总时长≤20秒，工件 part 第 2 次释放不得晚于十秒。'
        cycle = {'id': 'cycle', 'line': 1, 'source': text, 'kind': 'duration', 'maximum': 20}
        release = dict(cycle, id='drop', kind='release_deadline', item='part', index=2, maximum=10)
        bundle = self.candidate(load(EXAMPLES / 'transfer.json'))
        for i, rule in enumerate(
            (
                dict(release, maximum=20),
                dict(release, index=1),
                dict(release, source='总时长≤20秒', maximum=20),
                {
                    'id': 'where',
                    'line': 1,
                    'source': text,
                    'kind': 'release',
                    'item': 'part',
                    'index': 2,
                    'at': [4.6, 2.6, 0.5],
                    'tolerance': 0.001,
                },
            )
        ):
            with self.subTest(rule=rule):
                frozen = self.bind(text, [cycle, rule], f'wrong{i}')
                self.assertFalse(frozen['scope_complete'])
                result = self.assess(bundle)
                self.assertTrue(all(r['ok'] for r in result['results']))
                self.assertFalse(result['ok'])
                self.assertEqual(result['status'], 'requirements_review')
                self.assertEqual(result['first_unmet']['kind'], 'release_deadline')
        for i, rule in enumerate((dict(release, item='other'), dict(release, maximum=30))):
            frozen = self.bind(text, [cycle, release, dict(rule, id='extra')], f'conflict{i}')
            self.assertEqual(frozen['coverage']['issues'][0]['code'], 'condition_mismatch')

    def test_conditions_match_their_own_line_and_leave_unknown_text_for_review(self):
        text = '工件 part 必须在六秒内完成首次释放，并且第2次释放须在15秒内完成。'
        first = {
            'id': 'a',
            'line': 1,
            'source': text,
            'kind': 'release_deadline',
            'item': 'part',
            'index': 1,
            'maximum': 6,
        }
        second = dict(first, id='b', index=2, maximum=15)
        report = self.bind(text, [second, first])
        self.assertEqual([x['covered_by'] for x in report['coverage']['atoms']], [['a'], ['b']])
        self.assertTrue(report['scope_complete'])
        more = self.bind(text + '\n信号 loaded 末态为真。', [first, second], 'signal')
        self.assertEqual(more['coverage']['issues'][0]['line'], 2)
        self.assertEqual(more['coverage']['issues'][0]['kind'], 'signal')
        extra = text + '现场另查吸盘磨损。'
        self.bind(extra, [dict(first, source=extra), dict(second, source=extra)], 'manual')
        out = self.assess(self.candidate(load(EXAMPLES / 'transfer.json')))
        self.assertTrue(out['ok'])
        self.assertFalse(out['scope_complete'])
        self.assertEqual(out['status'], 'covered_passed')
        self.assertEqual(out['coverage']['manual'], [{'line': 1, 'text': '现场另查吸盘磨损'}])

    def test_deadline_binds_the_item_and_keeps_the_actor_for_review(self):
        drop = {'id': 'drop', 'line': 1, 'kind': 'release_deadline', 'index': 2, 'maximum': 10}
        for i, text in enumerate(
            (
                '工件 part 的第二次释放截止时间为10秒。',
                '工件 part 第2次释放时刻不得超过10秒。',
                '工件 part 必须于10秒内完成第二次释放。',
                '机器人 arm 在10秒内完成工件 part 的第二次释放。',
            )
        ):
            with self.subTest(text=text):
                rule = dict(drop, item='part', source=text)
                report = self.bind(text, [rule], f'item{i}')
                self.assertFalse(report['coverage']['issues'])
                self.assertEqual(report['coverage']['atoms'][0]['expected']['item'], 'part')
                self.assertEqual(report['scope_complete'], not text.startswith('机器人'))
                wrong = self.bind(text, [dict(rule, item='arm')], f'actor{i}')
                self.assertEqual(wrong['coverage']['issues'][0]['code'], 'condition_mismatch')
        for i, text in enumerate(
            ('机器人 arm 在10秒内完成第二次释放。', '机械臂 arm 第二次释放≤10秒。')
        ):
            report = self.bind(text, [dict(drop, item='part', source=text)], f'unnamed{i}')
            self.assertFalse(report['coverage']['issues'])
            self.assertNotIn('item', report['coverage']['atoms'][0]['expected'])
            self.assertIn('arm', report['coverage']['manual'][0]['text'])

    def test_freeze_without_plan_and_recompile_with_original_bytes(self):
        self.brief.write_text('验收 cycle：总时长≤5 秒。\n实物另检。', encoding='utf-8')
        first = freeze(self.brief, self.contract)
        self.assertEqual(first['uncovered'], [{'line': 2, 'text': '实物另检'}])
        self.assertEqual(first['brief_sha256'], project.file_digest(self.brief))
        self.assertEqual(
            first['fingerprint'], freeze(self.brief, self.root / 'two.json')['fingerprint']
        )
        with self.assertRaises(FileExistsError):
            freeze(self.brief, self.contract)
        original = self.brief.read_bytes()
        self.brief.write_bytes(original + b'\n')
        self.assertEqual(self.assess(self.root)['status'], 'invalid_contract')
        self.brief.write_bytes(original)
        # Even a recomputed outer fingerprint cannot replace a compiled literal.
        altered = load(self.contract)
        altered['requirements'][0]['maximum'] = 60
        del altered['fingerprint']
        altered['fingerprint'] = project.sha(project.encode(altered))
        self.contract.write_bytes(project.encode(altered))
        self.assertEqual(self.assess(self.root)['status'], 'invalid_contract')

    def test_reject_unmeasurable_or_unsafe_input_at_freeze(self):
        for text in (
            '只写普通文字。',
            '验收 bad：执行 import os。',
            '验收 bad：总时长≤1+2 秒。',
            '验收 bad：总时长≤-1 秒。',
            '验收 t：总时长≤5 秒。\n验收 t：总时长≤6 秒。',
        ):
            self.brief.write_text(text, encoding='utf-8')
            with self.subTest(text=text), self.assertRaises(ValueError):
                freeze(self.brief, self.contract)
            self.assertFalse(self.contract.exists())
        self.brief.write_text('5 秒完工，5 秒后复检。', encoding='utf-8')
        valid = {'id': 'cycle', 'kind': 'duration', 'line': 1, 'source': '5 秒完工', 'maximum': 5}
        for edit in [
            {'kind': 'eval'},
            {'expression': 'print(42)'},
            {'maximum': True},
            {'maximum': '5'},
            {'line': 2},
            {'source': '5 秒'},
            {'source': '缺失引文'},
        ]:
            self.rules.write_bytes(
                project.encode({'version': 1, 'requirements': [dict(valid, **edit)]})
            )
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                freeze(self.brief, self.contract, self.rules)
            self.assertFalse(self.contract.exists())
        self.rules.write_bytes(b'{"version":1,"version":1,"requirements":[]}')
        with self.assertRaisesRegex(ValueError, '重复字段'):
            freeze(self.brief, self.contract, self.rules)

    def test_plain_text_citation_sidecar_hash_and_snapshot(self):
        self.brief.write_text(
            '五秒完工，另查稳定性。\n验收 tip：机器人 R 最终末端 (1,2,0.55) 米，误差≤0 米。',
            encoding='utf-8',
        )
        sidecar = {
            'version': 1,
            'brief_sha256': project.file_digest(self.brief),
            'requirements': [
                {'id': 'time', 'kind': 'duration', 'maximum': 5, 'line': 1, 'source': '五秒完工'}
            ],
        }
        self.rules.write_bytes(b'\xef\xbb\xbf' + project.encode(sidecar) + b'\r\n')
        report = freeze(self.brief, self.contract, self.rules)
        self.assertEqual(report['rules_sha256'], project.file_digest(self.rules))
        self.assertEqual(report['uncovered'], [{'line': 1, 'text': '另查稳定性'}])
        updated = self.root / 'changed.md'
        updated.write_bytes(self.brief.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, '题面指纹'):
            freeze(updated, self.root / 'other.json', self.rules)
        self.rules.write_bytes(b'{}')
        result = self.assess(self.candidate(probe()))
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['fingerprint'], report['fingerprint'])
        replacement = self.root / 'replacement.json'
        sidecar['requirements'][0]['maximum'] = 60
        self.rules.write_bytes(project.encode(sidecar))
        freeze(self.brief, replacement, self.rules)
        bound = judge(
            self.brief, replacement, self.plan, self.root, fingerprint=report['fingerprint']
        )
        self.assertEqual(bound['status'], 'invalid_contract')
        self.assertIn('外部留存指纹', bound['first_unmet']['detail'])
        changed = load(self.contract)
        changed['rules_text'] += ' '
        self.contract.write_bytes(project.encode(changed))
        self.assertEqual(self.assess(self.root)['status'], 'invalid_contract')

    def test_item_directory_zip_and_forged_trace(self):
        folder = self.candidate(self.example('transfer'))
        result = self.assess(folder)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result, self.assess(folder / 'project.zip'))
        rows = {row['id']: row for row in result['results']}
        self.assertLess(rows['handoff']['actual']['t'], rows['delivery']['actual']['t'])
        self.assertEqual(rows['goal']['actual']['at'], [4.6, 2.6, 0.5])
        key = 'pass-0/trace.json'
        trace = load(folder / key)
        trace['frames'][1]['robots']['left']['axis'] = [1, 0, 0]
        (folder / key).write_bytes(project.encode(trace))
        manifest = load(folder / 'run.json')
        manifest['files'][key] = project.file_digest(folder / key)
        (folder / 'run.json').write_bytes(project.encode(manifest))
        result = self.assess(folder)
        self.assertEqual(result['status'], 'unreproduced')
        self.assertIn('确定性复放不符', result['first_unmet']['detail'])
        self.assertFalse(result['results'])

    def test_delete_or_relax_internal_goal_but_move_item_100_mm_off_target(self):
        raw = self.example('transfer')
        raw['tasks']['unload']['steps'][-2]['to'][0] += 0.1
        for mode in ('deleted', 'relaxed'):
            plan = deepcopy(raw)
            if mode == 'deleted':
                plan['checks'] = plan['checks'][1:]
            else:
                plan['checks'][0]['tolerance'] = 0.2
            result = self.assess(self.candidate(plan, mode) / 'project.zip')
            self.assertTrue(result['plan_ok'] and result['reproduced'])
            self.assertFalse(result['ok'])
            self.assertEqual(result['first_unmet']['id'], 'delivery')
            failed = {r['id']: r for r in result['results'] if not r['ok']}
            self.assertEqual(set(failed), {'goal', 'delivery'})
            self.assertAlmostEqual(failed['goal']['actual']['error'], 0.1)

    def test_failed_project_and_swapped_plan_do_not_enter_external_scoring(self):
        raw = self.example('transfer')
        raw['checks'][0]['at'][0] -= 1
        folder = self.candidate(raw, passed=False)
        result = self.assess(folder)
        self.assertEqual(result['status'], 'project_failed')
        self.assertFalse(result['results'])
        self.assertTrue(result['reproduced'])
        self.plan.write_bytes(self.plan.read_bytes() + b' ')
        self.assertEqual(self.assess(folder)['status'], 'unreproduced')

    def test_explicit_stop_window_includes_bracketing_frames_and_requires_full_evidence(self):
        line = '验收 park：机器人 R 在 0.05～0.25 秒静止于 (1,2) 米，偏航 0 弧度，位置误差≤0 米，偏航误差≤0 弧度。'
        self.brief.write_text(line, encoding='utf-8')
        freeze(self.brief, self.contract)
        raw = probe()
        raw['tasks']['read']['steps'] = [{'op': 'delay', 'seconds': 0.3}]
        out = self.assess(self.candidate(raw))
        self.assertTrue(out['ok'], out)
        self.assertEqual(out['results'][0]['actual']['interval'], [0, 0.3])
        raw['tasks']['read']['steps'][0]['seconds'] = 0.2
        out = self.assess(self.candidate(raw, 'short'))
        self.assertEqual(out['first_unmet']['id'], 'park')

    def test_range_identity_first_hit_and_tie_even_when_deltas_match(self):
        self.brief.write_text(
            '两次都命中 gate。\n验收 stroke：机器人 R 第 1 次减第 2 次读数为 1±0.01 米。',
            encoding='utf-8',
        )
        rule = {
            'id': 'hit',
            'line': 1,
            'source': '两次都命中 gate。',
            'kind': 'samples',
            'robot': 'R',
            'target': 'gate',
            'windows': [[0, 0], [0.2, 0.2]],
            'min_range': 4,
            'max_noise': 0,
        }
        project.put(self.rules, {'version': 1, 'requirements': [rule]})
        freeze(self.brief, self.contract, self.rules)
        raw = probe()
        self.assertTrue(self.assess(self.candidate(raw))['ok'])
        for mode in ('occluded', 'tied'):
            plan = deepcopy(raw)
            bodies = plan['scene']['objects']
            bodies['other'] = dict(bodies['gate'], kind='cylinder', size=[0.2, 0.2, 1])
            if mode == 'occluded':
                bodies['gate'] = dict(
                    bodies['gate'], pose=[4, 2, 0.5, 0], motion=[[0, 4, 2], [0.2, 3, 2]]
                )
            result = self.assess(self.candidate(plan, mode))
            self.assertTrue(result['plan_ok'])
            self.assertTrue(result['results'][0]['ok'])
            self.assertEqual(result['first_unmet']['id'], 'hit')
            targets = result['first_unmet']['actual']['readings'][0]['targets']
            self.assertEqual(targets, ['other'] if mode == 'occluded' else ['gate', 'other'])

    @unittest.skipUnless(find_spec('numpy'), '移动导航需要 NumPy')
    def test_airport_between_samples_drift_and_short_return(self):
        raw = self.example('airport')
        raw['checks'] = [raw['checks'][-1]]
        raw['tasks']['Patrol']['steps'][4:4] = [
            {'op': 'navigate', 'goal': [6.4, 3.5, yaw]} for yaw in (0.01, 0)
        ]
        raw['scene']['objects']['Pusher']['motion'][-1][1] = 8.7
        result = self.assess(self.candidate(raw))
        self.assertTrue(result['plan_ok'] and result['reproduced'])
        rows = {r['id']: r for r in result['results']}
        self.assertEqual({rid for rid in rows if not rows[rid]['ok']}, {'park', 'return', 'pusher'})
        self.assertAlmostEqual(rows['park']['actual']['max_rotation'], 0.01)
        self.assertAlmostEqual(rows['return']['actual']['error'], 0.1, places=5)
        self.assertEqual([x['t'] for x in rows['beam']['actual']['readings']], [20, 31, 41])

    @unittest.skipUnless(find_spec('numpy'), '扫描需要 NumPy')
    def test_gasket_removed_opening_and_raised_nozzle_pass_internal_checks(self):
        raw = self.example('gasket')
        raw['surfaces']['Cover']['holes'] = []
        for step in raw['tasks']['Seal']['steps']:
            for field in ('via', 'to'):
                if field in step and step[field][2] == 0.01:
                    step[field][2] += 0.003
        result = self.assess(self.candidate(raw) / 'project.zip')
        self.assertTrue(result['plan_ok'] and result['reproduced'])
        failed = {r['id']: r['actual'] for r in result['results'] if not r['ok']}
        self.assertEqual(set(failed), {'plate', 'activated', 'seal'})
        self.assertEqual(failed['plate']['holes'], [])
        self.assertAlmostEqual(failed['activated'][0]['area'], 0.7552)
        self.assertGreater(failed['activated'][0]['outside'], 0)
        self.assertAlmostEqual(failed['seal']['max_error'], 0.003)

    @unittest.skipUnless(find_spec('numpy'), '扫描需要 NumPy')
    def test_gasket_vertical_arc_then_polyline_passes_all_internal_checks(self):
        raw = self.example('gasket')
        steps = raw['tasks']['Seal']['steps']
        steps[4]['to'][0] = 0.999
        steps[5].update(via=[1, 0.1, 0.0101], to=[1.001, 0.1, 0.01])
        points = [fillet(i * math.pi / 12) for i in range(1, 7)]
        steps.insert(6, {'op': 'path', 'frame': 'Panel', 'points': points, 'speed': 0.16})
        out = self.assess(self.candidate(raw) / 'project.zip')
        self.assertTrue(out['plan_ok'] and out['reproduced'])
        self.assertEqual(out['status'], 'requirements_failed')
        self.assertEqual(out['first_unmet']['id'], 'seal')
        actual = out['first_unmet']['actual']
        self.assertLess(actual['max_error'], 0.002)
        self.assertEqual((actual['arcs'], actual['corners']), (4, 3))
        (bad,) = [c for c in actual['corner_checks'] if not c['ok']]
        self.assertEqual(bad['quadrant'], [1, -1])
        self.assertAlmostEqual(bad['normal_error'], math.pi / 2)
        self.assertAlmostEqual(bad['radius_error'], 0.1 - 0.00505)
        self.assertGreater(bad['center_error'], 0.09)
        self.assertLess(bad['sweep'], 0.03)

    @unittest.skipUnless(find_spec('numpy'), '扫描需要 NumPy')
    def test_gasket_contiguous_split_arcs_pass(self):
        raw = self.example('gasket')
        steps = raw['tasks']['Seal']['steps']
        steps[5:6] = [
            dict(steps[5], via=fillet(math.pi / 8), to=fillet(math.pi / 4)),
            dict(steps[5], via=fillet(3 * math.pi / 8)),
        ]
        next(c for c in raw['checks'] if c['id'] == 'FourFillets')['exact'] = 5
        out = self.assess(self.candidate(raw))
        self.assertTrue(out['ok'], out)
        actual = next(c['actual'] for c in out['results'] if c['id'] == 'seal')
        self.assertEqual((actual['arcs'], actual['corners']), (5, 4))
        (split,) = [c for c in actual['corner_checks'] if c['arcs'] == 2]
        self.assertAlmostEqual(split['sweep'], math.pi / 2)

    def test_corner_needs_both_tangencies_and_a_single_directed_sweep(self):
        points = []
        for i in range(9):
            x, y, _ = fillet(i * math.pi / 16)
            points.append((x - 0.6, y - 0.4, 0))

        def check(pts, spans, direction=1):
            return _corner(pts, spans, (1, -1), (0.4, 0.2), 0.1, direction)

        # A clockwise turn may start midway round the corner and finish at the seam.
        clockwise = points[4::-1] + points[:3:-1]
        self.assertTrue(check(clockwise, [(0, 4), (5, 9)], -1)['ok'])
        self.assertFalse(check(points, [(0, 8)], -1)['forward'])
        partial = check(points, [(1, 8)])
        self.assertFalse(partial['ok'])
        self.assertAlmostEqual(partial['radius_error'], 0)
        self.assertGreater(partial['endpoint_error'], 0.01)
        gap = check(points, [(0, 3), (5, 8)])
        self.assertFalse(gap['ok'])
        self.assertFalse(gap['connected'])
        self.assertAlmostEqual(gap['endpoint_error'], 0)
        self.assertAlmostEqual(gap['sweep'], 3 * math.pi / 8)
        self.assertFalse(check(points, [(0, 1), (1, 8)])['ok'])

    @unittest.skipUnless(find_spec('numpy'), '扫描需要 NumPy')
    def test_zero_retreat_still_requires_head_outside_before_permit(self):
        rows = {r['id']: r for r in load(BRIEFS / 'gasket-requirements.json')['requirements']}
        plate = dict(rows['plate'], line=1)
        text = 'Plasma 扫描完须退至板外才可置位 PanelClear，Dispenser 在板外等待。'
        permit = dict(rows['permit'], line=2, source=text, minimum=0)
        self.brief.write_text(plate['source'] + '\n' + text, encoding='utf-8')
        project.put(self.rules, {'version': 1, 'requirements': [plate, permit]})
        fp = freeze(self.brief, self.contract, self.rules)['fingerprint']
        raw = load(EXAMPLES / 'gasket.json')
        steps = raw['tasks']['Activate']['steps']
        steps.append(steps[2])
        steps[2] = dict(steps[2], to=[0.6, 0.1, 1.1])
        bundle = self.candidate(raw) / 'project.zip'
        out = judge(self.brief, self.contract, self.plan, bundle, fingerprint=fp)
        self.assertTrue(out['plan_ok'] and out['reproduced'])
        self.assertEqual(out['status'], 'requirements_failed')
        self.assertEqual(out['first_unmet']['id'], 'permit')
        actual = out['first_unmet']['actual']
        self.assertFalse(actual['head_outside'])
        self.assertTrue(actual['waiting_outside'])
        self.assertAlmostEqual(actual['retreat'], -0.1)

    def test_clearance_edges_corners_and_entire_wait_interval(self):
        rule = {'robot': 'A', 'waiting': 'B', 'signal': 'go', 'surface': 'plate', 'minimum': 0}
        plane = {'size': [1, 1], 'origin': [0, 0, 0], 'u': [1, 0, 0], 'v': [0, 1, 0]}
        cmd = {'signal': 'go', 'value': True}
        plan = {'tasks': {name: {'steps': [cmd]} for name in ('A', 'B')}}
        scan = {'surface': 'plate', 'robot': 'A', 'end': 1}
        frames = []
        for i in range(3):
            robots = {
                'A': {'tcp': [-0.12, -0.16, 1], 'op': 'set', 'step': 'A/1'},
                'B': {'tcp': [0.5, -0.01, 1], 'op': 'wait', 'step': 'B/1'},
            }
            frames.append({'t': i, 'robots': robots, 'signals': {'go': i == 2}})

        def check(samples, minimum=0):
            tr = {'frames': samples, 'processes': [scan]}
            return _clearance(dict(rule, minimum=minimum), plane, tr, plan)

        self.assertTrue(check(frames)[0])
        self.assertTrue(check(frames, 0.2)[0])
        self.assertFalse(check(frames, 0.201)[0])
        for name, tick in [('A', 1), ('A', 2), ('B', 0), ('B', 1), ('B', 2)]:
            for x, y in [(0, 0.5), (1, 0.5), (0.5, 0), (0.5, 1), (1, 1), (0.5, 0.5)]:
                with self.subTest(robot=name, tick=tick, x=x, y=y):
                    changed = deepcopy(frames)
                    changed[tick]['robots'][name]['tcp'] = [x, y, 1]
                    ok, actual = check(changed)
                    self.assertFalse(ok)
                    self.assertEqual(actual['head_outside'], name != 'A')
                    self.assertEqual(actual['waiting_outside'], name != 'B')

    @unittest.skipUnless(find_spec('numpy'), '移动导航需要 NumPy')
    def test_retry_judges_final_pass_only(self):
        self.brief.write_text('验收 cycle：总时长≤15 秒。', encoding='utf-8')
        freeze(self.brief, self.contract)
        folder = self.candidate(load(EXAMPLES / 'crossing.json'), retry=True)
        result = self.assess(folder / 'project.zip')
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['attempt'], 1)
        self.assertEqual(
            result['trace_sha256'], project.file_digest(folder / 'pass-1' / 'trace.json')
        )


def fillet(angle):
    return [1 + 0.1 * math.sin(angle), 0.2 - 0.1 * math.cos(angle), 0.01]


def probe():
    gate = {
        'kind': 'box',
        'size': [0.2, 1, 1],
        'pose': [3.1, 2, 0.5, 0],
        'motion': [[0, 3.1, 2], [0.2, 2.1, 2]],
    }
    return {
        'version': 2,
        'title': '双次读数',
        'scene': {'size': [6, 4], 'objects': {'gate': gate}},
        'robots': {'R': {'kind': 'mobile', 'pose': [1, 2, 0], 'sensors': {'noise': 0}}},
        'tasks': {
            'read': {
                'robot': 'R',
                'steps': [{'op': 'sample'}, {'op': 'delay', 'seconds': 0.1}, {'op': 'sample'}],
            }
        },
        'checks': [{'id': 'cycle', 'kind': 'duration', 'maximum': 5}],
    }
