import json
import tempfile
import unittest
from pathlib import Path

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


HERE = Path(__file__).resolve().parents[1]


def joined(lines):
    return '\n'.join(''.join(span['text'] for span in row) for row in lines)


class Eclipse(unittest.TestCase):
    def setUp(self):
        self.parser = make_parser()

    def config(self, *args):
        req = next(read_requests(['--app', 'eclipse', '--output', 'unused.png', *args], self.parser))
        plan = next(make_plans(req))
        self.assertEqual((plan.spec.engine, plan.ui_os), ('browser', 'windows'))
        return plan.spec.template.configure(plan)

    def test_default_editor_matches_package_declaration_and_ignores_literals(self):
        source = ('package school.exam;\r\n// class Wrong {\r\npublic class Test {\r\n'
                  '  private static final int LIMIT = 3;\r\n  public void print(String s, int n) {\r\n'
                  '    String name = "void fake() { HTML <b> }";\r\n  }\r\n}\r\n')
        cfg = self.config('--text', source, '--current-line', '6', '--project', 'Demo')
        self.assertEqual((cfg['view'], cfg['frame'], cfg['width'], cfg['tabs']),
                         ('editor', 'workspace', 1920, ['Test.java']))
        self.assertEqual([r['name'] for r in cfg['projectTree']],
                         ['JRE System Library [JavaSE-21]', 'src', 'school.exam', 'Test.java'])
        self.assertEqual([r['name'] for r in cfg['outline']],
                         ['school.exam', 'Test', 'LIMIT : int', 'print(String, int) : void'])
        self.assertTrue(all(cfg['outline'][2][k] for k in ('static', 'final', 'private')))
        self.assertTrue(cfg['outline'][-1]['selected'])
        self.assertEqual((cfg['folds'], cfg['methodRange']), ([5], [5, 7]))
        self.assertEqual(joined(cfg['code']), source.replace('\r', '').rstrip('\n'))
        self.assertIsNone(cfg['console'])

    def test_annotated_members_and_secondary_classes(self):
        source = ('public class Report {\n  @Flag(value={"a", "b"}) private int left = 1, right = 2;\n'
                  '  @SuppressWarnings("unused")\n  public <T> List<T> show(@Note("x") T value) {\n'
                  '    return List.of(value);\n  }\n}\nclass Helper {\n  void done() {}\n}')
        cfg = self.config('--view', 'debug', '--editor-text', source, '--current-line', '9')
        self.assertEqual(cfg['tabs'], ['Report.java'])
        self.assertEqual([r['name'] for r in cfg['outline']],
                         ['Report', 'left : int', 'right : int', 'show(T) : List<T>', 'Helper', 'done() : void'])
        self.assertEqual(cfg['debugStack'][-1], 'Helper.done() line: 9')

    def test_classic_java_style_and_tabs(self):
        source = 'class 示例 {\n\tvoid read() {\n\t\tint count = 1; // 条目\n\t}\n}'
        cfg = self.config('--v', 'editor', '--text', source, '--tabs', 'src/a/Test.java,src/b/Test.java',
                          '--active-tab', '2', '--breakpoints', '3')
        self.assertEqual(cfg['tabHints'], ['a', 'b'])
        self.assertEqual([r['path'] for r in cfg['projectTree'] if r['selected']], ['src/b/Test.java'])
        self.assertEqual(joined(cfg['code']), source)
        spans = {s['text']: s for row in cfg['code'] for s in row}
        self.assertTrue(spans['int']['bold'])
        self.assertEqual(spans['count']['fg'], '#6a3e3e')
        self.assertEqual(spans['// 条目']['fg'], '#3f7f5f')
        plain = self.config('--text', source, '--plain-text', '--frame', 'none')
        self.assertFalse(plain['outline'])
        self.assertEqual(joined(plain['code']), source)

    def test_real_workbench_data_and_debug_state(self):
        requests = manifest_requests(HERE / 'examples/eclipse.json', self.parser)
        configs = []
        for req in requests:
            plan = next(make_plans(req))
            configs.append(plan.spec.template.configure(plan))
        run, debug, editor, project, console = configs
        self.assertEqual(run['code'], debug['code'])
        self.assertEqual(run['currentLine'], 19)
        self.assertEqual(run['consoleTitle'], '<terminated> ScoreReport [Java Application]')
        self.assertEqual(joined(run['console']), joined(debug['console']) + '\nAverage: 89.25')
        self.assertEqual(debug['breakpoints'], [18])
        self.assertEqual(debug['methodRange'], [8, 20])
        self.assertEqual(debug['debugStack'][-1], 'ScoreReport.main(String[]) line: 18')
        self.assertEqual(debug['variables'][-1], {'name': 'sum', 'value': '357.0'})
        self.assertEqual(editor['tabs'], ['ScoreReport.java', 'Student.java'])
        self.assertEqual([n['name'] for n in project['projectTree'] if n['selected']], ['ScoreReport.java'])
        self.assertEqual(console['console'], run['console'])
        self.assertEqual(console['frame'], 'session')

    def test_ansi_console_and_source_are_independent(self):
        cfg = self.config('--view', 'run', '--editor-text', 'class A { String s = "\\n"; }',
                          '--ansi', '--text', r'\033[32mOK\033[0m C:\new\test', '--run-name', 'Tests')
        self.assertEqual(cfg['frame'], 'workspace')
        self.assertEqual(cfg['consoleTitle'], 'Tests [Java Application]')
        self.assertIn(r'"\n"', joined(cfg['code']))
        self.assertEqual(joined(cfg['console']), r'OK C:\new\test')
        self.assertNotEqual(cfg['console'][0][0]['fg'], cfg['console'][0][-1]['fg'])
        cfg = self.config('--view', 'debug', '--editor-text', 'class A {}', '--variable', 'data=a,b=c')
        self.assertEqual(cfg['variables'], [dict(name='data', value='a,b=c')])
        self.assertEqual(joined(cfg['console']), '')
        self.assertNotIn('Suspended', str(cfg['debugStack']))

    def test_flat_java_packages_default_package_maven_and_collapsed_nodes(self):
        tree = ['src/main/java/Entry.java', 'src/main/java/a/b/Main.java', 'src/main/java/a/b/io/Read.java',
                'src/test/java/a/b/Test.java', 'pom.xml', dict(path='out/', expanded=False, children=['Entry.class'])]
        cfg = self.config('--view', 'project', '--text', json.dumps(tree))
        rows = cfg['projectTree']
        self.assertEqual([r['name'] for r in rows if r['kind'] == 'source'], ['src/main/java', 'src/test/java'])
        self.assertEqual([r['name'] for r in rows if r['kind'] == 'package'],
                         ['(default package)', 'a.b', 'a.b.io', 'a.b'])
        self.assertTrue(all(r['depth'] == 2 for r in rows if r['kind'] == 'package'))
        self.assertNotIn('Entry.class', str(rows))
        self.assertTrue(cfg['rootSelected'])
        self.assertEqual((cfg['frame'], cfg['width']), ('session', 480))
        self.assertEqual(rows[-1]['kind'], 'maven')
        with self.assertRaisesRegex(ValueError, 'collapsed'):
            self.config('--view', 'project', '--text', '[{"path":"src/","expanded":false},'
                        '{"path":"src/p/A.java","selected":true}]')

    def test_v2_variables_cleared_when_source_context_changes(self):
        defaults = dict(preset='eclipse', view='debug', editor_text='class A {\n}', current_line=1,
                        variable=['a=1', 'data=x=y'], project='First')
        changes = [{}, dict(editor_text='class B {}'), dict(current_line=2), dict(project='Next'),
                   dict(frame='session'), dict(view='run'), dict(editor_text='class B {}', variable='b=2')]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'batch.json'
            items = [dict(output=f'{i}.png', **item) for i, item in enumerate(changes)]
            path.write_text(json.dumps(dict(version=2, defaults=defaults, items=items)), encoding='utf8')
            requests = list(manifest_requests(path, self.parser))
        self.assertEqual([req.variable for req in requests], [('a=1', 'data=x=y'), (), (), (), (), (), ('b=2',)])
        for req in requests:
            plan = next(make_plans(req))
            plan.spec.template.configure(plan)

    def test_reject_mismatched_options(self):
        for args in [('--ansi',), ('--ui-os', 'linux'), ('--os', 'windows'), ('--command', 'java Main'),
                     ('--view', 'terminal'), ('--view', 'run', '--variable', 'x=3'),
                     ('--view', 'debug', '--variable', 'x=3'), ('--view', 'run', '--frame', 'workspace'),
                     ('--view', 'debug', '--editor-text', 'x', '--variable', 'x=1', '--variable', 'x=2'),
                     ('--view', 'debug', '--editor-text', 'x', '--variable', 'value'),
                     ('--view', 'debug', '--editor-text', 'x', '--variable', 'x=1\ny=2'),
                     ('--width', '479'), ('--frame', 'session', '--project-tree', 'src/Main.java')]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.config('--text', 'x', *args)
