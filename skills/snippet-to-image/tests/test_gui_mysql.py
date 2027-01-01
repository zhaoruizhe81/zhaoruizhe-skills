import json
from pathlib import Path
import unittest

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from workspace_case import WorkspaceCase


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'
MYSQL = ('--app', 'mysql')
CLIENT = (*MYSQL, '--view', 'client')
CONNECT = (*MYSQL, '--view', 'connection')
TERMINAL = (*MYSQL, '--view', 'terminal', '--frame', 'workspace')


class MySQLPlans(unittest.TestCase):
    def plan(self, *args):
        request = next(read_requests([*args, '--output', 'unused.png'], make_parser()))
        return next(make_plans(request))

    def config(self, *args):
        plan = self.plan(*args)
        return plan.spec.template.configure(plan)

    def test_mysql_document_and_framed_routes(self):
        for flags in [(), ('--view', 'terminal'), ('--mysql-table',)]:
            with self.subTest(flags=flags):
                args = (*MYSQL, *flags, '--text', 'id\n1')
                self.assertEqual(self.plan(*args).frame, 'workspace')
                self.assertIsNone(self.plan(*args, '--frame', 'none').spec.template)
        for frame in ('session', 'workspace'):
            plan = self.plan(*MYSQL, '--view', 'terminal', '--frame', frame)
            self.assertEqual(plan.spec.template.folder, 'mysql')
            self.assertEqual(plan.frame, frame)
        for flags in [(*CONNECT, '--mysql-table'), (*CONNECT, '--panel', 'continuation'),
                      (*TERMINAL, '--panel', 'ssl'), (*TERMINAL, '--command', 'whoami'),
                      (*CLIENT, '--mysql-table', '--result', 'no-file.csv')]:
            with self.subTest(flags=flags), self.assertRaises(ValueError):
                self.plan(*flags, '--text', 'id\n1')

    def test_mysql_interactive_states_follow_transcript(self):
        for text, state in [('', 'ready'), ('mysql> ', 'ready'), ('mysql> SELECT 1\n    -> ', 'continuation'),
                            ("mysql> SELECT 'a\n    '> ", 'continuation'), ('Enter password: ', 'password'),
                            ('ERROR 1146 (42S02): missing', 'error'), ('ERROR 2013 (HY000): lost', 'disconnected'),
                            ('mysql> quit\r\nBye\r\n', 'disconnected')]:
            with self.subTest(text=text):
                data = self.config(*TERMINAL, '--text', text)
                self.assertEqual(data['panel'], state)
                self.assertEqual(data['panes'][0]['text'], text.replace('\r\n', '\n').removesuffix('\n') or 'mysql> ')
        data = self.config(*TERMINAL, '--panel', 'continuation', '--text', 'mysql> SELECT name')
        self.assertEqual(data['panes'][0]['text'], 'mysql> SELECT name\n    -> ')
        data = self.config(*TERMINAL, '--panel', 'ready', '--text', 'Database changed')
        self.assertEqual(data['panes'][0]['text'], 'Database changed\n\nmysql> ')

    def test_mysql_secrets_removed_before_browser(self):
        for args in [(*CONNECT, '--text', '{"password":"hideMe","user":"reader"}'),
                     (*CONNECT, '--connection', 'mysql://reader:hideMe@127.0.0.1:3306'),
                     (*TERMINAL, '--text', 'Enter password: hideMe\nmysql>'),
                     (*TERMINAL, '--text', '| user | password |\n+------+----------+\n| root | hideMe   |'),
                     (*TERMINAL, '--panel', 'password', '--text', 'hideMe'),
                     (*TERMINAL, '--text', 'mysql -P3306 -phideMe --password=hideMe'),
                     (*CLIENT, '--text', "ALTER USER 'reader' IDENTIFIED BY 'hideMe';"),
                     (*CLIENT, '--mysql-table', '--text', 'name,password\nreader,hideMe')]:
            with self.subTest(args=args):
                self.assertNotIn('hideMe', json.dumps(self.config(*args)))
        with self.assertRaisesRegex(ValueError, 'port'):
            self.config(*CONNECT, '--text', '{"port":65536}')

    def test_mysql_example_manifest(self):
        requests = manifest_requests(EXAMPLES / 'mysql.json', make_parser())
        plans = [next(make_plans(req)) for req in requests]
        self.assertTrue(all(p.output.name.startswith('mysql-') for p in plans))
        self.assertEqual([p.output.name for p in plans if p.request.mysql_table], ['mysql-client-table.png'])
        self.assertEqual({p.spec.view for p in plans}, {'client', 'connection', 'terminal'})
        states = {p.spec.template.configure(p)['panel'] for p in plans if p.spec.view == 'terminal'}
        self.assertLessEqual({'ready', 'continuation', 'error', 'disconnected'}, states)


