"""Resource declarations, dependency isolation and the real offline Chromium loader."""
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.apps.registry import Template
from scripts.engines.browser import Browser
from scripts.plugins import discovery
from scripts.plugins.assets import ComponentError, describe_assets, validate_assets
from scripts.plugins.lifecycle import PluginRegistry


GUI = discovery.GUI_ROOT


class PluginAssets(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.root = self.home / 'plugins' / 'sample'
        self.root.mkdir(parents=True)
        self.page = self.root / 'index.html'
        self.registry = PluginRegistry(self.home)

    def plugin(self, *, builtin=False, **data):
        return discovery.Plugin('sample', self.root, data, builtin)

    def test_generated_inventory_covers_nested_pages_and_python_images(self):
        for name, files in [('jianying', {'app.js', 'demo.json', 'stills/road.jpg'}),
                            ('navicat', {'index.html', 'query/index.html', 'query/query.js'})]:
            with self.subTest(name=name):
                plugin = discovery.read_plugin(GUI / name, builtin=True)
                generated = describe_assets(plugin, plugin.data['surfaces'])
                for key, value in generated.items():
                    self.assertEqual(plugin.data[key], value)
                self.assertTrue(files.issubset(generated['resources']))
                self.assertNotIn('plugin.json', generated['resources'])
                self.assertNotIn('plugin.py', generated['resources'])

    def test_missing_builtin_assets_are_isolated_before_import(self):
        gui = self.home / 'gui'
        target = shutil.copytree(GUI / 'jianying', gui / 'jianying')
        shutil.copytree(GUI / 'components', gui / 'components')
        (target / 'plugin.py').write_text('raise AssertionError("unexpected import")')
        with patch.object(discovery, 'GUI_ROOT', gui):
            for name in ('app.js', 'dialogs.css', 'stills/dusk.jpg'):
                missing = target / name
                missing.unlink()
                state = self.registry.refresh()
                self.assertFalse(state.active)
                self.assertEqual([i.id for i in state.issues], ['jianying'])
                self.assertIn(name, state.issues[0].error)
                shutil.copyfile(GUI / 'jianying' / name, missing)
            self.assertFalse(self.registry.refresh().issues)

    def test_old_manifest_and_new_allowlist_follow_html_css_and_js(self):
        self.page.write_text('''<!-- <script src="absent.js"></script> -->
            <link rel=stylesheet href="styles/theme.css?v=1"><script src=app.js></script>
            <style>.icon {background: url('#paint')}</style><img src="data:image/png;base64,AA==">
            <img srcset="poster.jpg 1x, poster.jpg 2x">''')
        styles = self.root / 'styles'
        styles.mkdir()
        (styles / 'theme.css').write_text('''/* url(bad.png) */ @import url(../base.css);
            @import "../more.css"; #sample {background: url('../image%20one.png')}''')
        (self.root / 'app.js').write_text('import {make} from "./helper.js";')
        for name in ('base.css', 'more.css', 'image one.png', 'poster.jpg', 'helper.js'):
            (self.root / name).touch()
        plugin = self.plugin()
        validate_assets(plugin)
        files = describe_assets(plugin, ['sample'])['resources']
        validate_assets(self.plugin(resources=files))
        for name in files:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, name):
                validate_assets(self.plugin(resources=[f for f in files if f != name]))
        (styles / 'theme.css').unlink()
        with self.assertRaisesRegex(ValueError, 'styles/theme.css'):
            validate_assets(plugin)

    def test_foreign_undeclared_and_symlink_resources_fail_before_loading(self):
        for url in ('https://example.invalid/x.js', '//other/x.js', '../other/x.js',
                    '/other/x.js', '%2e%2e/other/x.js', '../components/ui.js', 'file:///tmp/x.js'):
            self.page.write_text(f'<script src="{url}"></script>')
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate_assets(self.plugin())
        self.page.write_text('<div></div>')
        for path in ('plugin.json', 'plugin.py', '../outside.js', '/tmp/x.js', 'folder/../x.js'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                validate_assets(self.plugin(resources=['index.html', path]))
        (self.root / 'assets').symlink_to(self.home, target_is_directory=True)
        (self.home / 'other.js').touch()
        with self.assertRaisesRegex(ValueError, 'symlink'):
            validate_assets(self.plugin(resources=['index.html', 'assets/other.js']))

    def test_transitive_versions_and_invalid_declarations(self):
        root = 'components/windows-terminal.js'
        self.page.write_text(f'<script src="../{root}"></script>')
        generated = describe_assets(self.plugin(), ['sample'])
        self.assertEqual(generated['components'], [root])
        versions = generated['component_versions']
        for name in (root, 'components/ui.js', 'components/terminal.js', 'components/font.js',
                     'vendor/xterm/lib/xterm.js', 'vendor/xterm/css/xterm.css'):
            self.assertEqual(versions[name], 1)
        validate_assets(self.plugin(components=[root]))
        for name, version in [(root, True), (root, 2), ('components/font.js', '1')]:
            with self.subTest(name=name, version=version), self.assertRaisesRegex(ComponentError, name):
                validate_assets(self.plugin(components=[root], component_versions={name: version}))
        for invalid in ([], {'components/rich.js': 1}):
            with self.assertRaisesRegex(ValueError, 'component_versions'):
                validate_assets(self.plugin(components=[root], component_versions=invalid))

    def test_refresh_reloads_component_graph_and_only_isolates_its_dependents(self):
        gui = self.home / 'gui'
        components = shutil.copytree(GUI / 'components', gui / 'components')
        manifest = components / 'manifest.json'
        catalog = json.loads(manifest.read_text())
        rich, dialogue = 'components/rich.js', 'components/dialogue.js'
        for name, deps in [('sample', [rich]), ('chat', [dialogue]), ('other', [])]:
            root = self.root.with_name(name)
            root.mkdir(exist_ok=True)
            data = dict(id=name, name=name, version='1.0.0', api_version=1, entry='plugin.py',
                        default='main', views=[dict(view='main')], components=deps)
            (root / 'plugin.json').write_text(json.dumps(data))
            (root / 'plugin.py').touch()
            (root / 'index.html').write_text('<main></main>')
        with patch.object(discovery, 'GUI_ROOT', gui):
            self.assertFalse(self.registry.snapshot.issues)
            catalog[rich]['version'] = 2
            manifest.write_text(json.dumps(catalog))
            state = self.registry.refresh()
            self.assertEqual([p.id for p in state.active], ['other'])
            self.assertEqual({i.component for i in state.issues}, {rich})
            self.assertEqual(len({i.error for i in state.issues}), 1)
            self.assertIn('version', state.issues[0].error)
            catalog[rich] = dict(version=1, requires={dialogue: 1})
            manifest.write_text(json.dumps(catalog))
            state = self.registry.refresh()
            self.assertEqual(len({i.error for i in state.issues}), 1)
            self.assertIn('cyclic', state.issues[0].error)
            shutil.copyfile(GUI / 'components/manifest.json', manifest)
            (gui / rich).unlink()
            state = self.registry.refresh()
            self.assertEqual({(i.stage, i.component) for i in state.issues}, {('component', rich)})
            self.assertEqual(len(state.issues), 2)
            shutil.copyfile(GUI / rich, gui / rich)
            self.assertFalse(self.registry.refresh().issues)

    def registry_for(self, plugin):
        state = discovery.Snapshot((plugin,), (plugin,), frozenset(), ())
        return PluginRegistry(self.home, snapshot=state)

    def test_unified_loader_injects_transitive_dependencies_and_blocks_other_requests(self):
        self.page.write_text('''<div id="workspace">OK</div>
            <script defer src="../components/ui.js"></script>
            <script src="../components/windows-terminal.js"></script>
            <script src="../components/ui.js"></script>
            <script src="../components/dialogue.js"></script><script src="app.js"></script>''')
        (self.root / 'private.json').write_text('{}')
        (self.root / 'app.js').write_text('''window.renderWorkspace = async () => {
            if (![Terminal, renderTerminalPanes, sessionFont, SnippetUI.element, renderWindowsTerminal,
                 appendRich, dialogueMessage].every(x => typeof x === 'function')) throw Error('missing API');
            if (document.querySelectorAll('script[src$="/ui.js"]').length !== 1) throw Error('duplicate');
            for (const url of ['private.json', '../components/editor.js', '../jianying/app.js',
                              'https://example.invalid/data']) {
                const ok = await fetch(url).then(r => r.ok, () => false);
                if (ok) throw Error('forbidden resource ' + url);
            }
        };''')
        template = Template('sample', 'sample', 'renderWorkspace', None, None)
        with Browser() as gui:
            for builtin in (True, False):
                plugin = self.plugin(builtin=builtin, resources=['index.html', 'app.js'],
                                     components=['components/windows-terminal.js', 'components/dialogue.js'])
                with self.subTest(builtin=builtin), self.registry_for(plugin).use():
                    png = gui.screenshot(template, {'width': 320}, 1)
                    self.assertTrue(png.startswith(b'\x89PNG'))
                    self.assertEqual(gui.browser.contexts, [])

    def test_invalid_external_warning_result_closes_page_and_browser_recovers(self):
        self.page.write_text('''<div id="workspace">ok</div><script>
            window.renderWorkspace = ({result}) => result;</script>''')
        template = Template('sample', 'sample', 'renderWorkspace', None, None)
        with self.registry_for(self.plugin()).use(), Browser() as gui:
            for result in (True, 'text', [1], {'error': 'wrong'}):
                with self.subTest(result=result), self.assertRaisesRegex(ValueError, 'sample.*renderWorkspace.*警告'):
                    gui.screenshot(template, dict(width=320, result=result), 1)
                self.assertEqual(gui.browser.contexts, [])
            self.assertTrue(gui.screenshot(template, dict(width=320, result=[]), 1).startswith(b'\x89PNG'))

    def test_external_stuck_render_closes_page_and_browser_recovers(self):
        self.page.write_text('''<div id="workspace">ok</div><script>
            window.renderWorkspace = ({mode}) => {
                if (mode === 'async') return new Promise(() => {});
                if (mode === 'sync') while (true) {}
            };</script>''')
        template = Template('sample', 'sample', 'renderWorkspace', None, None)
        with self.registry_for(self.plugin()).use(), Browser() as gui:
            with patch.dict(os.environ, SNIPPET_PLUGIN_TIMEOUT='0.6'):
                for mode in ('async', 'sync'):
                    with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, '超时'):
                        gui.screenshot(template, dict(width=320, mode=mode), 1)
                    self.assertEqual(gui.browser.contexts, [])
            self.assertTrue(gui.screenshot(template, dict(width=320, mode='ok'), 1).startswith(b'\x89PNG'))
