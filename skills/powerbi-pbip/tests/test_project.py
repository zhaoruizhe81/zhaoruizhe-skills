import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from scripts.check import check
from scripts.pbipgen import _load_spec, build

ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / 'scripts/pbipgen.py'


class ProjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        _, self.spec = _load_spec(ROOT / 'examples/multitable/spec.json')
        self.spec['name'] = 'Demo.v2'
        self.base = self.out / 'Demo.v2'
        self.page = self.out / 'Demo.v2.Report/definition/pages/p1'
        self.tables = self.out / 'Demo.v2.SemanticModel/definition/tables'

    def snapshot(self):
        return {p: p.read_bytes() for p in self.out.rglob('*') if p.is_file()}

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, '-B', CLI, *args], cwd=self.out,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        return result

    def test_rebuild_removes_obsolete_generated_files_only(self):
        self.spec['pages'].append({'name': 'p2', 'visuals': [{'name': 'text', 'type': 'textbox'}]})
        build(self.spec, self.out)
        note = self.page / 'note.txt'
        other = self.out / 'Other.pbip'
        for p in (note, other):
            p.write_bytes(b'keep')
        self.spec['pages'].pop()
        self.spec['pages'][0]['visuals'] = self.spec['pages'][0]['visuals'][:1]
        self.spec['tables'].pop()
        self.spec['relationships'].pop()
        build(self.spec, self.out)
        self.assertEqual(check(str(self.base)), ([], 1))
        self.assertFalse((self.page.parent / 'p2').exists())
        self.assertFalse((self.page / 'visuals/v_month').exists())
        self.assertFalse((self.tables / '日期表.tmdl').exists())
        for p in (note, other):
            self.assertEqual(p.read_bytes(), b'keep')

    def test_failed_validation_and_publish_leave_previous_bytes(self):
        build(self.spec, self.out)
        before = self.snapshot()
        with self.assertRaises(ValueError):
            build(dict(self.spec, pages=[]), self.out)
        self.assertEqual(before, self.snapshot())
        replace = Path.replace

        def fail_on_entry(path, dst):
            if path.name == 'Demo.v2.pbip' and path.parent.name == 'new':
                raise OSError('模拟入口被锁定')
            return replace(path, dst)

        with patch.object(Path, 'replace', fail_on_entry), self.assertRaisesRegex(OSError, '锁定'):
            build(self.spec, self.out)
        self.assertEqual(before, self.snapshot())

    def test_reject_external_link(self):
        target = self.out / 'original'
        target.mkdir()
        (self.out / 'Demo.v2.Report').symlink_to(target, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, '符号链接'):
            build(self.spec, self.out)
        self.assertEqual(list(target.iterdir()), [])

    def test_checker_detects_missing_csv_conversion(self):
        build(self.spec, self.out)
        file = self.tables / '日期表.tmdl'
        file.write_text(file.read_text(encoding='utf-8').replace('Table.TransformColumnTypes', 'Broken'),
                        encoding='utf-8')
        self.assertIn('类型转换', str(check(str(self.base))[0]))

    def test_checker_accepts_custom_typed_csv(self):
        calendar = self.spec['tables'][-1]
        calendar.pop('csv')
        calendar['m'] = ('Csv.Document("2021-01-01,2021,1", '
                         '[Columns=type table [日期=date, 年份=number, 月份=number]])')
        build(self.spec, self.out)
        self.assertEqual(check(str(self.base))[0], [])

    def test_date_table_emits_is_key(self):
        build(self.spec, self.out)
        text = (self.tables / '日期表.tmdl').read_text(encoding='utf-8')
        self.assertEqual(text.count('\t\tisKey: true\n'), 1)
        self.assertEqual(check(str(self.base))[0], [])

    def test_checker_requires_active_table_projections(self):
        self.spec['pages'][0]['visuals'].append({
            'name': 'tbl', 'type': 'table', 'title': '明细',
            'values': ['销售订单表[订单ID]', '销售订单表[总销售额]']})
        build(self.spec, self.out)
        self.assertEqual(check(str(self.base))[0], [])
        file = self.page / 'visuals/tbl/visual.json'
        data = json.loads(file.read_text(encoding='utf-8'))
        projections = data['visual']['query']['queryState']['Values']['projections']
        self.assertEqual(len(projections), 2)
        self.assertTrue(all(item.get('active') is True for item in projections))

        projections[0]['active'] = False
        file.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        self.assertIn('active', str(check(str(self.base))[0]))
        projections[0].pop('active')
        file.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        self.assertIn('active', str(check(str(self.base))[0]))
        data['visual']['query']['queryState']['Values']['projections'] = []
        file.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        self.assertIn('Values.projections', str(check(str(self.base))[0]))

    def test_cli_out_and_pbix_commands(self):
        spec = self.out / 'spec.json'
        spec.write_text(json.dumps(dict(self.spec, out='project')), encoding='utf-8')
        self.cli('gen', spec, '--strict')
        self.assertTrue((self.out / 'project/Demo.v2.pbip').exists())
        archive = self.out / 'a.pbix'
        with zipfile.ZipFile(archive, 'w') as z:
            for path in (self.out / 'project/Demo.v2.Report').rglob('visual.json'):
                z.write(path, path.relative_to(self.out / 'project'))
        before = archive.read_bytes()
        self.cli('title', archive, spec, archive, code=1)
        self.assertEqual(archive.read_bytes(), before)
        self.cli('title', archive, spec, 'b.pbix')
        changes = self.out / 'patch.json'
        changes.write_text(json.dumps({'p1/c_total': {'vco': {'title': [
            {'properties': {'text': 'Test'}}]}}}), encoding='utf-8')
        self.cli('patch', 'b.pbix', 'c.pbix', changes)
        self.assertIn("title='Test'", self.cli('inspect', 'c.pbix').stdout)

    def test_cli_rejects_config_as_pbix_output(self):
        archive = self.out / 'input.pbix'
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('Report/definition/pages/p1/visuals/card/visual.json',
                       json.dumps({'name': 'card', 'visual': {}}))
        configs = {
            'title': {'visuals': [{'name': 'card', 'title': 'Test'}]},
            'patch': {'card': {'vco': {'title': [{'properties': {'text': 'Test'}}]}}},
        }
        for cmd, data in configs.items():
            config = self.out / f'{cmd}.json'
            config.write_text(json.dumps(data), encoding='utf-8')
            hard = self.out / f'{cmd}-hard.pbix'
            hard.hardlink_to(config)
            outputs = [config, config.name, hard]
            link = self.out / f'{cmd}-link.pbix'
            try:
                link.symlink_to(config)
            except OSError:  # Windows 可能禁用符号链接。
                pass
            else:
                outputs.append(link)
            before = self.snapshot()
            for out in outputs:
                with self.subTest(cmd=cmd, output=str(out)):
                    args = (config, out) if cmd == 'title' else (out, config)
                    result = self.cli(cmd, archive, *args, code=1)
                    self.assertIn('配置文件指向同一文件', result.stderr)
                    self.assertEqual(self.snapshot(), before)
                    self.assertTrue((self.out / out).samefile(config))

    def test_validate_only_reports_real_error_and_no_files(self):
        self.spec['pages'][0]['visuals'][1]['values'] = '客户表[missing]'
        spec = self.out / 'bad.json'
        spec.write_text(json.dumps(self.spec), encoding='utf-8')
        result = self.cli('gen', spec, '--strict', '--validate-only', code=1)
        self.assertIn('字段不存在', result.stdout)
        self.assertEqual(list(self.out.iterdir()), [spec])
