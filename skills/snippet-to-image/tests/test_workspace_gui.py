import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from scripts.apps.creative import VIEWS as CREATIVE_VIEWS
from scripts.core.plan import make_plans
from scripts.engines.browser import Browser, GUI_ROOT
from scripts.render_snippet import make_parser, read_requests


class WindowsWorkspaces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gui = Browser()
        cls.addClassCleanup(cls.gui.close)
        try:
            cls.gui._launch()
        except ValueError as exc:
            if 'requirements-gui.txt' in str(exc) or "Executable doesn't exist" in str(exc):
                raise unittest.SkipTest(str(exc).splitlines()[0]) from exc
            raise

    def plan(self, *args):
        req = next(read_requests([*args, '--output', 'unused.png'], make_parser()))
        return next(make_plans(req))

    @contextlib.contextmanager
    def page(self, *args):
        plan = self.plan(*args)
        template = plan.spec.template
        page = self.gui.browser.new_page(viewport={'width': plan.width, 'height': 720},
                                         offline=True, service_workers='block')
        urls = []
        page.on('request', lambda req: urls.append(req.url))
        try:
            page.goto((GUI_ROOT / template.folder / 'index.html').as_uri())
            page.evaluate(template.function, template.configure(plan))
            root = page.locator(template.selector)
            self.assertEqual(root.bounding_box()['width'], plan.width)
            self.assertEqual(root.evaluate('node => node.scrollWidth'), plan.width)
            yield page
            self.assertTrue(urls and all(url.startswith('file:') for url in urls))
            self.assertFalse(page.locator('iframe').count())
            allow_screen = plan.spec.app == 'windows-client' and plan.spec.view == 'browser'
            if not allow_screen and plan.spec.app not in ('jupyter', 'vmware') and plan.spec.app not in CREATIVE_VIEWS:
                self.assertFalse(page.locator('img').count())
            else:
                self.assertTrue(page.locator('img').evaluate_all(
                    r"imgs => imgs.every(i => /^data:image\/(png|jpeg);base64,/.test(i.src) && i.naturalWidth > 0)"))
        finally:
            page.close()

    def scene(self, preset, name, *args):
        folder = Path(__file__).resolve().parents[1] / 'examples' / 'creative'
        return self.page('--preset', preset, '--input', str(folder / (name + '.json')), *args)

    def access(self, view, *args):
        catalog = Path(__file__).resolve().parents[1] / 'examples' / 'access' / 'school.json'
        return self.page('--preset', 'access', '--catalog-file', str(catalog), '--view', view, *args)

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

    def ssms(self, view, *args, preset='ssms', source=None, results=()):
        folder = Path(__file__).resolve().parents[1] / 'examples' / 'ssms'
        files = ['--input', str(folder / source)] if source else []
        for name in results:
            files.extend(['--result', str(folder / name)])
        return self.page('--preset', preset, '--catalog-file', str(folder / 'gradebook.json'),
                         '--view', view, *files, *args)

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

    def client(self, view, *args, preset='win11'):
        return self.scene(preset, '../windows-client/school', '--view', view, *args)

    def test_windows_client_start_and_sign_in(self):
        for version in ('10', '11'):
            with self.client('desktop', '--panel', 'start', preset='win' + version) as page:
                self.assertEqual(page.locator('#workspace').get_attribute('data-version'), version)
                self.assertEqual(page.locator('.start-menu .sh-tile').count(), 12)
                self.assertEqual(page.locator('.desktop-icon').count(), 5)
                self.assertIn('08:36', page.locator('.taskbar').inner_text())
        with self.client('login', '--locale', 'en-US', '--width', '640') as page:
            self.assertIn('周老师', page.locator('.account').inner_text())
            self.assertFalse(page.locator('input, form, button[type="submit"]').count())

    def test_windows_client_explorer_and_mapping(self):
        for version in ('10', '11'):
            with self.client('explorer', '--node', '实验报告模板.docx', preset='win' + version) as page:
                self.assertIn('实验报告模板.docx', page.locator('.file-row.selected').inner_text())
                self.assertEqual(bool(page.locator('.sh-ribbon').count()), version == '10')
        with self.client('explorer', '--panel', 'map', '--width', '480') as page:
            self.assertIn(r'\\LAB-DC01\课程资料', page.locator('.map-drive').text_content())
        with self.client('explorer', '--panel', 'pc', '--node', 'Z:') as page:
            self.assertIn('Z:', page.locator('.drive.selected').inner_text())

    def test_windows_client_domain_and_network(self):
        for panel, selector, text in [('name', '.computer-name', 'PC-101.school.example'),
                                      ('join', '.domain-member', 'school.example'),
                                      ('welcome', '.domain-welcome', 'Welcome to the school.example domain.')]:
            with self.client('domain', '--panel', panel, '--width', '400', '--locale', 'en-US') as page:
                self.assertIn(text, page.locator(selector).text_content())
        with self.client('ipv4', '--panel', 'details') as page:
            details = page.locator('.network-details').inner_text()
            for text in ('10.20.30.100', '10.20.30.10', '02-00-00-30-10-01'):
                self.assertIn(text, details)
        with self.client('ipv4', '--panel', 'connections', '--node', '以太网 2') as page:
            self.assertIn('以太网 2', page.locator('.net-adapter.selected').inner_text())
        with self.client('ipv4', '--panel', 'properties') as page:
            self.assertTrue(page.locator('.ip-dns .ip-fields.disabled').count())
        with self.client('sharing', '--panel', 'security', '--node', '实验课学生 (SCHOOL\\实验课学生)') as page:
            self.assertEqual(page.locator('.permission-tick').count(), 3)

    def test_windows_client_terminals(self):
        with self.page('--preset', 'win11', '--view', 'terminal', '--panel', 'powershell', '--text',
                       'old\nsecond\nthird\nPC-101', '--rows', '2', '--box', 'PC-101') as page:
            self.assertEqual(page.locator('.wt-name').inner_text(), 'Windows PowerShell')
            self.assertEqual(page.locator('.client-tty .mark').count(), 1)
            text = page.locator('.xterm-rows').text_content()
            self.assertNotIn('second', text)
            self.assertIn('PC-101', text)
        with self.page('--preset', 'win10', '--view', 'terminal', '--panel', 'powershell',
                       '--command', 'hostname', '--text', 'PC-101') as page:
            self.assertFalse(page.locator('.wt-bar').count())
            self.assertIn('hostname', page.locator('.xterm-rows').text_content())
            self.assertEqual(page.locator('.wt-screen').evaluate('n=>getComputedStyle(n).backgroundColor'),
                             'rgb(1, 36, 86)')

    def test_windows_client_edge_is_offline(self):
        markup = '<img src="https://example.org/pixel">'
        scene = {'browser': {'url': 'https://example.org/', 'body': markup, 'title': 'Test'}}
        with self.page('--preset', 'win11', '--view', 'browser', '--text', json.dumps(scene)) as page:
            self.assertEqual(page.locator('.edge-url').text_content(), scene['browser']['url'])
            self.assertEqual(page.locator('.edge-body').text_content(), markup)
            self.assertFalse(page.locator('img, a').count())
        with tempfile.TemporaryDirectory() as tmp:
            from PIL import Image
            path = Path(tmp) / 'client.json'
            Image.new('RGB', (80, 50), 'blue').save(path.with_name('local.jpg'))
            path.write_text('{"screen":"local.jpg"}', encoding='utf-8')
            with self.page('--preset', 'win10', '--view', 'browser', '--frame', 'none', '--input', str(path)) as page:
                self.assertFalse(page.locator('.edge-address').count())
                self.assertEqual(page.locator('.edge-screen').evaluate('n=>n.naturalWidth'), 80)

    def test_windows_client_devices_disks_and_services(self):
        with self.client('devices', '--panel', 'properties', '--node', 'Intel(R) Ethernet Connection I219-LM') as page:
            self.assertIn('PCI 总线 0', page.locator('.device-fields').inner_text())
            self.assertIn('运转正常', page.locator('.device-message').inner_text())
        with self.client('disks', '--node', 'D:') as page:
            self.assertIn('D:', page.locator('.partition.selected').text_content())
            self.assertIn('D:', page.locator('.volume-table .selected').text_content())
        with self.client('services', '--node', 'DHCP Client') as page:
            self.assertIn('DHCP Client', page.locator('.service-info').inner_text())
            self.assertIn('DHCP Client', page.locator('.admin-row.selected').inner_text())

    def test_windows_client_registry_events_and_policy(self):
        with self.client('registry', '--node', 'HideFileExt') as page:
            self.assertIn('0x00000000 (0)', page.locator('.admin-row.selected').inner_text())
            self.assertIn('Explorer\\Advanced', page.locator('.registry-path').text_content())
        events = GUI_ROOT.parent / 'examples/windows-client/events.csv'
        with self.page('--preset', 'windows', '--view', 'events', '--input', str(events), '--node', '7036') as page:
            self.assertIn('7036', page.locator('.event-table .selected').text_content())
            self.assertIn('Print Spooler', page.locator('.admin-event-message').text_content())
        with self.client('policy', '--node', '禁止用户更改“我的文档”的路径') as page:
            self.assertIn('文件夹的位置', page.locator('.policy-info').text_content())

    def test_windows_client_settings_control_and_tasks(self):
        with self.client('settings', '--width', '480') as page:
            self.assertIn('PC-101', page.locator('.device-specs').text_content())
            self.assertIn('24H2', page.locator('.windows-specs').text_content())
        with self.client('settings', '--panel', 'network', '--node', '以太网 2') as page:
            self.assertIn('192.168.56.101', page.locator('.settings-network').text_content())
        with self.client('control', '--panel', 'icons', '--node', '网络和共享中心', '--locale', 'en-US',
                         preset='win10') as page:
            self.assertIn('Network and Sharing Center', page.locator('.control-item.selected').text_content())
        with self.client('tasks', '--node', 'Microsoft Edge (12)') as page:
            self.assertIn('Microsoft Edge', page.locator('.process-row.selected').text_content())
        with self.client('tasks', '--panel', 'performance', '--width', '480') as page:
            self.assertTrue(page.locator('.cpu-graph').is_visible())
        with self.client('tasks', '--panel', 'startup', '--node', 'Microsoft OneDrive', preset='win10') as page:
            self.assertIn('Microsoft OneDrive', page.locator('.startup-row.selected').text_content())

    def server(self, view, *args):
        return self.scene('winserver', '../windows-server/school', '--view', view, *args)

    def test_windows_server_dashboard_and_wizard(self):
        with self.server('dashboard') as page:
            self.assertEqual(page.locator('.role-card').count(), 7)
            self.assertEqual(page.locator('.sm-alert-count').all_text_contents(), ['2', '2'])
            self.assertTrue(page.locator('.manager-nav').is_visible())
        roles = json.dumps(dict(roles=['file'], install=['dns', 'ad'], server='LAB-DC01'))
        with self.page('--preset', 'server', '--view', 'roles', '--text', roles, '--node', 'dns',
                       '--locale', 'en-US', '--width', '480') as page:
            self.assertIn('DNS Server', page.locator('.role-tree .sm-selected').inner_text())
            self.assertEqual(page.locator('.role-tree .sm-box svg').count(), 3)
            self.assertIn('Installed', page.locator('.sm-option.sm-installed').inner_text())
        with self.server('roles', '--node', 'gpmc', '--frame', 'none') as page:
            self.assertIn('组策略管理', page.locator('.role-tree .sm-selected').inner_text())

    def test_windows_server_event_details_are_text_only(self):
        msg = '<img src="https://example.invalid/pixel">\n第二行'
        event = dict(TimeCreated='08:04', Id=0, ProviderName='DNS', Message=msg)
        with self.page('--preset', 'server', '--panel', 'events', '--text', json.dumps([event]),
                       '--width', '480') as page:
            self.assertEqual(page.locator('.event-row.selected > div').all_text_contents(),
                             ['', '0', '', 'DNS', '', '08:04'])
            self.assertEqual(page.locator('.event-text').text_content(), msg)
        with self.page('--preset', 'server', '--panel', 'events', '--text', '时间,来源,事件 ID\n10:00,DNS,1',
                       '--frame', 'none') as page:
            self.assertFalse(page.locator('.event-message, .event-tools').count())

    def test_windows_server_mmc_selection_and_frames(self):
        for view, panel, key, text in [('dns', 'forward', 'www', '10.20.30.10'),
                                       ('dns', 'reverse', '10.20.30.10', 'lab-dc01.school.example.'),
                                       ('dhcp', 'leases', '10.20.30.101', 'PC-102.school.example'),
                                       ('dhcp', 'pool', '10.20.30.200', '10.20.30.209'),
                                       ('dhcp', 'options', '006', 'DNS 服务器'),
                                       ('ad', None, '实验课学生', '课程资料只读访问'),
                                       ('gpo', None, '映射课程资料盘', '映射课程资料盘')]:
            args = ['--panel', panel] if panel else []
            with self.subTest(view=view, panel=panel), self.server(view, '--node', key, *args) as page:
                self.assertIn(text, page.locator('.mmc-row.selected').text_content())
                self.assertTrue(page.locator('.mmc-current').is_visible())
        with self.server('dns', '--locale', 'en-US', '--frame', 'none', '--width', '480') as page:
            self.assertFalse(page.locator('.mmc-menu, .mmc-tree, .mmc-toolbar').count())
            self.assertIn('Name', page.locator('.mmc-head').inner_text())
            self.assertEqual(page.locator('.mmc-row').count(), 7)

    def test_windows_server_iis_panels(self):
        args = ['--node', 'School Portal']
        with self.server('iis', *args) as page:
            self.assertTrue(page.locator('.iis-connections').is_visible())
            self.assertTrue(page.locator('.iis-actions').is_visible())
            self.assertIn(r'D:\Sites\Portal', page.locator('.iis-site.selected').text_content())
        with self.server('iis', *args, '--panel', 'home', '--width', '480') as page:
            self.assertEqual(page.locator('.iis-feature svg').count(), 14)
            self.assertFalse(page.locator('.iis-actions, .iis-connections').count())
        with self.server('iis', *args, '--panel', 'bindings', '--frame', 'none') as page:
            self.assertEqual(page.locator('.iis-binding').count(), 2)
            self.assertEqual(page.locator('.iis-binding').last.locator('.iis-cell').all_text_contents(),
                             ['https', 'www.school.example', '443', '10.20.30.10'])
        with self.server('iis', *args, '--panel', 'documents', '--locale', 'en-US') as page:
            self.assertEqual(page.locator('.iis-document').count(), 5)
            self.assertIn('Local', page.locator('.iis-document').first.inner_text())

    def test_windows_server_network_settings(self):
        with self.server('ipv4', '--panel', 'connections', '--node', '以太网 2', '--width', '400') as page:
            self.assertIn('Hyper-V', page.locator('.net-adapter.selected').inner_text())
        with self.server('ipv4') as page:
            self.assertEqual(page.locator('.ip-address .ip-input').all_text_contents(),
                             ['10.20.30.10', '255.255.255.0', '10.20.30.1'])
            self.assertEqual(page.locator('.ip-dns .ip-input').first.text_content(), '10.20.30.10')
            self.assertTrue(page.locator('.ip-checkbox.checked').is_visible())
        with self.server('ipv4', '--node', '以太网 2', '--locale', 'en-US') as page:
            self.assertEqual(page.locator('.ip-fields.disabled').count(), 2)
            self.assertFalse(any(page.locator('.ip-octet').all_text_contents()))

    def test_windows_server_sharing_and_security(self):
        with self.server('sharing') as page:
            self.assertIn(r'\\LAB-DC01\课程资料', page.locator('.share-path').text_content())
        for node, ticks in [(r'实验课学生 (SCHOOL\实验课学生)', 3), (r'机房管理员 (SCHOOL\机房管理员)', 5), ('SYSTEM', 6)]:
            with self.subTest(node=node), self.server('sharing', '--panel', 'security', '--node', node) as page:
                self.assertEqual(page.locator('.principal.selected').text_content(), node)
                self.assertEqual(page.locator('.permission-tick').count(), ticks)
                self.assertEqual(page.locator('.permission-table.inherited').count(), int(node == 'SYSTEM'))

    def test_packet_tracer_topology_and_port_state(self):
        for width in (480, 1330):
            with self.subTest(width=width), self.scene('pt', '../packet-tracer/branch', '--width', str(width),
                                                       '--show-ports', '--node', 'R1') as page:
                self.assertEqual(page.locator('.device').count(), 9)
                self.assertEqual(page.locator('.device.selected').get_attribute('data-id'), 'R1')
                self.assertEqual(page.locator('.link-marker').count(), 16)
                self.assertEqual(page.locator('.port-label').count(), 16)
                self.assertEqual(page.locator('.link-marker[data-status=pending]').count(), 1)
                serial = page.locator('.link[data-medium=serial]')
                self.assertEqual(serial.locator('.wire').evaluate('n => getComputedStyle(n).stroke'), 'rgb(255, 0, 0)')
                self.assertEqual(serial.locator('.link-marker[data-status=up]').count(), 2)
                self.assertIn('Successful', page.locator('.pt-pdu-row').last.text_content())
                self.assertTrue(page.locator('.toolbar').is_visible())
                labels = page.locator('.port-label, .device-caption, .note')
                self.assertTrue(labels.evaluate_all('''nodes => {
                    const boxes = nodes.map(n => n.getBoundingClientRect());
                    return boxes.every((a, i) => boxes.slice(i + 1).every(b =>
                        a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top));
                }'''))

    def test_packet_tracer_frame_and_untrusted_content(self):
        text = '<img src="https://example.invalid/">'
        data = {'devices': [{'id': 'a', 'name': text, 'model': 'PC', 'x': 0, 'y': 0}],
                'notes': [{'text': 'Line 1\nLine 2', 'x': 0, 'y': 100}]}
        with self.page('--preset', 'pt', '--frame', 'none', '--text', json.dumps(data)) as page:
            self.assertFalse(page.locator('.toolbar, .palette, .logical-bar, .mode-bar').count())
            self.assertEqual(page.locator('.device-name').text_content(), text)
            self.assertEqual(page.locator('.note tspan').count(), 2)
        page_data = {'url': 'https://example.invalid/', 'title': 'Example', 'text': text}
        with self.page('--preset', 'cisco', '--view', 'browser', '--text', json.dumps(page_data),
                       '--frame', 'session', '--width', '480') as page:
            self.assertFalse(page.locator('.pt-tabs').count())
            self.assertEqual(page.locator('.pt-url').text_content(), page_data['url'])
            self.assertEqual(page.locator('.pt-web-text').text_content(), text)

    def test_packet_tracer_desktop_and_dual_stack(self):
        with self.page('--preset', 'pt', '--view', 'desktop', '--width', '480', '--locale', 'zh-CN') as page:
            self.assertEqual(page.locator('.pt-tab.active').inner_text(), '桌面')
            self.assertEqual(page.locator('.desktop-icon').count(), 24)
            self.assertIn('命令提示符', page.locator('[data-tool=command]').text_content())
        with self.scene('pt', '../packet-tracer/branch', '--view', 'config', '--node', 'PC0') as page:
            self.assertEqual(page.locator('.pt-tab.active').inner_text(), 'Desktop')
            self.assertEqual(page.locator('.ipv4 [data-field=ip]').text_content(), '192.168.10.10')
            self.assertEqual(page.locator('.ipv6 [data-field=prefix]').text_content(), '64')
        with self.scene('pt', '../packet-tracer/branch', '--view', 'config', '--node', 'Laptop0') as page:
            self.assertEqual(page.locator('.ipv4 .pt-radio.checked').text_content(), 'DHCP')
            self.assertEqual(page.locator('.ipv4 [data-field=ip]').text_content(), '')

    def test_packet_tracer_command_prompt_and_ios(self):
        with self.page('--preset', 'pt', '--view', 'terminal', '--text', 'hidden\nC:\\>ipconfig\ndone\nC:\\>',
                       '--rows', '3', '--box', 'done') as page:
            self.assertEqual(page.locator('.pt-banner').inner_text(), 'Command Prompt')
            lines = page.locator('.xterm-rows')
            self.assertNotIn('hidden', lines.inner_text())
            self.assertIn('C:\\>ipconfig', lines.inner_text())
            self.assertEqual(lines.evaluate('n => getComputedStyle(n).color'), 'rgb(255, 255, 255)')
            box = page.locator('.mark').bounding_box()
            self.assertLessEqual(box['x'] + box['width'], page.locator('.pt-tty-scroll').bounding_box()['x'])
        with self.page('--preset', 'pt', '--view', 'console', '--text', 'R1#show interfaces') as page:
            self.assertEqual(page.locator('.pt-tab.active').inner_text(), 'CLI')
            self.assertEqual(page.locator('.pt-button').all_inner_texts(), ['Copy', 'Paste'])
            self.assertEqual(page.locator('.xterm-rows').evaluate('n => getComputedStyle(n).color'), 'rgb(0, 0, 0)')

    def test_packet_tracer_wrt_setup(self):
        for locale, label in [('en-US', 'Enabled'), ('zh-CN', '启用')]:
            with self.subTest(locale=locale), self.scene('pt', '../packet-tracer/branch', '--view', 'setup',
                                                       '--width', '480', '--locale', locale) as page:
                self.assertEqual(page.locator('.pt-tab.active').inner_text(), 'GUI')
                self.assertEqual(page.locator('.wrt-radios .on').text_content(), label)
                self.assertEqual(page.locator('.wrt-range').text_content(), '192.168.30.100 - 149')
                self.assertTrue(page.locator('.wrt-setup').evaluate('''node => {
                    const right = node.getBoundingClientRect().right;
                    return [...node.querySelectorAll('.wrt-field, .wrt-product > div')]
                      .every(n => n.getBoundingClientRect().right <= right + 1);
                }'''))

    def test_ensp_workspace_and_device_layout(self):
        for width in (480, 678, 1230):
            with self.subTest(width=width), self.scene('ensp', '../ensp/campus', '--width', str(width),
                                                       '--node', 'AR1', '--show-ports') as page:
                self.assertEqual(page.locator('.tools .tool-start').count(), 1)
                self.assertEqual(page.locator('.model').count(), 8)
                self.assertEqual(page.locator('.device').count(), 9)
                self.assertEqual(page.locator('.device.selected .device-name').text_content(), 'AR1')
                self.assertEqual(page.locator('.link[data-status="down"] .link-dot').count(), 2)
                self.assertEqual(page.locator('.port-label').count(), 16)
                self.assertTrue(page.locator('.topology').evaluate('node => node.scrollWidth <= node.clientWidth'))
                labels = page.locator('.port-label, .device-name, .topology-label')
                self.assertTrue(labels.evaluate_all('''nodes => {
                    const boxes = nodes.map(n => n.getBoundingClientRect());
                    return boxes.every((a, i) => boxes.slice(i + 1).every(b =>
                        a.right <= b.left || a.left >= b.right || a.bottom <= b.top || a.top >= b.bottom));
                }'''))

    def test_ensp_parallel_links_and_plain_labels(self):
        label = '<b>PC</b>'
        data = {'devices': [{'name': label, 'model': 'PC'}, {'name': 'SW', 'model': 'S5700'}],
                'links': [{'a': label, 'b': 'SW'}, {'a': 'SW', 'b': label}]}
        with self.page('--preset', 'ensp', '--frame', 'none', '--text', json.dumps(data)) as page:
            self.assertFalse(page.locator('.toolbar, .palette, .rail, .status, b').count())
            self.assertEqual(page.locator('.device-name').first.text_content(), label)
            self.assertEqual(page.locator('.link[data-status="unknown"]').count(), 2)
            offsets = page.locator('.link line').evaluate_all('lines => lines.map(l => l.y1.baseVal.value)')
            self.assertNotEqual(*offsets)
        with self.scene('ensp', '../ensp/campus', '--frame', 'session', '--locale', 'en-US') as page:
            self.assertFalse(page.locator('.palette, .toolbar, .port-label').count())
            self.assertIn('Total: 9', page.locator('.status').text_content())

    def test_ensp_device_panels_use_offline_text(self):
        with self.scene('ensp', '../ensp/campus', '--view', 'config', '--node', 'PC1', '--width', '480') as page:
            self.assertEqual(page.locator('.tab.active').inner_text(), '基础配置')
            self.assertEqual(page.locator('.ipv4 [data-field=ip]').text_content(), '192.168.10.11')
            self.assertEqual(page.locator('.ipv6 [data-field=prefix]').text_content(), '64')
            self.assertEqual(page.locator('.dns [data-field=dns1]').text_content(), '192.168.20.53')
        data = {'url': 'https://example.invalid/', 'response': '<img src="https://example.invalid/">',
                'download': True, 'filename': 'lab.html'}
        with self.page('--preset', 'ensp', '--view', 'client', '--text', json.dumps(data),
                       '--locale', 'en-US', '--width', '480') as page:
            self.assertEqual(page.locator('.tab.active').inner_text(), 'Client Info')
            self.assertEqual(page.locator('.http-text').text_content(), data['response'])
            self.assertIn('lab.html', page.locator('.download-dialog').inner_text())

    def test_ensp_terminal_tail_and_vrp(self):
        with self.page('--preset', 'ensp', '--view', 'terminal', '--text', 'hidden\nPC>status\ndone\nPC>',
                       '--rows', '3', '--box', 'done') as page:
            self.assertEqual(page.locator('.tab.active').inner_text(), '命令行')
            lines = page.locator('.xterm-rows')
            self.assertNotIn('hidden', lines.inner_text())
            self.assertIn('PC>status', lines.inner_text())
            self.assertEqual(lines.evaluate('n => getComputedStyle(n).color'), 'rgb(255, 255, 255)')
            box = page.locator('.mark').bounding_box()
            self.assertLessEqual(box['x'] + box['width'], page.locator('.tty-scroll').bounding_box()['x'])
        with self.page('--preset', 'ensp', '--view', 'console', '--text', '<AR1>') as page:
            self.assertFalse(page.locator('.tabs, .tty-scroll').count())
            lines = page.locator('.xterm-rows')
            self.assertIn('<AR1>', lines.inner_text())
            self.assertEqual(lines.evaluate('n => getComputedStyle(n).color'), 'rgb(255, 255, 0)')

    def test_bigdata_hdfs_overview_and_distribution(self):
        with self.scene('hadoop', '../bigdata/hadoop') as page:
            self.assertTrue(page.locator('.navbar').is_visible())
            self.assertIn('master:8020', page.locator('.overview').inner_text())
            summary = page.locator('.summary').inner_text()
            self.assertIn('Block Pool Used', summary)
            self.assertIn('14,224 blocks', summary)
            self.assertNotIn('42,671 blocks', summary)
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'datanodes', '--width', '480') as page:
            bars = page.locator('.histogram .bar').evaluate_all('bars => bars.map(b => +b.dataset.count)')
            self.assertEqual(bars, [0] * 6 + [2, 0, 0, 2] + [0] * 10)
            self.assertEqual(page.locator('.nodes-table .node-row').count(), 4)
            self.assertIn('9864', page.locator('.node-row[data-host="worker02"]').inner_text())

    def test_bigdata_node_and_yarn(self):
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'datanode', '--node', '192.0.2.12',
                        '--frame', 'session') as page:
            self.assertFalse(page.locator('.navbar').count())
            self.assertIn('9866', page.locator('.content').inner_text())
            pools = page.locator('.block-pools')
            self.assertIn('master:8020', pools.inner_text())
            self.assertIn('RUNNING', pools.inner_text())
            self.assertEqual(pools.locator('thead th').count(), 8)
            self.assertEqual(page.locator('.volumes tbody tr').count(), 2)
            self.assertIn('/data/02/hdfs/dn', page.locator('.volumes').inner_text())
        with self.scene('hadoop', '../bigdata/hadoop', '--view', 'yarn', '--width', '480') as page:
            self.assertIn('master:8088', page.locator('.overview').inner_text())
            self.assertIn('Cluster Metrics', page.locator('.metrics').inner_text())
            self.assertEqual(page.locator('.applications tbody tr').count(), 3)
            self.assertIn('DailySales', page.locator('.applications').inner_text())

    def test_bigdata_job_and_stage_links(self):
        with self.scene('spark', '../bigdata/spark') as page:
            self.assertIn('DailySales', page.locator('.navbar').inner_text())
            self.assertEqual(page.locator('.jobs-table tbody tr[data-id]').count(), 3)
            self.assertTrue(page.locator('.timeline .event').first.is_visible())
        with self.scene('spark', '../bigdata/spark', '--view', 'job', '--job-id', '1') as page:
            self.assertIn('Job 1', page.locator('.page-title').inner_text())
            self.assertEqual(page.locator('.dag .stage-node').count(), 2)
            self.assertEqual(page.locator('.dag .edge[data-from="1"][data-to="2"]').count(), 1)
            self.assertEqual(page.locator('.stages-table tbody tr[data-id]').count(), 2)
        with self.scene('spark', '../bigdata/spark', '--view', 'stages', '--frame', 'none') as page:
            self.assertFalse(page.locator('.navbar, .page-title').count())
            self.assertEqual(page.locator('.stages-table tbody tr[data-id]').count(), 4)
            self.assertIn('parquet', page.locator('.stages-table tr[data-id="3"]').inner_text())
        with self.scene('spark', '../bigdata/spark', '--view', 'stage', '--stage-id', '2') as page:
            self.assertIn('4 Completed Tasks', page.locator('.metrics').inner_text())
            self.assertIn('GC Time', page.locator('.metrics').inner_text())
            self.assertEqual(page.locator('.tasks-table tbody tr[data-id]').count(), 4)
            self.assertIn('worker01', page.locator('.tasks-table tr[data-id="12"]').inner_text())

    def test_bigdata_executors_and_query_zero(self):
        with self.scene('spark', '../bigdata/spark', '--view', 'executors', '--width', '480') as page:
            self.assertIn('Total(3)', page.locator('.summary').inner_text())
            self.assertEqual(page.locator('.executors-table tbody tr[data-id]').count(), 3)
            self.assertIn('worker02:42115', page.locator('.executors-table tr[data-id="2"]').inner_text())
        with self.scene('spark', '../bigdata/spark', '--view', 'sql', '--query-id', '0', '--width', '480') as page:
            self.assertEqual(page.locator('.sql-table tbody tr[data-id]').count(), 2)
            self.assertIn('Query 0', page.locator('.sql-plan').inner_text())
            self.assertEqual(page.locator('.sql-plan .operator').count(), 5)
            self.assertEqual(page.locator('.sql-plan .edge').count(), 4)
            self.assertIn('HashAggregate', page.locator('.operator[data-id="5"]').inner_text())

    def test_vmware_reference_and_library(self):
        with self.scene('vm', '../vmware/start', '--view', 'summary', '--width', '848') as page:
            self.assertFalse(page.locator('.library').count())
            for selector in ('.menubar', '.toolbar .play', '.summary .start-arrow', '.preview', '.details'):
                self.assertTrue(page.locator(selector).is_visible(), selector)
            self.assertEqual(page.locator('.tab.active .tab-name').inner_text(), 'Ubuntu 64 位')
            self.assertEqual(page.locator('.vm-device').count(), 10)
            self.assertIn('CD/DVD 2 (SATA)', page.locator('.device-label').all_inner_texts())
            self.assertIn('已关机', page.locator('.details').inner_text())
        with self.scene('vmware', '../vmware/lab', '--view', 'summary', '--width', '480') as page:
            self.assertFalse(page.locator('.start-arrow').count())
            self.assertEqual(page.locator('.machine.selected .machine-name').inner_text(), 'Ubuntu 22.04')
            self.assertEqual(page.locator('.tab.active .tab-name').inner_text(), 'Ubuntu 22.04')

    def test_vmware_tty_boxes_and_ubuntu(self):
        with self.page('--preset', 'vmware', '--text', 'progress\r\033[2K完成\n第二行\n$ ',
                       '--rows', '3', '--box', '完成..第二行', '--frame', 'session') as page:
            self.assertFalse(page.locator('.library, .menubar').count())
            self.assertTrue(page.locator('.tabs').is_visible())
            self.assertIn('Ctrl+Alt', page.locator('.status-bar').inner_text())
            lines = page.locator('.vm-tty .xterm-rows')
            self.assertNotIn('progress', lines.inner_text())
            self.assertIn('完成', lines.inner_text())
            mark = page.locator('.vm-tty .mark').bounding_box()
            self.assertLess(mark['x'], lines.bounding_box()['x'])
            self.assertAlmostEqual(mark['height'], lines.bounding_box()['height'] * 2 / 3, delta=1)
        with self.scene('vmware', '../vmware/desktop') as page:
            self.assertTrue(page.locator('.toolbar .pause').is_visible())
            self.assertIn('10:35', page.locator('.gnome-time').inner_text())
            self.assertIn('89.25', page.locator('.vm-ubuntu .xterm-rows').inner_text())
            self.assertTrue(page.locator('.vm-tty .xterm-fg-2').count())

    def test_vmware_hardware_panels(self):
        for key, label in [('memory', '6144'), ('cpu', '4'), ('disk', 'Ubuntu 22.04.vmdk'),
                           ('cdrom', 'ubuntu-22.04.5'), ('network', 'NAT')]:
            with self.subTest(device=key), self.scene('vm', '../vmware/lab', '--view', 'settings',
                    '--vm-device', key) as page:
                self.assertEqual(page.locator('.device-row.selected').get_attribute('data-device'), key)
                panel = page.locator('.device-panel')
                self.assertEqual(panel.get_attribute('data-device'), key)
                self.assertIn(label, panel.inner_text())
        with self.page('--preset', 'vm', '--view', 'settings', '--vm-device', 'cpu',
                       '--frame', 'none', '--width', '480') as page:
            self.assertFalse(page.locator('.device-row, .vm-tabs').count())
            self.assertEqual(page.locator('.vm-total').inner_text(), '4')

    def test_vmware_screen_image_without_chrome(self):
        from PIL import Image

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'desktop.png'
            Image.new('RGB', (80, 45), '#112233').save(path)
            with self.page('--preset', 'vm', '--input', str(path), '--frame', 'none', '--width', '640') as page:
                self.assertFalse(page.locator('.tabs, .status-bar, .vm-tty, .library').count())
                self.assertEqual(page.locator('.guest-screen').bounding_box(),
                                 dict(x=0, y=0, width=640, height=360))

    def test_wireshark_linked_field(self):
        source = Path(__file__).resolve().parents[1] / 'examples/wireshark/dns.json'
        with self.page('--preset', 'wireshark', '--input', str(source), '--packet-number', '7',
                       '--packet-field', 'dns.qry.name') as page:
            for selector in ('.menubar', '.toolbar', '.filter-bar', '.status-bar',
                             '#packet-list', '#packet-details', '#packet-bytes'):
                self.assertTrue(page.locator(selector).is_visible(), selector)
            self.assertEqual(page.locator('.packet-row').count(), 14)
            self.assertIn('Standard query 0x4a72', page.locator('.packet-row.selected').inner_text())
            self.assertIn('Name: example.org', page.locator('.detail-row.selected').inner_text())
            for selector in ('.hex .selected', '.ascii .selected'):
                selected = page.locator(selector)
                self.assertEqual(selected.evaluate_all('els => els.map(el=>Number(el.dataset.offset))'),
                                 list(range(54, 67)))
                self.assertNotEqual(selected.first.bounding_box()['y'], selected.last.bounding_box()['y'])
            self.assertIn('dns.qry.name', page.locator('.status-bar').inner_text())

    def test_wireshark_individual_panes(self):
        source = Path(__file__).resolve().parents[1] / 'examples/wireshark/dns.json'
        for view in ('list', 'details', 'bytes'):
            args = [] if view == 'list' else ['--packet-field', 'dns.a']
            with self.subTest(view=view), self.page('--preset', 'wireshark', '--input', str(source),
                    '--view', view, '--width', '480', *args) as page:
                for pane in ('list', 'details', 'bytes'):
                    self.assertEqual(page.locator('#packet-' + pane).is_visible(), pane == view)
                self.assertFalse(page.locator('.menubar').is_visible())
                if view == 'details':
                    self.assertIn('Address: 203.0.113.8', page.locator('.detail-row.selected').inner_text())
                elif view == 'bytes':
                    self.assertEqual(''.join(page.locator('.hex .selected').all_inner_texts()).lower(), 'cb007108')
                    self.assertEqual(page.locator('.ascii .selected').count(), 4)

    def test_wireshark_literal_session(self):
        raw = json.dumps({'language': 'en', 'filter': 'dns', 'packets': [
            {'info': '<img src="x">', 'details': ['<b>字段</b>'], 'bytes': '00 3c 3e 41'}]})
        with self.page('--preset', 'wireshark', '--frame', 'session', '--text', raw) as page:
            self.assertFalse(page.locator('.toolbar').is_visible())
            self.assertTrue(page.locator('.filter-bar').is_visible())
            self.assertIn('<img src="x">', page.locator('.packet-row').inner_text())
            self.assertIn('<b>字段</b>', page.locator('.detail-row').inner_text())
            chars = page.locator('.ascii .byte')
            self.assertEqual(chars.all_text_contents(), ['.', '<', '>', 'A'])
            self.assertEqual(chars.evaluate_all('els => new Set(els.map(el=>el.getBoundingClientRect().y)).size'), 1)

    def test_creative_doubao(self):
        with self.scene('doubao', 'chat') as page:
            self.assertEqual(page.locator('.message.user').count(), 2)
            self.assertEqual(page.locator('.assistant .markdown strong').count(), 3)
            self.assertEqual(page.locator('.user img').count(), 2)
            self.assertEqual(page.locator('.action').count(), 14)
            self.assertEqual(page.locator('.bubble').first.evaluate('el=>getComputedStyle(el).borderRadius'), '12px')
        with self.page('--preset', 'doubao', '--frame', 'session') as page:
            self.assertIn('有什么我能帮你的', page.locator('.greeting').inner_text())
            self.assertTrue(page.locator('.composer').is_visible())

    def test_platform_thinking_and_references(self):
        with self.scene('qwen', '../platforms/brief') as page:
            self.assertEqual(page.locator('.think-tool').get_attribute('aria-checked'), 'true')
            self.assertIn('策展手记.pdf', page.locator('.attachment').inner_text())
            self.assertEqual(page.locator('.assistant li').count(), 3)
            self.assertIn('展签', page.locator('.thought-body').inner_text())
        with self.scene('yuanbao','../platforms/research','--width','480') as page:
            self.assertEqual(page.locator('.search-tool').get_attribute('aria-checked'), 'true')
            self.assertEqual(page.locator('.source-card').count(), 2)
            self.assertIn('www.w3.org', page.locator('.source-card').first.inner_text())
            self.assertFalse(page.locator('.sources a').count())

    def test_platform_agents_and_library(self):
        for app, data, name in [('wenxin','copywriter','展览文案编辑'),('xinghuo','librarian','海岸展览小助手')]:
            with self.subTest(app=app), self.scene(app, '../platforms/'+data, '--view','agent') as page:
                self.assertEqual(page.locator('.agent-name').inner_text(), name)
                self.assertTrue(page.locator('.assistant strong').count())
                self.assertTrue(page.locator('img').count())
        with self.scene('xinghuo','../platforms/library','--view','knowledge','--width','480') as page:
            self.assertEqual(page.locator('.file-row .status.success').count(), 5)
            self.assertIn('讲解场次.xlsx', page.locator('.library').inner_text())
        with self.scene('wenxin','posters','--view','image','--frame','none') as page:
            self.assertEqual(page.locator('.gallery img').count(), 4)

    def test_platform_workflow_configuration_and_trial(self):
        with self.scene('bailian','../platforms/config') as page:
            self.assertEqual(page.locator('.node.selected').get_attribute('data-id'), 'guide')
            self.assertIn('通义千问-Max',page.locator('.panel').inner_text())
            self.assertIn('${sys.query}',page.locator('.panel').inner_text())
            self.assertFalse(page.locator('.trial').count())
        for width, frame in [(480,'none'), (1680,'workspace')]:
            with self.scene('bailian','../platforms/trial','--width',str(width),'--frame',frame) as page:
                self.assertEqual(page.locator('.lines circle').count(), 10)
                self.assertEqual(page.locator('.node').count(), 5)
                self.assertTrue(page.locator('.node').evaluate_all('''nodes => {
                    const area = document.querySelector('.canvas').getBoundingClientRect();
                    const boxes = nodes.map(n => n.getBoundingClientRect());
                    return boxes.every((a, i) => a.left >= area.left && a.right <= area.right &&
                        a.top >= area.top && a.bottom <= area.bottom && boxes.every((b, j) => i === j ||
                        a.right <= b.left || b.right <= a.left || a.bottom <= b.top || b.bottom <= a.top));
                }'''))
                if frame == 'none':
                    self.assertFalse(page.locator('.panel').count())
                else:
                    self.assertEqual(page.locator('.trial .step').count(), 4)
                    self.assertIn('14:00',page.locator('.trial .final').inner_text())

    def test_platform_creation_history(self):
        for app in ('wanxiang','kling'):
            with self.subTest(app=app), self.scene(app,'posters','--view','image','--width','480') as page:
                self.assertEqual(page.locator('.image-grid img').count(), 4)
                self.assertIn('文生图',page.locator('.record').inner_text())
            with self.scene(app,'../platforms/motion','--view','video','--frame','none') as page:
                self.assertFalse(page.locator('.composer, video, audio').count())
                self.assertEqual(page.locator('.video-preview img').count(), 2)
                self.assertIn('文生视频',page.locator('.record').first.inner_text())
                self.assertIn('图生视频',page.locator('.record').last.inner_text())
                self.assertEqual(page.locator('.references img').count(), 1)

    def test_assistant_deepseek(self):
        with self.scene('deepseek', '../assistants/analysis') as page:
            self.assertEqual(page.locator('.message.assistant').count(), 2)
            self.assertEqual(page.locator('td').count(), 12)
            self.assertIn('预约人数', page.locator('.thinking').inner_text())
            self.assertTrue(page.locator('.think-tool.active').is_visible())
            self.assertFalse(page.locator('.globe-tool.active').count())
        with self.page('--preset','deepseek','--frame','session') as page:
            self.assertTrue(page.locator('.greeting').is_visible())
            self.assertFalse(page.locator('.sidebar').count())

    def test_assistant_shared_transcript(self):
        for app in ('deepseek','kimi','coze'):
            with self.subTest(app=app), self.scene(app,'chat','--width','480','--frame','none') as page:
                self.assertEqual(page.locator('.user img').count(), 2)
                self.assertEqual(page.locator('.assistant strong').count(), 3)
                self.assertFalse(page.locator('.sidebar, .cz-sidebar, .composer, .cz-composer').count())
        with self.page('--preset','kimi','--text','<iframe>') as page:
            self.assertEqual(page.locator('.bubble').inner_text(), '<iframe>')
            self.assertEqual(page.locator('#workspace').get_attribute('data-appearance'), 'dark')

    def test_assistant_agent_and_preview(self):
        for frame in ('workspace','session'):
            with self.scene('coze','../assistants/guide','--view','agent','--frame',frame) as page:
                self.assertTrue(page.locator('.cz-preview').is_visible())
                self.assertEqual(page.locator('.cz-message').count(), 2)
                self.assertEqual(page.locator('.cz-settings').count(), int(frame == 'workspace'))
                if frame == 'workspace':
                    self.assertIn('visit_route',page.locator('.cz-persona').inner_text())

    def test_assistant_workflow_branches(self):
        for width in (480, 1440):
            with self.scene('coze','../assistants/route','--view','workflow','--width',str(width)) as page:
                self.assertEqual(page.locator('.wf-node').count(), 6)
                self.assertEqual(page.locator('.wf-links circle').count(), 12)
                self.assertEqual(page.locator('.wf-selected').get_attribute('data-id'), 'router')
                self.assertEqual(page.locator('.wf-edge-label').all_text_contents(), ['路线','作品'])
                self.assertTrue(page.locator('.wf-node').evaluate_all('''nodes => {
                    const c = document.querySelector('.wf-canvas').getBoundingClientRect();
                    return nodes.every(n => {const r = n.getBoundingClientRect();
                        return r.left >= c.left && r.right <= c.right && r.top >= c.top && r.bottom <= c.bottom});
                }'''))
                axis = 'y' if width < 650 else 'x'
                self.assertEqual(page.locator('[data-id=plan]').bounding_box()[axis],
                                 page.locator('[data-id=search]').bounding_box()[axis])

    def test_assistant_workflow_trial(self):
        with self.scene('coze','../assistants/trial','--view','workflow') as page:
            self.assertEqual(page.locator('.wf-node[data-status=success]').count(), 4)
            self.assertIn('4 号展墙', page.locator('.wf-trial').inner_text())
        with self.scene('coze','../assistants/trial','--view','workflow','--frame','none') as page:
            self.assertFalse(page.locator('.wf-trial, .wf-tools, .wf-header').count())
            self.assertEqual(page.locator('.wf-node').count(), 4)

    def test_creative_narrow_markdown(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'chat.json'
            text = '| 城市 | 描述 |\n|---|---|\n|港口|' + 'x' * 200 + '|\n\n```py\nprint(3)\n```\n<script>1</script>'
            path.write_text(json.dumps({'messages':[{'role':'assistant','text':text}]}))
            with self.page('--preset','doubao','--input',str(path),'--width','480','--frame','none') as page:
                self.assertEqual(page.locator('td').count(), 2)
                self.assertIn('print(3)',page.locator('pre').inner_text())
                self.assertFalse(page.locator('.composer, .markdown script').count())
                self.assertIn('<script>',page.locator('.markdown').inner_text())

    def test_creative_jimeng(self):
        with self.scene('jimeng', 'posters', '--width', '480') as page:
            self.assertEqual(page.locator('.image-grid img').count(), 4)
            self.assertIn('4张', page.locator('.controls').inner_text())
        with self.scene('jimeng', 'film', '--view', 'video') as page:
            self.assertEqual(page.locator('.references img').count(), 1)
            self.assertEqual(page.locator('.video-preview .duration').inner_text(), '5s')
            self.assertTrue(page.locator('.play-button').is_visible())
            self.assertFalse(page.locator('video, audio').count())
            self.assertIn('全能参考', page.locator('.controls').inner_text())

    def test_creative_haimian(self):
        with self.scene('haimian', 'music') as page:
            self.assertIn('[副歌]', page.locator('.lyrics').inner_text())
            self.assertEqual(page.locator('.song').count(), 4)
            self.assertEqual(page.locator('.cover img').first.bounding_box()['width'], 56)
            self.assertEqual(page.locator('.song').first.bounding_box()['height'], 72)
            self.assertEqual(page.locator('.liked').count(), 1)
        with self.scene('haimian', 'agent', '--view','agent', '--width','480') as page:
            self.assertEqual(page.locator('.message').count(), 2)
            self.assertEqual(page.locator('.song').count(), 2)
            self.assertIn('前奏', page.locator('.composer').inner_text())
        with self.scene('haimian', 'music', '--frame','none') as page:
            self.assertFalse(page.locator('.custom-form, audio').count())
            self.assertEqual(page.locator('.duration').first.inner_text(), '03:26')

    def test_jupyter_saved_markdown_table_stream_and_plot(self):
        path = Path(__file__).resolve().parents[1] / 'examples/scores.ipynb'
        with self.page('--input', str(path), '--active-cell', '2') as page:
            self.assertEqual(page.locator('.cell').count(), 4)
            self.assertEqual(page.locator('.cell.active').get_attribute('data-index'), '2')
            self.assertIn('scores', page.locator('.notebook-title').inner_text())
            self.assertIn('Python 3', page.locator('.kernel').inner_text())
            self.assertTrue(page.locator('.menubar').is_visible())
            self.assertTrue(page.locator('.toolbar').is_visible())
            self.assertEqual(page.locator('.cell h2').inner_text(), '班级成绩分析')
            self.assertEqual(page.locator('.output table tbody tr').count(), 4)
            self.assertIn('7.5', page.locator('.cell.active td').all_inner_texts())
            self.assertIn('进步最大的是 A 班', page.locator('.cell[data-index="3"]').inner_text())
            self.assertGreater(page.locator('.cell img').bounding_box()['width'], 400)

    def test_jupyter_inert_text_and_selected_output(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'case.ipynb'
            url = 'https://example.invalid/no.png'
            payload = f'<img src="{url}" onerror="alert(1)">'
            file.write_text(json.dumps(dict(nbformat=4, cells=[
                dict(cell_type='markdown', source=f'![alt]({url})\n{payload}'),
                dict(cell_type='code', source='pass', execution_count=3),
                dict(cell_type='code', source='print(' + repr(payload) + ')', execution_count=15, outputs=[
                    dict(output_type='execute_result', execution_count=15, data={
                        'text/html': '<script>alert(1)</script><table><tr><td>' + payload + 'ok</td></tr></table>'}),
                    dict(output_type='error', traceback=['\u001b[31mValueError\u001b[0m: 参数错误'])])
            ])), encoding='utf-8')
            with self.page('--input', str(file), '--frame', 'none', '--cells', '1,3', '--width', '360') as page:
                self.assertEqual(page.locator('.cell').count(), 2)
                self.assertEqual(page.locator('#workspace img, #workspace script, #workspace [onerror]').count(), 0)
                self.assertIn(payload, page.locator('.cell[data-index="3"] .input').inner_text())
                self.assertIn('[15]', page.locator('.cell[data-index="3"]').inner_text())
                self.assertEqual(page.locator('td').inner_text(), 'ok')
                self.assertIn('ValueError: 参数错误', page.locator('.cell[data-index="3"]').inner_text())
                self.assertFalse(page.locator('.toolbar').is_visible())

    def test_jupyter_session_and_snippet(self):
        with self.page('--preset', 'jupyter', '--frame', 'session', '--width', '480', '--text', 'print(123)',
                       '--cell-output', '123', '--execution-count', '9') as page:
            self.assertFalse(page.locator('.menubar').is_visible())
            self.assertTrue(page.locator('.toolbar').is_visible())
            self.assertIn('[9]', page.locator('.cell').inner_text())
            self.assertIn('123', page.locator('.output').inner_text())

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
