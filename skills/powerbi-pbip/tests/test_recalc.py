"""独立数据对照。仅写入临时副本，不需要 Power BI Desktop。"""

import io
import json
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts.pbip.cli import main
from scripts.pbip.fingerprints import fingerprint
from scripts.pbip.recalc import recalculate
from scripts.pbip.verify import _load_checks


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write(path, data):
    path.write_text(json.dumps(data), encoding='utf-8')
    return path


class RecalcTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.spec, self.plan = self.root / 'spec.json', self.root / 'recalc.json'

    def inline(self, rows, values, **query):
        cols = [{'name': k, 'type': t} for k, t in [('id', 'text'), ('year', 'int'), ('n', 'int'), ('p', 'decimal')]]
        write(self.spec, dict(table='T', columns=cols, rows=rows))
        write(self.plan, {'queries': {'q': dict(table='T', values=values, **query)}})
        return self.calc()['queries']['q']['groups']

    def calc(self, **options):
        return recalculate(self.spec, self.plan, **options)

    def copy(self, example='multitable'):
        shutil.copytree(EXAMPLES / example, self.root, dirs_exist_ok=True)

    def test_examples_reproduce_all_queries_without_desktop(self):
        for folder in ('sales', 'finance', 'multitable'):
            with self.subTest(folder=folder):
                base = EXAMPLES / folder
                with patch('scripts.pbip.verify.run_desktop', side_effect=AssertionError):
                    r = recalculate(base/'spec.json', base/'recalc.json', checks=base/'checks.json')
                self.assertTrue(r['passed'], r)
                self.assertEqual(r['desktop']['status'], '未提供')
                self.assertTrue(all(x['passed'] for x in r['expected'].values()))
        self.assertEqual(r['coverage']['rel_date']['unmatchedRows'], 0)
        self.assertEqual(r['coverage']['rel_date']['afterAmount'], 78460)
        group, = r['queries']['订单与日历']['groups']
        self.assertEqual(group['sources']['一月销售额']['lines'], ['CSV 第 30 行'])
        self.assertEqual(group['values']['一月销售额'], 5320)

    def test_month_starts_only_show_exact_lost_orders_then_restore(self):
        self.copy()
        path = self.root/'data/calendar.csv'
        original = path.read_bytes()
        lines = original.splitlines(keepends=True)
        path.write_bytes(lines[0] + b''.join(row for row in lines[1:] if b'-01,' in row))
        report = self.calc()
        self.assertFalse(report['passed'])
        rel = report['coverage']['rel_date']
        self.assertEqual((rel['beforeRows'], rel['afterRows'], rel['unmatchedRows']), (36, 1, 35))
        self.assertEqual((rel['beforeAmount'], rel['afterAmount'], rel['unmatchedAmount']), (78460, 2280, 76180))
        self.assertEqual(rel['unmatched'][0]['id'], 'O001')
        self.assertEqual(rel['unmatched'][0]['line'], 'CSV 第 2 行')
        self.assertNotIn('O035', [m['id'] for m in rel['unmatched']])
        path.write_bytes(original)
        self.assertTrue(self.calc()['passed'])

    def test_baseline_locates_one_order_across_reordering(self):
        self.copy()
        path = self.root/'data/orders.csv'
        lines = path.read_bytes().splitlines(keepends=True)
        lines[29] = lines[29].replace(b',14,380', b',15,380')
        lines[29], lines[1] = lines[1], lines[29]
        path.write_bytes(b''.join(lines))
        r = self.calc(baseline=EXAMPLES/'multitable/spec.json', checks=self.root/'checks.json')
        self.assertFalse(r['passed'])
        change, = r['baseline']['rows']
        self.assertEqual((change['key'], change['fields'], change['delta']), ('O029', {'数量': [14, 15]}, 380))
        self.assertEqual((change['beforeLine'], change['afterLine']), ('CSV 第 30 行', 'CSV 第 2 行'))
        self.assertEqual(r['baseline']['queries']['标准'][0]['delta'], {'数量': 1, '销售额': 380})
        self.assertNotIn('旗舰', r['baseline']['queries'])
        self.assertEqual(r['expected']['订单与日历']['differences'][0]['lines'], ['CSV 第 2 行'])

    def test_duplicate_and_missing_cannot_cancel(self):
        cols = [{'name': 'k'}, {'name': 'n', 'type': 'int'}]
        write(self.spec, {'tables': [dict(name='T', columns=cols, rows=[dict(k='X', n=7), dict(k='y', n=7)]),
                                     dict(name='D', columns=cols, rows=[dict(k='x'), dict(k='X ')])],
                          'relationships': [{'from': {'table': 'T', 'column': 'k'}, 'to': {'table': 'D', 'column': 'k'}}]})
        write(self.plan, {'tables': {'T': {'amount': 'n'}}, 'queries': {'q': {'table': 'T', 'values': {'n': 'count'}}}})
        r = self.calc()
        self.assertFalse(r['passed'])
        rel = r['coverage']['rel0']
        self.assertEqual((rel['beforeRows'], rel['afterRows'], rel['delta']), (2, 2, 0))
        self.assertEqual((rel['extraAmount'], rel['unmatchedAmount']), (7, 7))
        self.assertEqual(rel['duplicateKeys'][0]['lines'], ['rows[0]', 'rows[1]'])
        self.assertEqual(rel['repeated'][0]['line'], 'rows[0]')

    def test_latest_is_per_group_and_includes_all_ties(self):
        rows = [['id', 'year', 'n', 'p'], ['X', 2023, 2, '0.1'], ['x ', 2023, 3, '0.2'],
                ['X', 2024, 9, '0.4'], ['y', 2020, 1, '0.3'], ['X', None, 5, 7]]
        x, y = self.inline(rows, {'total': {'product': ['n', 'p']}, 'count': 'count'},
                           latest='year', asOf=2023, groupBy={'product': 'id'})
        self.assertEqual(x['lines'], ['rows[1]', 'rows[2]'])
        self.assertEqual(x['values'], {'total': '0.8', 'count': 2})
        self.assertEqual(y['lines'], ['rows[4]'])

    def test_zero_denominator_blanks_and_empty_sets(self):
        values = {'n': 'count', 'k': {'distinct': 'id'}, 'ratio': {'ratio': ['p', 'n']},
                  'sum': {'sum': 'p'}, 'prod': {'product': ['n', 'p']}}
        result, = self.inline([{'n': 0, 'p': 0.1}, {'p': 0.2, 'id': '  '}, {}], values)
        self.assertEqual(result['values'], dict(n=3, k=0, ratio=None, sum='0.3', prod=0))
        result, = self.inline([], values)
        self.assertEqual(result['values'], dict(n=0, k=0, ratio=None, sum=None, prod=None))

    def test_unsupported_m_filters_and_ambiguous_paths_are_pending(self):
        self.copy()
        spec = read(self.spec)
        spec['relationships'].append(dict(spec['relationships'][1], name='alternate'))
        spec['tables'].append(dict(name='外部', m='let Source = 0 in Source'))
        write(self.spec, spec)
        plan = read(self.plan)
        plan['queries']['复杂'] = dict(table='销售订单表', where={'or': []}, values={'n': 'count'})
        write(self.plan, plan)
        r = self.calc()
        self.assertFalse(r['passed'])
        for text in ('自定义 M', '复杂筛选', '第二条筛选路径'):
            self.assertIn(text, str(r['pending']))
        self.assertNotIn('groups', r['queries']['旗舰'])

    def test_invalid_numeric_has_physical_csv_line(self):
        self.copy('sales')
        path = self.root/'data/sales.csv'
        path.write_text('区域,产品,月份,销售额,数量\n\n"跨\n行",A,1,2,3\n华东,B,2,1x,4\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '销售额.*CSV 第 5 行'):
            self.calc()

    def test_large_integer_sum_is_exact_even_if_relative_tolerance_is_large(self):
        self.inline([{'n': 2**53 + 1}], {'value': {'sum': 'n'}})
        cfg = write(self.root/'checks.json', {'checks': [dict(name='q', dax='...', relTol=0.1, expected=[{'value': 2**53}])]})
        r = self.calc(checks=cfg)
        self.assertFalse(r['passed'])
        self.assertEqual(r['expected']['q']['differences'][0]['delta'], 1)

    def test_exact_fixed_decimal_expectation_does_not_round_to_integer(self):
        self.inline([{'p': 900000000000000}], {'amount': {'sum': 'p'}})
        cfg = self.root/'checks.json'
        cfg.write_text('{"checks":[{"name":"q","dax":"...","expected":[{"amount":900000000000000.0001}]}]}')
        r = self.calc(checks=cfg)
        self.assertFalse(r['passed'])
        difference, = r['expected']['q']['differences']
        self.assertEqual(difference['delta'], '-0.0001')
        self.assertEqual(difference['reference'], '900000000000000.0001')
        self.spec.write_text(self.spec.read_text().replace('900000000000000', '900000000000000.0001'))
        self.assertTrue(self.calc(checks=cfg)['passed'])

    def test_integer_ratio_and_cancellation_have_separate_precision(self):
        group, = self.inline([dict(n=1, year=3)], {'value': {'ratio': ['n', 'year']}})
        self.assertEqual(group['values']['value'], '0.' + '3' * 50)
        spec = read(self.spec)
        spec['columns'][2]['type'] = 'double'
        spec['rows'] = [dict(n=x) for x in (1e60, 1, -1e60)]
        write(self.spec, spec)
        write(self.plan, {'queries': {'q': dict(table='T', values={'s': {'sum': 'n'}})}})
        self.assertEqual(self.calc()['queries']['q']['groups'][0]['values']['s'], 1)

    def test_blank_is_distinct_from_zero_in_filter_and_baseline(self):
        group, = self.inline([{}, {'p': 0}], {'rows': 'count'}, where={'field': 'p', 'equals': None})
        self.assertEqual(group['lines'], ['rows[0]'])
        base = write(self.root/'base.json', read(self.spec))
        write(self.plan, {**read(self.plan), 'tables': {'T': {'amount': 'p'}}})
        write(self.spec, {**read(self.spec), 'rows': [{'p': 3}, {'p': 0}]})
        change, = self.calc(baseline=base)['baseline']['rows']
        self.assertIsNone(change['beforeAmount'])
        self.assertIsNone(change['delta'])
        with self.assertRaisesRegex(ValueError, '已存在'):
            self.calc(baseline=base, report=base)
        self.assertEqual(read(base)['rows'][0], {})

    def test_filter_mistakes_never_select_all_rows(self):
        self.inline([{'n': 3}], {'n': 'count'})
        data = read(self.plan)
        query = data['queries']['q']
        for condition in ({'field': 'n', 'equal': 3}, {'field': 'missing', 'equals': 3}):
            query['where'] = condition
            write(self.plan, data)
            r = self.calc()
            self.assertFalse(r['passed'])
            self.assertIn('pending', r['queries']['q'])
        for bad in ('NaN', 'Infinity', '1e999999999999999999999999999'):
            self.plan.write_text('{"queries":{"q":' + bad + '}}')
            with self.assertRaisesRegex(ValueError, '数值'):
                self.calc()

    def test_missing_reordered_and_duplicate_products_do_not_shift_amounts(self):
        self.copy('sales')
        checks = self.root/'checks.json'
        data = read(checks)
        first, second, third = data['checks'][1]['expected']
        for rows, message in (([second, third], '对照缺行'), ([second, first, third], '分组顺序不符'),
                              ([first, second, third, first], '对照分组重复')):
            data['checks'][1]['expected'] = rows
            r = self.calc(checks=write(checks, data))
            self.assertFalse(r['passed'])
            diff, = r['expected']['产品销量']['differences']
            self.assertEqual(diff['error'], message)
            if message == '对照缺行':
                self.assertEqual(diff['group'], {'Sales[产品]': '旗舰A'})
                self.assertEqual(diff['computed']['销量'], 849)
                self.assertEqual(len(diff['lines']), 24)

    def test_wrong_model_and_expected_do_not_backfeed_source_or_trust_flags(self):
        self.inline([{'n': 3}], {'n': 'count'})
        cfg = write(self.root/'checks.json', {'spec': self.spec.name, 'checks': [dict(name='q', dax='...', expected=[{'n': 2}])]})
        pbix = self.root/'mock.pbix'
        pbix.write_bytes(b'sample')
        check, = _load_checks(cfg)['checks']
        payload = dict(mode='verify', reportVersion=1, passed=True,
                       capture=dict(desktopVersion='test', refreshed=False, capturedAt='2026-01-02T03:00:00+00:00'),
                       files=dict(checks=fingerprint(cfg), spec=fingerprint(self.spec), pbix=fingerprint(pbix)),
                       checks=[dict(check, absTol=1e-9, relTol=1e-9, columns=['n'], rows=[{'n': 2}], passed=True)])
        capture = write(self.root/'capture.json', payload)
        r = self.calc(checks=cfg, pbix=pbix, capture=capture)
        self.assertFalse(r['passed'])
        self.assertEqual(r['queries']['q']['groups'][0]['values']['n'], 1)
        self.assertFalse(r['expected']['q']['passed'])
        self.assertFalse(r['desktop']['queries']['q']['passed'])
        pbix.write_bytes(b'changed')
        stale = self.calc(checks=cfg, pbix=pbix, capture=capture)
        self.assertIn('指纹', stale['desktop']['error'])
        self.assertNotIn('queries', stale['desktop'])

    def test_cli_new_report_only_and_mismatch_exits_one(self):
        self.copy('sales')
        output = self.root/'out.json'
        checks = self.root/'checks.json'
        data = read(checks)
        data['checks'][1]['expected'][0]['销量'] = 100
        write(checks, data)
        args = ['pbipgen.py', 'recalc', str(self.spec), str(self.plan), '--checks', str(checks), '--report', str(output)]
        stream = io.StringIO()
        with patch.object(sys, 'argv', args), redirect_stdout(stream), self.assertRaises(SystemExit) as end:
            main()
        self.assertEqual(end.exception.code, 1)
        self.assertEqual(json.loads(stream.getvalue()), read(output))
        diff, = read(output)['expected']['产品销量']['differences']
        self.assertEqual((diff['group']['Sales[产品]'], diff['delta']), ('旗舰A', 749))
        before = self.spec.read_bytes()
        with self.assertRaisesRegex(ValueError, '已存在'):
            self.calc(report=self.spec)
        self.assertEqual(self.spec.read_bytes(), before)
