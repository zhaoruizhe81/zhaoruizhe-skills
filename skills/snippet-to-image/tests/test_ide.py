import unittest

from scripts.cli import make_parser
from scripts.commands.render import read_requests
from scripts.core.plan import make_plans


class IDEInputs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parser = make_parser()

    def plan(self, preset, view, *args):
        command = ['--app', preset, '--view', view, '--output', 'unused.png', *args]
        return next(make_plans(next(read_requests(command, self.parser))))

    def data(self, preset, view, *args):
        plan = self.plan(preset, view, *args)
        return plan.spec.template.configure(plan)

    def test_app_defaults_to_workspace_for_views_with_document_variants(self):
        views = {'vscode-light': ('editor', 'terminal'), 'vscode-dark': ('editor', 'terminal'),
                 'pycharm': ('editor', 'terminal', 'run'), 'keil': ('build',), 'devcpp': ('run',),
                 'python-idle': ('editor', 'terminal'), 'ubuntu': ('terminal',), 'cmd': ('terminal',),
                 'powershell': ('terminal',), 'mysql': ('terminal',)}
        for preset, names in views.items():
            for view in names:
                with self.subTest(preset=preset, view=view):
                    self.assertEqual(self.plan(preset, view, '--text', 'ok').frame, 'workspace')
                    self.assertIsNone(self.plan(preset, view, '--text', 'ok', '--frame', 'none').spec.template)
                    for frame in ('session', 'workspace'):
                        plan = self.plan(preset, view, '--text', 'ok', '--frame', frame)
                        self.assertIsNotNone(plan.spec.template)
                        self.assertEqual(plan.frame, frame)

    def test_duplicate_names_and_mixed_path_separators(self):
        data = self.data('vscode-dark', 'problems', '--editor-text', 'x\ny', '--project', 'Weather',
                         '--tabs', 'src/main.py,tests/main.py', '--active-tab', '2', '--project-tree', 'docs/',
                         '--text', 'src/main.py:1:2: error: first\nD:\\Weather\\Tests\\main.py:2: warning: second\nHint')
        first, second, note = data['diagnostics']
        self.assertEqual((first['active'], second['active'], data['currentLine']), (False, True, 2))
        self.assertEqual((second['column'], second['severity'], second['message']), (1, 'warning', 'second'))
        self.assertEqual((note['message'], note['line'], note['active']), ('Hint', None, False))
        self.assertEqual(data['tabHints'], ['src', 'tests'])
        self.assertEqual([(r['name'], r['depth']) for r in data['tree'] if r['selected']], [('main.py', 2)])
        self.assertEqual([r['name'] for r in data['tree']], ['docs', 'src', 'main.py', 'tests', 'main.py'])
        with self.assertRaisesRegex(ValueError, 'ambiguous'):
            self.data('vscode-light', 'editor', '--frame', 'workspace', '--text', 'x', '--tabs', 'main.py',
                      '--project-tree', 'a/main.py', '--project-tree', 'b/main.py')

    def test_build_location_stays_within_source_and_respects_manual_cursor(self):
        for preset, log in [('keil', 'main.c(77): error: #20\nmain.c(2,10): warning: #177-D'),
                            ('devcpp', 'main.c:77: error: 未定义\nmain.c:2:10: 警告: 未使用')]:
            args = ['--frame', 'workspace', '--tabs', 'main.c', '--editor-text', 'one\ntwo', '--text', log]
            with self.subTest(preset=preset):
                data = self.data(preset, 'build', *args)
                self.assertEqual(data['currentLine'], 2)
                self.assertEqual(data['diagnostics'][1]['column'], 10)
                self.assertEqual(self.data(preset, 'build', *args, '--current-line', '1')['currentLine'], 1)

    def test_debug_accepts_source_alone_or_with_a_separate_log(self):
        args = ['--current-line', '2', '--breakpoints', '1,2,1', '--variable', 'x=a=b']
        source = 'x = 1\nprint(x)'
        direct = self.data('pycharm', 'debug', '--text', source, *args)
        paired = self.data('pycharm', 'debug', '--editor-text', source, '--lexer', 'python',
                           '--text', '\x1b[32mOK\x1b[0m', '--ansi', *args)
        self.assertEqual(direct['code'], paired['code'])
        self.assertIsNone(direct['console'])
        self.assertEqual(paired['console'][0][0]['text'], 'OK')
        self.assertEqual(paired['variables'], [{'name': 'x', 'value': 'a=b'}])
        self.assertEqual(paired['breakpoints'], [1, 2])
        with self.assertRaisesRegex(ValueError, 'outside the source'):
            self.data('pycharm', 'debug', '--text', 'short', *args)

    def test_register_watch_and_memory_data(self):
        self.assertEqual(self.data('keil', 'registers', '--register', 'R0=42')['registers'],
                         [{'name': 'R0', 'value': '42'}])
        self.assertEqual(self.data('keil', 'watch', '--text', 'x[0]=5')['variables'][0]['value'], '5')
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.data('keil', 'registers', '--text', 'R0=1\nR0=2')
        data = self.data('keil', 'memory', '--memory', '20000000: 41 42 ' + 'ff ' * 14 + '7e')
        self.assertEqual(data['memory'][0]['ascii'], 'AB' + '.' * 14)
        self.assertEqual(data['memory'][1], dict(address='0x20000010', bytes=['7E'], ascii='~'))
        for invalid in ('FFFFFFFF: 00 00', 'FFFFFFFF:', '2000: 1', '0x20000000: AB GG'):
            with self.subTest(value=invalid), self.assertRaisesRegex(ValueError, 'memory'):
                self.data('keil', 'memory', '--text', invalid)

    def test_interpreter_snapshot_needs_no_installed_environment(self):
        name = r'Z:\example\.venv\Scripts\python.exe'
        data = self.data('pycharm', 'interpreter', '--interpreter', name, '--text', 'requests 2.30 2.31\npip')
        self.assertEqual(data['interpreter'], name)
        self.assertEqual(data['packages'], [dict(name='requests', version='2.30', latest='2.31'),
                                            dict(name='pip', version='', latest='')])
        with self.assertRaisesRegex(ValueError, 'package'):
            self.data('pycharm', 'interpreter', '--text', 'a 1 2 3')
