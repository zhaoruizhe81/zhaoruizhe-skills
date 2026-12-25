import unittest

from scripts.sql_split import split_sql


class SqlSplitTests(unittest.TestCase):
    def test_empty_segments_bom_and_optional_final_semicolon(self):
        text = '\ufeff ; /* skip */; SELECT 1;;\n-- next;\r\nSELECT 2  '
        self.assertEqual(split_sql(text), ['SELECT 1;', '-- next;\r\nSELECT 2'])

    def test_quoted_semicolons_escaped_quotes_and_backslashes(self):
        first = r'''SELECT 'a'';b', "a"";b", `a``;b`, 'it\'s;ok', "a\";b", 'c:\\';'''
        self.assertEqual(split_sql(first + ' SELECT 2;'), [first, 'SELECT 2;'])

    def test_comments_and_multiline_literals_are_opaque(self):
        first = "# ; ' \r\nSELECT /* ; /* nested */ ; */ 1 -- ; \"\n + 2;"
        second = "SELECT '-- /* ;\nDELIMITER //\n# ;';"
        self.assertEqual(split_sql(first + second + '\n-- end;'), [first, second])

    def test_mysql_delimiter_changes_preserve_routine_and_comments(self):
        routine = "CREATE PROCEDURE p()\r\nBEGIN SELECT '$$'; /* $$ */ SELECT 2; END$$"
        text = ('-- routine\r\n  dELImiter $$\r\n' + routine + '\r\n'
                'DELIMITER //\nSELECT 3//\nDELIMITER ;\nSELECT 4;')
        self.assertEqual(split_sql(text), ['-- routine\r\n' + routine, 'SELECT 3//', 'SELECT 4;'])

    def test_postgres_dollar_quotes_are_case_sensitive(self):
        first = "DO $Body_1$ BEGIN RAISE NOTICE 'x;y'; -- $body_1$\nEND; $Body_1$;"
        second = "SELECT $$a; ' /* $other$;$$, $1, col$tag$;"
        self.assertEqual(split_sql(first + second), [first, second])

    def test_no_statements(self):
        for text in ('', ' \r\n', ';;;', '-- ;\n# ;\r/* ; */;', 'DELIMITER //\n//'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'No SQL statements'):
                split_sql(text)

    def test_unclosed_tokens_reject_even_after_valid_statements(self):
        for token in ("'", '"', '`', "'abc\\'", '/*', '/* /* */', '$$', '$tag$z;$Tag$'):
            with self.subTest(token=token), self.assertRaisesRegex(ValueError, 'Unterminated'):
                split_sql('SELECT 1; SELECT ' + token)

    def test_malformed_delimiters_and_missing_terminators(self):
        for text in ('DELIMITER', 'DELIMITER // extra', 'DELIMITER \\',
                     'DELIMITER //\nSELECT 1;', 'DELIMITER $$\nSELECT 1;\nDELIMITER ;'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, 'DELIMITER|terminator'):
                split_sql(text)
