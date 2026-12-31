import unittest

from workspace_case import WorkspaceCase


class SharedControls(WorkspaceCase, unittest.TestCase):
    def test_labels_stay_text_and_styles_stay_in_the_workspace(self):
        with self.access('datasheet', '--frame', 'none') as page:
            result = page.evaluate("""() => {
                const ui = window.SnippetUI;
                const outer = ui.element(document.body, 'ui-button');
                const panel = ui.element(document.getElementById('workspace'));
                const tabs = ui.tabs(panel, 'sample', [0, false, '<b>literal</b>'], 2);
                const button = ui.button(panel, 'sample', '<i>literal</i>');
                const mark = ui.mark(panel, 'sample', 'mixed');
                return [getComputedStyle(outer).display, getComputedStyle(button).display,
                        getComputedStyle(outer).getPropertyValue('--ui-accent'),
                        Array.from(tabs.children, tab => tab.textContent), button.textContent,
                        !!panel.querySelector('b,i'), mark.getAttribute('aria-checked'),
                        mark.classList.contains('checked')];
            }""")
            self.assertEqual(result, ['block', 'flex', '', ['0', 'false', '<b>literal</b>'],
                                      '<i>literal</i>', False, 'mixed', False])

    def test_localized_tabs_keep_their_capture_classes(self):
        cases = [
            (self.access('designer', '--panel', 'lookup', '--locale', 'en-US'),
             'access', '.field-tab.active', 'Lookup'),
            (self.ssms('security', '--panel', 'permissions', '--locale', 'en-US'),
             'ssms', '.sd-tab.sd-active', 'Explicit'),
            (self.client('domain', '--locale', 'en-US'),
             'windows-client', '.cd-tab.active', 'Computer Name'),
            (self.server('sharing', '--panel', 'security', '--locale', 'en-US'),
             'windows-server', '.property-tab.active', 'Security'),
        ]
        for case, theme, selector, expected in cases:
            with self.subTest(theme=theme), case as page:
                self.assertEqual(page.locator('#workspace').get_attribute('data-ui-theme'), theme)
                self.assertEqual(page.locator('html').get_attribute('lang'), 'en-US')
                self.assertEqual(page.locator(f'.ui-tabs {selector}[aria-selected=true]').text_content(), expected)

    def test_console_frames_and_selected_rows(self):
        for render, view, key, prefix in [(self.client, 'services', 'DHCP Client', 'admin'),
                                          (self.server, 'dns', 'www', 'mmc')]:
            for frame in ('workspace', 'session', 'none'):
                with self.subTest(view=view, frame=frame), render(view, '--node', key, '--frame', frame) as page:
                    self.assertEqual(page.locator('.ui-toolbar').count(), int(frame == 'workspace'))
                    self.assertEqual(bool(page.locator('.ui-tree-entry').count()), frame != 'none')
                    row = page.locator(f'.ui-report .{prefix}-row.selected')
                    self.assertIn(key, row.text_content())
                    self.assertEqual(row.evaluate('n => getComputedStyle(n).backgroundColor'), 'rgb(0, 120, 215)')

    def test_registry_path_and_disk_header_edges(self):
        with self.client('registry', '--node', 'HideFileExt') as page:
            path = page.locator('.registry-path .admin-text')
            self.assertEqual(path.first.bounding_box()['y'], path.last.bounding_box()['y'])
        with self.client('disks', '--node', 'D:') as page:
            columns = page.locator('.volume-table .admin-column')
            self.assertEqual(columns.first.evaluate('n => getComputedStyle(n).borderRightWidth'), '1px')
            self.assertEqual(columns.last.evaluate('n => getComputedStyle(n).borderRightWidth'), '0px')
