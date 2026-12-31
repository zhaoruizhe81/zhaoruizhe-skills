import unittest

from workspace_case import WorkspaceCase


class VSCodeGuiTests(WorkspaceCase, unittest.TestCase):
    def test_workspace_tracks_the_file_and_theme(self):
        source = 'def answer():\n\treturn 42'
        for mode, color in [('dark', 'rgb(30, 30, 30)'), ('light', 'rgb(255, 255, 255)')]:
            with self.subTest(mode=mode), self.page(
                    '--preset', 'vscode-' + mode, '--view', 'editor', '--frame', 'workspace',
                    '--project', 'Demo', '--project-tree', 'README.md', '--tabs', r'test/app.py,src\app.py',
                    '--active-tab', '2', '--current-line', '2', '--text', source) as page:
                root = page.locator('#workspace')
                self.assertEqual(root.evaluate('e => getComputedStyle(e).backgroundColor'), color)
                self.assertEqual(root.bounding_box()['x'], 0)
                self.assertEqual(root.bounding_box()['y'], 0)
                self.assertTrue(page.locator('.activity .active .i-explorer').is_visible())
                self.assertEqual(page.locator('.tree-row.selected .label').text_content(), 'app.py')
                self.assertIn('README.md', page.locator('.tree').text_content())
                self.assertEqual(page.locator('.editor-tab.active .directory').text_content(), 'src')
                self.assertEqual(page.locator('.breadcrumbs .label').all_text_contents(), ['src', 'app.py'])
                self.assertEqual(page.locator('.source .line-text').all_text_contents(), source.splitlines())
                self.assertEqual(page.locator('.source-line.current').get_attribute('data-line'), '2')
                self.assertIn('Python', page.locator('.status').text_content())
                self.assertFalse(page.locator('.panel').count())

    def test_terminal_only_and_paired_session(self):
        markup = '<img src="https://example.invalid/">'
        args = ('--preset', 'vscode-dark', '--view', 'terminal', '--width', '540',
                '--text', '\033[32mOK\033[0m\n' + markup)
        with self.page(*args, '--frame', 'workspace') as page:
            self.assertFalse(page.locator('.sidebar, .activity, .editor, .status').count())
            self.assertEqual(page.locator('.panel-tab.active').text_content(), '终端')
            self.assertEqual(page.locator('.session-name .label').text_content(), 'powershell')
            self.assertEqual(page.locator('.console .line-text').all_text_contents(), ['OK', markup])
            first = page.locator('.console .line-text span').first
            self.assertEqual(first.evaluate('e => getComputedStyle(e).color'), 'rgb(13, 188, 121)')
        with self.page(*args, '--frame', 'session', '--editor-text', 'print("OK")') as page:
            self.assertFalse(page.locator('.sidebar, .activity').count())
            self.assertTrue(page.locator('.editor-tab.active').is_visible())
            self.assertTrue(page.locator('.status').is_visible())
            self.assertEqual(page.locator('.source .line-text').text_content(), 'print("OK")')
            self.assertLess(page.locator('.editor').bounding_box()['y'], page.locator('.panel').bounding_box()['y'])

    def test_debug_narrow_workspace_and_literal_values(self):
        source = '# ' + '检查' * 45 + '\nn = 2\nprint(n)'
        markup = '<b>literal</b>'
        args = ('--preset', 'vscode-light', '--view', 'debug', '--width', '540',
                '--tabs', 'constants.py,helpers.py,src/main.py', '--active-tab', '3',
                '--breakpoints', '2,3', '--current-line', '2', '--run-name', 'Python: 当前文件',
                '--variable', 'n=2', '--variable', 'tag=' + markup, '--editor-text', source, '--text', '暂停')
        with self.page(*args) as page:
            self.assertTrue(page.locator('.activity .active .i-run').is_visible())
            self.assertEqual(page.locator('.variable-value').all_text_contents(), ['2', markup])
            self.assertFalse(page.locator('.variables b, .project').count())
            self.assertEqual(page.locator('.stack-row.selected .badge').text_content(), '2')
            self.assertEqual(page.locator('.breakpoints .badge').all_text_contents(), ['2', '3'])
            self.assertEqual(page.locator('.source-line.breakpoint').count(), 2)
            self.assertTrue(page.locator('.source-line.current.breakpoint .pointer').is_visible())
            self.assertEqual(page.locator('.source-line.current .line-text').text_content(), 'n = 2')
            self.assertGreater(page.locator('.source-line').first.bounding_box()['height'], 24)
            tab = page.locator('.editor-tab.active').bounding_box()
            tools = page.locator('.debug-toolbar').bounding_box()
            self.assertLessEqual(tab['x'] + tab['width'], tools['x'] + 1)
            self.assertGreaterEqual(tab['x'], page.locator('.editor').bounding_box()['x'] - 1)
            self.assertEqual(page.locator('.panel-tab.active').text_content(), '调试控制台')
            self.assertEqual(page.locator('.console .line-text').text_content(), '暂停')
        with self.page(*args, '--frame', 'none') as page:
            self.assertFalse(page.locator('.sidebar, .activity, .status, .panel-header, .editor-tabs').count())
            self.assertEqual(page.locator('.source .line-text').all_text_contents(), source.splitlines())
            self.assertEqual(page.locator('.console .line-text').text_content(), '暂停')

    def test_problems_respect_locations_and_active_path(self):
        args = ('--preset', 'vscode-light', '--view', 'problems', '--tabs', 'test/app.py,src/app.py',
                '--active-tab', '2', '--editor-text', 'import os\nprint(count, avg)')
        other = 'test/app.py:1:1: error: 其他文件\nsrc/app.py:9:1: warning: 越界\n普通日志 <b>提示</b>'
        with self.page(*args, '--text', other) as page:
            self.assertFalse(page.locator('.source-line.current, .problem-row.selected, .squiggle').count())
            self.assertEqual(page.locator('.problem-file .label').all_text_contents(), ['app.py', 'app.py'])
            self.assertEqual(page.locator('.problem-row.unlocated').text_content(), '普通日志 <b>提示</b>')
            self.assertNotIn('null', page.locator('.problems').text_content())
            self.assertFalse(page.locator('.problems b').count())
        log = other + '\nsrc/app.py:2:7: error: 缺少变量\nsrc/app.py(2,14): warning: 未赋值\nsrc/app.py:1:8: info: 导入'
        with self.page(*args, '--text', log) as page:
            self.assertEqual(page.locator('.problem-row.selected .location').text_content(), '[行 2, 列 7]')
            self.assertEqual(page.locator('.source-line.current .squiggle').all_text_contents(), ['count', 'avg'])
            self.assertEqual(page.locator('.source-line.current .line-text').text_content(), 'print(count, avg)')
            self.assertEqual(page.locator('.status-error').text_content(), '2')
            self.assertEqual(page.locator('.status-warning').text_content(), '2')
        with self.page(*args, '--text', log, '--current-line', '1') as page:
            self.assertEqual(page.locator('.source-line.current .squiggle').text_content(), 'os')
            self.assertEqual(page.locator('.problem-row.selected .location').text_content(), '[行 1, 列 8]')

    def test_region_capture_follows_the_source_selection(self):
        args = ('--preset', 'vscode-dark', '--view', 'debug', '--text', 'a = 1\nb = 2',
                '--current-line', '2', '--breakpoints', '2', '--region', 'current-line')
        with self.page(*args) as page:
            row = page.locator('.source-line.current').bounding_box()
        plan = self.plan(*args)
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), plan.request.scale, request=plan.request) as image:
            self.assertAlmostEqual(image.width, row['width'], delta=2)
            self.assertAlmostEqual(image.height, row['height'], delta=2)
