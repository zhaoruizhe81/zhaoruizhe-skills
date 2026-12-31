import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path

from scripts.apps.surfaces import SURFACES, Surface


GUI = Path(__file__).resolve().parents[1] / 'gui'


class SurfaceTests(unittest.TestCase):
    def test_registered_views_including_framed_editors(self):
        from scripts.apps.catalog import ALL_SPECS

        templates = [spec.template for spec in ALL_SPECS if spec.template]
        self.assertEqual({template.folder for template in templates}, set(SURFACES))
        for template in templates:
            with self.subTest(template=template.name):
                self.assertEqual(SURFACES[template.folder].targets['workspace'], template.selector)

    def test_all_gui_templates_have_one_surface(self):
        folders = {path.parent.relative_to(GUI).as_posix() for path in GUI.rglob('index.html')}
        self.assertTrue(folders)
        self.assertEqual(set(SURFACES), folders)
        for folder, surface in SURFACES.items():
            with self.subTest(folder=folder):
                self.assertIsInstance(surface, Surface)
                self.assertEqual(surface.targets['workspace'], '#workspace')
                self.assertGreater(len(surface.targets), 1)
                page = (GUI / folder / 'index.html').read_text(encoding='utf-8')
                self.assertEqual(page.count('id="workspace"'), 1)

    def test_only_documented_versions_and_interface_languages(self):
        versions = {key: item.version for key, item in SURFACES.items() if item.version != 'default'}
        self.assertLessEqual({'vmware': '17', 'xshell': '5', 'jupyter': '7',
                                    'hadoop': '3.4.2', 'spark': '3.5.7', 'ensp': '1.3.00.200T',
                                    'packet-tracer': '8.2.0', 'windows-server': '2019', 'windows-client': '11',
                                    'ssms': '19', 'access': '2019'}.items(), versions.items())
        self.assertEqual(SURFACES['ssms'].versions, ('19', '18'))
        self.assertEqual(SURFACES['windows-client'].versions, ('11', '10'))
        for folder, surface in SURFACES.items():
            with self.subTest(folder=folder):
                if folder in ('wireshark', 'ensp', 'windows-server', 'windows-client', 'ssms', 'access'):
                    self.assertEqual(surface.locales, ('zh-CN', 'en-US'))
                elif folder == 'packet-tracer':
                    self.assertEqual(surface.locales, ('en-US', 'zh-CN'))
                elif folder in ('idea', 'eclipse', 'jupyter', 'hadoop', 'spark'):
                    self.assertEqual(surface.locales, ('en-US',))
                elif folder in ('vmware', 'xshell', 'navicat', 'navicat/query', 'doubao', 'jimeng',
                                'haimian', 'deepseek', 'kimi', 'coze', 'qwen', 'yuanbao', 'wenxin',
                                'xinghuo', 'bailian', 'wanxiang', 'kling'):
                    self.assertEqual(surface.locales, ('zh-CN',))
                self.assertTrue(surface.locales)
                self.assertEqual(len(set(surface.locales)), len(surface.locales))
                self.assertEqual(surface.versions[0], surface.version)

    def test_target_lookup_cannot_change_registered_selectors(self):
        surface = SURFACES['idea']
        with self.assertRaises(FrozenInstanceError):
            surface.version = 'other'
        targets = surface.targets
        self.assertIsInstance(targets, dict)
        targets['editor'] = 'body'
        targets['custom'] = '*'
        self.assertEqual(surface.targets['editor'], '#workspace .editor')
        self.assertNotIn('custom', surface.targets)
        for raw in ('#workspace', '.editor', 'editor, body', 'editor *', ''):
            with self.subTest(raw=raw), self.assertRaises(KeyError):
                surface.targets[raw]

    def test_names_and_fixed_selectors_are_scoped_to_workspace(self):
        # Only IDs, classes, child positions and downward traversal are needed.
        name = r'[a-z][a-z0-9]*(?:-[a-z0-9]+)*'
        part = rf'[.#]{name}(?:\.{name})*(?::first-child|:first-of-type|:nth-child\(2\))?'
        for folder, surface in SURFACES.items():
            for key, selector in surface.targets.items():
                with self.subTest(folder=folder, key=key):
                    self.assertRegex(key, rf'\A{name}\Z')
                    if key != 'workspace':
                        self.assertRegex(selector, rf'\A#workspace {part}(?:(?: | > ){part})*\Z')

    def test_distinct_controls_and_panes(self):
        expected = {
            'access': {'ribbon': '.access-ribbon', 'cell': '.sheet-cell.selected', 'qbe': '.qbe-grid',
                       'diagram': '.relationship-map', 'form': '.access-form', 'page': '.report-page'},
            'windows-client': {'files': '.file-list', 'join': '.domain-join', 'details': '.network-details',
                               'permissions': '.permissions', 'key': '.registry-path', 'cpu': '.cpu-graph'},
            'windows-server': {'cards': '.role-cards', 'roles': '.role-tree', 'tree': '.mmc-tree',
                               'selected': '.mmc-row.selected', 'sites': '.iis-sites', 'adapters': '.net-adapters',
                               'ipv4': '.ip-properties', 'permissions': '.permissions'},
            'packet-tracer': {'canvas': '.topology', 'selected-device': '.device.selected', 'port': '.port-label',
                              'console': '.pt-tty', 'desktop': '.desktop-grid', 'dhcp': '.wrt-pool'},
            'ensp': {'canvas': '.topology', 'selected-device': '.device.selected', 'port': '.port-label',
                     'console': '.ensp-tty', 'ipv4': '.ipv4', 'download': '.download-dialog'},
            'vmware': {'start-button': '.vm-actions > .vm-action:first-child', 'library': '.library',
                       'devices': '.devices', 'summary': '.summary', 'console': '.console-host',
                       'device-panel': '.device-panel'},
            'xshell': {'left': '.xs-pane:first-child', 'right': '.xs-pane:nth-child(2)'},
            'wireshark': {'list': '#packet-list', 'details': '#packet-details', 'bytes': '#packet-bytes'},
            'navicat': {'console': '#transcript'},
            'navicat/query': {'editor': '#editor', 'results': '#results', 'grid': '#grid'},
            'ssms': {'editor': '.sql-editor', 'grid': '.result-grid.active .ssms-grid', 'object': '.object-node.selected',
                     'operator': '.plan-node.selected', 'permissions': '.permissions'},
            'idea': {'editor': '.editor', 'console': '.console', 'project': '.project'},
            'eclipse': {'project': '.package-explorer', 'variables': '.variables'},
            'jupyter': {'active-cell': '.cell.active', 'input': '.cell.active > .input'},
            'coze': {'preview': '.cz-preview', 'canvas': '.wf-canvas', 'run-button': '.wf-tools .wf-run'},
            'bailian': {'canvas': '.canvas', 'selected-node': '.node.selected', 'trial': '.panel.trial'},
            'xinghuo': {'library': '.library'},
            'haimian': {'songs': '.song-list'},
        }
        for folder, controls in expected.items():
            with self.subTest(folder=folder):
                targets = SURFACES[folder].targets
                for key, css in controls.items():
                    self.assertEqual(targets[key], '#workspace ' + css, key)

    def test_shared_names_across_chat_and_creation_templates(self):
        chat = {'thread', 'composer', 'sidebar', 'send-button'}
        for folder in ('doubao', 'deepseek', 'kimi', 'qwen', 'yuanbao', 'wenxin', 'xinghuo', 'coze'):
            with self.subTest(folder=folder):
                self.assertLessEqual(chat, SURFACES[folder].targets.keys())
        studio = {'first-record', 'first-gallery', 'composer'}
        for folder in ('jimeng', 'wanxiang', 'kling', 'wenxin'):
            with self.subTest(folder=folder):
                self.assertLessEqual(studio, SURFACES[folder].targets.keys())
