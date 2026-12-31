import json


class WindowsServerGuiMixin:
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
