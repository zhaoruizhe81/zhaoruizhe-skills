import json
import unittest
from pathlib import Path

from scripts.pbip.bindings import read_bindings
from scripts.pbip.model import build_index
from scripts.pbip.preflight import dax_issues, m_issues
from scripts.pbip.validation import validate
from scripts.pbip.visuals import visual_json


class Retail(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).resolve().parents[1]
        self.spec = json.loads((root / 'references/retail/repro.json').read_text())
        self.flow, self.pair, self.mixed, self.control = self.spec['pages'][0]['visuals']

    def visual(self, v):
        return visual_json(v, 0, build_index(self.spec))['visual']

    def test_funnel_roles(self):
        for kind in ('funnel', 'funnel_chart'):
            node = self.visual(dict(self.flow, type=kind, tooltips=['门店[销售额]']))
            self.assertEqual(node['visualType'], 'funnel')
            self.assertEqual(set(node['query']['queryState']), {'Category', 'Y', 'Tooltips'})
        self.flow.pop('y_field')
        self.assertRegex(validate(self.spec)[0][0], 'p1/flow.*角色 Y')
        self.flow['values'] = '阶段[人数]'
        self.assertRegex(validate(self.spec)[0][0], 'p1/flow.*Values')
        for kind in ('funnelChart', 'future'):
            self.assertIn(kind, read_bindings('p1', 'flow', {'visualType':kind})[1][0])

    def test_cross_role_alias(self):
        state = self.visual(self.pair)['query']['queryState']
        b = state['Columns']['projections'][0]
        self.assertEqual(b['nativeQueryRef'], '商品名称 (2)')
        self.assertEqual(b['queryRef'], '商品B.商品名称')
        for key in ('rows', 'columns'):
            self.pair[key] = {'field':self.pair[key][0], 'alias':'指定'}
        self.assertRegex(validate(self.spec)[0][0], 'p1/pair.*Rows.*Columns')
        self.pair['columns']['alias'] = '商品B'
        self.assertEqual(self.visual(self.pair)['query']['queryState']['Columns']['projections'][0]['field'], b['field'])

    def test_mixed_and_legacy(self):
        for v, last in [(self.mixed, 'Aggregation'), (self.control, 'Measure')]:
            p = self.visual(v)['query']['queryState']['Values']['projections']
            self.assertEqual([next(iter(x['field'])) for x in p], ['Column','Column',last])
            self.assertTrue(all(x['active'] for x in p))
        v = dict(self.mixed, agg='sum', values=[{'field':'门店[年]', 'agg':'none'}, '门店[年]'],
                 values_qrefs=['Sum(门店.年)', '年合计'])
        rows, issues = read_bindings('p1','mixed',self.visual(v))
        self.assertEqual(issues, [])
        self.assertEqual([r['function'] for r in rows], [None, 0])
        self.assertIn('Column', self.visual(dict(self.mixed, type='slicer', values='门店[金额]'))['query']['queryState']['Values']['projections'][0]['field'])

    def test_multiple_aggregates(self):
        v = dict(self.mixed, values=[{'field':'门店[金额]','agg':fn} for fn in ['sum','avg']])
        self.assertEqual([r['function'] for r in read_bindings('p1','mixed',self.visual(v))[0]], [0,1])
        with self.assertRaisesRegex(ValueError, 'queryRef 冲突'):
            self.visual(dict(v, values_qrefs=['X','x']))
        with self.assertRaisesRegex(ValueError, '不支持 sum'):
            self.visual(dict(v, values='商品A[商品名称]', agg='sum'))
        self.assertEqual(read_bindings('p1','v',self.visual(dict(v, values='商品A[商品名称]',agg='count')))[0][0]['function'], 5)

    def test_preflight_context(self):
        for var in ('PreviousYear','Prediction'):
            self.spec['tables'][2]['measures'][0]['dax'] = f'// 注释\nVAR /*注*/ {var} = 1 RETURN {var}'
            self.assertRegex(validate(self.spec)[0][0], f'门店.*销售额.*第 2 行.*__{var}')
        self.assertFalse(list(dax_issues('VAR __Prediction=1 RETURN PREVIOUSYEAR(\'日期表\'[日期]) /* VAR Prediction */ & "VAR PreviousYear"')))
        self.assertFalse(list(m_issues('Table.TransformColumnTypes(Source, {{"列", type text}}) // type table [a=type text]')))
        t = self.spec['tables'][0]
        del t['rows']
        t['m'] = '#table(type table [#"商品名称" = type text], {{"甲"}})'
        self.assertRegex(validate(self.spec)[0][0], '商品A 分区.*第 1 行.*列 = text')
        t['m'] = t['m'].replace('type text','text')
        self.assertFalse(list(m_issues(t['m'])))
