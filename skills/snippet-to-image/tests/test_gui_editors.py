import contextlib
import io
import json
import tempfile
from pathlib import Path


class EditorsGuiMixin:
    def test_query_tree_and_active_result(self):
        sql = "SELECT '<img src=https://example.invalid/>';\nSELECT 2;"
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / 'a.csv', Path(tmp) / 'b.csv'
            a.write_text('id\n1234', encoding='utf-8')
            b.write_text('name,score\n张三,98.250\n李四,NULL', encoding='utf-8')
            with self.page('--view', 'query', '--text', sql, '--database', 'school', '--connection', 'MySQL',
                           '--tabs', '学生,成绩', '--active-tab', '2', '--tables', 'students,scores',
                           '--result', str(a), '--result', str(b), '--active-result', '2', '--select-cell', '1,2') as page:
                for selector in ('#menubar', '#toolbar', '#query-toolbar', '#connection-bar', '#tree'):
                    self.assertTrue(page.locator(selector).is_visible(), selector)
                self.assertEqual(page.locator('#tree .tree-item').all_text_contents()[:5],
                                 ['MySQL', 'school', '表', 'students', 'scores'])
                self.assertEqual(page.locator('.query-tab.active .tab-name').text_content(), '成绩')
                self.assertEqual(page.locator('#editor .sql-code').all_text_contents(), sql.splitlines())
                self.assertEqual(page.locator('#result-tabs .active').text_content(), '结果 2')
                self.assertEqual(page.locator('#grid td.selected.numeric').text_content(), '98.250')
                self.assertEqual(page.locator('#grid td.null').text_content(), '(Null)')
                self.assertNotIn('1234', page.locator('#grid').text_content())

    def test_wide_query_keeps_numeric_values_and_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            grid = Path(tmp) / 'wide.csv'
            number = '12345678901234567890.00100'
            grid.write_text(','.join(f'c{i}' for i in range(16)) + '\n' + '0,' * 15 + number, encoding='utf-8')
            args = ('--view', 'query', '--preset', 'navicat-dark', '--width', '640', '--text', 'SELECT * FROM data;',
                    '--select-cell', '1,16', '--result', str(grid), '--frame', 'none', '--scale', '2')
            with self.page(*args) as page:
                self.assertFalse(page.locator('#toolbar').is_visible())
                self.assertFalse(page.locator('#tree').is_visible())
                self.assertGreater(page.locator('#grid table').count(), 1)
                self.assertEqual(page.locator('#grid td.selected').text_content(), number)
                self.assertTrue(page.locator('#grid td.selected').evaluate('td => td.scrollWidth <= td.clientWidth'))
            plan = self.plan(*args)
            template = plan.spec.template
            with contextlib.redirect_stderr(io.StringIO()) as stderr, \
                    self.gui.image(template, template.configure(plan), plan.request.scale) as image:
                self.assertEqual(image.width, 1280)
            self.assertIn('16 列', stderr.getvalue())

    def test_debug_toolbar_and_logical_lines(self):
        source = 'class Main {\n  public static void main(String[] args) {\n    // ' + '长注释' * 32 + '\n  }\n}'
        with self.page('--preset', 'idea', '--view', 'debug', '--frame', 'workspace', '--project', 'GradeBook',
                       '--editor-text', source, '--tabs', 'Util.java,Main.java', '--active-tab', '2',
                       '--current-line', '3', '--breakpoints', '2,3', '--text', '等待输入') as page:
            self.assertEqual(page.locator('.project-root .label').text_content(), 'GradeBook')
            self.assertEqual(page.locator('.editor-tab.active .label').text_content(), 'Main.java')
            self.assertEqual(page.locator('.source-line.breakpoint').count(), 2)
            self.assertEqual(page.locator('.source-line.current .line-text').text_content(), source.splitlines()[2])
            self.assertEqual(page.locator('.gutter .icon-run').count(), 2)
            for action in ('resume', 'step-over', 'step-into', 'step-out'):
                self.assertTrue(page.locator(f'.debug-actions .icon-{action}').is_visible(), action)
            self.assertEqual(page.locator('.debug-tab.active').text_content(), 'Console')
            self.assertEqual(page.locator('.console .line-text').text_content(), '等待输入')

    def test_standalone_run_console_preserves_ansi_and_literal_markup(self):
        message = '<img src="https://example.invalid/">'
        args = ('--preset', 'idea', '--view', 'run', '--text', '\033[32mOK\033[0m\n' + message,
                '--run-name', 'Demo', '--width', '480')
        for frame in ('session', 'none'):
            with self.subTest(frame=frame), self.page(*args, '--frame', frame) as page:
                self.assertFalse(page.locator('.editor').count())
                for selector in ('.run-actions', '.console-actions', '.run-tab'):
                    self.assertEqual(page.locator(selector).is_visible(), frame == 'session')
                self.assertEqual(page.locator('.console .line-text').all_text_contents(), ['OK', message])
                first = page.locator('.console .line-text span').first
                self.assertEqual(first.evaluate('s => getComputedStyle(s).color'), 'rgb(92, 150, 44)')

    def test_project_folders_and_unopened_entries(self):
        with self.page('--preset', 'idea', '--view', 'run', '--frame', 'workspace',
                       '--project', r'D:\Code\HelloWorld', '--editor-text', 'class HelloWorld {}',
                       '--tabs', r'src\HelloWorld.java', '--project-tree', '.idea/', '--project-tree', 'out/',
                       '--project-tree', 'src/Main.java', '--project-tree', '.gitignore', '--text', 'OK') as page:
            self.assertEqual(page.locator('.project-root .label').text_content(), 'HelloWorld')
            self.assertEqual(page.locator('.project-path').text_content(), r'D:\Code\HelloWorld')
            self.assertEqual(page.locator('.project-folder .label').all_text_contents(), ['.idea', 'out', 'src'])
            folder = page.locator('.project-folder[data-path="src"]')
            self.assertEqual(folder.get_attribute('data-expanded'), 'true')
            self.assertEqual(page.locator('.project-folder[data-path="out"]').get_attribute('data-expanded'), 'false')
            self.assertEqual(page.locator('.project-file.selected').get_attribute('data-path'), 'src/HelloWorld.java')
            self.assertEqual(page.locator('.editor-tab .label').all_text_contents(), ['HelloWorld.java'])
            self.assertTrue(page.locator('.project-file[data-path="src/Main.java"]').is_visible())
            self.assertEqual(page.locator('.project-group').count(), 2)
            parent = folder.locator('.label').bounding_box()
            child = page.locator('.project-file.selected .label').bounding_box()
            self.assertGreater(child['x'], parent['x'])
            self.assertGreater(child['y'], parent['y'])
            self.assertLess(child['y'], page.locator('.tool-window').bounding_box()['y'])

    def test_project_selection_and_disambiguated_tabs(self):
        tabs = 'src/main/java/demo/first/Main.java,src/main/java/demo/second/Main.java'
        args = ('--preset', 'idea', '--view', 'editor', '--frame', 'workspace', '--text', 'class Main {}',
                '--tabs', tabs, '--active-tab', '2', '--project-tree', 'src/<img src=x>.xml')
        with self.page(*args) as page:
            self.assertEqual(page.locator('.editor-tab .label').all_text_contents(), ['Main.java', 'Main.java'])
            hints = page.locator('.editor-tab .tab-hint').all_text_contents()
            self.assertTrue('first' in hints[0] and 'second' in hints[1])
            self.assertEqual(page.locator('.project-file.selected').get_attribute('data-path'), tabs.split(',')[1])
            self.assertEqual(page.locator('.project-folder[data-path="src/main/java"]').count(), 1)
            self.assertEqual(page.locator('.project-file.selected').get_attribute('data-depth'), '6')
            self.assertIn('<img src=x>.xml', page.locator('.tree').text_content())

    def test_narrow_long_tree_keeps_selection_inside_scroll_area(self):
        paths = [f'src/main/java/school/classroom/reports/Unit{n}.java' for n in range(40)]
        with self.page('--preset', 'idea', '--view', 'debug', '--frame', 'workspace', '--width', '480',
                       '--editor-text', 'class Unit39 {}', '--tabs', ','.join(paths), '--active-tab', '40') as page:
            selected = page.locator('.project-file.selected')
            self.assertEqual(selected.get_attribute('data-path'), paths[-1])
            self.assertEqual(page.locator('.editor-tab.active .label').text_content(), 'Unit39.java')
            tree = page.locator('.tree').bounding_box()
            root = page.locator('.project-root').bounding_box()
            label = selected.locator('.label').bounding_box()
            self.assertGreater(label['width'], 16)
            self.assertGreaterEqual(label['y'], root['y'] + root['height'] - 1)
            self.assertLessEqual(label['y'] + label['height'], tree['y'] + tree['height'] + 1)
            self.assertLessEqual(label['x'] + label['width'], tree['x'] + tree['width'] + 1)

    def test_standalone_maven_project_geometry_and_file_states(self):
        fixture = Path(__file__).resolve().parents[1] / 'examples' / 'finance-tree.json'
        project = '~/Desktop/project/S/个人财务管理系统的设计与实现'
        with self.page('--preset', 'idea', '--view', 'project', '--input', str(fixture),
                       '--project', project) as page:
            self.assertFalse(page.locator('.editor, .stripe, .tool-window, .project-header, .project-group').count())
            self.assertEqual(page.locator('.tree > *').count(), 26)
            self.assertEqual(page.locator('.tree .selected').count(), 1)
            self.assertEqual(page.locator('.project-root.selected .label').text_content(), project.split('/')[-1])
            self.assertEqual(page.locator('.project-path').text_content(), project)
            self.assertEqual(page.locator('.module-name').text_content(), '[personal-finance-system]')
            self.assertEqual(page.locator('#workspace').bounding_box(), dict(x=0, y=0, width=472, height=627))
            package = page.locator('[data-kind="package"] .label').first
            self.assertEqual(package.text_content(), 'com.graduation.finance')
            controller = page.locator('[data-path$="/controller"]')
            self.assertEqual(controller.get_attribute('data-expanded'), 'true')
            self.assertEqual(page.locator('[data-path$="/service"]').get_attribute('data-expanded'), 'false')
            self.assertEqual(page.locator('[data-depth="7"] .icon-class').count(), 6)
            self.assertTrue(page.locator('[data-kind="maven"] .icon-maven').is_visible())
            for status, name, color in [('ignored', '.idea', 'rgb(215, 155, 100)'),
                                        ('unversioned', 'FinanceBriefController', 'rgb(239, 136, 132)'),
                                        ('modified', 'FinanceRecordController', 'rgb(112, 175, 255)')]:
                label = page.locator(f'[data-status="{status}"] .label')
                self.assertEqual(label.text_content(), name)
                self.assertEqual(label.evaluate('n => getComputedStyle(n).color'), color)
            for selector, x in (('[data-path$="/controller"]', 155), ('[data-status="unversioned"]', 174),
                                ('[data-kind="maven"]', 79)):
                self.assertAlmostEqual(page.locator(selector + ' .label').bounding_box()['x'], x, delta=1)

    def test_standalone_tree_collapses_and_renders_literal_labels(self):
        tree = [{'path': 'archive', 'expanded': False, 'children': ['Hidden.java']},
                {'path': 'lib', 'module': '<img src=x>', 'children': [
                    {'path': 'Main.java', 'selected': True, 'status': 'added'}]}]
        with self.page('--preset', 'idea', '--view', 'project', '--text', json.dumps(tree),
                       '--width', '240', '--font-size', '16', '--line-gap', '2') as page:
            self.assertEqual(page.locator('.tree > *').count(), 4)
            self.assertNotIn('Hidden', page.locator('.tree').text_content())
            self.assertEqual(page.locator('.module-name').text_content(), '[<img src=x>]')
            self.assertEqual(page.locator('.tree .selected').get_attribute('data-path'), 'lib/Main.java')
            self.assertEqual(page.locator('.tree .selected').bounding_box()['height'], 30)

    def test_framed_editors_do_not_invent_results_or_output(self):
        for preset, editor, hidden in (('idea', '.source .line-text', '.tool-window'),
                                       ('navicat', '#editor .sql-code', '#results')):
            with self.subTest(preset=preset), self.page('--view', 'editor', '--preset', preset,
                                                       '--frame', 'session', '--text', 'a\n\nb') as page:
                self.assertEqual(page.locator(editor).all_text_contents(), ['a', '', 'b'])
                self.assertFalse(page.locator(hidden).is_visible())
