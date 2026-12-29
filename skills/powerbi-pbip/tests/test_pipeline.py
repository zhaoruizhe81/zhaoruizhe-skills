import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.pbip import pipeline
from scripts.pbip.cli import main
from scripts.pbip.fingerprints import digest_file


class RunTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / '测试 1.0'
        source = Path(__file__).resolve().parents[1] / 'examples' / 'sales'
        self.source = shutil.copytree(source, self.root / 'sales')
        self.spec = self.source / 'spec.json'
        self.csv = self.source / 'data' / 'sales.csv'
        self.config = self.source / 'checks.json'
        self.out = self.root / '本轮'
        self.probe = self.mock('pipeline.probe_desktop', return_value={'session': 2})
        self.export = self.mock('pipeline.run_desktop', side_effect=self.archive)
        self.observe = self.mock('pipeline._observe', side_effect=self.read_rows)
        self.query = self.mock('verify.run_desktop', side_effect=self.query_model)
        self.total = 1813

    def mock(self, name, **kwargs):
        context = patch('scripts.pbip.' + name, **kwargs)
        self.addCleanup(context.stop)
        return context.start()

    def archive(self, path, action, **_):
        self.assertEqual(action, 'export')
        root = path.parent / 'SalesDemo.Report'
        with ZipFile(path.with_suffix('.pbix'), 'x') as archive:
            for file in root.rglob('*.json'):
                archive.write(file, 'Report/' + file.relative_to(root).as_posix())

    def read_rows(self, pbix):
        rows = [('旗舰A', 849), ('标准B', 593), ('入门C', 371), ('合计', 1813)]
        data = {'source': pbix.name, 'pbixSha256': digest_file(pbix),
                'steps': [{'step': key, 'actual': {'p1/v5': value}} for key, value in rows]}
        (pbix.parent / 'observations.json').write_text(json.dumps(data), encoding='utf-8')

    def query_model(self, pbix, action, *, query_dir, timeout):
        self.assertEqual(action, 'query')
        self.assertTrue(pbix.is_file())
        data = [{'name': '销售汇总', 'columns': ['行数', '销售额', '销量'],
                 'rows': [{'行数': 72, '销售额': 5966.1, '销量': self.total}]},
                {'name': '产品销量', 'columns': ['Sales[产品]', '销量'],
                 'rows': [{'Sales[产品]': key, '销量': n} for key, n in [('旗舰A', 849), ('标准B', 593), ('入门C', 371)]]}]
        (query_dir / 'desktop-version.txt').write_text('test')
        (query_dir / 'results.json').write_text(json.dumps(data), encoding='utf-8')

    def execute(self, **kwargs):
        result = pipeline.run(self.spec, self.out, **kwargs)
        self.assertEqual(result, json.loads((self.out / 'run.json').read_text(encoding='utf-8')))
        for row in result['stages'].values():
            if row['status'] != '未执行':
                self.assertLessEqual(row['startedAt'], row['endedAt'])
                self.assertTrue(row['inputs'])
                self.assertIn('outputs', row)
                self.assertTrue(row['reason'])
        return result

    def test_offline_strict_readback_no_desktop(self):
        report = self.execute()
        self.assertTrue(report['passed'])
        self.assertEqual(report['stages']['readback']['visuals'], 8)
        for name in ['export', 'inspect', 'observe', 'verify', 'recheck']:
            self.assertEqual(report['stages'][name], {'status': '未执行', 'reason': '未请求'})
        self.probe.assert_not_called()
        self.export.assert_not_called()

    def test_preflight_cli_and_retry(self):
        for mode, suffix in [('probe', ['--preflight-only']), ('full', ['--retry-from', str(self.root / 'probe/run.json')])]:
            out = self.root / mode
            argv = ['pbipgen.py', 'run', str(self.spec), '--out', str(out), '--checks', str(self.config),
                    '--observe-example', *suffix]
            text = io.StringIO()
            with patch.object(sys, 'argv', argv), redirect_stdout(text):
                main()
            report = json.loads(text.getvalue())
            self.assertTrue(report['passed'])
            if mode == 'probe':
                self.assertEqual([p.name for p in out.iterdir()], ['run.json'])
                self.export.assert_not_called()
            else:
                self.assertTrue(all(step['status'] == '通过' for step in report['stages'].values()))
                self.assertEqual(report['summary']['通过'], 7)
                self.assertTrue(report['allPassed'])
                self.assertEqual(report['files']['verify']['sha256'], digest_file(out / 'capture.json'))
        self.probe.assert_called_with(self.spec.resolve(), query=True)
        self.assertEqual(self.query.call_count, 1)

    def test_export_only_never_queries(self):
        report = self.execute(export=True)
        self.probe.assert_called_once_with(self.spec.resolve(), query=False)
        self.assertTrue(report['passed'])
        self.assertIn('规格绑定核对通过', (self.out / 'inspect.txt').read_text(encoding='utf-8'))
        self.assertEqual(report['stages']['verify']['status'], '未执行')
        self.query.assert_not_called()

    def test_page_capture_failure_retains_model_results(self):
        self.mock('page_driver.probe_driver')
        self.mock('pages.desktop_copy', side_effect=ValueError('画布被弹窗遮挡'))
        plan = self.root / 'pages.json'
        plan.write_text('{}')
        result = self.execute(checks=self.config, page_plan=plan)
        self.assertFalse(result['passed'])
        self.assertEqual(result['stages']['observe']['status'], '待验')
        self.assertIn('弹窗遮挡', result['error'])
        self.assertEqual(result['summary']['需人工确认'], 4)
        self.assertEqual(result['summary']['通过'], 3)
        self.assertTrue((self.out / 'pages/observations.json').is_file())
        self.assertTrue((self.out / 'capture.json').is_file())
        self.assertEqual(result['files']['pagePlan']['sha256'], digest_file(plan))
        self.observe.assert_not_called()
        self.query.assert_called_once()

    def test_conflicting_observers_stop_before_launch(self):
        result = self.execute(checks=self.config, page_plan=self.config, observe_example=True)
        self.assertEqual(result['failedStep'], 'preflight')
        self.assertIn('--page-plan', result['error'])
        self.probe.assert_not_called()
        self.export.assert_not_called()

    def test_missing_csv_cli_stops_before_desktop(self):
        self.csv.unlink()
        text = io.StringIO()
        argv = ['pbipgen.py', 'run', str(self.spec), '--out', str(self.out), '--export']
        with patch.object(sys, 'argv', argv), redirect_stdout(text), self.assertRaises(SystemExit) as stop:
            main()
        self.assertEqual(stop.exception.code, 1)
        report = json.loads(text.getvalue())
        self.assertEqual(report['failedStep'], 'preflight')
        self.assertIn('sales.csv', report['error'])
        self.probe.assert_not_called()

    def test_missing_desktop(self):
        self.probe.side_effect = ValueError('导出缺少 Power BI Desktop')
        report = self.execute(export=True)
        self.assertEqual(report['failedStep'], 'preflight')
        self.assertIn('Desktop', report['error'])
        self.assertEqual(report['stages']['generate']['status'], '未执行')
        self.export.assert_not_called()

    def test_occupied_output_untouched(self):
        self.out.mkdir()
        target = self.out / 'SalesDemo.pbix'
        target.write_bytes(b'original')
        old = self.out / 'run.json'
        old.write_bytes(b'{"passed":true}')
        result = pipeline.run(self.spec, self.out, checks=self.config)
        self.assertEqual(result['failedStep'], 'preflight')
        self.assertFalse(result['passed'])
        self.assertEqual(target.read_bytes(), b'original')
        self.assertEqual(old.read_bytes(), b'{"passed":true}')
        self.probe.assert_not_called()

    def test_target_appears_after_preflight(self):
        target = self.out / 'SalesDemo.pbix'
        def collide(*args, **kwargs):
            target.write_bytes(b'original')
            return [], 8
        with patch.object(pipeline, 'check', side_effect=collide):
            report = self.execute(export=True)
        self.assertEqual(report['failedStep'], 'export')
        self.assertEqual(target.read_bytes(), b'original')
        self.export.assert_not_called()

    def test_refresh_failure_preserves_diagnostics(self):
        error = self.out / 'SalesDemo.pbip.refresh-test' / 'error.json'
        def fail(*args, **kwargs):
            error.parent.mkdir()
            error.write_bytes(b'{}')
            raise ValueError('数据刷新失败')
        self.export.side_effect = fail
        report = self.execute(checks=self.config, observe_example=True)
        self.assertEqual(report['failedStep'], 'export')
        self.assertEqual(report['stages']['export']['diagnostics'], [str(error)])
        self.assertTrue((self.out / 'SalesDemo.pbip').is_file())
        self.assertEqual(report['stages']['verify']['reason'], 'export 失败')
        self.observe.assert_not_called()
        self.query.assert_not_called()

    def test_previous_success_cannot_mask_dax_failure(self):
        self.assertTrue(self.execute(checks=self.config, observe_example=True)['passed'])
        old = self.out / 'run.json'
        original = old.read_bytes()
        self.out = self.root / 'new'
        self.total = 1812
        report = self.execute(checks=self.config, observe_example=True, retry_from=old)
        self.assertEqual(report['failedStep'], 'verify')
        self.assertIn('实际 1812', report['error'])
        self.assertIn('S1', report['error'])
        self.assertEqual(report['summary']['失败'], 1)
        self.assertTrue((self.out / 'capture.json').exists())
        self.assertFalse((self.out / 'recheck.json').exists())
        self.assertEqual(old.read_bytes(), original)
        self.assertEqual(self.query.call_count, 2)

    def test_missing_interaction_not_passed(self):
        report = self.execute(checks=self.config)
        self.assertEqual(report['failedStep'], 'verify')
        self.assertEqual(report['summary']['需人工确认'], 4)
        self.observe.assert_not_called()

    def test_retry_refuses_different_source_bytes(self):
        self.execute()
        old = self.out / 'run.json'
        self.out = self.root / 'new'
        self.csv.write_bytes(self.csv.read_bytes() + b'\n')
        report = self.execute(retry_from=old)
        self.assertEqual(report['failedStep'], 'preflight')
        self.assertIn('指纹', report['error'])

    def test_mid_export_source_change_stops_before_verify(self):
        def replace_source(*args, **kwargs):
            self.archive(*args, **kwargs)
            self.csv.write_bytes(b'changed')
        self.export.side_effect = replace_source
        report = self.execute(checks=self.config)
        self.assertEqual(report['failedStep'], 'export')
        self.assertIn('csv:0:Sales', report['error'])
        self.query.assert_not_called()

    def test_wrong_checks_spec_and_invalid_readback(self):
        config = self.source / 'bad.json'
        config.write_text(self.config.read_text(encoding='utf-8').replace('spec.json', 'other.json'), encoding='utf-8')
        self.assertEqual(self.execute(checks=config)['failedStep'], 'validate')
        self.out = self.root / 'readback'
        with patch.object(pipeline, 'check', return_value=(['缺少 p1/v5'], 7)):
            report = self.execute(export=True)
        self.assertEqual(report['failedStep'], 'readback')
        self.assertIn('p1/v5', report['error'])
        self.export.assert_not_called()
