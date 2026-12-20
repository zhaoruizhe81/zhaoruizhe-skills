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
            data = [{'name': '行数', 'rows': rows}]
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
