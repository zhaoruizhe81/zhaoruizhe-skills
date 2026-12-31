import unittest

from workspace_case import WorkspaceCase


class PyCharmWorkspaces(WorkspaceCase, unittest.TestCase):
    def test_pycharm_editor_tracks_the_active_file_and_line(self):
        code = 'def average(scores):\n    return sum(scores) / len(scores)\n\nprint(average([9, 7]))'
        with self.page('--preset', 'pycharm', '--view', 'editor', '--frame', 'workspace',
                       '--project', r'D:\Code\School', '--tabs', 'tests/grades.py,src/grades.py',
                       '--active-tab', '2', '--project-tree', 'README.md', '--current-line', '2',
                       '--interpreter', 'Python 3.11 (School)', '--text', code) as page:
            self.assertEqual(page.locator('#workspace').get_attribute('data-ui-theme'), 'pycharm')
            self.assertEqual(page.locator('.project-root .label').first.text_content(), 'School')
            self.assertEqual(page.locator('.project-file.selected').text_content(), 'grades.py')
            self.assertEqual(page.locator('.breadcrumbs .label').all_text_contents(), ['School', 'src', 'grades.py'])
            self.assertEqual(page.locator('.editor-tab.active .tab-hint').text_content(), 'src')
            self.assertEqual(page.locator('.source .line-text').all_text_contents(), code.splitlines())
            self.assertEqual(page.locator('.current .line-text').text_content(), code.splitlines()[1])
            self.assertEqual(page.locator('.status-interpreter').text_content(), 'Python 3.11 (School)')
            self.assertTrue(page.locator('.toolbar .icon-bug').is_visible())
            self.assertFalse(page.locator('.tool-window').count())

    def test_pycharm_debug_at_minimum_width(self):
        literal = '<img src="https://example.invalid/">'
        code = 'def show(x):\n    # ' + '长注释' * 42 + '\n    print(x)\nshow(7)'
        tabs = ','.join(f'app/model/unit_{i:02}.py' for i in range(40))
        with self.page('--preset', 'pycharm', '--view', 'debug', '--width', '560',
                       '--tabs', tabs, '--active-tab', '40', '--editor-text', code,
                       '--current-line', '3', '--breakpoints', '3,4', '--text', '暂停',
                       '--variable', 'x=7', '--variable', 'tag=' + literal) as page:
            for parent, child in [('.tab-list', '.editor-tab.active'), ('.tree', '.project-file.selected')]:
                outer = page.locator(parent).bounding_box()
                inner = page.locator(child).bounding_box()
                for axis, size in [('x', 'width'), ('y', 'height')]:
                    self.assertGreaterEqual(inner[axis], outer[axis] - 1)
                    self.assertLessEqual(inner[axis] + inner[size], outer[axis] + outer[size] + 1)
            self.assertEqual(page.locator('.frames .selected').text_content(), 'unit_39.py:3')
            self.assertEqual(page.locator('.source-line.breakpoint').count(), 2)
            self.assertEqual(page.locator('.current.breakpoint').get_attribute('data-line'), '3')
            self.assertGreater(page.locator('[data-line="2"]').bounding_box()['height'], 40)
            self.assertEqual(page.locator('.variable-value').all_text_contents(), ['7', literal])
            self.assertEqual(page.locator('.console .line-text').text_content(), '暂停')
            self.assertTrue(page.locator('.debug-actions .icon-step-into').is_visible())
            self.assertGreaterEqual(page.locator('.debug-console').bounding_box()['y'],
                                    page.locator('.variables').bounding_box()['y'] + 1)

    def test_pycharm_run_and_terminal_without_source(self):
        literal = '<script>alert(1)</script>'
        for view, frame in [('run', 'workspace'), ('terminal', 'session')]:
            with self.subTest(view=view), self.page('--preset', 'pycharm', '--view', view, '--frame', frame,
                                                    '--text', '\033[32mOK\033[0m\n' + literal) as page:
                self.assertFalse(page.locator('.editor, .project, .menubar, .status-bar, #workspace script').count())
                self.assertEqual(page.locator('.tool-title').text_content(), view.title() + ':')
                self.assertEqual(page.locator('.run-actions').count(), int(view == 'run'))
                self.assertEqual(page.locator('.console .line-text').all_text_contents(), ['OK', literal])
                colors = page.locator('.console span').evaluate_all('spans => spans.map(s => s.style.color)')
                self.assertNotEqual(colors[0], colors[-1])

    def test_pycharm_session_pairs_code_with_run_output(self):
        with self.page('--preset', 'pycharm', '--view', 'run', '--frame', 'session', '--run-name', 'Grades',
                       '--editor-text', 'print(7)', '--text', '7\nProcess finished with exit code 0') as page:
            self.assertFalse(page.locator('.project, .toolbar, .menubar').count())
            self.assertEqual(page.locator('.source .line-text').text_content(), 'print(7)')
            self.assertEqual(page.locator('.run-tab .label').text_content(), 'Grades')
            self.assertEqual(page.locator('.console .line-text').all_text_contents(),
                             ['7', 'Process finished with exit code 0'])
            self.assertGreater(page.locator('.console').bounding_box()['y'], page.locator('.editor').bounding_box()['y'])

    def test_pycharm_project_interpreter_and_package_table(self):
        path = r'D:\School\.venv\Scripts\python.exe'
        args = ('--preset', 'pycharm', '--view', 'interpreter', '--project', 'School', '--interpreter', path,
                '--text', 'numpy 1.26.0 1.26.4\npip 24.0 24.0', '--width', '560')
        with self.page(*args) as page:
            self.assertEqual(page.locator('.settings-tree .selected').text_content(), 'Project Interpreter')
            self.assertEqual(page.locator('.interpreter-path').text_content(), path)
            self.assertEqual(page.locator('.package-column').all_text_contents(), ['Package', 'Version', 'Latest version'])
            self.assertEqual(page.locator('.package-cell').all_text_contents(),
                             ['numpy', '1.26.0', '1.26.4', 'pip', '24.0', '24.0'])
            self.assertEqual(page.locator('.settings-footer .ui-button').all_text_contents(), ['OK', 'Cancel', 'Apply'])
            self.assertFalse(page.locator('.editor, .tool-window').count())
        with self.page(*args, '--frame', 'none') as page:
            self.assertFalse(page.locator('.settings-tree, .settings-header, .settings-footer').count())
            self.assertTrue(page.locator('.packages').is_visible())

    def test_pycharm_debug_region_capture(self):
        args = ('--preset', 'pycharm', '--view', 'debug', '--text', 'total = 42', '--current-line', '1',
                '--variable', 'total=42', '--region', 'variables', '--annotations', '[{"target":"variables"}]')
        plan = self.plan(*args)
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), plan.request.scale, request=plan.request) as image:
            self.assertGreater(image.width, 150)
            self.assertLess(image.width, plan.width * plan.request.scale)
            self.assertGreater(image.height, 35)
