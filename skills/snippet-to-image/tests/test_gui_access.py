import json


class AccessGuiMixin:
    def test_access_navigation_sheet_and_tight_grid(self):
        with self.access('explorer', '--node', '按班级查成绩') as page:
            self.assertIn('按班级查成绩', page.locator('.nav-object.selected').inner_text())
            self.assertEqual(page.locator('.nav-object').count(), 10)
        with self.access('datasheet', '--tabs', '课程,学生', '--node', '学生', '--select-cell', '2,2') as page:
            self.assertIn('学生', page.locator('.access-tab.active').inner_text())
            self.assertEqual(page.locator('.sheet-cell.selected').inner_text(), '张一帆')
            self.assertEqual(page.locator('.sheet-check.checked').count(), 5)
            grid = page.locator('.sheet-data').bounding_box()
            last = page.locator('.sheet-row:not(.sheet-new) .sheet-cell').last.bounding_box()
            for axis, dim in (('x', 'width'), ('y', 'height')):
                self.assertAlmostEqual(grid[axis] + grid[dim], last[axis] + last[dim], delta=1)

    def test_access_grid_region_keeps_totals_without_new_row(self):
        args = ('--node', '课程', '--text', '{"totals":["总计","","7",""]}')
        with self.access('datasheet', *args) as page:
            self.assertEqual(page.locator('.sheet-new + .sheet-total').count(), 1)
        with self.access('datasheet', *args, '--region', 'grid') as page:
            self.assertFalse(page.locator('.sheet-new').count())
            self.assertEqual(page.locator('.sheet-row').count(), 2)
            self.assertIn('7', page.locator('.sheet-total').inner_text())
            grid = page.locator('.sheet-data').bounding_box()
            last = page.locator('.sheet-total .sheet-cell').last.bounding_box()
            for axis, dim in (('x', 'width'), ('y', 'height')):
                self.assertAlmostEqual(grid[axis] + grid[dim], last[axis] + last[dim], delta=1)

    def test_access_designer_key_and_lookup_properties(self):
        with self.access('designer', '--node', '考试成绩') as page:
            self.assertEqual(page.locator('.field-key svg').count(), 2)
            self.assertNotIn('无重复', page.locator('.field-properties').inner_text())
        with self.access('designer', '--text', '{"field":"班级"}', '--panel', 'lookup') as page:
            self.assertEqual(page.locator('.field-row.selected .field-name').inner_text(), '班级')
            self.assertIn('计算机 1 班;计算机 2 班', page.locator('.field-properties').inner_text())

    def test_access_relationships_and_edit_dialog(self):
        with self.access('relationships', '--node', '课程', '--frame', 'none') as page:
            self.assertEqual(page.locator('.relation-table.selected .relation-title').inner_text(), '课程')
            self.assertCountEqual(page.locator('.relation-cardinality').all_text_contents(), ['1', '∞'] * 2)
            self.assertEqual(page.locator('.access-ribbon').count(), 0)
        with self.access('relationships', '--panel', 'edit', '--locale', 'en-US', '--width', '640') as page:
            self.assertIn('Referential Integrity', page.locator('.integrity').inner_text())
            self.assertEqual(page.locator('.cascade-update svg').count(), 1)
            self.assertEqual(page.locator('.cascade-delete svg').count(), 0)

    def test_access_query_design_parameter_and_result(self):
        with self.access('query') as page:
            self.assertIn('[请输入班级]', page.locator('.qbe-criteria').inner_text())
            self.assertEqual(page.locator('.qbe-show svg').count(), 4)
        with self.access('query', '--panel', 'parameter') as page:
            self.assertIn('计算机 1 班', page.locator('.query-parameter').inner_text())
        with self.access('query', '--panel', 'result', '--node', '课程平均分', '--select-cell', '1,2') as page:
            self.assertEqual(page.locator('.sheet-cell.selected').inner_text(), '90.20')
            self.assertIn('10', page.locator('.sheet-total').inner_text())

    def test_access_sql_and_cell_text_are_inert(self):
        value = '<img src="https://example.invalid/x">'
        with self.page('--preset', 'msaccess', '--view', 'query', '--text', f"SELECT '{value}'\nFROM T;",
                       '--highlight-lines', '1', '--frame', 'none') as page:
            self.assertIn(value, page.locator('.sql-selection').text_content())
        with self.page('--preset', 'access', '--text', json.dumps([{'内容': value}])) as page:
            self.assertEqual(page.locator('.sheet-cell.selected').text_content(), value)

    def test_access_form_parent_child_and_boolean(self):
        with self.access('form', '--record', '2') as page:
            self.assertIn('张一帆', page.locator('.form-control.selected').inner_text())
            self.assertEqual(page.locator('.af-check.checked').count(), 1)
            detail = page.locator('.subform').inner_text()
            self.assertIn('1002', detail)
            self.assertIn('94', detail)
            self.assertNotIn('1001', detail)
        with self.access('form', '--record', '6', '--panel', 'layout') as page:
            self.assertEqual(page.locator('.af-check:not(.checked)').count(), 1)
            self.assertTrue(page.locator('.property-sheet').is_visible())

    def test_access_grouped_report_and_design(self):
        with self.access('report') as page:
            self.assertEqual(page.locator('.report-group').count(), 2)
            self.assertEqual(page.locator('.report-detail').count(), 6)
            self.assertIn('李嘉言', page.locator('.report-detail').last.inner_text())
            self.assertIn('第 1 页', page.locator('.report-page').inner_text())
        for view in ('report', 'form'):
            with self.access(view, '--panel', 'design') as page:
                self.assertIn('姓名', page.locator('.design-control.selected').inner_text())
                self.assertTrue(page.locator('.property-sheet').is_visible())
