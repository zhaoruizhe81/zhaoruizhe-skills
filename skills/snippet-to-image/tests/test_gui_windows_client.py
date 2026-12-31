import json
import tempfile
from pathlib import Path

from scripts.engines.browser import GUI_ROOT


class WindowsClientGuiMixin:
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
