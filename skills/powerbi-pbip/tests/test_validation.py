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

    def test_calendar_covers_all_orders_and_detects_original_defect(self):
        _, spec = _load_spec(EXAMPLES / 'multitable/spec.json')
        self.assertEqual(validate(spec), ([], []))
        calendar = spec['tables'][-1]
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
