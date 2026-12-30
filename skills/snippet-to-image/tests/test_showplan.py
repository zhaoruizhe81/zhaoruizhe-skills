import json
import unittest

from scripts.content.showplan import parse_showplan, validate_plan


NS = 'http://schemas.microsoft.com/sqlserver/2004/07/showplan'


def document(*batches):
    blocks = ''.join(f'<Batch><Statements>{batch}</Statements></Batch>' for batch in batches)
    return f'<ShowPlanXML><BatchSequence>{blocks}</BatchSequence></ShowPlanXML>'


def statement(rel, attributes='StatementType="SELECT"'):
    return f'<StmtSimple {attributes}><QueryPlan>{rel}</QueryPlan></StmtSimple>'


SCAN = '<RelOp PhysicalOp="Table Scan" NodeId="0" EstimatedTotalSubtreeCost="2"/>'
JOIN = '''<RelOp NodeId="0" PhysicalOp="Hash Match" LogicalOp="Inner Join"
           EstimateRows="2.5E+1" EstimatedTotalSubtreeCost="8">
  <RunTimeInformation><RunTimeCountersPerThread ActualRows="900"/></RunTimeInformation>
  <Hash>
    <RelOp NodeId="1" PhysicalOp="Table Scan" EstimateRows="0" EstimatedTotalSubtreeCost="2">
      <TableScan><Object Schema="[dbo]" Table="[Sales]"/></TableScan>
    </RelOp>
    <RelOp NodeId="2" PhysicalOp="Filter" EstimatedTotalSubtreeCost="5">
      <Filter>
        <RelOp NodeId="3" PhysicalOp="Index Seek" EstimatedTotalSubtreeCost="4">
          <IndexScan><Object Database="[Demo]" Schema="[dbo]" Table="[Items]" Index="[IX_Code]"/></IndexScan>
        </RelOp>
        <Predicate><ScalarOperator ScalarString="[Code] &gt; 0"/></Predicate>
      </Filter>
    </RelOp>
  </Hash>
</RelOp>'''


