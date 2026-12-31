import json


class PacketTracerGuiMixin:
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
