import json
import tempfile
import unittest
from pathlib import Path

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


class IdeaProject(unittest.TestCase):
    def setUp(self):
        self.parser = make_parser()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def config(self, *args, view='editor', frame='workspace'):
        argv = ['--app', 'idea', '--view', view, '--frame', frame, '--output', 'out.png',
                '--text', 'class Main {}', *args]
        plan = next(make_plans(next(read_requests(argv, self.parser))))
        return plan.spec.template.configure(plan)

    def project(self, *args):
        argv = ['--app', 'idea', '--view', 'project', '--output', 'tree.png', *args]
        plan = next(make_plans(next(read_requests(argv, self.parser))))
        return plan.spec.template.configure(plan)

    def batch(self, defaults, *items):
        path = self.root / 'manifest.json'
        path.write_text(json.dumps(dict(version=2, defaults=defaults, items=items)), encoding='utf-8')
        return list(manifest_requests(path, self.parser))

    def test_windows_root_shared_parents_and_same_name_tabs(self):
        cfg = self.config('--project', r'D:\代码\Demo', '--tabs',
                          r'D:\代码\Demo\src\one\app\Main.java,src/two/app/Main.java,README.md',
                          '--active-tab', '2', '--project-tree', '.idea/', '--project-tree', 'out\\',
                          '--project-tree', 'src/one/app/Main.java', '--project-tree', 'SRC/one/app/Util.java')
        self.assertEqual((cfg['project'], cfg['projectPath']), ('Demo', r'D:\代码\Demo'))
        self.assertEqual(cfg['tabs'], ['Main.java', 'Main.java', 'README.md'])
        self.assertEqual(cfg['tabHints'], ['one/app', 'two/app', ''])
        self.assertEqual(cfg['runName'], 'Main')
        rows = cfg['projectTree']
        self.assertEqual([r['path'] for r in rows if r['selected']], ['src/two/app/Main.java'])
        self.assertEqual([r['name'] for r in rows if r['depth'] == 1], ['.idea', 'out', 'src', 'README.md'])
        self.assertEqual([r['kind'] for r in rows[:4]], ['folder', 'excluded', 'source', 'package'])
        self.assertEqual([r['expanded'] for r in rows[:4]], [False, False, True, True])
        self.assertEqual(sum(r['name'] == 'Main.java' for r in rows), 2)
        self.assertEqual(next(r['depth'] for r in rows if r['selected']), 4)

    def test_only_relative_tabs_and_no_sidebar_in_session(self):
        paths = ('--tabs', 'Main.java,src/Main.java,src/sub/Helper.java', '--active-tab', '2')
        cfg = self.config(*paths)
        self.assertEqual(cfg['tabHints'], ['./', 'src', ''])
        self.assertEqual([r['path'] for r in cfg['projectTree']],
                         ['src', 'src/sub', 'src/sub/Helper.java', 'src/Main.java', 'Main.java'])
        session = self.config(*paths, frame='session')
        self.assertNotIn('projectTree', session)
        self.assertEqual(session['tabs'], cfg['tabs'])
        self.assertNotIn('projectTree', self.config('--tabs', 'One.java,Two.java'))

    def test_tree_is_separate_from_open_tabs_and_never_read(self):
        flags = ('--project-tree', 'src/main/java/测试/Main.java', '--project-tree', 'src/test/java/Test.java',
                 '--project-tree', 'src/main/resources/不存在.properties')
        cfg = self.config(*flags, '--editor-text', 'class Main {}', view='run')
        self.assertEqual(cfg['tabs'], ['Main.java'])
        rows = {r['path']: r for r in cfg['projectTree']}
        self.assertTrue(rows['src/main/java/测试/Main.java']['selected'])
        self.assertEqual(rows['src/test/java']['kind'], 'test')
        self.assertEqual(rows['src/main/resources']['kind'], 'folder')
        self.assertIn('src/main/resources/不存在.properties', rows)
        self.assertNotIn('Main.java', rows)

    def test_inferred_source_and_explicit_batch_paths(self):
        root = self.root / 'src' / 'demo'
        root.mkdir(parents=True)
        (root / 'Main.java').write_text('class Main {}', encoding='utf-8')
        (root / 'Unrelated.java').touch()
        defaults = dict(preset='idea', view='editor', frame='workspace', input='src/demo/Main.java', output='x.png')
        tree = ['src/demo/Main.java', 'test/Main.java']
        for req in self.batch(defaults, {}, {'project_tree': tree}, {'project_tree': 'README.md'}):
            plan = next(make_plans(req))
            cfg = plan.spec.template.configure(plan)
            self.assertEqual([r['path'] for r in cfg['projectTree'] if r['selected']], ['src/demo/Main.java'])
            self.assertNotIn('Unrelated', str(cfg))
            self.assertNotIn(str(self.root), str(cfg))

    def test_tree_inheritance_and_declared_project_aliases(self):
        defaults = dict(preset='idea', view='editor', frame='workspace', text='x', project='A',
                        project_tree=['src/Main.java', 'tests/'])
        jobs = self.batch(defaults, {}, {'project_tree': None}, {'project': 'B'}, {'frame': 'session'},
                          {'preset': 'navicat', 'view': 'query'}, {'project_tree': ['new/']})
        self.assertEqual([job.project_tree for job in jobs],
                         [('src/Main.java', 'tests/'), (), (), (), (), ('new/',)])
        for option in ('--pro', '--proj', '--proje', '--projec', '--project'):
            self.assertEqual(self.config(option, 'Demo')['project'], 'Demo')
        for value in ([], [False], ['\n'], ['ok', '']):
            with self.assertRaisesRegex(ValueError, 'item.project_tree'):
                self.batch(defaults, {'project_tree': value})

    def test_invalid_or_ambiguous_project_metadata(self):
        for args in (('--project-tree', 'src', '--tabs', 'src/Main.java'),
                     ('--project-tree', 'file/', '--tabs', 'file'), ('--tabs', 'src/'),
                     ('--tabs', '../Main.java'), ('--project-tree', '.'),
                     ('--project', r'D:\Code\Demo', '--tabs', r'D:\Code\Other\Main.java'),
                     ('--project-tree', 'a/Main.java', '--project-tree', 'b/Main.java')):
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, '--project-tree|--tabs'):
                self.config(*args)
        with self.assertRaisesRegex(ValueError, 'workspace'):
            self.config('--project-tree', 'src/', frame='session')
        with self.assertRaisesRegex(ValueError, 'editor-input'):
            self.config('--project-tree', 'src/', view='debug')

    def test_standalone_paths_and_compact_packages(self):
        paths = [r'src\main\java\com\example\app\controller\Main.java',
                 'src/main/java/com/example/app/service/', 'src/main/resources/', 'src/test/', 'pom.xml']
        repeated = self.project(*(arg for path in paths for arg in ('--project-tree', path)))
        self.assertEqual(self.project('--text', '\r\n'.join(paths)), repeated)
        rows = repeated['projectTree']
        self.assertEqual([r['name'] for r in rows],
                         ['src', 'main', 'java', 'com.example.app', 'controller', 'Main.java',
                          'service', 'resources', 'test', 'pom.xml'])
        self.assertEqual([r['kind'] for r in rows[:4]], ['folder', 'folder', 'source', 'package'])
        self.assertEqual(rows[3]['path'], 'src/main/java/com/example/app')
        self.assertEqual(rows[5]['depth'], 6)
        self.assertEqual(rows[-1]['kind'], 'maven')
        self.assertTrue(repeated['rootSelected'])
        self.assertIsNone(repeated['code'])
        self.assertNotIn('tabs', repeated)

    def test_module_state_collapsed_folders_and_selection(self):
        root = '~/Desktop/project/S/个人财务管理系统'
        tree = [{'path': '.idea/', 'status': 'ignored'},
                {'path': 'backend', 'module': 'personal-finance-system', 'children': [
                    {'path': 'src/main/java/com/finance', 'children': [
                        {'path': 'dto', 'expanded': False, 'children': ['Hidden.java']},
                        {'path': 'api/Stats.java', 'selected': True, 'status': 'modified'}]}, 'pom.xml']}]
        source = self.root / '项目.json'
        source.write_text(json.dumps(tree, ensure_ascii=False), encoding='utf-8-sig')
        cfg = self.project('--project', root, '--input', str(source))
        self.assertEqual((cfg['project'], cfg['projectPath']), ('个人财务管理系统', root))
        self.assertFalse(cfg['rootSelected'])
        rows = {row['name']: row for row in cfg['projectTree']}
        self.assertEqual(rows['backend']['module'], 'personal-finance-system')
        self.assertEqual(rows['backend']['kind'], 'module')
        self.assertEqual(rows['.idea']['status'], 'ignored')
        self.assertFalse(rows['dto']['expanded'])
        self.assertNotIn('Hidden.java', rows)
        self.assertEqual([r['name'] for r in rows.values() if r['selected']], ['Stats.java'])
        self.assertEqual(rows['Stats.java']['status'], 'modified')
        self.assertEqual(rows['Stats.java']['path'], 'backend/src/main/java/com/finance/api/Stats.java')
        req, = self.batch(dict(preset='idea', project=root, view='project', output='x.png'), {'project_tree': tree})
        plan = next(make_plans(req))
        self.assertEqual(plan.spec.template.configure(plan), cfg)

    def test_tree_and_editor_do_not_inherit_wrong_input(self):
        defaults = dict(preset='idea', view='editor', frame='workspace', lexer='java', text='class App {}',
                        project_tree=[{'path': 'src/App.java', 'status': 'added'}], tabs=['src/App.java'],
                        output='x.png')
        sidebar, workspace = self.batch(defaults, {'view': 'project'}, {})
        self.assertIsNone(sidebar.text)
        self.assertIsNone(sidebar.lexer)
        self.assertIsNone(sidebar.tabs)
        for req in (sidebar, workspace):
            plan = next(make_plans(req))
            self.assertEqual(plan.spec.template.configure(plan)['projectTree'][1]['status'], 'added')
        defaults = dict(preset='idea', view='project', input='tree.json')
        replaced, editor = self.batch(defaults, {'project_tree': 'src/'}, {'view': 'editor', 'text': 'class A {}'})
        self.assertIsNone(replaced.input)
        self.assertIsNone(editor.input)
        terminal, = self.batch(defaults, {'preset': 'cmd', 'command': 'dir'})
        self.assertIsNone(terminal.input)
        run = dict(preset='idea', view='run', frame='workspace', text='log', editor_input='Main.java',
                   project_tree=['src/Main.java'], output='x.png')
        sidebar, = self.batch(run, {'view': 'project'})
        self.assertIsNone(sidebar.editor_input)
        self.assertIsNone(sidebar.text)
        self.assertEqual(sidebar.project_tree, ('src/Main.java',))

    def test_bad_tree_entries_and_incompatible_options(self):
        for data in ([{'path': 'p', 'status': 'typo'}], [{'path': 'p/', 'expanded': 1}],
                     [{'path': 'p', 'children': 'x'}], [{'path': 'p', 'module': ''}],
                     [{'path': 'p', 'children': ['../other']}], [{'path': 'p', 'children': [r'D:\abs']}],
                     [{'path': 'a', 'selected': True}, {'path': 'b', 'selected': True}],
                     [{'path': 'p', 'expanded': False, 'children': [{'path': 'a', 'selected': True}]}]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                self.project('--text', json.dumps(data))
        for args in ((), ('--project-tree', 'x', '--text', 'y'), ('--text', 'x', '--lexer', 'java'),
                     ('--text', 'x', '--tabs', 'a,b'), ('--text', 'x', '--frame', 'workspace')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.project(*args)
