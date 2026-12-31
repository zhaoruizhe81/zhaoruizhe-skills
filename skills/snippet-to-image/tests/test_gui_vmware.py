import tempfile
from pathlib import Path


class VmwareGuiMixin:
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
