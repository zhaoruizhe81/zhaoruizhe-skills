import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.batch import batch_items
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.content import access_native
from scripts.content.access import PANELS, snapshot
from scripts.core.output import Output, Page
from scripts.core.plan import make_plans


LAB = Path(__file__).resolve().parents[1] / 'examples' / 'access'
CATALOG = LAB / 'school.json'
SCENE = CATALOG.read_text(encoding='utf-8')


def request(*args, preset='access', output='unused.png'):
    return next(read_requests(['--app', preset, *args, '--output', output], make_parser()))


def render(*args, **options):
    plan = next(make_plans(request(*args, **options)))
    return plan.spec.template.configure(plan)


class AccessTests(unittest.TestCase):
    def test_examples_cover_all_views_and_panels(self):
        requests = list(manifest_requests(LAB.with_suffix('.json'), make_parser()))
        self.assertEqual(len(requests), 34)
        seen = set()
        for req in requests:
            plan = next(make_plans(req))
            config = plan.spec.template.configure(plan)
            seen.add((config['view'], config['panel']))
            if req.catalog_file:
                self.assertEqual(req.catalog_file, CATALOG)
                self.assertEqual(config['database'], '教学管理.accdb')
        self.assertEqual(seen, {(v, p) for v, panels in PANELS.items() for p in panels or ('',)})

    def test_alias_default_selection_and_active_tab(self):
        args = ('--catalog-file', str(CATALOG), '--tabs', '课程,学生,考试成绩')
        c = render(*args, '--node', '学生', '--select-cell', '2,2', preset='msaccess')
        self.assertEqual((c['view'], c['locale'], c['version']), ('datasheet', 'zh-CN', '2019'))
        self.assertEqual((c['active'], c['object'], c['selected'], c['rows'][1][1]), (1, '学生', [1, 1], '张一帆'))
        self.assertEqual(render(*args, '--active-tab', '3')['object'], '考试成绩')
        with self.assertRaisesRegex(ValueError, 'active document'):
            render(*args, '--active-tab', '1', '--node', '学生')

    def test_imports_keep_empty_values_and_number_spelling(self):
        c = render('--text', 'Name\tScore\nNULL\t90.00\n\\N\t', '--locale', 'en-US')
        self.assertEqual(c['object'], 'Table1')
        self.assertEqual(c['rows'], [['NULL', '90.00'], ['\\N', '']])
        grid = snapshot('[{"name":"A","value":null},{"name":"B","value":0.00}]', 'datasheet')
        self.assertEqual(grid['rows'], [['A', None], ['B', '0.00']])
        grades = snapshot(SCENE, 'datasheet', node='考试成绩', cell='11,3')
        self.assertIsNone(grades['rows'][10][2])
        self.assertEqual([f['name'] for f in grades['fields'] if f['key']], ['学生编号', '课程代码'])

    def test_relationship_fields_and_partial_query_graph(self):
        graph = snapshot(SCENE, 'relationships', panel='edit', node='学生')
        self.assertEqual(len(graph['tables']), 3)
        self.assertEqual([r['foreign'] for r in graph['relations']], ['学生编号', '课程代码'])
        self.assertTrue(graph['relations'][0]['cascadeUpdate'])
        query = snapshot(SCENE, 'query', node='课程平均分')
        self.assertEqual([t['name'] for t in query['tables']], ['课程', '考试成绩'])
        self.assertEqual(len(query['relations']), 1)
        self.assertEqual(query['columns'][1]['total'], '平均值')
        with self.assertRaisesRegex(ValueError, 'relationship field'):
            snapshot(SCENE.replace('"foreign":"学生编号"', '"foreign":"不存在"'), 'relationships')

    def test_sql_parameter_and_saved_results_only(self):
        args = ('--view', 'query', '--catalog-file', str(CATALOG))
        c = render(*args, '--panel', 'parameter')
        self.assertEqual(c['parameter'], {'prompt': '请输入班级', 'value': '计算机 1 班'})
        self.assertFalse(c['columns'][-1]['show'])
        self.assertEqual(render(*args, '--panel', 'sql', '--highlight-lines', '3-5')['selection'], [3, 5])
        result = render(*args, '--panel', 'result', '--node', '课程平均分')
        self.assertEqual([row[1] for row in result['rows']], ['90.20', '89.90'])
        result_file = str(LAB / 'honors.csv')
        self.assertEqual(render(*args, '--result', result_file)['rows'][1][2], '92.5')
        sql = render('--view', 'query', '--input', str(LAB / 'honors.sql'))
        self.assertEqual(sql['panel'], 'sql')
        for source in ('SELECT * FROM T', '{"queries":[{"name":"Q","sql":"SELECT * FROM T"}]}'):
            with self.assertRaises(ValueError):
                render('--view', 'query', '--text', source, '--panel', 'result')

    def test_linked_subform_and_grouped_report_match_catalog(self):
        for number in (1, 2, 5, 6):
            form = snapshot(SCENE, 'form', current=number)
            key = form['rows'][form['record']][0]
            self.assertEqual(key, str(1000 + number))
            scores = [row[2] for row in snapshot(SCENE, 'datasheet', node='考试成绩')['rows'] if row[0] == key]
            self.assertEqual([row[2] for row in form['subform']['rows']], scores)
            self.assertEqual(len(scores), 2)
        report = snapshot(SCENE, 'report')
        self.assertEqual((report['source'], report['group'], len(report['rows'])), ('全校成绩明细', '班级', 6))
        self.assertEqual(report['rows'][1][-2:], ['88', '94'])

    def test_reject_invalid_selections_and_shapes(self):
        with self.assertRaisesRegex(ValueError, 'record source'):
            render()
        for options in (('--view', 'form', '--record', '0'), ('--view', 'form', '--record', '7'),
                        ('--record', '1'), ('--panel', 'general'), ('--view', 'query', '--panel', 'bad'),
                        ('--view', 'query', '--panel', 'design', '--select-cell', '1,1'),
                        ('--view', 'query', '--highlight-lines', '8'), ('--view', 'relationships', '--node', 'x'),
                        ('--node', 'x'), ('--select-cell', '7,2'), ('--ui-version', '2021'), ('--ui-os', 'linux')):
            with self.subTest(options=options), self.assertRaises(ValueError):
                render('--catalog-file', str(CATALOG), *options)
        for override in ({'relation': 0}, {'relations': [None]}, {'tables': [{'name': 'T', 'x': 1}]},
                         {'tables': [{'name': 'T', 'fields': ['a', 'a']}]}, {'tables': [{'name': 'T'}] * 2}):
            with self.subTest(override=override), self.assertRaises(ValueError):
                snapshot(json.dumps(override), 'relationships', catalog=json.loads(SCENE))

    def test_native_schema_uses_both_dialects_and_relationship_flags(self):
        access = 'CREATE TABLE [学生]\n(\n [学号] Long Integer,\n [姓名] Text (16) NOT NULL,\n [在读] Boolean\n);'
        pg = 'CREATE TABLE "学生"\n(\n "学号" SERIAL,\n "姓名" VARCHAR (16)\n);\n' \
             'ALTER TABLE "学生" ADD CONSTRAINT "PK" PRIMARY KEY ("学号", "姓名");'
        fields = access_native._schema(access, pg)['学生']['fields']
        self.assertEqual([f['type'] for f in fields], ['AutoNumber', 'Short Text', 'Yes/No'])
        self.assertEqual([f['key'] for f in fields], [True, True, False])
        self.assertEqual(fields[1]['size'], '16')
        csv = 'szReferencedObject,szObject,szReferencedColumn,szColumn,grbit\n学生,成绩,学号,学生编号,4352\n'
        link, = access_native._relations(csv, {'学生', '成绩'})
        self.assertTrue(link['integrity'] and link['cascadeUpdate'] and link['cascadeDelete'])
        self.assertFalse(link['oneToOne'])

    def test_native_export_only_reads_declared_objects(self):
        native = Path('demo.ACCDB')
        catalog = dict(tables=[dict(name='T', fields=['ID'])], queries=[dict(name='Q')])
        with patch.object(access_native, 'catalog', return_value=catalog), \
                patch.object(access_native, 'export', return_value='ID\n7') as export, \
                patch.object(access_native, 'query_text', return_value='SELECT ID FROM T') as sql:
            args = ('--input', str(native))
            self.assertEqual(render(*args, '--view', 'query')['sql'], 'SELECT ID FROM T')
            sql.assert_called_once_with(native, 'Q')
            self.assertEqual(render(*args, '--view', 'designer')['fields'][0]['name'], 'ID')
            with self.assertRaises(ValueError):
                render(*args, '--node', 'MSysObjects')
            with self.assertRaises(ValueError):
                render('--catalog-file', str(native), '--text', '{"tables":[{"name":"X"}]}')
            export.assert_not_called()
            self.assertEqual(render(*args)['rows'], [['7']])
            export.assert_called_once_with(native, 'T')

    def test_optional_tools_and_input_protection(self):
        with patch('subprocess.Popen', side_effect=FileNotFoundError), self.assertRaisesRegex(ValueError, 'MDB Tools'):
            access_native.catalog(CATALOG)
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'db.accdb'
            source.write_bytes(b'explicit input')
            target = source.with_suffix('.png')
            target.hardlink_to(source)
            for option in ('--input', '--catalog-file'):
                req = request(option, str(source), output=str(target))
                output = Output()
                output.protect(req)
                with self.assertRaisesRegex(ValueError, 'overwrite an input'):
                    output.save(next(make_plans(req)), Page(None, lambda: None))

    def test_manifest_switch_drops_stale_object_and_record(self):
        defaults = dict(preset='access', catalog_file='school.json', view='form', node='学生档案', panel='view', record=5)
        changes = [{}, {'node': '课程信息'}, {'view': 'designer'}, {'catalog_file': 'other.json'}, {'preset': 'ssms'}]
        data = dict(version=2, defaults=defaults, items=[dict(row, output=f'{i}.png') for i, row in enumerate(changes)])
        rows = [v for _, v, _ in batch_items(Path('batch.json'), make_parser(), data=data)]
        self.assertEqual(rows[0]['record'], 5)
        for row in rows[1:]:
            self.assertNotIn('record', row)
        self.assertNotIn('panel', rows[2])
        self.assertNotIn('node', rows[3])
        self.assertNotIn('catalog_file', rows[4])
