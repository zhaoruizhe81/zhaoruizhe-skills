class SsmsGuiMixin:
    def test_ssms_connection_and_database(self):
        with self.ssms('connect', '--text', '{"auth":"sql","login":"reader"}',
                       '--locale', 'en-US', '--width', '400', preset='ssms18') as page:
            self.assertEqual(page.locator('#workspace').get_attribute('data-version'), '18')
            self.assertIn('SQL Server', page.locator('.authentication').text_content())
            self.assertEqual(page.locator('.sd-password').text_content(), '')
            self.assertEqual(page.locator('input, form').count(), 0)
        with self.ssms('database') as page:
            files = page.locator('.database-files').text_content()
            self.assertIn('GradeBook.mdf', files)
            self.assertIn('GradeBook_log.ldf', files)

    def test_ssms_tree_and_designer(self):
        with self.ssms('explorer', '--node', 'dbo.Grade.StudentID', '--width', '300') as page:
            self.assertIn('StudentID (PK, FK, int', page.locator('.object-node.selected').text_content())
        with self.ssms('designer', '--node', 'dbo.Student') as page:
            self.assertEqual(page.locator('.design-row.selected .design-name').text_content(), 'StudentID')
            self.assertIn('1001', page.locator('.column-properties').text_content())

    def test_ssms_highlight_and_multiple_results(self):
        with self.ssms('query', '--tabs', 'view.sql,query.sql', '--active-tab', '2', '--line-numbers',
                       '--highlight-lines', '2-6', '--active-result', '2', '--select-cell', '2,3',
                       source='query.sql', results=('grades.csv', 'summary.tsv')) as page:
            self.assertEqual(page.locator('.document-tab.active .document-name').text_content(), 'query.sql')
            self.assertEqual(page.locator('.sql-line.selected').count(), 5)
            self.assertEqual(page.locator('.sql-line.current.selected').count(), 1)
            self.assertGreater(page.locator('.sql-selection').bounding_box()['height'],
                               4 * page.locator('.sql-line').first.bounding_box()['height'])
            self.assertEqual(page.locator('.result-grid').count(), 2)
            self.assertEqual(page.locator('.result-grid.active .result-cell.selected').text_content(), '90.00')
            self.assertEqual(page.locator('.result-cell.null').text_content(), 'NULL')

    def test_ssms_messages_and_literal_content(self):
        text = "SELECT N'<img src=https://example.invalid/x>' AS note;"
        with self.ssms('query', '--text', text, '--panel', 'messages', results=('error.txt',)) as page:
            self.assertIn('<img src=', page.locator('.sql-editor').text_content())
            self.assertIn('547', page.locator('.message-error').first.text_content())
            self.assertIn('错误', page.locator('.query-status').text_content())
        with self.ssms('messages', '--frame', 'none', source='insert.txt') as page:
            self.assertEqual(page.locator('.message-error, .ssms-tools, .object-tree').count(), 0)
            self.assertIn('8', page.locator('.messages').text_content())

    def test_ssms_data_modes_and_grid_bounds(self):
        with self.ssms('data', '--node', 'dbo.Student', source='students.csv') as page:
            self.assertEqual(page.locator('.edit-grid .insert-row').count(), 1)
            self.assertEqual(page.locator('.result-cell.identity').first.text_content(), '1001')
        with self.ssms('data', '--node', 'dbo.Student', '--panel', 'select', source='students.csv') as page:
            sql = page.locator('.sql-editor').text_content()
            self.assertIn('TOP (1000)', sql)
            self.assertIn('[GradeBook].[dbo].[Student]', sql)
            self.assertEqual(page.locator('.insert-row').count(), 0)
        with self.ssms('result', '--frame', 'none', source='summary.tsv') as page:
            self.assertLess(page.locator('.ssms-grid').bounding_box()['width'],
                            page.locator('.grid-viewport').bounding_box()['width'])

    def test_ssms_diagram_and_plans(self):
        with self.ssms('diagram', '--node', 'dbo.Grade') as page:
            self.assertEqual(page.locator('.diagram-table').count(), 4)
            self.assertEqual(page.locator('.diagram-table.selected').get_attribute('data-table'), 'dbo.Grade')
        for source, operator in (('plan.json', 'Hash Match'), ('lookup.sqlplan', 'Clustered Index Seek')):
            with self.ssms('plan', '--node', '0', '--locale', 'en-US', '--width', '640', source=source) as page:
                selected = page.locator('.plan-node.selected')
                self.assertEqual(selected.get_attribute('data-id'), '0')
                self.assertEqual(selected.get_attribute('data-operator'), operator)
                self.assertIn('SELECT', page.locator('.plan-statement').text_content())

    def test_ssms_roles_permissions_and_backup(self):
        with self.ssms('security', '--panel', 'membership') as page:
            self.assertEqual(page.locator('.database-roles .sd-checked').count(), 2)
            self.assertIn('课程查询员', page.locator('.database-roles').text_content())
        with self.ssms('security', '--panel', 'permissions') as page:
            self.assertIn('视图', page.locator('.dialog-body').text_content())
            self.assertIn('SELECT', page.locator('.permissions').text_content())
        with self.ssms('backup') as page:
            self.assertIn(r'E:\SQLBackup\GradeBook_20261218.bak', page.locator('.backup-destination').text_content())
        with self.ssms('restore') as page:
            self.assertIn('GradeBook_Review', page.locator('.dialog-body').text_content())
            self.assertEqual(page.locator('.restore-sets .sd-checked').count(), 1)
