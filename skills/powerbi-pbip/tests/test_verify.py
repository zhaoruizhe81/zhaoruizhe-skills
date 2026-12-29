import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.pbip.cli import main
from scripts.pbip.verify import _differences, verify_model


class VerifyTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.report = self.root / 'report.json'
        self.source = self.root / 'source.pbix'
        self.source.write_bytes(b'unmodified')
        self.config = self.root / 'checks.json'
        self.check = {'name': '行数', 'dax': 'EVALUATE ROW("n",COUNTROWS(T))', 'expected': [{'n': 16}]}
        self.write_checks([self.check])

    def write_checks(self, checks):
        self.config.write_text(json.dumps({'checks': checks}), encoding='utf-8-sig')

    def desktop(self, rows):
        def run(path, action, *, query_dir, timeout):
            self.assertEqual(path, self.source.resolve())
            self.assertEqual(action, 'query')
            payload = json.loads((query_dir / 'queries.json').read_text(encoding='utf-8'))
            self.assertEqual(payload, [{'name': '行数', 'dax': self.check['dax']}])
            data = [{'name': '行数', 'columns': ['n'], 'rows': rows}]
            (query_dir / 'desktop-version.txt').write_text('2.155.756.0')
            (query_dir / 'results.json').write_text(json.dumps(data), encoding='utf-8')
        return patch('scripts.pbip.verify.run_desktop', side_effect=run)

    def test_cli_success_and_mismatch_exit_status(self):
        for n in (15, 16):
            argv = ['pbipgen.py', 'verify', str(self.source), str(self.config), '--report', str(self.report)]
            out = io.StringIO()
            with self.desktop([{'n': n}]), redirect_stdout(out), patch.object(sys, 'argv', argv):
                if n == 16:
                    main()
                else:
                    with self.assertRaises(SystemExit) as stop:
                        main()
                    self.assertEqual(stop.exception.code, 1)
            result = json.loads(out.getvalue())
            self.assertEqual(result, json.loads(self.report.read_text(encoding='utf-8')))
            self.assertEqual(result['passed'], n == 16)
            if n != 16:
                self.assertIn('预期 16，实际 15', result['checks'][0]['errors'][0])
            self.report.unlink()
        self.assertEqual(self.source.read_bytes(), b'unmodified')

    def test_empty_rows_missing_rows_and_column_names(self):
        self.assertEqual(list(_differences({'expected': []}, [])), [])
        for rows in ([], [{'n': 16}, {'n': 0}], [{'N': 16}], [{'n': 16, 'more': None}]):
            self.assertTrue(list(_differences(self.check, rows)))

    def test_order_types_and_tolerances(self):
        expected = [{'x': 123.456, 'y': None}, {'x': 0.0, 'y': True}]
        check = dict(expected=expected, absTol=0.01, relTol=0.001)
        near = [{'x': 123.5, 'y': None}, {'x': 0.001, 'y': True}]
        self.assertEqual(list(_differences(check, near)), [])
        self.assertTrue(list(_differences(check, near[::-1])))
        for a, b in ((1, True), (False, 0), ('1', 1), (None, ''), (2**60, 2**60 + 1), (1.2, 1.3)):
            self.assertTrue(list(_differences({'expected': [{'x': a}]}, [{'x': b}])))

    @patch('scripts.pbip.verify.run_desktop')
    def test_invalid_configs_stop_before_launch(self, run):
        for changes in ({'dax': ''}, {'name': None}, {'expected': {}}, {'expected': [{}]},
                        {'expected': [{'n': 1}, {'wrong': 2}]}, {'expected': [{'n': [1]}]},
                        {'absTol': -1}, {'relTol': 1}, {'absTol': True}, {'relTol': 10**400},
                        {'absTol': float('nan')}, {'absTlo': 0.1}):
            self.write_checks([{**self.check, **changes}])
            with self.assertRaises(ValueError):
                verify_model(self.source, self.config)
        for checks in ([], [self.check, self.check]):
            self.write_checks(checks)
            with self.assertRaises(ValueError):
                verify_model(self.source, self.config)
        run.assert_not_called()

    @patch('scripts.pbip.verify.run_desktop')
    def test_refuse_overwrite_even_before_launch(self, run):
        self.report.write_text('old')
        for output in (self.source, self.config, self.report):
            with self.assertRaises(ValueError):
                verify_model(self.source, self.config, output)
        run.assert_not_called()
        self.assertEqual(self.report.read_text(), 'old')

    @patch('scripts.pbip.verify.run_desktop', side_effect=ValueError('无本地模型'))
    def test_desktop_failure_produces_negative_report(self, run):
        result = verify_model(self.source, self.config, self.report)
        self.assertFalse(result['passed'])
        self.assertIn('无本地模型', result['error'])
        self.assertEqual(result, json.loads(self.report.read_text(encoding='utf-8')))

    @patch('scripts.pbip.verify.run_desktop', side_effect=ValueError('Provider failed: Password=not-for-report'))
    def test_provider_diagnostics_are_not_copied_to_reports(self, run):
        report = verify_model(self.source, self.config, self.report)
        self.assertEqual(report['failedStep'], 'desktop')
        self.assertNotIn('not-for-report', self.report.read_text(encoding='utf-8'))

    def test_inputs_changed_while_querying_invalidate_even_correct_rows(self):
        for path in (self.source, self.config):
            original = path.read_bytes()
            with self.desktop([{'n': 16}]) as runner:
                query = runner.side_effect

                def replace(*args, **kwargs):
                    query(*args, **kwargs)
                    path.write_bytes(original + b' ')

                runner.side_effect = replace
                report = verify_model(self.source, self.config, self.report)
            path.write_bytes(original)
            self.assertTrue(report['checks'][0]['passed'])
            self.assertFalse(report['passed'])
            self.assertEqual(report['failedStep'], 'fingerprint')
            replay = verify_model(self.source, self.config, evidence=self.report)
            self.assertIn('作废', replay['error'])
            self.report.unlink()

    def test_offline_ignores_flags_in_both_directions_and_allows_renaming(self):
        for n in (16, 15):
            with self.desktop([{'n': n}]):
                report = verify_model(self.source, self.config)
            self.assertEqual(report['checks'][0]['absTol'], 1e-9)
            self.assertEqual(report['capture']['desktopVersion'], '2.155.756.0')
            self.assertFalse(report['capture']['refreshed'])
            report['passed'] = report['checks'][0]['passed'] = n != 16
            report['checks'][0]['errors'] = []
            self.report.write_text(json.dumps(report))
            target = self.source.rename(self.root / '新 报表.1.pbix')
            argv = ['pbipgen.py', 'recheck', str(target), str(self.config), str(self.report)]
            out = io.StringIO()
            with patch.object(sys, 'argv', argv), redirect_stdout(out), patch('scripts.pbip.verify.run_desktop') as run:
                if n == 16:
                    main()
                else:
                    with self.assertRaises(SystemExit) as stop:
                        main()
                    self.assertEqual(stop.exception.code, 1)
            run.assert_not_called()
            self.assertEqual(json.loads(out.getvalue())['passed'], n == 16)
            target.rename(self.source)

    def test_replaced_pbix_and_modified_expectation_expire_evidence(self):
        with self.desktop([{'n': 16}]):
            verify_model(self.source, self.config, self.report)
        for path, altered in [(self.source, b'modified!!'), (self.config, self.config.read_bytes().replace(b'16', b'15'))]:
            original = path.read_bytes()
            self.assertEqual(len(original), len(altered))
            path.write_bytes(altered)
            result = verify_model(self.source, self.config, evidence=self.report)
            self.assertEqual(result['failedStep'], 'fingerprint')
            self.assertFalse(result['passed'])
            path.write_bytes(original)

    def test_explicit_spec_and_csv_are_bound_even_without_requirements(self):
        spec = self.root / 'spec.json'
        csv = self.root / 'data.csv'
        csv.write_text('n\n16\n')
        spec.write_text(json.dumps({'table': 'T', 'csv': csv.name}))
        self.config.write_text(json.dumps({'checks': [self.check], 'spec': spec.name}))
        with self.desktop([{'n': 16}]):
            report = verify_model(self.source, self.config, self.report)
        self.assertEqual(set(report['files']), {'pbix', 'checks', 'spec', 'csv:0:T'})
        for path in (spec, csv):
            original = path.read_bytes()
            path.write_bytes(original + b' ')
            replay = verify_model(self.source, self.config, evidence=self.report)
            self.assertEqual(replay['failedStep'], 'fingerprint')
            path.write_bytes(original)
        csv.unlink()
        replay = verify_model(self.source, self.config, evidence=self.report)
        self.assertIn('data.csv', replay['error'])
        self.assertFalse(replay['passed'])

    def test_empty_set_retains_columns_and_replays(self):
        self.write_checks([{**self.check, 'expected': []}])
        with self.desktop([]):
            verify_model(self.source, self.config, self.report)
        result = verify_model(self.source, self.config, evidence=self.report)
        self.assertTrue(result['passed'])
        self.assertEqual(result['checks'][0]['columns'], ['n'])

    def test_replay_preserves_null_order_and_configured_tolerance(self):
        self.write_checks([{**self.check, 'expected': [{'n': None}, {'n': 0.125}], 'absTol': 0.01}])
        with self.desktop([{'n': None}, {'n': 0.124}]):
            capture = verify_model(self.source, self.config, self.report)
        self.assertTrue(verify_model(self.source, self.config, evidence=self.report)['passed'])
        capture['checks'][0]['rows'].reverse()
        self.report.write_text(json.dumps(capture))
        replay = verify_model(self.source, self.config, evidence=self.report)
        self.assertFalse(replay['passed'])
        self.assertEqual(len(replay['checks'][0]['errors']), 2)

    def test_legacy_and_incomplete_evidence_do_not_pass(self):
        with self.desktop([{'n': 16}]):
            report = verify_model(self.source, self.config)
        check = report['checks'][0]
        for change in [{'rows': []}, {'rows': None}, {'expected': []}, {'columns': ['x']}, {'dax': 'other'},
                       {'relTol': 0.5}, {'rows': [{'n': True}]}, {'rows': [{'n': float('nan')}]}]:
            self.report.write_text(json.dumps({**report, 'checks': [{**check, **change}]}))
            result = verify_model(self.source, self.config, evidence=self.report)
            self.assertFalse(result['passed'], change)
            if change == {'rows': []}:
                self.assertIn('行数预期 1，实际 0', result['checks'][0]['errors'][0])
        for invalid in [{'passed': True, 'checks': [check]}, {**report, 'checks': []},
                        {**report, 'capture': {**report['capture'], 'refreshed': True}}, {**report, 'files': {}}]:
            self.report.write_text(json.dumps(invalid))
            result = verify_model(self.source, self.config, evidence=self.report)
            self.assertFalse(result['passed'])
            self.assertIn(result['failedStep'], ('evidence', 'fingerprint', 'results'))
            if 'reportVersion' not in invalid:
                self.assertIn('重新采集', result['error'])