class MySQLGui(WorkspaceCase, unittest.TestCase):
    def test_mysql_connection_is_static_and_localized(self):
        source = json.dumps({'host':'demo.invalid', 'port':3307, 'user':'<img src=https://example.invalid>',
                             'password':'hideMe', 'database':'school'})
        with self.page(*CONNECT, '--text', source, '--locale', 'zh-CN', '--width', '540') as page:
            self.assertEqual(page.locator('.hostname').text_content(), 'demo.invalid')
            self.assertEqual(page.locator('.username').text_content(), '<img src=https://example.invalid>')
            self.assertEqual(page.locator('.port').text_content(), '3307')
            self.assertEqual(page.locator('.database').text_content(), 'school')
            self.assertEqual(page.locator('.test-connection').text_content(), '测试连接')
            self.assertNotIn('hideMe', page.content())
            self.assertFalse(page.locator('input, form').count())
        with self.page(*CONNECT, '--panel', 'ssl', '--text', '{"ssl":"Require"}') as page:
            self.assertEqual(page.locator('.settings-tab.active').text_content(), 'SSL')
            self.assertIn('Require', page.locator('.parameters').text_content())

    def test_mysql_client_tree_editor_grid_and_error(self):
        sql = "SELECT '<script>bad()</script>', 成绩\nFROM scores;"
        with self.page(*CLIENT, '--text', sql, '--database', 'school', '--tables', 'students,scores',
                       '--tabs', 'schema,grades', '--active-tab', '2', '--result', str(EXAMPLES / 'result.csv'),
                       '--select-cell', '3,5') as page:
            self.assertEqual(page.locator('.sql-code').all_text_contents(), sql.splitlines())
            self.assertIn('students', page.locator('.schema-tree').text_content())
            self.assertEqual(page.locator('.query-tab.active .clip').text_content(), 'grades')
            self.assertEqual(page.locator('.selected-cell').text_content(), '100.00')
            self.assertEqual(page.locator('.null').count(), 2)
            self.assertIn('4 rows returned', page.locator('.output').text_content())
            self.assertIn('Ready', page.locator('.status').text_content())
        source = json.dumps({'sql':'SELECT * FROM missing;', 'message':"Error Code: 1146. Table doesn't exist"})
        with self.page(*CLIENT, '--text', source, '--width', '640') as page:
            self.assertIn('1146', page.locator('.output .error').text_content())
            self.assertFalse(page.locator('.result-grid').count())

    def test_mysql_ascii_table_and_tail(self):
        for args in (CLIENT, TERMINAL):
            with self.subTest(view=args), self.page(*args, '--mysql-table', '--input', str(EXAMPLES / 'result.csv')) as page:
                text = page.locator('.console').text_content()
                for value in ('王一帆', '100.00', 'NULL', '4 rows in set'):
                    self.assertIn(value, text)
                self.assertTrue(page.locator('.ascii-table').is_visible())
        with self.page(*TERMINAL, '--rows', '2', '--text', 'removed\nmysql> SELECT\n    -> ') as page:
            self.assertNotIn('removed', page.locator('.console').text_content())
            self.assertIn('->', page.locator('.prompt').text_content())

    def test_mysql_region_capture(self):
        args = (*TERMINAL, '--text', 'mysql> SELECT 1\n    -> ', '--region', 'prompt', '--scale', '2')
        plan = self.plan(*args)
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), plan.request.scale, request=plan.request) as image:
            self.assertLess(image.height, 60)
            self.assertGreater(image.width, 1200)
