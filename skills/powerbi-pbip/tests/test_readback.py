import json
import shutil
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
CHECK = ROOT / 'scripts/check.py'


class ReadbackTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def generate(self, example='sales', spec=None):
        self.source = ROOT / f'examples/{example}/spec.json'
        if spec is not None:
            self.source = self.root / 'spec.json'
            self.source.write_text(json.dumps(spec), encoding='utf-8')
        _, data = _load_spec(self.source)
        name = data['name']
        self.out = self.root / name
        build(data, self.out)
        self.project = self.out / name
        self.entry = self.out / f'{name}.pbip'
        self.report = self.out / f'{name}.Report'
        self.pages = self.report / 'definition/pages'
        self.model = self.out / f'{name}.SemanticModel/definition'

    def cli(self, *messages, compare=True):
        args = [sys.executable, '-B', CHECK, self.project]
        if compare:
            args += ['--spec', self.source]
        result = subprocess.run(args, cwd=self.root, capture_output=True, text=True)
        output = result.stdout + result.stderr
        self.assertNotIn('Traceback', output)
        self.assertEqual(result.returncode, 1 if messages else 0, output)
        for message in messages:
            self.assertIn(message, output)

    def test_empty_entry(self):
        self.generate()
        self.entry.write_bytes(b'{}')
        self.cli('SalesDemo.pbip', 'artifacts', compare=False)

    def test_empty_dataset_reference(self):
        self.generate()
        (self.report / 'definition.pbir').write_bytes(b'{}')
        self.cli('definition.pbir', 'datasetReference', compare=False)

    def visual(self, name, page='p1'):
        return self.pages / page / 'visuals' / name / 'visual.json'

    def inspect(self, *errors):
        # 只封装磁盘上的 PBIR，模拟导出后检查，不需要 Desktop 或源 CSV。
        archive = self.root / 'export.pbix'
        with zipfile.ZipFile(archive, 'w') as z:
            for f in self.pages.glob('*/visuals/*/visual.json'):
                z.write(f, 'Report/' + f.relative_to(self.report).as_posix())
        before = archive.read_bytes()
        result = subprocess.run([sys.executable, '-B', ROOT / 'scripts/pbipgen.py', 'inspect',
                                 archive, '--spec', self.source], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(archive.read_bytes(), before)
        self.assertNotIn('Traceback', result.stderr)
        self.assertEqual(result.returncode, 1 if errors else 0, result.stderr)
        for message in errors:
            self.assertIn(message, result.stderr)
        return result.stdout

    def test_projection_details_agree_before_and_after_packaging(self):
        self.generate()
        lines = self.inspect().splitlines()
        output = subprocess.check_output([sys.executable, '-B', CHECK, self.entry, '--bindings'],
                                         cwd=self.root, text=True)
        bindings = [line.strip() for line in lines if '.projections[' in line]
        self.assertEqual(len(bindings), 16)
        self.assertEqual(sorted(bindings), sorted(line for line in output.splitlines() if '.projections[' in line))
        self.assertIn("p1/v5 Values.projections[1] Column Sales[销售额] aggregation=Sum(0) active=true "
                      "queryRef='Sum(Sales.销售额)' nativeQueryRef='Sum of 销售额'", bindings)

    def test_bindings_report_wrong_measure_despite_unchanged_alias(self):
        self.generate()
        file = self.visual('c1')
        node = json.loads(file.read_bytes())
        item = node['visual']['query']['queryState']['Values']['projections'][0]
        item['field']['Measure']['Property'] = '销量合计'
        file.write_text(json.dumps(node), encoding='utf-8')
        output = self.inspect('p1/c1', 'Measure.Property', '销售额合计', '销量合计')
        self.assertIn('Measure Sales[销量合计]', output)
        self.assertIn("queryRef='Sales.销售额合计'", output)

    def test_category_only_fails_before_generation_and_on_disk(self):
        self.generate()
        _, spec = _load_spec(self.source)
        v = next(v for v in spec['pages'][0]['visuals'] if v['name'] == 'v1')
        for key in ('y_field', 'series'):
            del v[key]
        with self.assertRaisesRegex(ValueError, 'v1.*缺少数值角色 Y'):
            build(spec, self.root / 'missing')
        self.assertFalse((self.root / 'missing').exists())
        file = self.visual('v1')
        node = json.loads(file.read_bytes())
        state = node['visual']['query']['queryState']
        del state['Y'], state['Series']
        file.write_text(json.dumps(node), encoding='utf-8')
        self.cli('p1/v1', '缺少数值角色 Y', compare=False)
        self.inspect('p1/v1', '缺少数值角色 Y')

    def test_swapped_columns_and_date_levels(self):
        for example, name, role, first, second in [('sales', 'v5', 'Values', '产品', '销售额'),
                                                   ('multitable', 'v_month', 'Category', '年份', '月份')]:
            with self.subTest(example=example):
                self.generate(example)
                file = self.visual(name)
                node = json.loads(file.read_bytes())
                items = node['visual']['query']['queryState'][role]['projections']
                items[0], items[1] = items[1], items[0]
                file.write_text(json.dumps(node), encoding='utf-8')
                messages = (f'p1/{name}', f'{role}.projections[0]', f'{role}.projections[1]', first, second)
                self.cli(*messages)
                self.inspect(*messages)

    def test_unknown_and_hidden_projections_and_aggregation_reported_together(self):
        self.generate()
        file = self.visual('v5')
        node = json.loads(file.read_bytes())
        items = node['visual']['query']['queryState']['Values']['projections']
        items[0]['field'] = {'CustomExpression': {}}
        items[1]['active'] = False
        items[2]['field']['Aggregation']['Function'] = 1
        file.write_text(json.dumps(node), encoding='utf-8')
        messages = ('p1/v5', 'projections[0].field 待解析', 'projections[1].active',
                    'projections[2].field.Aggregation.Function')
        self.cli(*messages)
        self.assertIn('aggregation=Avg(1)', self.inspect(*messages))
        file.unlink()
        self.inspect('缺失视觉 p1/v5')

    def mutations(self, cases):
        for file, old, new, *expected in cases:
            with self.subTest(file=file.name, change=old):
                content = file.read_bytes()
                text = content.decode('utf-8').replace('\r\n', '\n')
                self.assertIn(old, text)
                try:
                    file.write_text(text.replace(old, new, 1), encoding='utf-8')
                    self.cli(file.name, *expected)
                finally:
                    file.write_bytes(content)

    def test_examples_read_disk_without_renderer_manifest_or_source_csv(self):
        for example, count in [('finance', 5), ('sales', 8), ('multitable', 8)]:
            with self.subTest(example=example):
                self.generate(example)
                next(self.out.glob('.*.pbipgen.json')).unlink()
                with patch('scripts.pbip.project._render', side_effect=AssertionError), \
                        patch('scripts.pbip.model.tmdl_table', side_effect=AssertionError), \
                        patch('scripts.pbip.visuals.visual_json', side_effect=AssertionError), \
                        patch('scripts.pbip.relationships.csv_rows', side_effect=AssertionError):
                    self.assertEqual(check(self.entry, self.source), ([], count))
                    self.assertEqual(check(self.project), ([], count))
                self.cli()

    def test_other_project_with_same_name_is_not_followed(self):
        self.generate()
        shutil.copytree(self.out, self.root / 'other')
        self.mutations([
            (self.entry, 'SalesDemo.Report', '../other/SalesDemo.Report', 'report.path', 'other'),
            (self.report / 'definition.pbir', '../SalesDemo.SemanticModel',
             '../../other/SalesDemo.SemanticModel', 'datasetReference', 'other'),
        ])

    def test_missing_target_and_empty_definitions(self):
        self.generate()
        for file in (self.model.parent / 'definition.pbism', self.model / 'model.tmdl',
                     self.report / 'definition/report.json', self.report / 'definition/version.json',
                     self.pages / 'pages.json', self.pages / 'p1/page.json', self.visual('c1')):
            with self.subTest(file=file.name):
                content = file.read_bytes()
                file.write_bytes(b'{}')
                self.cli(file.name, compare=False)
                file.write_bytes(content)
        self.model.parent.rename(self.out / 'missing')
        self.cli('definition.pbir', '目标缺失', compare=False)

    def test_redirected_entry_and_additional_model_file(self):
        self.generate()
        other = self.root / 'copy.pbip'
        self.entry.rename(other)
        self.entry.symlink_to(other)
        self.cli('SalesDemo.pbip', '重定向')
        self.entry.unlink()
        other.rename(self.entry)
        (self.model / 'relationships.tmdl').write_bytes(b'relationship extra')
        self.cli('relationships.tmdl', '待验')

    def test_missing_visual(self):
        self.generate()
        shutil.rmtree(self.visual('c1').parent)
        self.cli('期望 8 个，实有 7 个', '缺失 p1/c1')

    def test_same_count_different_identity_and_no_writes(self):
        self.generate()
        extra = self.visual('c9')
        self.visual('c1').parent.rename(extra.parent)
        data = json.loads(extra.read_bytes())
        data['name'] = 'c9'
        extra.write_text(json.dumps(data), encoding='utf-8')
        before = {f: f.read_bytes() for f in self.out.rglob('*') if f.is_file()}
        self.cli('缺失 p1/c1', '多余 p1/c9')
        self.assertEqual(before, {f: f.read_bytes() for f in self.out.rglob('*') if f.is_file()})

    def test_renamed_page_and_orphan_page(self):
        self.generate()
        (self.pages / 'p1').rename(self.pages / 'p9')
        self.cli('缺失 p1', '多余 p9', 'page.json name')

    def test_v1_defaults_and_page_metadata(self):
        source = json.loads((ROOT / 'examples/sales/spec.json').read_bytes())
        source.pop('page')
        source['csv'] = str(ROOT / 'examples/sales/data/sales.csv')
        self.generate(spec=source)
        self.cli()
        page = self.pages / 'p1/page.json'
        self.mutations([(page, '第 1 页', '新页面', 'displayName'), (page, '1280', '950', 'width'),
                        (page, '720', '800', 'height'), (page, '"p1"', '"p7"', 'name')])

    def test_visual_metadata_and_real_field_behind_unchanged_queryref(self):
        self.generate()
        card = self.visual('c1')
        self.mutations([
            (card, '"card"', '"tableEx"', 'p1/c1', 'visualType'),
            (card, '"x": 40', '"x": 80', 'p1/c1', 'position.x'),
            (card, '"tabOrder": 0', '"tabOrder": 4', 'tabOrder'),
            (card, "'销售额合计'", "'销量合计'", 'p1/c1', 'title', '销量合计'),
            (card, '"Property": "销售额合计"', '"Property": "销量合计"',
             'p1/c1', 'Measure.Property', '销售额合计', '销量合计'),
            (self.visual('v1'), '"Function": 0', '"Function": 1', 'p1/v1', 'Aggregation.Function'),
        ])

    def test_model_changes_and_unparsed_declaration(self):
        self.generate('multitable')
        model = self.model / 'model.tmdl'
        dates = self.model / 'tables/日期表.tmdl'
        orders = self.model / 'tables/销售订单表.tmdl'
        self.mutations([
            (model, 'relationship rel_date', 'relationship rel_date\n\tisActive: false', 'rel_date.isActive'),
            (model, "'日期表'.'日期'", "'日期表'.'年份'", 'rel_date.toColumn', '年份'),
            (dates, 'isKey: true', 'isKey: false', '日期表[日期].isKey'),
            (dates, 'dataType: dateTime', 'dataType: string', '日期表[日期].dataType'),
            (dates, 'mode: import', 'mode: directQuery', 'partitions.日期表.mode'),
            (dates, 'calendar.csv', 'other.csv', 'partitions.日期表.source'),
            (orders, '*', '+', '销售订单表[销售额].dax'),
            (orders, '\tmeasure 总销售额', '\tunknown 总销售额', '待验', 'unknown'),
        ])
        dates.unlink()
        self.cli('缺失 日期表')

    def test_multiline_dax_changed_only_at_end(self):
        self.generate('finance')
        self.mutations([(self.model / 'tables/Fin.tmdl', 'assets - equity', 'assets + equity',
                         'Fin[资产负债率].dax', '第 4 行', 'assets + equity')])

    def test_quoted_names_expressions_hierarchies_and_custom_m(self):
        self.generate(spec={
            'name': '报表 1.0',
            'expressions': [{'name': 'p = 1', 'isParameter': True, 'value': 'East'},
                            {'name': 'helper', 'value': 'let\n    a = 123\nin a'}],
            'tables': [
                {'name': "O'Brien 1.0", 'columns': [{'name': "d'ate", 'type': 'int'}],
                 'm': 'let\n    src = #table({"d\'ate"}, {{1}})\nin\n    src',
                 'hierarchies': [{'name': 'h.1', 'levels': ["d'ate"]}],
                 'calc': [{'name': 'x = 2', 'type': 'int', 'dax': 'VAR x = 1\nRETURN x + 1'}],
                 'measures': [{'name': "m's", 'dax': 'VAR x = 4\n\nRETURN x'}]},
                {'name': 'Dim', 'columns': [{'name': 'ID', 'type': 'int'}], 'rows': [{'ID': 1}]},
            ],
            'relationships': [{'name': "r's", 'inactive': True,
                               'from': {'table': "O'Brien 1.0", 'column': "d'ate"},
                               'to': {'table': 'Dim', 'column': 'ID'}}],
            'pages': [{'visuals': [{'name': 'c', 'type': 'card', 'values': "O'Brien 1.0[m's]"}]}],
        })
        self.cli()
        table = self.model / "tables/O'Brien 1.0.tmdl"
        self.mutations([(table, '{{1}}', '{{2}}', 'partitions', 'source'),
                        (table, 'RETURN x + 1', 'RETURN x + 3', 'x = 2].dax'),
                        (self.model / 'model.tmdl', 'a = 123', 'a = 124', 'expressions.helper')])

    def test_multi_page_reused_visual_names_filters_aliases_and_axes(self):
        visual = {'name': 'v', 'type': 'line', 'category': 'T[x]', 'y_field': 'T[y]',
                  'y_field_qrefs': ['alias.value'], 'xAxis': {'start': 2006, 'end': 2021},
                  'yAxis': {'showTitle': True}, 'filters': [{'field': 'T[x]', 'values': [2006]}]}
        self.generate(spec={
            'name': 'Demo', 'tables': [{'name': 'T', 'columns': [{'name': k, 'type': 'int'} for k in 'xy'],
                                        'rows': [['x', 'y'], [2006, 1]]}],
            'pages': [{'visuals': [visual]}, {'visuals': [dict(visual, title="It's OK")],
                                              'filters': [{'field': 'T[y]', 'values': [1]}]}],
        })
        self.cli()
        pages = self.pages / 'pages.json'
        p2 = self.visual('v', 'p2')
        self.assertEqual(self.inspect().count("queryRef='alias.value'"), 2)
        self.mutations([
            (pages, '"p1",\n    "p2"', '"p2",\n    "p1"', 'pageOrder'),
            (pages, '"p1",\n    "p2"', '"p1",\n    "p1"', '重复页'),
            (pages, '"activePageName": "p1"', '"activePageName": "p2"', 'activePageName'),
            (p2, '2021D', '2025D', 'p2/v', 'categoryAxis', '2025D'),
            (p2, '2006L', '2008L', 'p2/v', 'filterConfig', '2008L'),
            (self.pages / 'p2/page.json', '1L', '2L', 'filterConfig', '2L'),
            (p2, 'alias.value', 'other.value', 'p2/v', 'queryRef'),
        ])
