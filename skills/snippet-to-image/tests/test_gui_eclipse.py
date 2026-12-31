from pathlib import Path


class EclipseGuiMixin:
    def test_eclipse_java_workbench_matches_windows_panes(self):
        folder = Path(__file__).resolve().parents[1] / 'examples/eclipse'
        source = folder / 'src/demo/grades/ScoreReport.java'
        with self.page('--preset', 'eclipse', '--view', 'run', '--project', 'GradeBook',
                       '--editor-input', str(source), '--current-line', '19',
                       '--input', str(folder / 'run.txt')) as page:
            for selector in ('.menubar', '.main-toolbar', '.package-explorer', '.outline', '.status-bar'):
                self.assertTrue(page.locator(selector).is_visible(), selector)
            self.assertEqual(page.locator('#workspace').bounding_box()['height'], 990)
            self.assertEqual(page.locator('.editor').bounding_box()['x'], 484)
            self.assertEqual(page.locator('.tool-window').bounding_box()['y'], 735)
            self.assertEqual(page.locator('.package-explorer .tree-row.selected').get_attribute('data-path'),
                             'src/demo/grades/ScoreReport.java')
            self.assertEqual(page.locator('.editor-tab.active .label').text_content(), 'ScoreReport.java')
            self.assertEqual(page.locator('.outline-tree .selected').get_attribute('data-line'), '8')
            self.assertEqual(page.locator('.source .fold-mark').count(), 2)
            self.assertEqual(page.locator('.source .line-text').all_text_contents(),
                             source.read_text(encoding='utf8').splitlines())
            self.assertEqual(page.locator('.console-title').text_content(), '<terminated> ScoreReport [Java Application]')
            self.assertEqual(page.locator('.console .line-text').all_text_contents()[-1], 'Average: 89.25')

    def test_eclipse_debug_location_and_variables_on_narrow_window(self):
        source = 'class Main {\n  void run() {\n    // ' + '说明' * 50 + '\n    int n = 2;\n  }\n}'
        html = '<img src="https://example.invalid/">'
        with self.page('--preset', 'eclipse', '--view', 'debug', '--width', '480',
                       '--editor-text', source, '--breakpoints', '2,4', '--current-line', '4',
                       '--variable', 'n=2', '--variable', 'tag=' + html, '--text', '暂停') as page:
            self.assertTrue(page.locator('.debug-view').is_visible())
            self.assertTrue(page.locator('.variables').is_visible())
            self.assertEqual(page.locator('.variable-row .variable-value').all_text_contents(), ['2', html])
            self.assertEqual(page.locator('.debug-stack .selected .label').text_content(), 'Main.run() line: 4')
            self.assertEqual(page.locator('.source-line.breakpoint').count(), 2)
            self.assertGreater(page.locator('.source-line[data-line="3"]').bounding_box()['height'], 20)
            current = page.locator('.source-line.current.breakpoint')
            self.assertEqual(current.get_attribute('data-line'), '4')
            self.assertEqual(current.locator('.line-text').text_content(), '    int n = 2;')
            self.assertEqual(page.locator('.console .line-text').text_content(), '暂停')

    def test_eclipse_standalone_explorer_and_console(self):
        with self.page('--preset', 'eclipse', '--view', 'project', '--width', '240', '--project', 'Demo',
                       '--project-tree', 'src/x/y/Entry.java', '--project-tree', 'src/x/y/z/Util.java') as page:
            self.assertEqual(page.locator('.view-tab.active .label').text_content(), 'Package Explorer')
            packages = page.locator('.tree-row[data-kind="package"]')
            self.assertEqual(packages.all_text_contents(), ['x.y', 'x.y.z'])
            self.assertEqual(packages.evaluate_all('rows => rows.map(r => r.dataset.depth)'), ['2', '2'])
            self.assertFalse(page.locator('.editor, .tool-window').count())
        with self.page('--preset', 'eclipse', '--view', 'run', '--run-name', 'Tests',
                       '--text', '\033[31m错误\033[0m <img>') as page:
            self.assertEqual(page.locator('.console-title').text_content(), 'Tests [Java Application]')
            self.assertEqual(page.locator('.console .line-text').text_content(), '错误 <img>')
            self.assertFalse(page.locator('.menubar, .editor').count())

    def test_eclipse_editor_only_and_unframed_source(self):
        with self.page('--preset', 'eclipse', '--text', 'class App {}') as page:
            self.assertTrue(page.locator('.problem-header').is_visible())
            self.assertFalse(page.locator('.console').count())
        with self.page('--preset', 'eclipse', '--frame', 'none', '--text', 'class App {}') as page:
            self.assertEqual(page.locator('.source .line-text').text_content(), 'class App {}')
            self.assertFalse(page.locator('.menubar, .editor-tab, .outline, .tool-window').count())
