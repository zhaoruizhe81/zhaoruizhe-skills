import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from scripts.apps.catalog import VIEWS, has_view
from scripts.core.output import numbered
from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.core.session import RenderSession
from scripts.engines.browser import Browser
from scripts.presets import PRESETS
from scripts.render_snippet import main, make_parser, read_requests


class Plans(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.parser = make_parser()

    def plan(self, *args):
        request = next(read_requests([*args, '--output', str(self.root / 'image.png')], self.parser))
        return next(make_plans(request))

    def manifest(self, items, defaults=None):
        path = self.root / 'jobs.json'
        path.write_text(json.dumps({'version': 2, 'defaults': defaults or {}, 'items': items}), encoding='utf-8')
        return f'--batch={path}'

    def test_cli_and_batch_share_a_typed_request(self):
        options = ['--preset', 'xshell', '--command', 'pwd', '--box', '1']
        cli = self.plan(*options, '--u', 'student')
        self.assertEqual(cli, self.plan(*options, '--u=student'))
        batch = self.manifest([{'username': 'student', 'command': 'pwd', 'box': ['1'], 'output': 'image.png'}],
                              {'preset': 'xshell'})
        item = next(read_requests([batch], self.parser))
        self.assertEqual((item.origin('username'), item.origin('preset'), item.origin('frame')),
                         ('item', 'defaults', None))
        self.assertEqual(item.box, ('1',))
        self.assertEqual(replace(item, index=None, base=Path('.'), origins=cli.request.origins), cli.request)
        with self.assertRaises(FrozenInstanceError):
            cli.request.preset = 'cmd'
        with self.assertRaises(FrozenInstanceError):
            cli.frame = 'none'
        options = {a.dest for a in self.parser._actions} - {'help', 'batch'}
        self.assertEqual(options, {f.name for f in fields(Request)} - {'origins', 'index', 'base'})
        self.assertEqual(len(options), 86)

    def test_supported_and_rejected_views(self):
        browser_apps = ('vmware', 'vm', 'wireshark', 'eclipse', 'jupyter', 'doubao', 'jimeng', 'haimian', 'deepseek', 'kimi', 'coze',
                        'qwen', 'yuanbao', 'wenxin', 'xinghuo', 'bailian', 'wanxiang', 'kling', 'hadoop', 'spark', 'ensp',
                        'packet-tracer', 'pt', 'cisco', 'windows-server', 'winserver', 'server',
                        'windows-client', 'windows', 'win10', 'win11', 'ssms', 'sqlserver', 'ssms18', 'ssms19',
                        'access', 'msaccess')
        for preset in (*PRESETS, 'xshell', *browser_apps):
            for view in {v for _, v in VIEWS}:
                with self.subTest(preset=preset, view=view):
                    args = ('--preset', preset, '--view', view, '--text', 'OK')
                    if not has_view(preset, view):
                        with self.assertRaises(ValueError):
                            self.plan(*args)
                        continue
                    plan = self.plan(*args)
                    gui = ((preset in ('xshell', 'navicat', 'navicat-dark') and view == 'terminal')
                           or (preset == 'idea' and view in ('run', 'debug', 'project')) or view == 'query'
                           or preset in browser_apps)
                    frame = 'none'
                    if preset in ('hadoop', 'spark', 'ensp', 'packet-tracer', 'pt', 'cisco',
                                  'windows-server', 'winserver', 'server', 'windows-client', 'windows', 'win10', 'win11',
                                  'ssms', 'sqlserver', 'ssms18', 'ssms19', 'access', 'msaccess'):
                        frame = 'workspace'
                    elif preset in ('vmware', 'vm'):
                        frame = 'session' if view == 'settings' else 'workspace'
                    elif preset == 'eclipse':
                        frame = 'workspace' if view == 'editor' else 'session'
                    elif preset == 'xshell' or (preset == 'idea' and view in ('run', 'debug')):
                        frame = 'session'
                    elif view in ('packets', 'query', 'notebook', 'chat', 'image', 'video', 'custom', 'agent', 'workflow', 'knowledge'):
                        frame = 'workspace'
                    self.assertEqual(plan.spec.view, view)
                    self.assertEqual(plan.spec.engine, 'browser' if gui else 'pillow')
                    self.assertEqual(plan.frame, frame)
                    if gui:
                        self.assertEqual(plan.spec.platforms, ('windows',))
                        self.assertEqual(plan.ui_os, 'windows')
                        for client in ('macos', 'linux'):
                            with self.assertRaisesRegex(ValueError, 'windows only'):
                                self.plan(*args, '--ui-os', client)

    def test_terminal_and_client_are_independent(self):
        for system, prefix in [('linux', '[root@vm ~]#'), ('windows', r'PS C:\Users\root>'),
                               ('macos', 'root@vm ~ #')]:
            plan = self.plan('--preset', 'xshell', '--ui-os', 'windows', '--os', system, '--tabs', 'vm',
                             '--username', 'root', '--command', 'pwd', '--frame', 'none')
            self.assertEqual((plan.ui_os, plan.system, plan.width, plan.font_size), ('windows', system, 1024, 16))
            self.assertEqual(plan.spec.template.configure(plan, clock=None)['panes'][0]['text'], prefix + ' pwd')
        terminal = ('--view', 'terminal', '--os', 'windows', '--command', 'dir', '--shell', 'cmd')
        remote = self.plan(*terminal, '--ui-os', 'macos', '--preset', 'idea')
        self.assertEqual((remote.ui_os, remote.system, remote.prompt), ('macos', 'windows', r'C:\Users\admin>dir'))
        self.assertEqual(self.plan(*terminal, '--ui-os', 'linux').preset, 'ubuntu')
        self.assertEqual(self.plan(*terminal).preset, 'cmd')
        with self.assertRaisesRegex(ValueError, 'infer OS'):
            self.plan('--ui-os', 'windows', '--command', 'pwd')
        log = 'real@server:/srv$ pwd\n/srv'
        self.assertEqual(self.plan('--ui-os', 'windows', '--os', 'linux', '--text', log).source.text, log)

    def test_explicit_views_override_filename_detection(self):
        path = self.root / 'error.py'
        path.write_text('ValueError: oops', encoding='utf-8')
        args = ('--input', str(path), '--preset', 'pycharm')
        self.assertIsNotNone(self.plan(*args).source.lexer)
        self.assertTrue(self.plan(*args, '--view', 'run').source.diagnostics)
        self.assertFalse(self.plan(*args, '--view', 'terminal').source.diagnostics)
        self.assertIsNone(self.plan(*args, '--view', 'terminal').source.lexer)
        color = ('--text', '\033[32mOK\033[0m')
        self.assertFalse(self.plan(*color, '--view', 'editor').source.ansi)
        self.assertTrue(self.plan(*color, '--view', 'terminal').source.ansi)
        for flags in [('--preset', 'cmd', '--lexer', 'python'), ('--preset', 'navicat', '--ansi'),
                      ('--preset', 'cmd', '--mysql-table'), ('--theme', 'dark', '--mysql-table')]:
            self.assertEqual(self.plan('--text', 'n\n1', *flags).spec.engine, 'pillow')

    def test_legacy_and_explicit_views_render_the_same_pixels(self):
        pairs = [(('--grid',), 'result', 'x,y\n1,2'), (('--structure',), 'structure', 'Field,Type\nid,int'),
                 (('--messages',), 'messages', 'Query OK'), (('--preset', 'navicat'), 'editor', 'SELECT 1;'),
                 (('--preset', 'pycharm'), 'run', 'ValueError: oops'),
                 (('--preset', 'keil'), 'build', 'test.c: error: #65')]
        with contextlib.redirect_stdout(io.StringIO()), patch.object(Browser, '_launch', side_effect=AssertionError):
            for legacy, view, content in pairs:
                for layout in (False, True) if view in ('result', 'structure', 'messages') else (False,):
                    opts = ['--text', content]
                    if layout:
                        path = self.root / 'data.csv'
                        path.write_text(content, encoding='utf-8')
                        opts = ['--text', 'SELECT 1', '--layout', 'query-result', '--result', str(path)]
                    old, new = (self.root / name for name in ('old.png', 'new.png'))
                    main([*opts, *legacy, '--output', str(old)])
                    style = legacy if legacy[0] == '--preset' else ()
                    main([*opts, *style, '--view', view, '--frame', 'none', '--output', str(new)])
                    self.assertEqual(old.read_bytes(), new.read_bytes(), (view, layout))

    def test_incompatible_fields_rejected_before_launch(self):
        nav = ('--preset', 'navicat', '--view', 'terminal')
        with patch.object(Browser, '_launch', side_effect=AssertionError), RenderSession() as session:
            for args in [(*nav, '--ansi'), (*nav, '--decode-escapes'), (*nav, '--os', 'windows'),
                         (*nav, '--rows', '5'), (*nav, '--text', '\x1b[31m'), (*nav, '--clock'),
                         (*nav, '--command', 'echo'), ('--view', 'editor', '--command', 'ls'),
                         ('--view', 'editor', '--ansi'), ('--view', 'terminal', '--lexer', 'python'),
                         ('--view', 'result', '--messages'), ('--view', 'editor', '--frame', 'session'),
                         ('--view', 'terminal', '--mysql-table', '--preset', 'python-idle')]:
                request = next(read_requests(['--text', 'OK', '--output', str(self.root / 'a.png'), *args], self.parser))
                with self.subTest(args=args), self.assertRaises(ValueError):
                    session.render(request)
            self.assertFalse(session.output.written)

    def test_cross_engine_duplicate_stops_before_browser(self):
        batch = self.manifest([{'output': 'a.png'}, {'preset': 'xshell', 'output': 'dir/../a.png'},
                               {'output': 'c.png'}], {'text': 'OK'})
        with patch.object(Browser, '_launch', side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as failure:
            main([batch])
        self.assertEqual(failure.exception.code, 2)
        self.assertIn('item 2: duplicate batch output', err.getvalue())
        self.assertEqual(out.getvalue().splitlines(), [f'Rendered {self.root / "a.png"}'])
        self.assertFalse((self.root / 'c.png').exists())

    def test_numbering_and_partial_failure(self):
        self.assertEqual(numbered(Path('file.name.PNG'), 987, 1001), Path('file.name-987-1001.PNG'))
        (self.root / 'q.sql').write_text('SELECT 1; SELECT 2;', encoding='utf-8')
        (self.root / 'a.csv').write_text('id\n1\n2', encoding='utf-8')
        job = {'sql_file': 'q.sql', 'layout': 'query-result', 'result': ['a.csv', 'missing.csv'],
               'split_lines': 1, 'output': 'q.PNG', 'dpi': 144}
        with contextlib.redirect_stdout(io.StringIO()) as out, RenderSession() as session:
            request = next(read_requests([self.manifest([job])], self.parser))
            with self.assertRaisesRegex(ValueError, 'item 1: statement 2: .*missing.csv'):
                session.render(request)
            paths = [self.root / f'q-001-{i:03}.PNG' for i in (1, 2)]
            self.assertEqual(session.output.written, {p.resolve() for p in paths})
            self.assertEqual(out.getvalue().splitlines(), [f'Rendered {p}' for p in paths])
            for path in paths:
                with Image.open(path) as image:
                    self.assertAlmostEqual(image.info['dpi'][0], 144, delta=.02)

    def test_output_failure_closes_image_without_reserving_the_path(self):
        plan = self.plan('--text', 'ok', '--split-lines', '1')
        with RenderSession() as session, contextlib.redirect_stdout(io.StringIO()) as out:
            with patch.object(Image.Image, 'save', side_effect=OSError('disk full')), \
                    self.assertRaisesRegex(ValueError, 'page 1: disk full'):
                session.render(plan.request)
            self.assertFalse(out.getvalue())
            self.assertFalse(session.output.written)
            session.render(plan.request)
            self.assertTrue((self.root / 'image-001.png').exists())
