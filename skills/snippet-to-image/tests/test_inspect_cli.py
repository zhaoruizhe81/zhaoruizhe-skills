"""Exercise snip's metadata queries without rendering any sample images."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from scripts.snip import main


ROOT = Path(__file__).resolve().parents[1]


class InspectCliTests(unittest.TestCase):
    def invoke(self, *argv, status=0, stderr=False):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(list(argv))
        self.assertEqual(code, status, err.getvalue() or out.getvalue())
        if stderr:
            self.assertEqual(out.getvalue(), '')
            return err.getvalue()
        self.assertEqual(err.getvalue(), '')
        return out.getvalue()

    def query(self, *argv, status=0):
        data = json.loads(self.invoke(*argv, '--json', status=status))
        self.assertEqual(data['command'], argv[0])
        self.assertEqual(data['ok'], status == 0)
        return data

    def test_help_and_text(self):
        for name in ('list', 'info', 'views', 'options', 'regions'):
            with self.subTest(name=name):
                help_text = self.invoke(name, '--help')
                self.assertIn('用法  snip ' + name, help_text)
                self.assertIn('--json', help_text)
        self.assertIn('vscode-dark、vscode-light', self.invoke('list'))
        self.assertIn('默认视图', self.invoke('info', 'keil'))
        self.assertIn('使用 --app 时优先', self.invoke('views', 'keil'))
        self.assertIn('实际可见', self.invoke('regions', 'keil'))
        output = self.invoke('options', 'keil')
        for text in ('通用参数', '视图专属参数', '--register', '寄存器快照', '560～8192', 'snip render', '--app', '-o'):
            self.assertIn(text, output)

    def test_id_alias_preset_and_pinned_version(self):
        for name in ('vscode', 'vscode-dark', 'vscode-light'):
            info = self.query('info', name)
            self.assertEqual(info['id'], 'vscode')
            self.assertEqual(info['presets'], ['vscode-dark', 'vscode-light'])
        self.assertEqual(self.query('info', 'pt')['id'], 'packet-tracer')
        self.assertEqual(self.query('info', 'win10')['ui_versions'], ['10'])
        self.assertEqual(self.query('options', 'ssms18')['options']['ui_version']['choices'], ['18'])

    def test_same_name_document_and_window(self):
        views = self.query('views', 'keil')['views']
        build = [row for row in views if row['view'] == 'build']
        self.assertEqual(len(build), 2)
        self.assertTrue(build[0]['document'])
        self.assertEqual(build[0]['frames'], ['none'])
        self.assertTrue(build[1]['framed'])
        self.assertEqual(build[1]['frames'], ['workspace', 'session'])
        args = ('keil', '--view', 'build', '--frame')
        document = self.query('regions', *args, 'none')
        self.assertEqual(document['regions'], ['workspace', 'text', 'line-N'])
        window = self.query('regions', *args, 'session')
        self.assertIn('console', window['regions'])
        self.assertNotIn('line-N', window['regions'])
        self.assertEqual(window['groups'][0]['views'], {'build': ['session']})
        self.assertEqual(window['regions'], self.query('regions', *args, 'workspace')['regions'])
        self.assertIn('候选', window['note'])
        self.assertEqual(len(self.query('regions', 'keil', '--view', 'build')['groups']), 2)

    def test_option_metadata_and_filters(self):
        args = ('options', 'keil', '--view', 'registers', '--frame')
        options = self.query(*args, 'workspace')['options']
        self.assertEqual(options['input']['type'], 'path')
        self.assertEqual(options['input']['scope'], 'common')
        self.assertEqual(options['output']['flag'], '--output')
        self.assertIn('-o', options['output']['aliases'])
        self.assertEqual(options['annotations']['type'], 'json')
        self.assertEqual(options['register']['flag'], '--register')
        self.assertEqual(options['register']['qualified_flag'], '--keil.register')
        self.assertEqual(options['register']['qualified_name'], 'keil.register')
        self.assertNotIn('qualified_flag', options['width'])
        query = self.query('options', 'ssms18', '--view', 'plan')['options']['query_id']
        self.assertEqual(query['qualified_flag'], '--ssms.query-id')
        self.assertEqual(query['qualified_name'], 'ssms.query_id')
        self.assertTrue(options['register']['repeated'])
        self.assertEqual(options['register']['scope'], 'view')
        self.assertEqual(options['width']['minimum'], 560)
        self.assertEqual(options['width']['maximum'], 8192)
        self.assertEqual(options['locale']['choices'], ['en-US'])
        self.assertEqual(options['frame']['choices'], ['workspace'])
        self.assertIn('project_tree', options)
        session = self.query(*args, 'session')
        self.assertEqual(options.keys(), session['options'].keys())
        self.assertEqual(session['options']['frame']['choices'], ['session'])
        self.assertIn('插件校验', session['note'])
        for key in ('memory', 'variable', 'sql_file', 'command', 'select_cell', 'split_lines', 'max_columns'):
            self.assertNotIn(key, options)
        document = self.query('options', 'keil', '--view', 'build', '--frame', 'none')['options']
        self.assertIn('max_columns', document)
        self.assertNotIn('width', document)
        self.assertNotIn('ui_scale', document)
        self.assertEqual(self.query('options', 'vscode')['options']['app']['choices'],
                         ['vscode', 'vscode-dark', 'vscode-light'])

    def test_all_declared_candidates_are_preserved(self):
        from scripts.diagnostics import capabilities

        data = capabilities()
        for app in data['plugins']:
            with self.subTest(app=app):
                options = self.query('options', app)['options']
                groups = self.query('regions', app)['groups']
                for row in data['views']:
                    if row['app'] != app:
                        continue
                    self.assertFalse(set(row['options'] + row['modes']) - options.keys())
                    if 'template' in row:
                        group = next(g for g in groups if g['template'] == row['template'])
                        self.assertEqual(group['regions'], data['templates'][row['template']]['targets'])
                        self.assertTrue(set(row['frames']).issubset(group['views'][row['view']]))

    def test_invalid_queries_return_status_without_system_exit(self):
        for argv in [('info', 'unknown'), ('views',), ('options', 'keil', '--view', 'query'),
                     ('regions', 'keil', '--frame', 'bad'), ('list', '--view', 'debug'),
                     ('options', 'keil', '--frame'), ('regions', 'idea', '--view', 'project', '--frame', 'workspace')]:
            with self.subTest(argv=argv):
                error = self.query(*argv, status=2)['error']
                self.assertIn(error, self.invoke(*argv, status=2, stderr=True))
                self.assertRegex(error, '[一-鿿]')

    def test_separator_keeps_help_and_json_literal(self):
        for name in ('list', 'info', 'views', 'regions', 'options'):
            for literal in ('--help', '-h', '--json'):
                with self.subTest(name=name, literal=literal):
                    reply = json.loads(self.invoke(name, '--json', '--', literal, status=2))
                    self.assertFalse(reply['ok'])
                    self.assertEqual(reply['command'], name)
                    self.assertIn(literal, reply['error'].split('，')[0])
                    if name != 'list':
                        self.assertIn('未知软件或预设', reply['error'])
            with self.subTest(name=name, output='text'):
                args = () if name == 'list' else ('vscode',)
                error = self.invoke(name, *args, '--', '--json', status=2, stderr=True)
                self.assertIn('不支持参数', error)
                self.assertIn('--json', error)

    def test_separator_preserves_preceding_flags(self):
        self.assertIn('用法  snip info', self.invoke('info', '-h', '--', '--json'))
        output = self.invoke('regions', '--view', 'editor', '--frame', 'none', '--json', '--', 'vscode')
        self.assertEqual(json.loads(output), self.query('regions', 'vscode', '--view', 'editor', '--frame', 'none'))

    def cold(self, home, *args, status=0):
        process = subprocess.run([sys.executable, '-B', *args], cwd=ROOT, capture_output=True,
                                 text=True, timeout=30, env=dict(os.environ, SNIPPET_PLUGIN_HOME=str(home)))
        self.assertEqual(process.returncode, status, process.stderr or process.stdout)
        self.assertEqual(process.stderr, '')
        return process.stdout

    def test_active_plugins_and_lazy_imports_in_fresh_process(self):
        with tempfile.TemporaryDirectory() as home:
            result = json.loads(self.cold(home, 'scripts/snip.py', 'list', '--json'))
            self.assertEqual(set(result), {'ok', 'command', 'apps'})
            builtins = result['apps']
            expected = {p.parent.name for p in (ROOT / 'gui').glob('*/plugin.json')}
            self.assertCountEqual([item['id'] for item in builtins], expected)
            shutil.copytree(ROOT / 'references' / 'lab-log', Path(home) / 'plugins' / 'lab-log')
            (Path(home) / 'disabled.json').write_text('["keil"]', encoding='utf-8')
            output = self.cold(home, '-c', '''import sys
from scripts.snip import main
for argv in (['list'], ['info', 'pt'], ['views', 'vscode'], ['regions', 'lab-log'], ['options', 'lab-log']):
    assert main(argv) == 0
loaded = [m for m in sys.modules if m.startswith(('gui.', '_snippet_provider_', 'playwright', 'scripts.engines.'))]
assert not loaded, loaded
''')
            self.assertNotIn('keil', output)
            self.assertIn('实验记录', output)
            self.assertIn('--log-caption', output)
            self.assertIn('Heading for the event list', output)

    def test_quarantined_queries_report_the_cause_without_hiding_a_builtin(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp).resolve()
            for name in ('broken', 'disabled', 'keil'):
                folder = home / 'plugins' / name
                folder.mkdir(parents=True)
                (folder / 'plugin.json').write_text('{', encoding='utf-8')
            (home / 'disabled.json').write_text('["disabled"]', encoding='utf-8')
            output = self.cold(home, 'scripts/snip.py', 'list')
            self.assertIn('已隔离', output)
            self.assertIn('broken', output)
            self.assertIn('外接 keil', output)
            self.assertIn('snip doctor', output)
            self.assertNotIn('disabled', output)
            self.assertNotIn('plugin.json', output)
            result = json.loads(self.cold(home, 'scripts/snip.py', 'list', '--json'))
            self.assertTrue(result['ok'])
            apps = {app['id']: app for app in result['apps']}
            self.assertTrue(apps['keil']['builtin'])
            self.assertNotIn('broken', apps)
            issues = {issue['id']: issue for issue in result['issues']}
            self.assertEqual(set(issues), {'broken', 'keil'})
            self.assertFalse(issues['keil']['builtin'])
            self.assertEqual(issues['broken']['path'], str(home / 'plugins' / 'broken'))
            self.assertEqual(json.loads(self.cold(home, 'scripts/snip.py', 'info', 'keil', '--json'))['id'], 'keil')
            for command in ('info', 'views', 'regions', 'options'):
                with self.subTest(command=command):
                    failure = json.loads(self.cold(home, 'scripts/snip.py', command, 'broken', '--json', status=2))
                    self.assertFalse(failure['ok'])
                    self.assertEqual(failure['command'], command)
                    self.assertIn(issues['broken']['error'], failure['error'])
                    self.assertIn(issues['broken']['hint'], failure['error'])