class ShowPlanXMLTest(unittest.TestCase):
    def test_decoded_namespaced_plan_costs_estimates_and_ownership(self):
        attrs = ('StatementType="SELECT" StatementText="SELECT N\'茶 &amp; 水\'" '
                 'StatementSubTreeCost="8" StatementEstRows="17"')
        xml = document(statement(JOIN, attrs) + statement(SCAN))
        raw = '\ufeff<?xml version="1.0" encoding="utf-16"?>\n' + xml.replace(
            '<ShowPlanXML>', f'<ShowPlanXML xmlns="{NS}">')
        plan = parse_showplan(raw)
        self.assertEqual((plan['sql'], plan['cost']), ("SELECT N'茶 & 水'", 80))
        root = plan['root']
        self.assertEqual((root['id'], root['operator'], root['rows']), ('statement', 'SELECT', 17))
        self.assertIsNone(root['cost'])
        join, = root['children']
        scan, where = join['children']
        seek, = where['children']
        self.assertEqual((join['id'], join['operator'], join['logical'], join['rows']),
                         ('0', 'Hash Match', 'Inner Join', 25))
        self.assertEqual([n['cost'] for n in (join, scan, where, seek)], [12.5, 25, 12.5, 50])
        self.assertEqual((scan['rows'], scan['object']), (0, '[dbo].[Sales]'))
        self.assertEqual((where['object'], where['details']), ('', '[Code] > 0'))
        self.assertEqual((join['object'], join['details']), ('', ''))
        self.assertEqual(seek['object'], '[Demo].[dbo].[Items].[IX_Code]')
        self.assertIsNone(seek['rows'])
        self.assertEqual(validate_plan(plan), plan)

    def test_statement_index_and_batch_scoped_denominator(self):
        first = statement(SCAN, 'StatementId="9" StatementType="DELETE" StatementSubTreeCost="2"')
        second = statement(JOIN, 'StatementId="10" StatementText="update t set x=1"')
        xml = document('<StmtUseDb Database="demo"/>' + first + second, first)
        for index, name, cost in [(1, 'DELETE', 20), (2, 'UPDATE', 80), (3, 'DELETE', 100)]:
            plan = parse_showplan(xml, index)
            self.assertEqual((plan['root']['operator'], plan['cost']), (name, cost))
        for index in (0, -1, 4, 1.0, True, '2', None):
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, 'statement'):
                parse_showplan(xml, index)

    def test_prefixed_namespace_and_zero_costs(self):
        xml = f'''<s:ShowPlanXML xmlns:s="{NS}"><s:StmtSimple StatementType="SELECT" StatementSubTreeCost="0">
          <s:QueryPlan><s:RelOp PhysicalOp="Constant Scan" EstimatedTotalSubtreeCost="0"/></s:QueryPlan>
        </s:StmtSimple></s:ShowPlanXML>'''
        plan = parse_showplan(xml)
        self.assertIsNone(plan['cost'])
        self.assertIsNone(plan['root']['children'][0]['cost'])
        zero = statement('<RelOp PhysicalOp="Constant Scan" EstimatedTotalSubtreeCost="0"/>')
        self.assertEqual(parse_showplan(document(zero + statement(SCAN)))['cost'], 0)

    def test_incomplete_estimates_and_cpu_io_fallback(self):
        leaf = '<RelOp PhysicalOp="Index Seek" EstimateCPU="0.3" EstimateIO="0.7"/>'
        parent = f'<RelOp PhysicalOp="Sort" EstimatedTotalSubtreeCost="4"><Sort>{leaf}</Sort></RelOp>'
        xml = document(statement(parent) + statement('<RelOp PhysicalOp="Top"/>'))
        plan = parse_showplan(xml)
        self.assertIsNone(plan['cost'])
        sort, = plan['root']['children']
        self.assertIsNone(sort['cost'])
        self.assertEqual(sort['children'][0]['cost'], 25)
        self.assertIsNone(parse_showplan(xml, 2)['root']['children'][0]['cost'])

    def test_dtd_entities_invalid_xml_and_no_plan(self):
        xml = document(statement(SCAN))
        for bad in ('<!DOCTYPE ShowPlanXML>' + xml,
                    '<!DOCTYPE ShowPlanXML SYSTEM "https://example.invalid/plan.dtd">' + xml,
                    '<!DOCTYPE ShowPlanXML [<!ENTITY x "plan">]>' + xml,
                    '<!ENTITY x "plan">' + xml, xml.replace('Table Scan', '&unknown;'),
                    xml.replace('Table Scan', '\x00'), '<ShowPlanXML>', '<unrelated/>',
                    document('<StmtSimple/>'), document(statement('')), document(statement(SCAN + SCAN))):
            with self.subTest(bad=bad[:80]), self.assertRaises(ValueError):
                parse_showplan(bad)

    def test_bad_relops_and_numbers(self):
        for rel in (JOIN.replace('NodeId="3"', 'NodeId="0"'), '<RelOp/>', '<RelOp PhysicalOp=" "/>',
                    JOIN.replace('EstimateRows="0"', 'EstimateRows="-1"'),
                    JOIN.replace('EstimateRows="0"', 'EstimateRows="NaN"'),
                    SCAN.replace('Cost="2"', 'Cost="inf"'), SCAN.replace('Cost="2"', 'Cost="two"'),
                    SCAN.replace('Cost="2"', 'Cost="1_0"'), SCAN.replace('Cost="2"', 'Cost="1e400"')):
            with self.subTest(rel=rel[:80]), self.assertRaises(ValueError):
                parse_showplan(document(statement(rel)))
        with self.assertRaisesRegex(ValueError, 'StatementSubTreeCost'):
            parse_showplan(document(statement(SCAN, 'StatementSubTreeCost="-0.1"')))

    def test_document_and_operator_budgets(self):
        for body in ('<x>' * 130 + '</x>' * 130, '<x/>' * 50001,
                     '<RelOp PhysicalOp="Top">' * 33 + SCAN + '</RelOp>' * 33,
                     '<RelOp PhysicalOp="Concatenation">' + '<RelOp PhysicalOp="Top"/>' * 256 + '</RelOp>'):
            with self.subTest(prefix=body[:45]), self.assertRaisesRegex(ValueError, 'levels|nodes|elements'):
                parse_showplan(document(statement(body)))


