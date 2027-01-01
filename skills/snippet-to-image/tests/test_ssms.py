import json
import tempfile
import unittest
from pathlib import Path

from scripts.apps.catalog import VIEWS
from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.content.ssms import PANELS, snapshot
from scripts.core.output import Output, Page, numbered
from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.sql_split import split_tsql


LAB = Path(__file__).resolve().parents[1] / 'examples' / 'ssms'
CATALOG = LAB / 'gradebook.json'
SCENE = CATALOG.read_text(encoding='utf-8')


def request(*args, preset='ssms', output='unused.png'):
    return next(read_requests(['--app', preset, *args, '--output', output], make_parser()))


def render(*args, **options):
    plan = next(make_plans(request(*args, **options)))
    return plan.spec.template.configure(plan)


def sql(config):
    return '\n'.join(''.join(span['text'] for span in line) for line in config['code'])


class SsmsTests(unittest.TestCase):
    def test_example_inventory_and_catalog_paths(self):
        requests = list(manifest_requests(LAB.with_suffix('.json'), make_parser()))
        self.assertEqual(len(requests), 42)
        panels = {key: set() for key in PANELS}
        for req in requests:
            self.assertEqual(req.catalog_file, CATALOG)
            plan = next(make_plans(req))
            config = plan.spec.template.configure(plan)
            self.assertEqual(config['database'], 'GradeBook')
            if req.view in panels:
                panels[req.view].add(config['panel'])
        self.assertEqual(panels, {key: set(values) for key, values in PANELS.items()})
        self.assertEqual({r.view for r in requests}, {view for app, view in VIEWS if app == 'ssms'})

    def test_versions_default_view_and_unsupported_combinations(self):
        for preset, version in [('ssms', '19'), ('sqlserver', '19'), ('ssms18', '18'), ('ssms19', '19')]:
            config = render('--text', 'SELECT 1', preset=preset)
            self.assertEqual((config['version'], config['view'], config['locale']), (version, 'query', 'zh-CN'))
        self.assertEqual(render('--ui-version', '18', '--locale', 'en-US')['version'], '18')
        with self.assertRaisesRegex(ValueError, 'conflicts'):
            render('--ui-version', '19', preset='ssms18')
        for args in (('--panel', 'user'), ('--view', 'connect', '--result', 'x.csv'),
                     ('--layout', 'query-result'), ('--view', 'messages', '--line-numbers'),
                     ('--view', 'explorer', '--node', 'wrong'), ('--ui-os', 'linux'),
                     ('--view', 'data', '--panel', 'result'), ('--select-cell', '1,1')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                render(*args)

    def test_catalog_overrides_and_column_keys(self):
        config = render('--catalog-file', str(CATALOG), '--view', 'designer', '--node', 'dbo.Grade',
                        '--text', '{"column":"Score"}', '--connection', 'LAB', '--database', 'Copy')
        self.assertEqual((config['connection'], config['database'], config['selectedColumn']), ('LAB', 'Copy', 2))
        self.assertTrue(config['table']['columns'][2]['nullable'])
        key = config['table']['columns'][0]
        self.assertTrue(key['primary'] and key['foreign'])
        self.assertNotIn('security', config)
        for name in ('dbo.Grade.StudentID', 'dbo.tr_Grade_Update', 'dbo.usp_StudentGrades', 'dbo.v_Transcript'):
            self.assertEqual(snapshot(SCENE, 'explorer', node=name)['selected'], name)
        self.assertEqual(len(snapshot(SCENE, 'diagram')['relations']), 2)
        with self.assertRaisesRegex(ValueError, 'catalog-file'):
            snapshot('SELECT 1', 'query', catalog={'sql': 'SELECT 2'})

    def test_constraints_and_permissions(self):
        sec = snapshot(SCENE, 'security', panel='permissions')['security']
        self.assertEqual(sec['objectType'], 'view')
        self.assertEqual(sec['membership'], ['public', '课程查询员'])
        self.assertNotIn('password', sec)
        self.assertEqual(snapshot(SCENE, 'database')['files'][1]['filegroup'], '')
        self.assertEqual(snapshot(SCENE, 'restore')['backup']['destination'], 'GradeBook_Review')
        for view, data in [('connect', {'password': 'unused'}), ('database', {'files': [{'name': 'A', 'kind': 'bad'}]}),
                           ('security', {'security': {'permissions': [{'name': 'SELECT', 'grant': True, 'deny': True}]}}),
                           ('security', {'security': {'membership': ['X', 'X']}}),
                           ('diagram', {'tables': ['A', 'A']}), ('explorer', {'relations': [{'from': 'A'}]}),
                           ('designer', {'tables': [{'name': 'T', 'columns': [{'name': 'x', 'type': 'int',
                                                                              'primary': True, 'nullable': True}]}]}),
                           ('backup', {'backup': {'kind': 'bad'}})]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                snapshot(json.dumps(data), view)

    def test_descending_identity_and_inline_decimal_precision(self):
        column = {'name': 'ID', 'type': 'int', 'identity': True, 'seed': 0, 'increment': -2}
        scene = {'tables': [{'name': 'dbo.T', 'columns': [column]}]}
        table = snapshot(json.dumps(scene), 'designer')['table']
        self.assertEqual(table['columns'][0], column | {'primary': False, 'foreign': False,
                         'nullable': False, 'description': '', 'default': ''})
        for invalid in (0, -(2**53), True):
            column['increment'] = invalid
            with self.assertRaises(ValueError):
                snapshot(json.dumps(scene), 'designer')
        result = render('--text', '{"sql":"SELECT 90.00", "results":[[{"score":90.00}]]}')
        self.assertEqual(result['results'][0]['rows'], [['90.00']])
        with self.assertRaises(ValueError):
            snapshot('{"sql":3.5}', 'query')

    def test_sql_colors_line_selection_and_literal_paths(self):
        text = "-- 中文\nSELECT N'C:\\new\\test', COUNT(*)\nFROM dbo.Student;"
        config = render('--text', text, '--line-numbers', '--highlight-lines', '2-3')
        self.assertEqual(sql(config), text)
        self.assertTrue(config['lineNumbers'])
        self.assertEqual((config['selection'], config['currentLine']), ([2, 3], 2))
        colors = {span['fg'] for row in config['code'] for span in row}
        self.assertTrue({'#008000', '#0000ff', '#ff0000'} <= colors)
        for value in ('0', '1-4', '3-2', '1,2'):
            with self.assertRaisesRegex(ValueError, 'highlight-lines'):
                render('--text', text, '--highlight-lines', value)

    def test_multiple_results_null_selected_and_message_text(self):
        args = ['--input', str(LAB / 'query.sql'), '--result', str(LAB / 'grades.csv'),
                '--result', str(LAB / 'summary.tsv'), '--active-result', '2']
        config = render(*args, '--select-cell', '2,3')
        first, second = config['results']
        self.assertEqual((config['panel'], config['rowCount']), ('result', 7))
        self.assertIsNone(first['rows'][-1][-1])
        self.assertIsNone(first['selected'])
        self.assertEqual(second['selected'], [1, 2])
        self.assertEqual(second['rows'][1][2], '90.00')
        for opt, arg in (('--select-cell', '3,3'), ('--active-result', '0'), ('--panel', 'messages')):
            with self.assertRaises(ValueError):
                render(*args, opt, arg)
        log = render('--text', 'UPDATE dbo.Grade SET Score=105', '--panel', 'messages',
                     '--result', str(LAB / 'error.txt'))
        self.assertEqual(log['messages'], (LAB / 'error.txt').read_text(encoding='utf-8'))
        self.assertIsNone(log['rowCount'])

    def test_data_select_quoted_names_and_saved_sql(self):
        args = ['--view', 'data', '--panel', 'select', '--database', 'A]B', '--node', 'dbo.Exam']
        config = render(*args, '--text', '{"columns":["a]b","score"],"rows":[[null,92.00]]}')
        self.assertEqual(sql(config), 'SELECT TOP (1000) [a]]b]\n      ,[score]\n  FROM [A]]B].[dbo].[Exam]')
        self.assertEqual(config['results'][0]['rows'], [[None, '92.00']])
        saved = render(*args, '--text', '{"sql":"SELECT TOP (1) x FROM T", "results":[[{"x":"NULL"}]]}')
        self.assertEqual(sql(saved), 'SELECT TOP (1) x FROM T')
        self.assertEqual(saved['results'][0]['rows'], [['NULL']])

    def test_standalone_delimited_files_match_query_results(self):
        with tempfile.TemporaryDirectory() as root:
            for suffix, delimiter in (('.CSV', ','), ('.tsv', '\t')):
                path = Path(root, 'rows' + suffix)
                for header in ('[id]', '{id}'):
                    text = f'{header}{delimiter}[label]\n001{delimiter}A\n2{delimiter}NULL'
                    path.write_text(text, encoding='utf-8-sig')
                    expected = render('--text', 'SELECT 1', '--result', str(path))['results']
                    self.assertEqual(expected[0]['headers'], [header, '[label]'])
                    self.assertEqual(expected[0]['rows'], [['001', 'A'], ['2', None]])
                    for view in ('result', 'data'):
                        with self.subTest(view=view, suffix=suffix, header=header):
                            config = render('--view', view, '--input', str(path))
                            self.assertEqual(config['results'], expected)

    def test_standalone_json_grid_and_scene_keep_result_formats(self):
        grid = '{"columns":["score"],"rows":[[90.00],[1.20E+003]]}'
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, 'rows.json')
            for raw in (grid, '[{"score":90.00},{"score":1.20E+003}]', '{"results":[' + grid + ']}',
                        json.dumps({'results': ['score\n90.00\n1.20E+003']})):
                path.write_text(raw, encoding='utf-8')
                for view in ('result', 'data'):
                    with self.subTest(view=view, raw=raw):
                        config = render('--view', view, '--input', str(path))
                        self.assertEqual(config['results'][0]['rows'], [['90.00'], ['1.20E+003']])

    def test_go_batches_keep_procedures_comments_and_quoted_go(self):
        text = "\ufeffGO\r\nSELECT N'it''s\r\nGO\r\nC:\\';\r\nGO 3 -- repeat\r\nSELECT [a]]\nGO\nb];\n/* /* x */\nGO\n*/\nGO\n-- tail"
        first, second = split_tsql(text)
        self.assertIn("C:\\'", first)
        self.assertIn('/* /* x */', second)
        self.assertEqual(len(split_tsql((LAB / 'trigger.sql').read_text(encoding='utf-8'))), 1)
        plans = list(make_plans(request('--sql-file', str(LAB / 'procedure.sql'))))
        self.assertEqual([numbered(p.output, p.statement).name for p in plans], ['unused-001.png', 'unused-002.png'])
        self.assertIn('SET NOCOUNT ON;', plans[0].raw)
        self.assertTrue(plans[1].raw.startswith('EXEC '))
        with self.assertRaisesRegex(ValueError, 'one --result'):
            list(make_plans(request('--sql-file', str(LAB / 'procedure.sql'), '--result', 'only.csv')))
        for malformed in ('/* comment', "SELECT 'text", 'GO\n-- comment'):
            with self.assertRaises(ValueError):
                split_tsql(malformed)

    def test_plan_statement_and_operator_zero(self):
        for filename, op in (('plan.json', 'Hash Match'), ('lookup.sqlplan', 'Clustered Index Seek')):
            config = render('--view', 'plan', '--node', '0', '--input', str(LAB / filename))
            self.assertEqual((config['selected'], config['queryId']), ('0', 1))
            self.assertEqual(config['plan']['root']['children'][0]['operator'], op)
        self.assertEqual(snapshot('{"operator":"Scan"}', 'plan', node='0')['plan']['root']['id'], '0')
        for key, value in (('--node', 'absent'), ('--query-id', '0'), ('--query-id', '2')):
            with self.assertRaises(ValueError):
                render('--view', 'plan', '--input', str(LAB / 'lookup.sqlplan'), key, value)

    def test_catalog_is_an_input_even_through_a_hard_link(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'catalog.json'
            path.write_text('{}', encoding='utf-8')
            dest = Path(tmp) / 'shared.png'
            dest.hardlink_to(path)
            req = request('--catalog-file', str(path), '--view', 'connect', output=str(dest))
            output = Output()
            output.protect(req)
            with self.assertRaisesRegex(ValueError, 'overwrite an input'):
                output.save(next(make_plans(req)), Page(None, lambda: None))

    def test_manifest_drops_incompatible_selections(self):
        defaults = dict(preset='ssms', ui_version='19', view='query', text='SELECT 1', panel='editor',
                        highlight_lines='1', current_line=1, catalog_file='catalog.json', line_numbers=True)
        items = [{}, {'preset': 'ssms18'}, {'text': 'SELECT 2'}, {'view': 'security'}, {'preset': 'win11'}]
        data = dict(version=2, defaults=defaults, items=[dict(row, output=f'{i}.png') for i, row in enumerate(items)])
        rows = [v for _, v, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertTrue(rows[0]['line_numbers'])
        self.assertNotIn('ui_version', rows[1])
        for row in rows[2:]:
            self.assertFalse({'highlight_lines', 'current_line'} & row.keys())
        self.assertNotIn('panel', rows[3])
        self.assertNotIn('catalog_file', rows[4])

    def test_manifest_query_panel_changes_require_explicit_result(self):
        parser = make_parser()

        def merge(defaults, item):
            data = dict(version=2, defaults=defaults, items=[dict(item, output='out.png')])
            return next(batch_items(LAB / 'batch.json', parser, data=data))

        for old, new in (('result', 'messages'), (None, 'messages'), ('messages', 'result'), ('messages', None)):
            with self.subTest(old=old, new=new):
                defaults = dict(preset='ssms19', text='SELECT 1',
                                result='error.txt' if old == 'messages' else 'grades.csv')
                if old:
                    defaults.update(view='query', panel=old)
                if old != 'messages':
                    defaults.update(select_cell='1,1', active_result=1)
                with self.assertRaisesRegex(ValueError, r'item 1: defaults\.result.*item\.result.*result:null'):
                    merge(defaults, dict(panel=new))
                path = 'error.txt' if new == 'messages' else 'grades.csv'
                _, values, origins = merge(defaults, dict(panel=new, result=path))
                self.assertEqual(values['result'], [LAB / path])
                self.assertEqual(origins['result'], 'item')
                self.assertFalse({'select_cell', 'active_result'} & values.keys())
                plan = next(make_plans(Request.from_values(values, origins=origins)))
                config = plan.spec.template.configure(plan)
                self.assertEqual(config['panel'], new or 'result')
                if new == 'messages':
                    self.assertEqual(config['messages'], (LAB / path).read_text(encoding='utf-8'))
                else:
                    self.assertEqual(config['results'], render('--view', 'result', '--input', str(LAB / path))['results'])
                _, cleared, _ = merge(defaults, dict(panel=new, result=None))
                self.assertNotIn('result', cleared)
                _, same, _ = merge(defaults, dict(panel=old or 'result'))
                self.assertEqual(same['result'], [LAB / defaults['result']])
                _, unchanged, _ = merge(defaults, {})
                self.assertEqual(unchanged['result'], same['result'])
