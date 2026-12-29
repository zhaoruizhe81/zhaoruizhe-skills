import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from zipfile import ZipFile

from scripts.pbip.differences import compare_reports
from scripts.pbip.inspection import inspect_structure
from scripts.pbipgen import _load_spec, build


ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / 'examples/sales/spec.json'
TITLE = '/pages/p1/visuals/c1/visual/visualContainerObjects/title/0/properties/text/expr/Literal/Value'


class InspectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.spec = _load_spec(SPEC)[1]
        self.a, self.b = self.generate('a'), self.generate('b')

    def generate(self, name):
        folder = self.root / name
        build(self.spec, folder)
        return folder / 'SalesDemo.pbip'

    def change(self, edit, name='c1', page='p1'):
        file = self.b.parent / f'SalesDemo.Report/definition/pages/{page}/visuals/{name}/visual.json'
        node = json.loads(file.read_bytes())
        edit(node)
        file.write_text(json.dumps(node), encoding='utf-8')

    def pack(self, entry, data=b'abcd'):
        target = entry.with_suffix('.pbix')
        report = entry.parent / 'SalesDemo.Report'
        with ZipFile(target, 'w') as archive:
            for file in (report / 'definition').rglob('*.json'):
                archive.write(file, 'Report/' + file.relative_to(report).as_posix())
            if data is not None:
                archive.writestr('DataModel', data)
        return target

    def cli(self, *args, code=0):
        command = [sys.executable, '-B', ROOT / 'scripts/pbipgen.py', *args]
        result = subprocess.run(command, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout[:600])
        self.assertEqual(result.stderr, '')
        return json.loads(result.stdout)

    def test_same_report_in_both_formats(self):
        pbix = self.pack(self.a)
        original = pbix.read_bytes()
        x = self.cli('inspect', self.a, '--json', '--spec', SPEC)
        y = self.cli('inspect', pbix, '--json', '--spec', SPEC)
        for key in ('schemaVersion', 'project', 'pages', 'pagesMetadata', 'report', 'bindings'):
            self.assertEqual(x[key], y[key])
        self.assertEqual(x['schemaVersion'], 1)
        self.assertEqual(x['model']['definition']['relationships'], {})
        self.assertIsNone(y['model']['definition'])
        self.assertIn('二进制', y['model']['reason'])
        row = next(r for r in x['bindings'] if r['visual'] == 'v5' and r['index'] == 2)
        self.assertEqual((row['page'], row['role'], row['field'], row['function']), ('p1', 'Values', '数量', 0))
        diff = compare_reports(self.a, pbix)
        self.assertEqual(diff['modelComparison'], 'unknown')
        self.assertIsNone(diff['identifiers'])
        self.assertFalse(any(diff['changes'].values()))
        self.assertFalse(diff['passed'])
        self.assertEqual(pbix.read_bytes(), original)

    def test_regeneration_only_changes_generated_ids(self):
        diff = self.cli('diff', self.a, self.b)
        self.assertTrue(diff['passed'])
        self.assertFalse(any(diff['changes'].values()))
        ids = {item['path'] for item in diff['identifiers']['changed']}
        self.assertTrue({'/report', '/model', '/lineageTags/Sales/table'} <= ids)
        self.assertIn('/lineageTags/Sales/members/Sales[销量合计]', ids)
        self.assertFalse(any(compare_reports(self.a, self.a)['identifiers'].values()))

    @staticmethod
    def edit_title(node):
        title = node['visual']['visualContainerObjects']['title'][0]['properties']
        title['text']['expr']['Literal']['Value'] = "'复核销售额'"

    def test_title_then_hidden_rebinding(self):
        self.change(self.edit_title)
        diff = self.cli('diff', self.a, self.b, '--expect', TITLE)
        self.assertTrue(diff['passed'])
        self.assertEqual(diff['changes']['changed'], [dict(path=TITLE, category='title',
                         before="'销售额合计'", after="'复核销售额'")])
        self.assertEqual(compare_reports(self.a, self.b)['unexpected'], [TITLE])

        def rebind(node):
            projection = node['visual']['query']['queryState']['Values']['projections'][0]
            projection['field']['Measure']['Property'] = '销量合计'

        self.change(rebind)
        diff = self.cli('diff', self.a, self.b, '--expect', TITLE, code=1)
        self.assertEqual(diff['unexpected'], [
            '/pages/p1/visuals/c1/visual/query/queryState/Values/projections/0/field/Measure/Property'])
        snapshot = self.cli('inspect', self.pack(self.b), '--json', '--spec', SPEC, code=1)
        self.assertIn('Measure.Property', str(snapshot['errors']))

    def test_same_visual_name_on_second_page_and_unmet_expectation(self):
        page = deepcopy(self.spec['pages'][0])
        page['name'] = 'p2'
        self.spec['pages'].append(page)
        self.a, self.b = self.generate('a2'), self.generate('b2')
        self.change(self.edit_title, page='p2')
        diff = compare_reports(self.a, self.b, [TITLE])
        self.assertEqual(diff['missing'], [TITLE])
        self.assertEqual(diff['unexpected'], [TITLE.replace('/p1/', '/p2/')])
        self.assertFalse(diff['passed'])

    def test_categories_order_and_exact_paths(self):
        def edit(node):
            node['position']['x'] += 1
            node['filterConfig'] = {'filters': []}
            node['visual']['query']['sortDefinition'] = {'sort': []}
            node['visual'].setdefault('objects', {})['valueAxis'] = [{'properties': {'end': 88}}]
            del node['visual']['visualContainerObjects']['title']

        def average(node):
            items = node['visual']['query']['queryState']['Values']['projections']
            items[2]['field']['Aggregation']['Function'] = 1

        self.change(edit, 'v1')
        self.change(average, 'v5')
        diff = compare_reports(self.a, self.b)
        for group, labels in [('added', {'filter', 'sort', 'axis'}), ('removed', {'title'}),
                              ('changed', {'aggregation', 'position'})]:
            self.assertEqual({item['category'] for item in diff['changes'][group]}, labels)
        self.assertTrue(compare_reports(self.a, self.b, diff['unexpected'])['passed'])
        self.assertFalse(compare_reports(self.a, self.b, ['/pages/p1'])['passed'])

    def test_projection_order_matters(self):
        def swap(node):
            items = node['visual']['query']['queryState']['Values']['projections']
            items[1], items[2] = items[2], items[1]

        self.change(swap, 'v5')
        diff = compare_reports(self.pack(self.a), self.pack(self.b))
        self.assertFalse(diff['passed'])
        self.assertEqual({i['category'] for i in diff['changes']['changed']}, {'order'})
        self.assertIn('/projections/1/', diff['unexpected'][0])

    def test_model_change_beyond_requested_title(self):
        self.change(self.edit_title)
        file = self.b.parent / 'SalesDemo.SemanticModel/definition/tables/Sales.tmdl'
        file.write_text(file.read_text(encoding='utf-8').replace('SUM(', 'MAX(', 1), encoding='utf-8')
        diff = compare_reports(self.a, self.b, [TITLE])
        self.assertEqual(diff['unexpected'], ['/model/definition/tables/Sales/members/Sales[销售额合计]/dax'])
        self.assertFalse(diff['passed'])

    def test_axis_and_filter_values_keep_original_paths(self):
        chart = next(v for v in self.spec['pages'][0]['visuals'] if v['name'] == 'v1')
        chart['yAxis'] = {'start': 0, 'end': 1200}
        chart['filters'] = [{'field': 'Sales[月份]', 'values': [1, 2]}]
        self.a = self.generate('a3')
        chart['yAxis']['end'] = 1500
        chart['filters'][0]['values'][1] = 3
        self.b = self.generate('b3')
        diff = compare_reports(self.a, self.b)
        items = {item['category']: item for item in diff['changes']['changed']}
        self.assertEqual(len(diff['unexpected']), 2)
        self.assertIn('/valueAxis/0/properties/end/', items['axis']['path'])
        self.assertIn('/filterConfig/filters/0/', items['filter']['path'])
        self.assertEqual(items['axis']['after'], '1500D')

    def test_unreadable_model_still_compares_report(self):
        self.change(self.edit_title)
        (self.b.parent / 'SalesDemo.Report/definition.pbir').write_bytes(b'{}')
        diff = compare_reports(self.a, self.b, [TITLE])
        self.assertEqual(diff['after']['model']['status'], 'unknown')
        self.assertIn('datasetReference', diff['after']['model']['reason'])
        self.assertEqual(diff['unexpected'], [])
        self.assertFalse(diff['passed'])

    def test_binary_model_changed_same_size_and_missing(self):
        old = self.pack(self.a)
        self.change(self.edit_title)
        self.assertTrue(compare_reports(old, self.pack(self.b), [TITLE])['passed'])
        for data, status in [(b'xyzz', 'binaryChanged'), (None, 'unknown'), (b'', 'unknown')]:
            with self.subTest(data=data):
                result = compare_reports(old, self.pack(self.b, data), [TITLE])
                self.assertEqual(result['modelComparison'], status)
                self.assertEqual(result['unexpected'], [])
                self.assertFalse(result['passed'])

    def test_escaped_names_and_strict_boolean_comparison(self):
        def edit(node):
            node['visual']['drillFilterOtherVisuals'] = 1
            node['x/y~z'] = None

        self.change(edit)
        result = compare_reports(self.a, self.b)
        self.assertEqual(result['unexpected'], ['/pages/p1/visuals/c1/visual/drillFilterOtherVisuals',
                                                '/pages/p1/visuals/c1/x~1y~0z'])

    def test_ambiguous_or_missing_report_rejected(self):
        self.change(lambda node: node.update(name='other'))
        with self.assertRaisesRegex(ValueError, '内部名'):
            inspect_structure(self.pack(self.b))
        old = self.a.with_suffix('.pbix')
        with ZipFile(old, 'w') as archive:
            archive.writestr('Report/Layout', b'{}')
        with self.assertRaisesRegex(ValueError, 'PBIR'):
            compare_reports(old, old)
