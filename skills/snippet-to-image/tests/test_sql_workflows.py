import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor

from scripts.grid import GRIDS
from scripts.presets import PRESETS
from scripts.render_snippet import main
from scripts.sql_output import message_lines


class SqlWorkflows(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)

    def source(self, name, text):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return str(path)

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main(list(args))

    def load(self, name):
        with Image.open(self.root / name) as image:
            return image.copy()

    def render(self, *args):
        self.run_cli(*args, '--output', str(self.root / 'test.png'))
        return self.load('test.png')

    def test_console_modes(self):
        for preset, text in [('keil', 'main.c(9): error: #65'), ('pycharm', 'ValueError: input')]:
            args = ['--preset', preset, '--input', self.source('run.log', text)]
            plain = self.render(*args, '--plain-text')
            self.assertNotEqual(self.render(*args).tobytes(), plain.tobytes())
            self.assertEqual(self.render(*args, '--lexer', 'text').tobytes(), plain.tobytes())
            colored = ['--preset', preset, '--text', '\x1b[32m' + text + '\x1b[0m']
            self.assertEqual(self.render(*colored).tobytes(), self.render(*colored, '--ansi').tobytes())

    def test_query_grid_repeats_query_and_fits_both_widths(self):
        source = self.source('rows.tsv', 'n\n1\n2')
        for preset, colors in GRIDS.items():
            for sql in ['SELECT 1;', 'SELECT n FROM student_scores ORDER BY n;']:
                opts = ['--preset', preset, '--scale', '2', '--line-numbers', '--text', sql]
                query = self.render(*opts)
                self.run_cli(*opts, '--layout', 'query-result', '--result', source, '--split-lines', '1',
                             '--output', str(self.root / 'pair.png'), '--select-cell', '2,1')
                for n in (1, 2):
                    image = self.load(f'pair-{n:03}.png')
                    self.assertGreaterEqual(image.width, query.width)
                    self.assertEqual(image.crop((0, 0, *query.size)).tobytes(), query.tobytes())
                    self.assertEqual(image.getpixel((image.width - 1, image.height - 1)),
                                     ImageColor.getrgb(colors.rule))
                    palette = {color for _, color in image.getcolors(100000)}
                    self.assertEqual(ImageColor.getrgb(colors.selection) in palette, n == 2)
                    background = Image.new('RGB', image.size, colors.body)
                    self.assertEqual(ImageChops.difference(image, background).getbbox(), (0, 0, *image.size))

    def test_messages(self):
        messages = [{'status': 'success', 'affected_rows': 0, 'elapsed': '0.0010 s'},
                    {'error': '1146 - no table', 'elapsed_ms': 3.5}]
        theme = PRESETS['navicat']
        lines = message_lines(json.dumps(messages), '.json', theme)
        self.assertEqual([row[0].text for row in lines], ['执行成功', '影响的行数: 0', '时间: 0.0010 s',
                                                       '执行失败', '1146 - no table', '时间: 3.5 ms'])
        self.assertNotEqual(lines[0][0].fg, lines[3][0].fg)
        self.assertEqual(message_lines('{"affected_rows":3}', '', theme)[0][0].text, '影响的行数: 3')
        text = 'Query OK\n[ERR] invalid field\n> 时间: 0.001s'
        self.assertEqual([row[0].text for row in message_lines(text, '', theme)], text.splitlines())
        src = self.source('status.json', json.dumps(messages))
        combined = self.render('--layout', 'query-result', '--result', src, '--messages',
                               '--text', 'UPDATE t SET n=1;', '--preset', 'navicat-dark')
        standalone = self.render('--input', src, '--messages', '--preset', 'navicat-dark')
        self.assertEqual(combined.crop((0, combined.height - standalone.height, standalone.width,
                                        combined.height)).tobytes(), standalone.tobytes())

    def test_malformed_messages(self):
        for bad in ['', '[]', '{}', '{"status":"done"}', '{"status":"success","error":"x"}',
                    '{"affected_rows":false}', '{"elapsed_ms":-1}', '{"message":null}', '{"unknown":1}']:
            with self.subTest(text=bad), self.assertRaises(ValueError):
                message_lines(bad, '', PRESETS['navicat'])

    def test_batch_sql_pairing_structure_and_mysql(self):
        self.source('input.sql', "SELECT ';'; SELECT 22;")
        self.source('a.csv', 'label\n;')
        self.source('b.json', '[{"n":22}]')
        config = {'items': [
            {'sql_file': 'input.sql', 'output_dir': 'sql', 'layout': 'query-result',
             'result': ['a.csv', 'b.json']},
            {'mode': 'structure', 'text': 'Field,Type,Key\nid,int,PRI', 'output': 'fields.png'},
            {'mode': 'mysql_table', 'text': 'n\n1\n2', 'split_lines': 1, 'output': 'mysql.png'}]}
        self.run_cli('--batch', self.source('jobs.json', json.dumps(config)))
        for n, (query, file) in enumerate([("SELECT ';';", 'a.csv'), ('SELECT 22;', 'b.json')], 1):
            expected = self.render('--text', query, '--layout', 'query-result', '--result', str(self.root / file))
            self.assertEqual(self.load(f'sql/input-{n:03}.png').tobytes(), expected.tobytes())
        self.assertGreater(self.load('fields.png').width, self.load('mysql-001.png').width)
        for n, footer in [(1, ''), (2, '\n2 rows in set')]:
            table = f'+---+\n| n |\n+---+\n| {n} |\n+---+' + footer
            expected = self.render('--preset', 'mysql', '--plain-text', '--text', table)
            self.assertEqual(self.load(f'mysql-{n:03}.png').tobytes(), expected.tobytes())

    def test_sql_file_numbering_and_errors(self):
        sql = self.source('source.sql', "SELECT 1; SELECT 'abc;';")
        out = str(self.root / 'sql.png')
        self.run_cli('--sql-file', sql, '--output', out)
        expected = self.render('--text', "SELECT 'abc;';", '--preset', 'navicat')
        self.assertEqual(self.load('sql-002.png').tobytes(), expected.tobytes())
        result = self.source('one.csv', 'n\n1')
        for options in [('--sql-file', sql, '--layout', 'query-result', '--result', result),
                        ('--text', 'x', '--result', result), ('--text', 'x', '--layout', 'query-result'),
                        ('--text', 'x', '--structure'), ('--text', 'x', '--messages', '--grid'),
                        ('--text', 'x', '--mysql-table', '--select-cell', '1,1'),
                        ('--sql-file', sql, '--decode-escapes'), ('--sql-file', sql, '--plain-text')]:
            with self.subTest(options=options), self.assertRaises(SystemExit):
                self.run_cli(*options, '--output', str(self.root / 'bad.png'))
        self.assertFalse(list(self.root.glob('bad*.png')))
