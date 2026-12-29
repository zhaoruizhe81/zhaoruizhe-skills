import hashlib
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
        self.manifest = self.out / '.Demo.v2.pbipgen.json'
        self.work = self.out / '.pbipgen-Demo.v2.work'

    def snapshot(self):
        return {p: p.read_bytes() for p in self.out.rglob('*') if p.is_file()}

    def assert_manifest(self, excluded=()):
        data = json.loads(self.manifest.read_bytes())
        self.assertEqual(data['version'], 1)
        self.assertEqual(data['project'], self.spec['name'])
        expected = {p.relative_to(self.out).as_posix(): hashlib.sha256(content).hexdigest()
                    for p, content in self.snapshot().items() if p != self.manifest and p not in excluded}
        self.assertEqual(data['files'], expected)
        self.assertFalse(self.work.exists())

    def assert_conflict(self, *messages):
        before = self.snapshot()
        with patch.object(Path, 'replace') as replace, self.assertRaises(ValueError) as raised:
            build(self.spec, self.out)
        replace.assert_not_called()
        for msg in messages:
            self.assertIn(msg, str(raised.exception))
        self.assertEqual(before, self.snapshot())

    def cli(self, *args, code=0):
        result = subprocess.run([sys.executable, '-B', CLI, *args], cwd=self.out,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        return result

    def test_rebuild_preserves_handwritten_power_bi_files(self):
        build(self.spec, self.out)
        manual = (self.tables / 'Custom.tmdl', self.page.parent / 'custom/page.json',
                  self.page / 'visuals/custom/visual.json')
        for path in manual:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'handwritten')
        build(self.spec, self.out)
        for path in manual:
            with self.subTest(path=path):
                self.assertTrue(path.is_file(), path)
                self.assertEqual(path.read_bytes(), b'handwritten')
        self.assert_manifest(manual)

    def test_first_build_alongside_other_files_and_project(self):
        other = dict(self.spec, name='中文 报表.v2')
        build(other, self.out)
        build(other, self.out)
        before = self.snapshot()
        self.assertIn(self.out / '.中文 报表.v2.pbipgen.json', before)
        build(self.spec, self.out)
        self.assert_manifest(before)
        self.assertTrue(before.items() <= self.snapshot().items())

    def test_untracked_modified_and_deleted_collected_before_any_write(self):
        build(self.spec, self.out)
        self.spec['pages'][0]['visuals'] = [{'name': 'manual', 'type': 'textbox'}]
        manual = self.page / 'visuals/manual/visual.json'
        manual.parent.mkdir()
        manual.write_bytes(b'user')
        (self.page / 'visuals/v_month/visual.json').write_bytes(b'modified, slated for removal')
        (self.tables / '客户表.tmdl').write_bytes(b'modified, slated for update')
        (self.page / 'page.json').unlink()
        self.assert_conflict('manual/visual.json', '未登记', 'v_month/visual.json', '客户表.tmdl',
                             '已修改', 'p1/page.json', '缺失', '--out')

    def test_missing_file_also_removed_from_spec(self):
        build(self.spec, self.out)
        (self.page / 'visuals/v_month/visual.json').unlink()
        self.spec['pages'][0]['visuals'] = self.spec['pages'][0]['visuals'][:1]
        build(self.spec, self.out)
        self.assert_manifest()

    def test_manual_page_and_orphaned_visual_guard(self):
        self.spec['pages'].append({'name': 'p2', 'visuals': []})
        build(self.spec, self.out)
        custom = self.page.parent / 'private/page.json'
        visual = self.page.parent / 'p2/visuals/custom/visual.json'
        for path in (custom, visual):
            path.parent.mkdir(parents=True)
            path.write_bytes(b'keep')
        self.spec['pages'].pop()
        self.assert_conflict('private/page.json', 'p2/visuals/custom/visual.json')

    def test_legacy_project_no_adoption_even_if_only_one_root_survives(self):
        for name in ('Demo.v2.pbip', 'Demo.v2.Report', 'Demo.v2.SemanticModel'):
            path = self.out / name
            with self.subTest(path=path):
                if path.suffix == '.pbip':
                    path.write_bytes(b'legacy')
                    self.assert_conflict(name, '没有清单', '--out')
                    path.unlink()
                else:
                    path.mkdir()
                    self.assert_conflict(name, '没有清单', '--out')
                    path.rmdir()

    def test_bad_manifest_never_authorizes_deletion(self):
        build(self.spec, self.out)
        original = self.manifest.read_text(encoding='utf-8')
        data = json.loads(original)
        other = self.out / 'Other.pbip'
        other.write_bytes(b'keep')
        bad = ['{', 'null', '{}', original.replace('"files": {', '"files": {}, "files": {'),
               json.dumps(dict(data, project='Other')), json.dumps(dict(data, version=True)),
               json.dumps(dict(data, version=2)), json.dumps(dict(data, files=[])),
               json.dumps(dict(data, filesSha256='0' * 64))]
        for path in ('../Other.pbip', 'Other.pbip', str(other), 'C:/Other.pbip',
                     'Demo.v2.Report/definition/pages/p1/visuals/../visual.json',
                     'Demo.v2.Report/definition/pages/p1/visuals/..\\other/visual.json',
                     'Demo.v2.SemanticModel/definition/tables/../Custom.tmdl',
                     'Demo.v2.SemanticModel/.pbi/cache.abf', 'Demo.v2.Report/definition/REPORT.json'):
            files = dict(data['files'])
            files[path] = hashlib.sha256(other.read_bytes()).hexdigest()
            bad.append(json.dumps(dict(data, files=files)))
        for i, text in enumerate(bad):
            with self.subTest(i=i):
                self.manifest.write_text(text, encoding='utf-8')
                self.assert_conflict('清单', '--out')

    def test_link_in_owned_file_or_manifest_is_not_followed(self):
        build(self.spec, self.out)
        for path in (self.page / 'page.json', self.manifest):
            other = self.out / 'original'
            path.replace(other)
            path.hardlink_to(other)
            self.assert_conflict('硬链接')
            path.unlink()
            path.symlink_to(other)
            self.assert_conflict('符号链接')
            path.unlink()
            other.replace(path)

    def test_rebuild_removes_obsolete_generated_files_only(self):
        self.spec['pages'].append({'name': 'p2', 'visuals': [{'name': 'text', 'type': 'textbox'}]})
        build(self.spec, self.out)
        note = self.page / 'note.txt'
        other = self.out / 'Other.pbip'
        cache = self.tables.parents[1] / '.pbi/cache.abf'
        cache.parent.mkdir()
        manual = self.tables / 'Custom.tmdl'
        extra = note, other, manual, cache, self.out / 'Demo.v2.pbix'
        for p in extra:
            p.write_bytes(b'keep')
        manual.write_bytes(b'table Custom\n\tpartition Custom = m\n\t\tsource = #table({"X"}, {{1}})\n')
        untouched = {p: p.read_bytes() for p in extra}
        self.spec['pages'].pop()
        self.spec['pages'][0]['visuals'] = self.spec['pages'][0]['visuals'][:1]
        self.spec['tables'].pop()
        self.spec['relationships'].pop()
        build(self.spec, self.out)
        self.assertEqual(check(str(self.base)), ([], 1))
        self.assertFalse((self.page.parent / 'p2').exists())
        self.assertFalse((self.page / 'visuals/v_month').exists())
        self.assertFalse((self.tables / '日期表.tmdl').exists())
        self.assert_manifest(extra)
        for p in extra:
            self.assertEqual(p.read_bytes(), untouched[p])

    def test_publish_failures_restore_every_file_and_allow_retry(self):
        replace = Path.replace
        for stage in ('backup', 'table', 'entry', 'manifest'):
            with self.subTest(stage=stage):
                out = self.out / stage
                build(self.spec, out)
                before = self.snapshot()

                def fail(path, dst):
                    if ((stage == 'backup' and dst.parent.name == 'previous' and path.suffix == '.pbip')
                            or (stage == 'table' and 'new' in path.parts and path.suffix == '.tmdl')
                            or (stage == 'entry' and path.parent.name == 'new' and path.suffix == '.pbip')
                            or (stage == 'manifest' and path.parent.name == 'new' and path.name == self.manifest.name)):
                        raise PermissionError(stage)
                    return replace(path, dst)

                changed = dict(self.spec, theme='Changed')
                with patch.object(Path, 'replace', fail), self.assertRaisesRegex(PermissionError, stage):
                    build(changed, out)
                self.assertEqual(before, self.snapshot())
                self.assertFalse((out / self.work.name).exists())
                build(changed, out)
                self.assertIn('Changed', (out / 'Demo.v2.Report/definition/report.json').read_text())

    def test_first_publish_failure_does_not_block_retry(self):
        replace = Path.replace

        def fail(path, dst):
            if dst == self.manifest:
                raise PermissionError('manifest')
            return replace(path, dst)

        with patch.object(Path, 'replace', fail), self.assertRaisesRegex(PermissionError, 'manifest'):
            build(self.spec, self.out)
        self.assertEqual(list(self.out.iterdir()), [])
        build(self.spec, self.out)
        self.assert_manifest()

    def test_edit_during_backup_is_restored_and_not_published_over(self):
        build(self.spec, self.out)
        before = self.snapshot()
        replace = Path.replace
        edited = self.tables / '客户表.tmdl'
        before[edited] = b'last minute edit'

        def race(path, dst):
            if path == edited:
                path.write_bytes(before[edited])
            return replace(path, dst)

        with patch.object(Path, 'replace', race), self.assertRaisesRegex(ValueError, '备份期间'):
            build(self.spec, self.out)
        self.assertEqual(before, self.snapshot())

    def test_cli_conflict_exits_nonzero_and_lists_paths(self):
        spec = self.out / 'spec.json'
        spec.write_text(json.dumps(self.spec), encoding='utf-8')
        build(self.spec, self.out)
        (self.tables / '产品表.tmdl').write_bytes(b'changed')
        (self.page / 'page.json').unlink()
        before = self.snapshot()
        result = self.cli('gen', spec, '--strict', '--out', '.', code=1)
        self.assertIn('产品表.tmdl', result.stderr)
        self.assertIn('p1/page.json', result.stderr)
        self.assertIn('--out', result.stderr)
        self.assertNotIn('OK ', result.stdout)
        self.assertEqual(before, self.snapshot())

    def test_recovery_failure_retains_unrestored_file_and_blocks_retry(self):
        build(self.spec, self.out)
        before = self.snapshot()
        replace = Path.replace
        backup = self.work / 'previous'
        missing = self.tables / '客户表.tmdl'

        def fail(path, dst):
            if path.parent.name == 'new' and path.suffix == '.pbip':
                raise OSError('entry')
            if backup in path.parents and dst == missing:
                raise OSError('restore')
            return replace(path, dst)

        with patch.object(Path, 'replace', fail), self.assertRaises(OSError) as err:
            build(self.spec, self.out)
        self.assertIn(str(backup), str(err.exception))
        self.assertIn('客户表.tmdl', str(err.exception))
        self.assertEqual((backup / missing.relative_to(self.out)).read_bytes(), before.pop(missing))
        self.assertTrue(before.items() <= self.snapshot().items())
        self.assert_conflict(self.work.name, 'previous')

    def test_concurrent_process_and_interrupted_publish(self):
        from scripts.pbip.project import _render

        spec = self.out / 'spec.json'
        spec.write_text(json.dumps(self.spec), encoding='utf-8')

        def during_render(data, staged):
            _render(data, staged)
            result = self.cli('gen', spec, '--out', '.', code=1)
            self.assertIn(self.work.name, result.stderr)
            spec.write_text(json.dumps(dict(data, name='Other')), encoding='utf-8')
            self.cli('gen', spec, '--out', '.')

        with patch('scripts.pbip.project._render', during_render):
            build(self.spec, self.out)
        self.assertTrue((self.out / 'Other.pbip').is_file())
        self.assertEqual(check(str(self.base)), ([], 8))
        for folder in ('new', 'previous'):
            (self.work / folder).mkdir(parents=True)
            (self.work / folder / 'Demo.v2.pbip').write_bytes(b'preserve')
        self.assert_conflict(self.work.name, '中断')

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
