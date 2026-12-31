import unittest
from itertools import zip_longest
from pathlib import Path
from unittest.mock import patch

from wcwidth import wcswidth

from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.engines import document
from scripts.grid_data import parse_grid
from scripts.sql_tables import mysql_table, parse_structure


class StructureTests(unittest.TestCase):
    def test_show_full_columns(self):
        text = ('\ufeffField\tType\tCollation\tNull\tKey\tDefault\tExtra\tPrivileges\tComment\n'
                'id\tint(11) unsigned\tNULL\tNO\tPRI\tNULL\tauto_increment\tselect\t编号\n'
                'price\tdecimal(12,2)\tNULL\tNO\tMUL\t0.00\t\tselect\t单价\n'
                "state\tenum('a','b')\tutf8_bin\tYES\tUNI\ta\t\tselect\t\n")
        headers, rows, numeric = parse_structure(text, '.TSV')
        self.assertEqual(headers, ['字段名', '类型', '长度', '主键', '非空', '默认值', '注释'])
        self.assertEqual(rows, [
            ['id', 'int unsigned', '11', '☑', '☑', None, '编号'],
            ['price', 'decimal', '12,2', '☐', '☑', '0.00', '单价'],
            ['state', "enum('a','b')", '', '☐', '☐', 'a', ''],
        ])
        self.assertEqual(numeric, [False] * 7)

    def test_chinese_csv_and_json_aliases(self):
        text = '名称,数据类型,长度,主键,非空,默认值,备注\n码,varchar,12,否,是,0001,"a,b"'
        objects = '''[{"column_name":"码","COLUMN_TYPE":"varchar(12)",
                     "primary_key":false,"is_nullable":"NO","column_default":"0001",
                     "column_comment":"a,b"}]'''
        table = '''{"columns":["name","type","length","PK","Not Null","default","comment"],
                    "rows":[["码","varchar",12,0,true,"0001","a,b"]]}'''
        expected = parse_structure(text)
        self.assertEqual(expected[1], [['码', 'varchar', '12', '☐', '☑', '0001', 'a,b']])
        self.assertEqual(expected[2], [False, False, True, False, False, True, False])
        for value in (objects, table):
            with self.subTest(value=value):
                self.assertEqual(parse_structure(value), expected)

    def test_optional_columns_and_primary_key(self):
        self.assertEqual(parse_structure('字段名,类型')[1:], ([], [False] * 7))
        text = 'Field,Type,Key\nid,bigint,PRI\n内容,text,'
        self.assertEqual(parse_structure(text)[1], [
            ['id', 'bigint', '', '☑', '☑', '', ''],
            ['内容', 'text', '', '☐', '☐', '', ''],
        ])

    def test_invalid_metadata(self):
        for text in ('id,name\n1,item', 'Field,Type\nid,NULL', 'name,type\n,int',
                     'name,type,pk\nid,int,maybe', 'Field,Type\nprice,decimal(10,2)'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_structure(text)


class MysqlTableTests(unittest.TestCase):
    def test_first_page_measures_all_columns_but_formats_and_parses_only_its_records(self):
        req = Request(text='name\nAnn\nB\nCharlie\nD', mysql_table=True, split_lines=1,
                      line_numbers=True, output=Path('unused.png'))
        with patch.object(document, 'parse_lines', wraps=document.parse_lines) as parse, \
                patch('scripts.sql_tables.zip_longest', wraps=zip_longest) as format_rows:
            pages = document.layout_pages(next(make_plans(req)))
            self.addCleanup(pages.close)
            self.assertEqual(next(pages)[0], 1)
            # Transposing wrapped cells into printable rows is only needed for the header and Ann.
            self.assertEqual([call.args for call in format_rows.call_args_list], [(['name'],), (['Ann'],)])
            self.assertEqual(parse.call_count, 1)
            self.assertIn('| Ann     |', parse.call_args.args[0])
            self.assertEqual(next(pages)[0], 2)
            self.assertEqual(format_rows.call_args.args, (['B'],))
            self.assertEqual(parse.call_count, 2)

    def test_page_numbers_and_gutter_include_wrapped_headers_and_footer(self):
        cases = [('id', None, [(None, 1, 4)]), ('id', 2, [(1, 1, 4)]),
                 ('n\n1', None, [(None, 1, 6)]), ('n\n1\n2\n3\n4\n5', 5, [(1, 1, 10)]),
                 ('name\n"ABCD\nX"\nZ\nY', 2, [(1, 1, 9), (2, 10, 7)])]
        for raw, split, expected in cases:
            with self.subTest(raw=raw, split=split), patch.object(document, '_fonts'), \
                    patch.object(document, 'text_block') as draw:
                req = Request(text=raw, mysql_table=True, split_lines=split, max_columns=2,
                              line_numbers=True, output=Path('unused.png'))
                reference = mysql_table(*parse_grid(raw), split_lines=split, max_columns=2)
                self.assertIsInstance(reference, list)
                actual = []
                for number, block in document.layout_pages(next(make_plans(req))):
                    self.assertIs(block, draw.return_value)
                    lines, options = draw.call_args.args[0], draw.call_args.kwargs
                    text = '\n'.join(''.join(span.text for span in row) for row in lines)
                    self.assertEqual(text, reference[len(actual)])
                    actual.append((number, options['start_line'], len(lines)))
                    self.assertEqual(options['number_digits'], len(str(sum(height for _, _, height in expected))))
                self.assertEqual(actual, expected)

    def test_alignment_and_pagination(self):
        grid = parse_grid('id,姓名\n1,林\n200,张三\n3,NULL')
        self.assertEqual(mysql_table(*grid, split_lines=2), [
            '+-----+------+\n| id  | 姓名 |\n+-----+------+\n'
            '|   1 | 林   |\n| 200 | 张三 |\n+-----+------+',
            '+-----+------+\n| id  | 姓名 |\n+-----+------+\n'
            '|   3 | NULL |\n+-----+------+\n3 rows in set',
        ])

    def test_empty_and_single_record(self):
        self.assertEqual(mysql_table(*parse_grid('id'), split_lines=1),
                         ['+----+\n| id |\n+----+\nEmpty set'])
        grid = parse_grid('[{"n":-1.23000000000000000000001E+007,"v":null,"empty":""}]')
        page, = mysql_table(*grid)
        self.assertIn('| -1.23000000000000000000001E+007 | NULL |       |', page)
        self.assertEqual(page.splitlines()[-1], '1 row in set')

    def test_wrap_multiline_record_without_splitting_graphemes(self):
        text = 'id,说明\n1,"中a\u0301B\r\nC\rD"\n2,"a\tZ"'
        first, last = mysql_table(*parse_grid(text), max_columns=3, tab_size=3, split_lines=1)
        self.assertEqual(first.splitlines()[:4], [
            '+----+-----+', '| id | 说  |', '|    | 明  |', '+----+-----+',
        ])
        self.assertEqual(first.splitlines()[4:-1], [
            '|  1 | 中a\u0301 |', '|    | B   |', '|    | C   |', '|    | D   |',
        ])
        self.assertEqual(last.splitlines()[4:-2], ['|  2 | a   |', '|    | Z   |'])
        self.assertEqual(first.splitlines()[:4], last.splitlines()[:4])
        for line in first.splitlines() + last.splitlines()[:-1]:
            self.assertEqual(wcswidth(line), 12)
