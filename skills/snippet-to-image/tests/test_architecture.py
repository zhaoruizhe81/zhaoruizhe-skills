import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from scripts import snip
from scripts.apps.catalog import REGISTRY, VIEWS, app_name
from scripts.apps.registry import Registry, ViewSpec
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.output import numbered
from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.core.session import RenderSession
from scripts.engines.browser import Browser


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
        return path

    def test_cli_and_batch_share_a_typed_request(self):
        options = ['--app', 'xshell', '--command', 'pwd', '--box', '1']
        cli = self.plan(*options, '--u', 'student')
        self.assertEqual(cli, self.plan(*options, '--u=student'))
        batch = self.manifest([{'username': 'student', 'command': 'pwd', 'box': ['1'], 'output': 'image.png'}],
                              {'preset': 'xshell'})
        item = next(manifest_requests(batch, self.parser))
        self.assertEqual((item.origin('username'), item.origin('preset'), item.origin('frame')),
                         ('item', 'defaults', None))
        self.assertEqual(item.box, ('1',))
        self.assertEqual(replace(item, index=None, base=Path('.'), origins=cli.request.origins), cli.request)
        with self.assertRaises(FrozenInstanceError):
            cli.request.preset = 'cmd'
        with self.assertRaises(FrozenInstanceError):
            cli.frame = 'none'
        options = {a.dest for a in self.parser._actions} - {'help', '_file', '_json'}
        self.assertEqual(options, {f.name for f in fields(Request)} - {'origins', 'index', 'base'})
        self.assertEqual(options, set(self.parser.option_specs))

    def test_split_sql_and_option_validation_match_both_entry_points(self):
        path = self.root / 'test.sql'
        path.write_text('SELECT 1\nGO\nSELECT 2', encoding='utf-8')
        for preset in ('ssms', 'sqlserver', 'ssms18', 'ssms19', 'navicat'):
            for key in ('plain_text', 'decode_escapes'):
                with self.subTest(preset=preset, key=key):
                    flags = ['--app', preset, '--sql-file', str(path), '--' + key.replace('_', '-'),
                             '--output', str(self.root / 'image.png')]
                    job = dict(preset=preset, sql_file=path.name, output='image.png', **{key: True})
                    for requests in (read_requests(flags, self.parser),
                                     manifest_requests(self.manifest([job]), self.parser)):
                        if preset == 'navicat':
                            with self.assertRaises(ValueError):
                                list(make_plans(next(requests)))
                        else:
                            plans = make_plans(next(requests))
                            self.assertEqual([(p.statement, p.raw.strip()) for p in plans],
                                             [(1, 'SELECT 1'), (2, 'SELECT 2')])

    def test_registration_collisions_leave_other_entries_usable(self):
        registry = Registry()
        for app in ('a', 'b'):
            registry.add(ViewSpec(app, 'editor'))
        registry.application('a', default='editor', aliases=('aa',), versions={'a1': '1'},
                             suffixes=('.sample',), implicit=('editor',))
        for kwargs in (dict(aliases=('aa',)), dict(aliases=('b',)), dict(versions={'a1': '2'}),
                       dict(aliases=('bb',), versions={'bb': '2'}), dict(suffixes=('.sample',)),
                       dict(suffixes=('.x', '.x')), dict(implicit=('editor',)), dict(implicit=('other',))):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                registry.application('b', default='editor', **kwargs)
        with self.assertRaises(ValueError):
            registry.add(ViewSpec('aa', 'editor'))
        registry.application('b', default='editor', aliases=('bb',), suffixes=('.x',))
        self.assertEqual(registry.suffixes, {'.sample': 'a', '.x': 'b'})
        self.assertEqual(registry.versions, {'a1': '1'})

    def test_supported_and_rejected_views(self):
        for preset in self.parser.option_specs['preset'].choices:
            for view in {v for _, v in VIEWS}:
                with self.subTest(preset=preset, view=view):
                    args = ('--app', preset, '--view', view, '--text', 'OK')
                    key = (app_name(preset), view)
                    spec = REGISTRY.framed.get(key) or VIEWS.get(key)
                    if not spec:
                        with self.assertRaises(ValueError):
                            self.plan(*args)
                        continue
                    plan = self.plan(*args)
                    self.assertIs(plan.spec, spec)
                    expected_frame = 'workspace' if key in REGISTRY.framed else spec.log_frame or spec.frames[0]
                    self.assertEqual(plan.frame, expected_frame)
                    if key in REGISTRY.framed:
                        document = self.plan(*args, '--frame', 'none')
                        self.assertIs(document.spec, VIEWS[key])
                        self.assertEqual(document.frame, 'none')
                    if spec.template:
                        platform = 'linux' if spec.app == 'ubuntu' else 'windows'
                        self.assertEqual(plan.spec.platforms, (platform,))
                        self.assertEqual(plan.ui_os, platform)
                        for client in {'macos', 'linux', 'windows'} - {platform}:
                            with self.assertRaisesRegex(ValueError, f'{platform} only'):
                                self.plan(*args, '--ui-os', client)

    def test_terminal_and_client_are_independent(self):
        for system, prefix in [('linux', '[root@vm ~]#'), ('windows', r'PS C:\Users\root>'),
                               ('macos', 'root@vm ~ #')]:
            plan = self.plan('--app', 'xshell', '--ui-os', 'windows', '--os', system, '--tabs', 'vm',
                             '--username', 'root', '--command', 'pwd', '--frame', 'none')
            self.assertEqual((plan.ui_os, plan.system, plan.width, plan.font_size), ('windows', system, 1024, 16))
            self.assertEqual(plan.spec.template.configure(plan, clock=None)['panes'][0]['text'], prefix + ' pwd')
        terminal = ('--view', 'terminal', '--os', 'windows', '--command', 'dir', '--shell', 'cmd')
        remote = self.plan(*terminal, '--ui-os', 'macos', '--app', 'idea', '--frame', 'none')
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
        args = ('--input', str(path), '--app', 'pycharm', '--frame', 'none')
        self.assertIsNotNone(self.plan(*args).source.lexer)
        self.assertTrue(self.plan(*args, '--view', 'run').source.diagnostics)
        self.assertFalse(self.plan(*args, '--view', 'terminal').source.diagnostics)
        self.assertIsNone(self.plan(*args, '--view', 'terminal').source.lexer)
        color = ('--text', '\033[32mOK\033[0m')
        self.assertFalse(self.plan(*color, '--view', 'editor').source.ansi)
        self.assertTrue(self.plan(*color, '--view', 'terminal').source.ansi)
        for flags in [('--app', 'cmd', '--lexer', 'python'), ('--app', 'navicat', '--ansi'),
                      ('--app', 'cmd', '--mysql-table'), ('--theme', 'dark', '--mysql-table')]:
            self.assertIsNone(self.plan('--text', 'n\n1', '--frame', 'none', *flags).spec.template)

    def test_inferred_and_explicit_document_views_render_the_same_pixels(self):
        pairs = [(('--grid',), 'result', 'x,y\n1,2'), (('--structure',), 'structure', 'Field,Type\nid,int'),
                 (('--messages',), 'messages', 'Query OK'), (('--app', 'navicat'), 'editor', 'SELECT 1;'),
                 (('--app', 'pycharm'), 'run', 'ValueError: oops'),
                 (('--app', 'keil'), 'build', 'test.c: error: #65')]
        with contextlib.redirect_stdout(io.StringIO()), RenderSession() as session, \
                patch.object(Browser, 'screenshot', side_effect=AssertionError('unexpected window template')):
            for inferred, view, content in pairs:
                for layout in (False, True) if view in ('result', 'structure', 'messages') else (False,):
                    opts = ['--text', content]
                    if layout:
                        path = self.root / 'data.csv'
                        path.write_text(content, encoding='utf-8')
                        opts = ['--text', 'SELECT 1', '--layout', 'query-result', '--result', str(path)]
                    suffix = f'{view}-{layout}.png'
                    old, new = (self.root / (prefix + suffix) for prefix in ('old-', 'new-'))
                    style = inferred if inferred[0] == '--app' else ()
                    for args, target in [(inferred, old), ((*style, '--view', view), new)]:
                        request, = read_requests([*opts, *args, '--frame', 'none', '-o', str(target)], self.parser)
                        session.render(request)
                    self.assertEqual(old.read_bytes(), new.read_bytes(), (view, layout))
            self.assertEqual(len(session.gui.browser.contexts), 1)

    def test_incompatible_fields_rejected_before_launch(self):
        nav = ('--app', 'navicat', '--view', 'terminal')
        with patch.object(Browser, '_launch', side_effect=AssertionError), RenderSession() as session:
            for args in [(*nav, '--ansi'), (*nav, '--decode-escapes'), (*nav, '--os', 'windows'),
                         (*nav, '--rows', '5'), (*nav, '--text', '\x1b[31m'), (*nav, '--clock'),
                         (*nav, '--command', 'echo'), ('--view', 'editor', '--command', 'ls'),
                         ('--view', 'editor', '--ansi'), ('--view', 'terminal', '--lexer', 'python'),
                         ('--view', 'result', '--messages'), ('--view', 'editor', '--frame', 'session'),
                         ('--view', 'terminal', '--mysql-table', '--app', 'python-idle')]:
                request = next(read_requests(['--text', 'OK', '--output', str(self.root / 'a.png'), *args], self.parser))
                with self.subTest(args=args), self.assertRaises(ValueError):
                    session.render(request)
            self.assertFalse(session.output.written)

    def test_mixed_duplicate_stops_before_second_render(self):
        batch = self.manifest([{'output': 'a.png'}, {'preset': 'xshell', 'output': 'dir/../a.png'},
                               {'output': 'c.png'}], {'text': 'OK'})
        with patch.object(Browser, 'screenshot', side_effect=AssertionError), contextlib.redirect_stdout(io.StringIO()) as out, \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(snip.main(['batch', str(batch)]), 2)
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
            request = next(manifest_requests(self.manifest([job]), self.parser))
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
