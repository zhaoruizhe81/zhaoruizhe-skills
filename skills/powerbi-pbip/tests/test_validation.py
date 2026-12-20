import csv
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

from scripts.pbip.fields import unknown_fields
from scripts.pbipgen import _load_spec, validate

EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def table(name, values):
    return {'name': name, 'columns': [{'name': 'id', 'type': 'int64'}],
            'rows': [['id']] + [[n] for n in values]}


def rel(many, one):
    return {'from': {'table': many, 'column': 'id'}, 'to': {'table': one, 'column': 'id'}}


class ValidationTest(unittest.TestCase):
    def setUp(self):
        self.spec = {'name': 'Demo', 'tables': [table('T', [1, 2]), table('U', [1, 2])],
                     'relationships': [rel('T', 'U')], 'pages': [{'name': 'p', 'visuals': [
                         {'name': 'v', 'type': 'card', 'values': 'T[id]'}]}]}

    def test_unknown_fields_suggest_local_names(self):
        self.spec.update(cultrue='zh-CN', expressions=[{'name': 'e', 'value': '1', 'isParamter': True}])
        t = self.spec['tables'][0]
        t.update(dataCatgory='Time', calc=[{'name': 'n', 'type': 'int', 'dax': '1', 'isKey': True}],
                 hierarchies=[{'name': 'h', 'levels': ['id'], 'level': []}],
                 measures=[{'name': 'm', 'dax': '1', 'displayFoler': '指标'}])
        t['columns'][0]['summarise'] = 'none'
        r = self.spec['relationships'][0]
        r.update(inactiv=True)
        r['from']['colum'] = 'id'
        r['to']['tabl'] = 'U'
        p = self.spec['pages'][0]
        p.update(widht=500, filters=[{'field': 'U[id]', 'values': [1], 'value': 1}])
        p['visuals'][0].update(titleSzie=18, filters=[{'field': 'T[id]', 'values': [2], 'fild': 'T[id]'}])
        errors, warnings = validate(self.spec)
        self.assertEqual(errors, [])
        expected = [('spec', 'cultrue', 'culture'), ('expressions[0]', 'isParamter', 'isParameter'),
                    ('tables[0]', 'dataCatgory', 'dataCategory'), ('tables[0].calc[0]', 'isKey', ''),
                    ('tables[0].hierarchies[0]', 'level', 'levels'),
                    ('tables[0].measures[0]', 'displayFoler', 'displayFolder'),
                    ('tables[0].columns[0]', 'summarise', 'summarize'),
                    ('relationships[0]', 'inactiv', 'inactive'), ('relationships[0].from', 'colum', 'column'),
                    ('relationships[0].to', 'tabl', 'table'), ('pages[0]', 'widht', 'width'),
                    ('pages[0].filters[0]', 'value', 'values'), ('visuals[0]', 'titleSzie', 'titleSize'),
                    ('visuals[0].filters[0]', 'fild', 'field')]
        self.assertEqual(len(warnings), len(expected), warnings)
        for path, typo, suggestion in expected:
            with self.subTest(path=path, typo=typo):
                self.assertTrue(any(path in w and f'未知字段 {typo!r}' in w and suggestion in w
                                    for w in warnings), warnings)

    def test_unknown_fields_skip_data_and_custom_contents(self):
        t = self.spec['tables'][0]
        t['columns'].append({'name': 'titlle', 'type': 'text'})
        t['rows'] = [{'id': 1, 'titlle': 'A'}, {'id': 2, 'titlle': 'B'}]
        visual = self.spec['pages'][0]['visuals'][0]
        visual.update(values_qrefs=['custom.ref'], extension={'pages': [{'widht': 123}]})
        errors, warnings = validate(self.spec)
        self.assertEqual(errors, [])
        self.assertEqual(len(warnings), 1, warnings)
        self.assertIn('extension', warnings[0])

    def test_axis_options_are_checked_by_visuals_only(self):
        visual = self.spec['pages'][0]['visuals'][0]
        visual.update(xAxis={'custom': 1}, yAxis={'titleSzie': 2})
        self.assertEqual(list(unknown_fields(self.spec)), [])

    def test_flat_spec_warns_once_and_only_strict_fails(self):
        spec = dict(name='Demo', table='T', columns=[{'name': 'id', 'type': 'int', 'formt': '0'}],
                    rows=[{'id': 1}], page={'display': '首页', 'heigth': 720},
                    visuals=[{'name': 'c', 'type': 'card', 'field': 'T[id]', 'field_qref': ['T.id']}])
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'spec.json'
            path.write_text(json.dumps(spec), encoding='utf-8')
            cli = EXAMPLES.parent / 'scripts' / 'pbipgen.py'
            for flags, code in (([], 0), (['--strict'], 1)):
                result = subprocess.run([sys.executable, '-B', '-X', 'utf8', cli, 'gen', path,
                                         '--validate-only', *flags], cwd=tmp, capture_output=True, encoding='utf-8')
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertEqual(result.stdout.count('未知字段'), 3, result.stdout)
                for suggestion in ('format', 'height', 'field_qrefs'):
                    self.assertIn(suggestion, result.stdout)

    def test_invalid_input(self):
        cases = [('', {'name': '../escape'}, '路径'), ('', {'name': None}, 'name'),
                 ('table', {'columns': [{'name': 'id', 'type': 'bad'}]}, '列类型'),
                 ('table', {'columns': [{'name': 'id', 'summarize': 'unknown'}]}, 'summarize'),
                 ('table', {'hierarchies': [{'name': 'h', 'levels': ['bad']}]}, '层次'),
                 ('table', {'m': 'x'}, '数据源'), ('table', {'rows': [['id'], []]}, 'rows'),
                 ('', {'expressions': [{'name': 't', 'value': 'abc'}]}, '表名重复'),
                 ('page', {'name': 'x' * 51}, '50'), ('visual', {'name': 'x' * 51}, '50'),
                 ('page', {'filters': [{'field': 'T[bad]', 'values': [1]}]}, '筛选字段'),
                 ('visual', {'agg': 'bad'}, '聚合'), ('visual', {'values': 'missing'}, '字段引用'),
                 ('visual', {'category': 'U[id]'}, '无角色'), ('visual', {'name': 'a/b'}, '路径'),
                 ('visual', {'values_qrefs': []}, 'qrefs'), ('visual', {'w': 0}, '尺寸')]
        for where, change, message in cases:
            spec = deepcopy(self.spec)
            page = spec['pages'][0]
            target = {'': spec, 'table': spec['tables'][0], 'page': page, 'visual': page['visuals'][0]}
            target[where].update(change)
            with self.subTest(change=change):
                self.assertIn(message, str(validate(spec)[0]))

    def test_csv_missing_header_and_short_record(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'demo.csv'
            t = self.spec['tables'][0]
            del t['rows']
            t['csv'] = str(path)
            self.assertIn('demo.csv', str(validate(self.spec)[0]))
            for text, msg in [('other\n1', '表头'), ('id\n1,2', '列数')]:
                path.write_text(text, encoding='utf-8')
                self.assertIn(msg, str(validate(self.spec)[0]))

    def test_duplicate_unmatched_incompatible_and_missing_keys(self):
        dim = self.spec['tables'][1]
        dim['rows'] = [{'id': 1}, {'id': '01'}]
        self.assertIn('重复键', str(validate(self.spec)[0]))
        dim['rows'].pop()
        self.assertIn('1 行未匹配', str(validate(self.spec)[1]))
        dim['columns'][0]['type'] = 'text'
        self.assertIn('类型不一致', str(validate(self.spec)[0]))
        del self.spec['relationships'][0]['to']
        self.assertIn('缺少 to', str(validate(self.spec)[0]))

    def test_directed_paths(self):
        self.spec['tables'] += [table('V', [1, 2]), table('W', [1, 2])]
        rels = self.spec['relationships'] = [rel('T', 'U'), rel('T', 'V'), rel('W', 'U'), rel('W', 'V')]
        self.assertEqual(validate(self.spec), ([], []))
        rels[2:] = [rel('U', 'W'), rel('V', 'W')]
        self.assertIn('第二条筛选路径', str(validate(self.spec)[1]))
        rels[-1]['inactive'] = True
        self.assertEqual(validate(self.spec), ([], []))

    def test_is_key_boolean_single_and_time_type(self):
        spec = deepcopy(self.spec)
        spec['tables'][0]['columns'][0]['isKey'] = 'yes'
        self.assertIn('isKey', str(validate(spec)[0]))

        spec = deepcopy(self.spec)
        spec['tables'][0]['columns'] = [
            {'name': 'id', 'type': 'int64', 'isKey': True},
            {'name': 'other', 'type': 'int64', 'isKey': True}]
        self.assertIn('至多一个', str(validate(spec)[0]))

        spec = deepcopy(self.spec)
        table = spec['tables'][0]
        table['dataCategory'] = 'Time'
        table['columns'][0]['isKey'] = True
        self.assertIn('date/datetime', str(validate(spec)[0]))

        table['columns'][0]['type'] = 'datetime'
        candidate = spec['tables'][1]['columns'][0]
        candidate['type'] = 'datetime'
        table['rows'] = [['id'], ['2021-01-01'], ['2021-01-02']]
        spec['tables'][1]['rows'] = [['id'], ['2021-01-01'], ['2021-01-02']]
        self.assertEqual(validate(spec), ([], []))

    def test_is_key_checks_rows_and_csv_values(self):
        for kind, rows, message in (
                ('int64', [['id'], [None]], '空值'),
                ('int64', [['id'], [1], [1]], '重复键'),
                ('text', [['id'], [''], ['a']], '空值'),
                ('text', [['id'], [' '], ['a']], '空值'),
                ('text', [['id'], ['A'], ['a ']], '重复键')):
            spec = deepcopy(self.spec)
            spec.pop('relationships')
            table = spec['tables'][0]
            table['columns'][0].update(type=kind, isKey=True)
            table['rows'] = rows
            with self.subTest(kind=kind, rows=rows):
                self.assertIn(message, str(validate(spec)[0]))

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'keys.csv'
            for text, message in (('id\n1\n1\n', '重复键'), ('id\n1\n""\n', '空值')):
                path.write_text(text, encoding='utf-8')
                spec = deepcopy(self.spec)
                spec.pop('relationships')
                table = spec['tables'][0]
                table.pop('rows')
                table['csv'] = str(path)
                table['columns'][0]['isKey'] = True
                with self.subTest(csv=text):
                    self.assertIn(message, str(validate(spec)[0]))

    def test_is_key_skips_data_inference_for_custom_m(self):
        spec = deepcopy(self.spec)
        spec.pop('relationships')
        table = spec['tables'][0]
        table.pop('rows')
        table['m'] = '#table({"id"}, {{"dup"}, {"dup"}})'
        table['columns'][0].update(type='text', isKey=True)
        self.assertEqual(validate(spec), ([], []))

    def test_calendar_covers_all_orders_and_detects_original_defect(self):
        _, spec = _load_spec(EXAMPLES / 'multitable/spec.json')
        self.assertEqual(validate(spec), ([], []))
        calendar = spec['tables'][-1]
        self.assertIs(calendar['columns'][0]['isKey'], True)
        with open(calendar['csv'], encoding='utf-8-sig') as f:
            days = list(csv.DictReader(f))
        dates = [date(2021, 1, 1) + timedelta(days=i) for i in range(365)]
        self.assertEqual([(d.isoformat(), d.year, d.month) for d in dates],
                         [(r['日期'], int(r['年份']), int(r['月份'])) for r in days])
        with open(spec['tables'][0]['csv'], encoding='utf-8-sig') as f:
            orders = list(csv.DictReader(f))
        self.assertEqual(len(orders), 36)
        self.assertEqual(sum(int(r['数量']) * int(r['单价']) for r in orders), 78460)
        del calendar['csv']
        calendar['rows'] = [r for r in days if r['日期'].endswith('-01')]
        self.assertIn('35 行未匹配', str(validate(spec)[1]))
