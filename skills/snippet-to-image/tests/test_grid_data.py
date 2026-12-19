import unittest

from scripts.grid_data import parse_grid


class GridDataTests(unittest.TestCase):
    def test_csv_quoted_records_and_duplicate_headers(self):
        text = '\ufeffid,id,"a,\tb"\r\n001,"","line 1\r\n""line 2"""\r\n'
        self.assertEqual(parse_grid(text), (
            ['id', 'id', 'a,\tb'], [['001', '', 'line 1\r\n"line 2"']],
            [True, False, False],
        ))

    def test_auto_tsv_uses_full_quoted_header(self):
        text = '"first,\nname"\tvalue\n"a\tb"\t-.50\n'
        expected = (['first,\nname', 'value'], [['a\tb', '-.50']], [False, True])
        for suffix in ('', '.txt', '.TSV'):
            with self.subTest(suffix=suffix):
                self.assertEqual(parse_grid(text, suffix), expected)

    def test_suffix_overrides_content(self):
        self.assertEqual(parse_grid('[id],v\n1,x\ty', '.CSV'),
                         (['[id]', 'v'], [['1', 'x\ty']], [True, False]))
        self.assertEqual(parse_grid('a,b\n1,2', '.tsv'), (['a,b'], [['1,2']], [False]))
        with self.assertRaises(ValueError):
            parse_grid('a,b\n1,2', '.json')

    def test_only_exact_delimited_null_markers(self):
        for delimiter in (',', '\t'):
            with self.subTest(delimiter=delimiter):
                header = ['NULL', 'b', 'c', 'd', 'e', 'f', 'g']
                fields = ['"NULL"', r'\N', 'null', ' NULL', '\\N ', '""', '']
                text = delimiter.join(header) + '\n' + delimiter.join(fields)
                self.assertEqual(parse_grid(text), (
                    header, [[None, None, 'null', ' NULL', '\\N ', '', '']], [False] * 7,
                ))

    def test_json_union_and_missing_fields(self):
        text = ' \n[{"z":null,"a":"NULL"},{"a":"","z":3,"b":true},{"b":false}]'
        self.assertEqual(parse_grid(text, '.data'), (
            ['z', 'a', 'b'],
            [[None, 'NULL', None], ['3', '', 'true'], [None, None, 'false']],
            [True, False, False],
        ))

    def test_json_explicit_columns_and_numeric_spelling(self):
        text = r'''{"columns":["n","n","other"],"rows":[
            [-0,1.230000000000000000001,"\\N"],
            ["0002",-3.00E+007,null]]}'''
        self.assertEqual(parse_grid(text, '.JSON'), (
            ['n', 'n', 'other'],
            [['-0', '1.230000000000000000001', r'\N'], ['0002', '-3.00E+007', None]],
            [True, True, False],
        ))

    def test_numeric_flags_consider_all_nonempty_cells(self):
        text = 'a,b,c,d,e\n+01,1,NULL,,1e-2\n,2,NULL,,.5\nNULL,2x,NULL,,7.\n'
        self.assertEqual(parse_grid(text)[2], [True, False, False, False, True])

    def test_headers_without_rows(self):
        for text in ('x,x\n', 'x\tx', '{"columns":["x","x"],"rows":[]}'):
            with self.subTest(text=text):
                self.assertEqual(parse_grid(text), (['x', 'x'], [], [False, False]))

    def test_reject_missing_header(self):
        for text in ('', '  ', '\na,b', ',\n1,2', '[]', '[{}]', '{"columns":[],"rows":[]}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_grid(text)

    def test_reject_malformed_or_ragged_records(self):
        for text in ('a,b\n1', 'a\tb\n1\t2\t3', 'a,b\n1,"unterminated',
                     '{"columns":["x"],"rows":[[]]}', '[{"a":1}'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_grid(text)

    def test_reject_invalid_json_shapes_and_values(self):
        for text in ('{}', '{"columns":["x"]}', '{"columns":[1],"rows":[]}',
                     '{"columns":["x"],"rows":["1"]}', '{"columns":["x"],"rows":[[{}]]}',
                     '[{"a":1},null]', '[[1]]', '[{"a":[]}]', '[{"a":NaN}]', 'null'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_grid(text, '.json')
