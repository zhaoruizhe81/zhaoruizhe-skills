import unittest

from workspace_case import WorkspaceCase


class EmbeddedIdeGuiTests(WorkspaceCase, unittest.TestCase):
    def test_devcpp_diagnostics_follow_the_active_file(self):
        source = 'int main() {\n    return total;\n}'
        log = 'test/main.cpp:2:6: warning: unused variable\nsrc/main.cpp:2:12: error: total was not declared'
        with self.page('--preset', 'devcpp', '--view', 'build', '--project', 'Scores', '--width', '520',
                       '--tabs', 'test/main.cpp,src/main.cpp', '--active-tab', '2',
                       '--editor-text', source, '--text', log) as page:
            self.assertEqual(page.locator('.project .selected .label').text_content(), 'main.cpp')
            self.assertEqual(page.locator('.editor-tab.active').get_attribute('data-path'), 'src/main.cpp')
            self.assertEqual(page.locator('.editor').get_attribute('data-severity'), 'error')
            self.assertEqual(page.locator('.source-line.current').get_attribute('data-line'), '2')
            self.assertEqual(page.locator('.source-line.current .line-text').text_content(), source.splitlines()[1])
            self.assertEqual(page.locator('.diagnostic-row.selected .filename').text_content(), 'src/main.cpp')
            self.assertEqual(page.locator('.diagnostic-row.selected .column').text_content(), '12')
            self.assertEqual(page.locator('.console .line-text').all_text_contents(), log.splitlines())
            self.assertTrue(page.locator('.toolbar .compile-icon').is_visible())

    def test_devcpp_run_session_uses_literal_output(self):
        text = '<img src="https://example.invalid/">'
        with self.page('--preset', 'devcpp', '--view', 'run', '--frame', 'session',
                       '--run-name', 'score.exe', '--text', '\033[32mOK\033[0m\n' + text) as page:
            self.assertFalse(page.locator('.project, .menubar, .editor, .diagnostics').count())
            self.assertEqual(page.locator('.run-tab .label').text_content(), 'score.exe')
            self.assertEqual(page.locator('.console .line-text').all_text_contents(), ['OK', text])
            self.assertEqual(page.locator('.console').evaluate('n => getComputedStyle(n).backgroundColor'),
                             'rgb(0, 0, 0)')
            self.assertEqual(page.locator('.console .line-text').first.locator('span').first.evaluate(
                's => getComputedStyle(s).color'), 'rgb(0, 128, 0)')

    def test_keil_build_highlights_only_the_matching_diagnostic(self):
        log = 'Build target \'T1\'\ntest/main.c(2): error: #20: missing\nsrc/main.c(2): warning: #177: unused'
        with self.page('--preset', 'keil', '--view', 'build', '--frame', 'workspace', '--run-name', 'T1',
                       '--tabs', 'test/main.c,src/main.c', '--active-tab', '2',
                       '--editor-text', 'int main(void) {\n    int n;\n}', '--text', log) as page:
            self.assertEqual(page.locator('.editor').get_attribute('data-severity'), 'warning')
            self.assertTrue(page.locator('.source-line.current .arrow-icon').is_visible())
            self.assertTrue(page.locator('.toolbar .build-icon').is_visible())
            self.assertEqual(page.locator('.tool-window .dock-title').text_content(), 'Build Output')
            self.assertEqual(page.locator('.console .line-text').all_text_contents(), log.splitlines())
            self.assertFalse(page.locator('.debug-pane').count())

    def test_keil_debug_registers_watch_memory_and_command(self):
        source = 'int main(void) {\n    // ' + '采样' * 55 + '\n    return i;\n}'
        memory = '0x20000000: 48 69 00 FF 20 20 20 20 30 31 32 33 34 35 36 37 41 42'
        with self.page('--preset', 'keil', '--view', 'debug', '--width', '560', '--editor-text', source,
                       '--text', 'Stopped in main', '--current-line', '3', '--breakpoints', '1,3',
                       '--register', 'R0=0x00000002', '--variable', 'i=2', '--variable', 'tag=<img src=x>',
                       '--memory', memory) as page:
            self.assertTrue(page.locator('.source-line.current.breakpoint .arrow-icon').is_visible())
            self.assertEqual(page.locator('.source-line.breakpoint').count(), 2)
            self.assertEqual(page.locator('.source .line-text').all_text_contents(), source.splitlines())
            self.assertGreater(page.locator('.source-line[data-line="2"]').bounding_box()['height'], 35)
            self.assertEqual(page.locator('.registers .binding-row .value').text_content(), '0x00000002')
            self.assertEqual(page.locator('.watch .binding-row .value').all_text_contents(), ['2', '<img src=x>'])
            self.assertEqual(page.locator('.memory .address').all_text_contents(), ['0x20000000', '0x20000010'])
            self.assertEqual(page.locator('.memory .ascii').all_text_contents(), ['Hi..    01234567', 'AB'])
            self.assertEqual(page.locator('.console .line-text').text_content(), 'Stopped in main')
            self.assertGreater(page.locator('.memory').bounding_box()['y'], page.locator('.watch').bounding_box()['y'])

    def test_keil_individual_debug_views_and_crops(self):
        for view, flag, value, selector, expected in (
                ('registers', '--register', 'R1=0x2A', '.binding-row .value', '0x2A'),
                ('watch', '--variable', 'a[0]=42', '.binding-name', 'a[0]'),
                ('memory', '--memory', '0x8000000: 4f 4b', '.bytes', '4F 4B')):
            args = ('--preset', 'keil', '--view', view, '--frame', 'session', '--region', view, flag, value)
            with self.subTest(view=view):
                with self.page(*args) as page:
                    self.assertFalse(page.locator('.project, .editor, .console').count())
                    self.assertEqual(page.locator('.debug-pane').count(), 1)
                    self.assertEqual(page.locator(f'.{view} {selector}').text_content(), expected)
                    area = page.locator(f'.{view}').bounding_box()
                plan = self.plan(*args)
                template = plan.spec.template
                with self.gui.image(template, template.configure(plan), 1, request=plan.request) as crop:
                    self.assertEqual(crop.size, (round(area['width']), round(area['height'])))

    def test_keil_debug_without_a_command_log(self):
        with self.page('--preset', 'keil', '--view', 'debug', '--editor-text', 'int main(void) {}',
                       '--register', 'PC=0x08000020', '--current-line', '1') as page:
            self.assertEqual(page.locator('.debug-pane').count(), 3)
            self.assertFalse(page.locator('.tool-window, .console').count())

    def test_unframed_editor_keeps_source_and_hides_chrome(self):
        for preset in ('devcpp', 'keil'):
            with self.subTest(preset=preset), self.page('--preset', preset, '--view', 'editor', '--frame', 'none',
                                                       '--text', 'int x;\nint y;', '--current-line', '2') as page:
                self.assertFalse(page.locator('.menubar, .project, .toolbar, .editor-tab, .tool-window').count())
                self.assertEqual(page.locator('.current .line-text').text_content(), 'int y;')
