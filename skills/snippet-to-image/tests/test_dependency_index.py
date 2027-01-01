"""Preflight uses declarations, including those of unavailable applications."""
import json

from scripts.batch import batch_items
from scripts.capabilities.media import scene_images
from scripts.cli import make_parser
from scripts.core.dependency_index import declared_inputs
from scripts.plugins import PluginRegistry
from test_plugin_manager import PluginHome


class InputDeclarations(PluginHome):
    def setUp(self):
        super().setUp()
        self.registry = PluginRegistry(self.home)
        self.scene = self.root / 'scene.json'
        self.scene.write_text(json.dumps(dict(still='still.png', preview='preview.png',
                                              screen='screen.png', comments='text.png')), encoding='utf-8')

    def resources(self, **item):
        paths = set()
        manifest = dict(version=2, items=[dict(input=self.scene.name, output='out.png', **item)])
        for entry in batch_items(self.root / 'jobs.json', make_parser(), data=manifest, indexing=True):
            paths.add(entry.path)
            if entry.assets:
                paths.update(scene_images(entry.path, entry.assets))
        return {p.name for p in paths}

    def test_disabled_declarations_follow_the_generation_without_importing_code(self):
        entry = self.place('stillbox', aliases=['stills'], entry='raise AssertionError("imported")',
                           views=[dict(view='main', assets=['still'], options=['sidecar'])],
                           option_groups=[dict(name='StillOptions', fields=[dict(name='sidecar', type='path')])])
        self.state.write_text('["stillbox", "windows-client"]', encoding='utf-8')
        with self.registry.use():
            for name in ('stills', 'stillbox'):
                self.assertEqual(self.resources(app=name, sidecar='cover.png'),
                                 {'scene.json', 'still.png', 'cover.png'})
            self.assertEqual(self.resources(**{'stillbox.sidecar': 'cover.png'}),
                             {'scene.json', 'still.png', 'cover.png'})
            self.assertEqual(self.resources(app='win10'), {'scene.json', 'screen.png'})
            data = json.loads(entry.read_text(encoding='utf-8'))
            data['views'][0]['assets'] = ['preview']
            entry.write_text(json.dumps(data), encoding='utf-8')
            self.registry.refresh()
            self.assertEqual(declared_inputs('stills').assets, ('still',))
        with self.registry.use():
            self.assertEqual(declared_inputs('stills').assets, ('preview',))

    def test_quarantine_cannot_hide_host_inputs_or_steal_an_active_alias(self):
        self.place('broken', aliases=['jy'], views=[dict(view='main', assets=['still'])],
                   option_groups=[dict(name='TestOptions', fields=[dict(name='input', type='str')])])
        with self.registry.use() as state:
            self.assertIn('broken', {issue.id for issue in state.snapshot.issues})
            self.assertEqual(self.resources(app='broken'), {'scene.json', 'still.png'})
            self.assertEqual(self.resources(app='jy'), {'scene.json', 'preview.png'})

    def test_unknown_selector_only_reserves_known_asset_fields(self):
        with self.registry.use():
            self.assertEqual(self.resources(app='misspelled'), {'scene.json', 'preview.png', 'screen.png'})
            self.assertEqual(self.resources(app='vm', view='settings'), {'scene.json'})
            self.assertEqual(self.resources(), {'scene.json'})

    def test_malformed_scene_paths_do_not_hide_other_inputs(self):
        for invalid in ('bad\ud800.png', 'bad\udc80.png', 'bad\x00.png'):
            with self.subTest(invalid=invalid), self.registry.use():
                data = dict(preview=invalid, captions=[dict(image='still.png')])
                self.scene.write_text(json.dumps(data), encoding='utf-8')
                self.assertEqual(self.resources(app='jy'), {'scene.json', 'still.png'})
