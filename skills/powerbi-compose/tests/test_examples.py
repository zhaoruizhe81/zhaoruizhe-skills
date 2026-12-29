"""用原始 CSV 和故意改错的独立工程约束验收样例，不执行 Desktop。"""

import csv
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from scripts.check import check
from scripts.pbip.verify import _differences, _load_checks

if __package__:
    from .example_controls import generate_controls
else:
    from example_controls import generate_controls


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


def source(example, name):
    with (EXAMPLES / example / 'data' / name).open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


class ExampleTests(unittest.TestCase):
    def compare(self, example, results, observations):
        config = _load_checks(EXAMPLES / example / 'checks.json')
        queries = {c['name']: c for c in config['checks']}
        self.assertEqual(queries.keys(), results.keys())
        for name, rows in results.items():
            self.assertEqual(list(_differences(queries[name], rows)), [], name)
        reqs = config['requirements']
        self.assertTrue(all(r['required'] for r in reqs))
        self.assertEqual([r['target'] for r in reqs if r['type'] == 'dax'], list(results))
        self.assertEqual([(r['step'], r['target'], r['expected']) for r in reqs if r['type'] == 'interaction'],
                         observations)
        return queries

    def test_finance_flows_and_point_in_time_balances(self):
        rows = source('finance', 'fin.csv')
        years = {int(r['年份']): r for r in rows}
        self.assertEqual(sorted(years), list(range(2020, 2025)))
        revenue = sum(Decimal(r['营业收入']) for r in rows)
        profit = sum(Decimal(r['净利润']) for r in rows)

        def ratio(row):
            return 1 - Decimal(row['净资产']) / Decimal(row['总资产'])

        current, previous = ratio(years[2024]), ratio(years[2023])
        queries = self.compare('finance', {
            '年度范围与整体净利率': [{'行数': len(rows), '年份数': len(years), '首年': min(years), '末年': max(years),
                            '营收': float(revenue), '净利': float(profit), '净利率': float(profit / revenue)}],
            '所选最新期': [{'最新年': 2024, '负债率': float(current)}],
            '截至2023年': [{'最新年': 2023, '负债率': float(previous)}],
        }, [('初始', 'p1/c3', f'{current:.2%}'), ('2023', 'p1/c3', f'{previous:.2%}'),
            ('清除', 'p1/c3', f'{current:.2%}')])
        for name, year in [('所选最新期', 2024), ('截至2023年', 2023)]:
            balances = {key: sum(Decimal(r[key]) for y, r in years.items() if y <= year)
                        for key in ('净资产', '总资产')}
            wrong = [{'最新年': year, '负债率': float(ratio(balances))}]
            self.assertTrue(list(_differences(queries[name], wrong)))

    def test_sales_products_detail_and_total(self):
        rows = source('sales', 'sales.csv')
        amount = sum(Decimal(r['销售额']) for r in rows)
        qty = {}
        for r in rows:
            qty[r['产品']] = qty.get(r['产品'], 0) + int(r['数量'])
        products = sorted(qty, key=qty.get, reverse=True)
        self.assertEqual(len(products), 3)
        self.compare('sales', {
            '销售汇总': [{'行数': len(rows), '销售额': float(amount), '销量': sum(qty.values())}],
            '产品销量': [{'Sales[产品]': p, '销量': qty[p]} for p in products],
        }, [(p, 'p1/v5', qty[p]) for p in products] + [('合计', 'p1/v5', sum(qty.values()))])

    def test_calendar_coverage_does_not_establish_filter_propagation(self):
        orders = source('multitable', 'orders.csv')
        categories = {r['产品ID']: r['类别'] for r in source('multitable', 'products.csv')}
        days = {r['日期']: int(r['月份']) for r in source('multitable', 'calendar.csv')}

        def totals(rows):
            return {'销售额': sum(int(r['数量']) * int(r['单价']) for r in rows),
                    '数量': sum(int(r['数量']) for r in rows)}

        full = totals(orders)
        january = totals([r for r in orders if days.get(r['订单日期']) == 1])
        overview = {'订单数': len(orders), '天数': len(days), '日期漏配': sum(r['订单日期'] not in days for r in orders),
                    **full, '一月销售额': january['销售额']}
        filtered = {k: totals([r for r in orders if categories[r['产品ID']] == k]) for k in ('旗舰', '标准')}
        steps = {'初始': full, **filtered, '清除': full}
        queries = self.compare('multitable', {'订单与日历': [overview], **{k: [v] for k, v in filtered.items()}},
                               [(step, target, values[key]) for step, values in steps.items()
                                for target, key in [('p1/c_total', '销售额'), ('p1/c_qty', '数量')]])
        disconnected = {**overview, '一月销售额': full['销售额']}
        self.assertTrue(list(_differences(queries['订单与日历'], [disconnected])))

    def test_each_control_has_one_locatable_difference_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'negative'
            generate_controls(out)
            for example, symptom in [('finance', 'Fin[资产负债率].dax'), ('sales', 'Values.projections[2].active'),
                                     ('multitable', '缺失 rel_date')]:
                entry, = (out / example).glob('*.pbip')
                errors, _ = check(entry, EXAMPLES / example / 'spec.json')
                self.assertEqual(len(errors), 1, errors)
                self.assertIn(symptom, errors[0])
            with self.assertRaises(FileExistsError):
                generate_controls(out)
