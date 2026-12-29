import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.pbip.cli import main
from scripts.pbip.fingerprints import digest_file
from scripts.pbip.spec import _load_spec
from scripts.pbip.verify import verify_model
from scripts.pbipgen import build


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples/multitable'


class RequirementTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / 'report.pbix'
        self.config = self.root / 'checks.json'
        self.log = self.root / 'observations.json'
        self.data = json.loads((EXAMPLE / 'checks.json').read_text(encoding='utf-8'))
        self.data['spec'] = str(EXAMPLE / 'spec.json')
        self.results = [{'name': c['name'], 'columns': list(c['expected'][0]), 'rows': deepcopy(c['expected'])}
                        for c in self.data['checks']]
        self.observed = {'source': self.source.name, 'steps': [
            {'step': step, 'actual': {'p1/c_total': total, 'p1/c_qty': qty}}
            for step, total, qty in [('初始', 78460, 351), ('旗舰', 27460.0, 120),
                                     ('标准', 51000, 231), ('清除', 78460, 351)]]}
        _, spec = _load_spec(EXAMPLE / 'spec.json')
        build(spec, self.root)
        self.report = self.root / 'MultiTableDemo.Report'
        self.archive()
        desktop = patch('scripts.pbip.verify.run_desktop', side_effect=self.query)
        self.run_query = desktop.start()
        self.addCleanup(desktop.stop)

    def archive(self):
        with ZipFile(self.source, 'w') as z:
            for path in self.report.rglob('*.json'):
                z.write(path, 'Report/' + path.relative_to(self.report).as_posix())

    def query(self, path, action, *, query_dir, timeout):
        self.assertEqual((path, action), (self.source.resolve(), 'query'))
        (query_dir / 'desktop-version.txt').write_text('2.155.756.0')
        (query_dir / 'results.json').write_text(json.dumps(self.results), encoding='utf-8')

    def verify(self, observed=True):
        self.config.write_text(json.dumps(self.data), encoding='utf-8')
        self.observed['pbixSha256'] = digest_file(self.source)
        self.log.write_text(json.dumps(self.observed), encoding='utf-8')
        return verify_model(self.source, self.config, observations=self.log if observed else None)

    def test_no_interaction_evidence_full_and_removed_clear(self):
        original = self.source.read_bytes()
        report = self.verify(False)
        self.assertTrue(all(c['passed'] for c in report['checks']))
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary'], {'通过': 6, '失败': 0, '需人工确认': 8, '未执行': 0})
        self.assertEqual(report['pending'][0]['target'], 'p1/c_total')
        report = self.verify()
        self.assertTrue(report['allPassed'])
        self.assertTrue(report['passed'])
        self.assertEqual(report['pending'], [])
        for row in report['requirements']:
            self.assertTrue(row['evidence'])
            self.assertEqual(row['actual'], row['expected'])
        self.observed['steps'].pop()
        report = self.verify()
        self.assertFalse(report['passed'])
        self.assertEqual([(r['id'], r['status']) for r in report['pending']], [('I7', '未执行'), ('I8', '未执行')])
        self.assertEqual(self.source.read_bytes(), original)

    def test_wrong_and_missing_cards_are_independent(self):
        step = self.observed['steps'][1]
        step['actual'] = {'p1/c_total': 78460}
        step['note'] = '卡片没有跟随筛选'
        report = self.verify()
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary']['失败'], 1)
        self.assertEqual([r['id'] for r in report['pending']], ['I4'])
        row = next(r for r in report['requirements'] if r['id'] == 'I3')
        self.assertEqual((row['expected'], row['actual'], row['note']), (27460, 78460, step['note']))
        self.assertIn('observations.json#/steps/1', row['evidence'])

    def test_pbix_column_mismatch_despite_unchanged_display_name(self):
        path = self.report / 'definition/pages/p1/visuals/sl_category/visual.json'
        node = json.loads(path.read_text(encoding='utf-8'))
        projection = node['visual']['query']['queryState']['Values']['projections'][0]
        projection['field']['Column']['Property'] = '产品名称'
        path.write_text(json.dumps(node), encoding='utf-8')
        self.archive()
        report = self.verify()
        self.assertFalse(report['passed'])
        failed = [r for r in report['requirements'] if r['status'] == '失败']
        self.assertEqual([r['id'] for r in failed], ['V1'])
        self.assertIn('产品名称', failed[0]['errors'][0])
        self.assertIn('sl_category/visual.json', failed[0]['evidence'])

    def test_missing_visual_and_unreadable_container(self):
        (self.report / 'definition/pages/p1/visuals/c_qty/visual.json').unlink()
        self.archive()
        report = self.verify()
        self.assertFalse(report['passed'])
        self.assertEqual([r['id'] for r in report['requirements'] if r['status'] == '失败'],
                         ['V3', 'I2', 'I4', 'I6', 'I8'])
        self.source.write_bytes(b'invalid')
        self.assertFalse(self.verify()['passed'])

    def test_invalid_requirements_stop_before_queries(self):
        original = self.data['requirements']
        for i, change in [(0, {'id': 'D2'}), (0, {'type': 'other'}), (0, {'target': 'missing'}),
                          (0, {'required': 1}), (0, {'text': ''}), (3, {'target': 'p2/sl_category'}),
                          (3, {'expected': 'alias'}), (6, {'step': '旗舰'}), (6, {'precondition': ' '}),
                          (6, {'expected': None}), (6, {'expected': ' '}), (6, {'expected': {}})]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.data['requirements'] = deepcopy(original)
                self.data['requirements'][i].update(change)
                self.verify()
        self.data['requirements'] = []
        with self.assertRaises(ValueError):
            self.verify()
        self.run_query.assert_not_called()

    def test_wrong_source_unknown_target_duplicate_and_reordered_steps(self):
        other = self.root / 'other.pbix'
        other.write_bytes(self.source.read_bytes())
        self.observed['source'] = other.name
        with self.assertRaisesRegex(ValueError, 'source'):
            self.verify()
        self.observed['source'] = self.source.name
        steps = self.observed['steps']
        for invalid in (steps[::-1], steps + steps[:1], [{'step': '初始', 'actual': {'other': 351}}],
                        [{'step': '初始', 'actual': {'p1/c_qty': None}}], [{'step': '初始', 'passed': True}]):
            self.observed['steps'] = invalid
            with self.assertRaises(ValueError):
                self.verify()
        self.run_query.assert_not_called()

    def test_dax_mismatch_optional_requirement_and_unmapped_query(self):
        self.results[0]['rows'][0]['订单数'] = 35
        report = self.verify()
        self.assertFalse(report['passed'])
        first = report['requirements'][0]
        self.assertEqual((first['status'], first['evidence']), ('失败', '#/checks/0/rows'))
        self.data['requirements'][0]['required'] = False
        report = self.verify()
        self.assertTrue(report['passed'])
        self.assertFalse(report['allPassed'])
        self.data['requirements'].pop(0)
        self.assertFalse(self.verify()['passed'])

    def test_unavailable_desktop_keeps_page_results(self):
        self.run_query.side_effect = ValueError('Desktop 不可用')
        report = self.verify()
        self.assertFalse(report['passed'])
        self.assertEqual(report['summary']['通过'], 11)
        self.assertEqual([r['id'] for r in report['pending']], ['D1', 'D2', 'D3'])
        self.assertEqual(report['requirements'][0]['errors'], ['Desktop 不可用'])

    def test_recheck_rebuilds_requirements_for_renamed_pbix_without_desktop(self):
        old = self.verify()
        self.assertEqual(len(old['files']), 8)
        old.update(passed=False, allPassed=False, requirements=[], summary={'失败': 14})
        evidence = self.root / 'evidence.json'
        evidence.write_text(json.dumps(old))
        target = self.source.rename(self.root / 'renamed.pbix')
        with patch('scripts.pbip.requirements._read_targets', return_value={}) as reader:
            reader.side_effect = AssertionError('缺操作文件时不应进入视觉核验')
            missing = verify_model(target, self.config, evidence=evidence)
            self.assertIn('observations', missing['error'])
        result = verify_model(target, self.config, observations=self.log, evidence=evidence)
        self.assertTrue(result['allPassed'])
        self.assertEqual(result['summary']['通过'], 14)
        self.assertIn('renamed.pbix!', result['requirements'][3]['evidence'])
        self.assertEqual(self.run_query.call_count, 1)
        self.log.write_bytes(self.log.read_bytes() + b' ')
        stale = verify_model(target, self.config, observations=self.log, evidence=evidence)
        self.assertEqual(stale['failedStep'], 'fingerprint')

    def test_legacy_or_wrong_observation_hash_fails_before_desktop(self):
        self.config.write_text(json.dumps(self.data))
        for record in (self.observed, {**self.observed, 'pbixSha256': 'a' * 64}):
            self.log.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'pbixSha256'):
                verify_model(self.source, self.config, observations=self.log)
        self.run_query.assert_not_called()

    def test_missing_interactions_stay_pending_even_if_summary_was_edited(self):
        self.observed['steps'].pop()
        old = self.verify()
        old.update(passed=True, allPassed=True, pending=[], summary={'通过': 14})
        evidence = self.root / 'evidence.json'
        evidence.write_text(json.dumps(old))
        report = verify_model(self.source, self.config, observations=self.log, evidence=evidence)
        self.assertFalse(report['passed'])
        self.assertEqual([r['id'] for r in report['pending']], ['I7', 'I8'])

    def test_cli_missing_evidence_exits_nonzero_and_records_report(self):
        self.observed['steps'][-1]['actual'].pop('p1/c_qty')
        self.verify()
        output = self.root / 'result.json'
        argv = ['pbipgen.py', 'verify', str(self.source), str(self.config), '--observations', str(self.log),
                '--report', str(output)]
        stream = io.StringIO()
        with patch.object(sys, 'argv', argv), redirect_stdout(stream), self.assertRaises(SystemExit) as stop:
            main()
        self.assertEqual(stop.exception.code, 1)
        report = json.loads(output.read_text(encoding='utf-8'))
        self.assertEqual(json.loads(stream.getvalue()), report)
        self.assertEqual([r['id'] for r in report['pending']], ['I8'])
