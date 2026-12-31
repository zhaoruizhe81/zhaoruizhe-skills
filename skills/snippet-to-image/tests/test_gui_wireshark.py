import json
from pathlib import Path


class WiresharkGuiMixin:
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