class ShowPlanJSONTest(unittest.TestCase):
    def test_defaults_and_generated_ids_do_not_replace_explicit_ids(self):
        tree = dict(operator='SELECT', children=[dict(operator='Sort'), dict(operator='Index Seek', id=0),
                                                dict(operator='Table Scan', id='1', rows=0, cost=0)])
        raw = json.dumps(tree)
        plan = parse_showplan('\ufeff' + raw)
        self.assertEqual(plan, validate_plan({'root': tree}))
        self.assertEqual(json.dumps(tree), raw)
        self.assertEqual((plan['sql'], plan['cost']), ('', None))
        root = plan['root']
        sort, seek, scan = root['children']
        self.assertEqual(len({item['id'] for item in (root, sort, seek, scan)}), 4)
        self.assertEqual((seek['id'], scan['id'], scan['rows'], scan['cost']), ('0', '1', 0, 0))
        self.assertEqual(sort, dict(operator='Sort', id=sort['id'], rows=None, cost=None, object='',
                                    logical='', details='', children=[]))
        self.assertEqual(parse_showplan(json.dumps(plan)), plan)

    def test_json_roundtrip_and_single_statement(self):
        plan = dict(sql='SELECT 1', cost=100, root=dict(operator='SELECT', id='r', logical='Output',
                    object='[demo]', cost=0.75, rows=0.25, details='a\nb', children=[]))
        self.assertEqual(parse_showplan(json.dumps(plan)), plan)
        with self.assertRaisesRegex(ValueError, 'statement'):
            parse_showplan(json.dumps(plan), 2)

    def test_ambiguous_json_and_invalid_unicode(self):
        for raw in ('{"operator":"Sort", "operator":"Top"}', '{"root":{"id":1,"id":2,"operator":"Scan"}}',
                    r'{"sql":"\ud800","root":{"operator":"Scan"}}', '{"operator":"Scan","rows":1e400}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_showplan(raw)

    def test_bad_shapes_types_and_ranges(self):
        root = {'operator': 'SELECT'}
        for bad in (None, [], {}, {'root': []}, {'root': root, 'sql': True}, {'root': root, 'file': 'x'},
                    {'root': {}}, {'root': root, 'cost': False}, {'root': root, 'cost': 101}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate_plan(bad)
        for key, values in dict(id=['', False, -1, 1.0, None, 'x' * 129], operator=[False, ' ', None, 'x' * 257],
                                object=[1], logical=[{}], details=[None, 'x' * 16385], extra=[True],
                                children=[{}, None, [1], [{}]], rows=[False, -1, '3', float('inf'), 10**400],
                                cost=[-1, 100.1, True, '5', float('nan')]).items():
            for value in values:
                with self.subTest(field=key), self.assertRaises(ValueError):
                    validate_plan({'root': root | {key: value}})
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            validate_plan(dict(operator='Sort', id=0, children=[dict(operator='Top', id='0')]))

    def test_size_depth_cycles_and_invalid_input(self):
        leaf = dict(operator='Scan')
        wide = dict(operator='Union', children=[leaf] * 255)
        self.assertEqual(len(validate_plan(wide)['root']['children']), 255)
        wide['children'].append(leaf)
        deep = leaf
        for _ in range(31):
            deep = dict(operator='Filter', children=[deep])
        self.assertEqual(validate_plan(deep)['root']['operator'], 'Filter')
        cycle = dict(operator='Top')
        cycle['children'] = [cycle]
        for bad in (cycle, wide, dict(operator='Sort', children=[deep])):
            with self.assertRaisesRegex(ValueError, 'nodes|levels'):
                validate_plan(bad)
        for raw in (b'{}', None, '', 'x.sqlplan', '{}{}', '[' * 2000 + ']' * 2000,
                    ' ' * (4 * 1024 * 1024) + '{"operator":"Top"}'):
            with self.assertRaises(ValueError):
                parse_showplan(raw)
