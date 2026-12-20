import csv
import tempfile
import unittest
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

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
