import unittest

from scripts.pbip.model import m_expression, normalize_rows, tmdl_table


class InlineRows(unittest.TestCase):
    def test_constraints_do_not_coerce_values_or_change_emitted_m(self):
        columns = [{'name': 'code', 'type': 'text'}, {'name': 'ok', 'type': 'bool'},
                   {'name': 'total', 'type': 'double'}]
        table = dict(name='T', columns=columns, rows=[['code', 'ok', 'total'], ['001', False, 0]])
        before = tmdl_table(table).split('source =', 1)[1]
        columns[0].update(unique=True, required=True)
        columns[2].update(min=0, max=2)
        self.assertEqual(tmdl_table(table).split('source =', 1)[1], before)
        self.assertIn('{"001", false, 0}', before)

    def render(self, rows, names=('code', 'amount', 'active')):
        return tmdl_table({'name': 'T', 'columns': [{'name': n} for n in names], 'rows': rows})

    def test_normalize_for_relationships(self):
        for rows in ([['active', 'code'], [False, '001']], [{'active': False, 'code': '001'}]):
            with self.subTest(rows=rows):
                names, records = normalize_rows(rows, ['code', 'amount', 'active'])
                self.assertEqual(names, ['code', 'amount', 'active'])
                self.assertEqual(list(records[0]), names)
                self.assertEqual(records, [{'code': '001', 'amount': None, 'active': False}])
                self.assertIs(records[0]['active'], False)
                self.assertNotIn('amount', rows[0])

    def test_normalize_rejects_invalid_input_before_serialization(self):
        for rows, names in (([], ['a', 'a']), ([{'a': '1'}], ['b']), ([['a'], [1, 2]], []),
                            ([{'a': {}}], []), ([{'a': float('inf')}], []), ([], 'a')):
            with self.subTest(rows=rows, names=names), self.assertRaises(ValueError):
                normalize_rows(rows, names)

    def test_header_is_not_data_and_values_follow_declared_order(self):
        rows = [['amount', 'code'], [1, 'A'], [2, 'B']]
        self.assertIn('#table({"code", "amount", "active"}, {{"A", 1, null}, {"B", 2, null}})',
                      self.render(rows))

    def test_sparse_records_keep_late_fields_empty_strings_and_false(self):
        rows = [{'active': False}, {'code': '', 'amount': 0},
                {'active': True, 'amount': -1.5, 'code': None}]
        self.assertIn('#table({"code", "amount", "active"}, '
                      '{{null, null, false}, {"", 0, null}, {null, -1.5, true}})', self.render(rows))

    def test_undeclared_schema_collects_all_keys_in_first_seen_order(self):
        self.assertIn('#table({"b", "a"}, {{1, null}, {null, 2}})',
                      self.render([{'b': 1}, {'a': 2}], ()))
        self.assertIn('#table({"列1", "列2"}, {{"A", 1}, {"B", 2}})',
                      self.render([['列1', '列2'], ['A', 1], ['B', 2]], ()))

    def test_empty_table_is_distinct_from_placeholder(self):
        for rows in ([], [['code']]):
            with self.subTest(rows=rows):
                self.assertIn('#table({"code", "amount", "active"}, {})', self.render(rows))
        self.assertIn('#table({"占位"}, {{1}})', tmdl_table({'name': 'T'}))

    def test_escape_names_and_values(self):
        text = self.render([['x"'], ['#(lf)\r\n\t"quoted"\x00']], ('x"',))
        self.assertIn('#table({"x"""}, {{"#(#)(lf)#(cr)#(lf)#(tab)""quoted""#(0000)"}})', text)

    def test_invalid_shapes_and_unsupported_values(self):
        for rows in (None, {}, 'bad', [None], [[]], [[1]], [['']], [['code', 'code']],
                     [['code'], []], [['code'], [1, 2]], [['code'], {}], [{}, ['a']],
                     [['extra']], [{'code': 1}, {'extra': 2}], [{'code': {}}],
                     [{'amount': float('nan')}], [['amount'], [float('inf')]], [['code'], [[1]]]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.render(rows)

    def test_invalid_declarations(self):
        for table in ({'columns': [{'name': 'a'}, {'name': 'a'}]}, {'columns': [None]},
                      {'columns': [{}]}, {'columns': [{'name': 'a', 'type': 'oops'}]},
                      {'csv': 'a.csv'}, {'m': '1'}):
            with self.subTest(table=table), self.assertRaises(ValueError):
                tmdl_table({'name': 'T', 'rows': [{'a': 1}], **table})


class TableSources(unittest.TestCase):
    def test_malformed_members_raise_value_error(self):
        for table in ({'calc': [{'name': 'x'}]}, {'measures': [{'dax': '1'}]},
                      {'hierarchies': [{'name': 'h'}]}, {'m': 1}, {'csv': []}):
            with self.subTest(table=table), self.assertRaises(ValueError):
                tmdl_table({'name': 'T', **table})

    def test_date_datetime_and_csv_escaping(self):
        text = tmdl_table({'name': 'Data', 'csv': 'C:\\a#(tab)".csv', 'columns': [
            {'name': 'd"', 'type': 'date'}, {'name': 'ts', 'type': 'dateTime'},
            {'name': 'ok', 'type': 'bool'}, {'name': 'key', 'type': 'int'}]})
        self.assertIn('File.Contents("C:\\a#(#)(tab)"".csv")', text)
        self.assertIn('{{"d""", type date}, {"ts", type datetime}, '
                      '{"ok", type logical}, {"key", Int64.Type}}', text)
        self.assertEqual(text.count('dataType: dateTime\n'), 2)

    def test_quote_table_and_partition_for_every_source(self):
        for source in ({'csv': 't.csv'}, {'m': '#table({}, {})'}, {'rows': [{'a': 1}]}, {}):
            with self.subTest(source=source):
                text = tmdl_table({'name': "O'Brien 1.0", **source})
                self.assertTrue(text.startswith("table 'O''Brien 1.0'\n"))
                self.assertIn("\tpartition 'O''Brien 1.0' = m\n", text)


class Expressions(unittest.TestCase):
    def test_raw_m(self):
        self.assertEqual(m_expression({'name': 'f', 'value': '(x) => x + 1'}),
                         '\texpression f = (x) => x + 1')
        self.assertEqual(m_expression({'name': "Joe's fn", 'value': 'let\r\n    x = 1\r\nin x\r\n'}),
                         "\texpression 'Joe''s fn' =\n\t\tlet\n\t\t    x = 1\n\t\tin x")

    def test_parameter_literals_and_metadata(self):
        for kind, value, expected in (('Text', '000313', '"000313"'),
                                      ('Text', 'x"\n#(cr)', '"x""#(lf)#(#)(cr)"'),
                                      ('Logical', False, 'false'), ('Logical', 'True', 'true'),
                                      ('Number', 0, '0'), ('Number', -0.5, '-0.5'),
                                      ('Number', '1.25e-3', '1.25e-3'),
                                      ('Date', '2024-02-29', '#date(2024, 2, 29)')):
            with self.subTest(kind=kind, value=value):
                text = m_expression({'name': 'My Param', 'isParameter': True, 'type': kind, 'value': value})
                self.assertEqual(text, f"\texpression 'My Param' = {expected} meta "
                                 f'[IsParameterQuery=true, Type="{kind}", IsParameterQueryRequired=true]')
        self.assertIn(' = "001" meta ', m_expression({'name': 'p', 'isParameter': True, 'value': '001'}))

    def test_invalid_expression_or_parameter(self):
        for e in (None, {}, {'name': 'x'}, {'name': ' ', 'value': '1'}, {'name': 'x', 'value': ' '},
                  {'name': 'x', 'value': False}, {'name': 'x', 'value': '1', 'isParameter': 'false'}):
            with self.subTest(e=e), self.assertRaises(ValueError):
                m_expression(e)
        for kind, value in (('Date', '2023-02-29'), ('Date', '20240101'), ('Logical', 1),
                            ('Logical', 'yes'), ('Number', '1 + 2'), ('Number', True),
                            ('Number', float('inf')), ('Text', None), ('other', 'abc')):
            with self.subTest(kind=kind, value=value), self.assertRaises(ValueError):
                m_expression({'name': 'x', 'isParameter': True, 'type': kind, 'value': value})
