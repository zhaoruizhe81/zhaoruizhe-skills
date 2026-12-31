import json


class EnspGuiMixin:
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
