import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from scripts.core.session import RenderSession
from scripts.engines.browser import Browser


def content(rows):
    return '\n'.join(''.join(part['text'] for part in row) for row in rows)


class Workspaces(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.parser = make_parser()

    def file(self, name, text):
        path = self.root / name
        path.write_text(text, encoding='utf-8')
        return str(path)

    def request(self, *args):
        return next(read_requests([*args, '--output', str(self.root / 'result.png')], self.parser))

    def batch(self, defaults, *items):
        data = {'version': 2, 'defaults': defaults, 'items': items}
        path = self.file('batch.json', json.dumps(data))
        return list(manifest_requests(Path(path), self.parser))

    def config(self, *args):
        plan = next(make_plans(self.request(*args)))
        return plan.spec.template.configure(plan)

    def test_framed_editor_defaults_to_workspace_and_is_windows_only(self):
        for preset in ('idea', 'navicat', 'navicat-dark'):
            args = ('--view', 'editor', '--app', preset, '--text', 'x')
            self.assertEqual(next(make_plans(self.request(*args))).frame, 'workspace')
            for frame in ('none', 'session', 'workspace'):
                with self.subTest(preset=preset, frame=frame):
                    plan = next(make_plans(self.request(*args, '--frame', frame)))
                    self.assertEqual(plan.spec.engine, 'browser')
                    self.assertEqual(plan.spec.template is None, frame == 'none')
                    if frame == 'none':
                        continue
                    config = plan.spec.template.configure(plan)
                    self.assertEqual(content(config['code']), 'x')
                    self.assertFalse(config.get('console') or config.get('results'))
                    for platform in ('macos', 'linux'):
                        with self.assertRaisesRegex(ValueError, 'windows only'):
                            next(make_plans(self.request(*args, '--frame', frame, '--ui-os', platform)))

    def test_multi_result_and_numbered_queries_are_distinct(self):
        sql = self.file('班级.sql', 'SELECT 1;\nSELECT 2;')
        a = self.file('a.csv', 'id,score\n1,99.00\n2,NULL')
        b = self.file('b.json', '[{"mean": 98.250}]')
        args = ('--view', 'query', '--result', a, '--result', b)
        cfg = self.config(*args, '--input', sql, '--active-result', '2', '--select-cell', '1,1')
        self.assertEqual(cfg['tabs'], ['班级'])
        self.assertEqual((cfg['frame'], cfg['activeResult']), ('workspace', 2))
        self.assertEqual(content(cfg['code']), 'SELECT 1;\nSELECT 2;')
        first, second = cfg['results']
        self.assertEqual(first['rows'], [['1', '99.00'], ['2', None]])
        self.assertIsNone(first['selected'])
        self.assertEqual(second, dict(headers=['mean'], rows=[['98.250']], numeric=[True], selected=(1, 1)))
        plans = list(make_plans(self.request(*args, '--sql-file', sql)))
        self.assertEqual([(p.statement, p.results) for p in plans], [(1, (Path(a),)), (2, (Path(b),))])
        self.assertTrue(all(len(p.spec.template.configure(p)['results']) == 1 for p in plans))
        with self.assertRaisesRegex(ValueError, 'each of 2 statements'):
            self.config('--view', 'query', '--sql-file', sql, '--result', a)

    def test_idea_runnable_lines_breakpoints_and_ansi(self):
        source = '// class Other { void main() {} }\r\nclass Main {\r\n  public static void main(String[] args) {}\r\n}\r\n'
        cfg = self.config('--app', 'idea', '--view', 'debug', '--editor-text', source,
                          '--lexer', 'java', '--current-line', '3', '--breakpoints', '2,3,3',
                          '--tabs', 'Helper.java,Main.java', '--active-tab', '2', '--text',
                          'wait\r\033[2K\033[32mOK\033[0m\nC:\\new\\test', '--ansi')
        self.assertEqual(content(cfg['code']), source.replace('\r', '').rstrip('\n'))
        self.assertEqual((cfg['runLines'], cfg['currentLine'], cfg['breakpoints']), ([2, 3], 3, [2, 3]))
        self.assertEqual((cfg['runName'], cfg['activeTab']), ('Main', 2))
        self.assertEqual(content(cfg['console']), 'OK\nC:\\new\\test')
        self.assertEqual(cfg['console'][0][0]['fg'], '#5c962c')
        standalone = self.config('--app', 'idea', '--view', 'run', '--text', 'hello', '--run-name', 'App')
        self.assertIsNone(standalone['code'])
        self.assertEqual(content(standalone['console']), 'hello')
        self.assertEqual(standalone['runName'], 'App')

    def test_debug_before_first_output(self):
        cfg = self.config('--app', 'idea', '--view', 'debug', '--editor-text', 'class Main {}',
                          '--current-line', '1', '--breakpoints', '1')
        self.assertEqual(content(cfg['console']), '')
        self.assertEqual(cfg['currentLine'], 1)
        self.assertEqual(content(cfg['code']), 'class Main {}')

    def test_query_cli_matches_v2(self):
        self.file('a.tsv', 'id\tname\n1\tAlice')
        text = r'SELECT *\nFROM people;'
        for layout in (None, 'query-result'):
            options = dict(text=text, result=['a.tsv'], decode_escapes=True, plain_text=True,
                           tables=['people', 'classes'], database='school', output='out.png', layout=layout)
            item, = self.batch({'view': 'query', 'tabs': ['one', 'two'], 'active_tab': 2}, options)
            plan = next(make_plans(item))
            cfg = plan.spec.template.configure(plan)
            self.assertEqual(cfg, self.config('--view', 'query', '--text', text, '--result', str(self.root / 'a.tsv'),
                                             '--decode-escapes', '--plain-text', '--tables', 'people,classes',
                                             '--database', 'school', '--tabs', 'one,two', '--active-tab', '2',
                                             *(['--layout', layout] if layout else [])))
            self.assertEqual(content(cfg['code']), 'SELECT *\nFROM people;')

    def test_transcript_and_source_are_independent_in_batch(self):
        self.file('App.java', 'class App {\n}\n')
        defaults = dict(preset='idea', view='debug', editor_input='App.java', lexer='java',
                        text=r'\033[32mOK\033[0m', breakpoints=[1, 2], current_line=2, output='app.png')
        first, second, third = self.batch(defaults, {'ansi': True}, {'editor_text': 'class B {}'},
                                          {'editor_input': None, 'text': 'new log'})
        self.assertEqual(first.editor_input, self.root / 'App.java')
        self.assertEqual((first.origin('lexer'), first.lexer, first.ansi), ('defaults', 'java', True))
        self.assertEqual(first.breakpoints, '1,2')
        self.assertEqual((second.editor_input, second.current_line, second.breakpoints), (None, None, None))
        self.assertEqual((third.editor_input, third.lexer, third.current_line), (None, None, None))
        with self.assertRaisesRegex(ValueError, 'defaults.editor_input'):
            self.batch(defaults, {'preset': 'xshell'})

    def test_styles_do_not_mix_editor_tabs_with_terminal_tabs(self):
        defaults = dict(preset='xshell', tabs=['vm1', 'vm2'], active_tab=2, text='x')
        query, run = self.batch(defaults, dict(preset='navicat', view='query'), dict(preset='idea', view='run'))
        for request in (query, run):
            self.assertIsNone(request.tabs)
            self.assertIsNone(request.active_tab)
        item, = self.batch({'tabs': ['A', 'B'], 'active_tab': 2}, {'preset': 'idea', 'view': 'editor', 'frame': 'session'})
        self.assertEqual((item.tabs, item.active_tab), ('A,B', 2))
        defaults = dict(view='query', text='SELECT 1', result=['one.csv', 'two.csv'], active_result=2, select_cell='3,1')
        item, = self.batch(defaults, {'result': 'new.csv'})
        self.assertEqual((item.active_result, item.select_cell), (None, None))
        first, second = self.batch(defaults, {'active_result': 1}, {'active_result': 1, 'select_cell': '1,1'})
        self.assertEqual((first.select_cell, second.select_cell), (None, '1,1'))
        with self.assertRaisesRegex(ValueError, 'defaults.result'):
            self.batch(defaults, {'text': 'SELECT 2'})

    def test_bad_fields_stop_before_chromium(self):
        result = self.file('grid.csv', 'id\n1')
        nav = ('--view', 'query', '--text', 'SELECT 1')
        idea = ('--app', 'idea', '--view', 'debug', '--text', 'ok')
        cases = [(*nav, '--width', '639'), (*nav, '--active-result', '1'), (*nav, '--tables', 'a,,b'),
                 (*nav, '--select-cell', '1,1'), (*nav, '--breakpoints', '1'), (*nav, '--ansi'),
                 (*nav, '--result', result, '--select-cell', '2,1'), (*nav, '--active-tab', '0'),
                 (*idea, '--width', '479'), (*idea, '--current-line', '1'), (*idea, '--lexer', 'java'),
                 (*idea, '--editor-text', 'code', '--current-line', '2'), (*idea, '--os', 'windows'),
                 (*idea, '--editor-text', 'code', '--breakpoints', '1,0'), (*idea, '--connection', 'a'),
                 (*idea, '--run-name', 'x\ny'), (*idea, '--editor-text', 'code', '--breakpoints', '2')]
        with patch.object(Browser, '_launch', side_effect=AssertionError), RenderSession() as session:
            for args in cases:
                with self.subTest(args=args), self.assertRaises(ValueError):
                    session.render(self.request(*args))
            self.assertFalse(session.output.written)

    def test_declared_active_tab_aliases(self):
        for prefix in ('--ac', '--act', '--acti', '--activ', '--active', '--active-'):
            req = self.request('--app=xshell', '--co', 'pwd', '--tabs', 'one,two', prefix, '2')
            self.assertEqual((req.preset, req.command, req.active_tab), ('xshell', 'pwd', 2))
        with self.assertRaisesRegex(ValueError, '--active-t'):
            self.request('--app=xshell', '--co', 'pwd', '--tabs', 'one,two', '--active-t', '2')
