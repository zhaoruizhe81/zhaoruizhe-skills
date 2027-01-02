"""Preflight uses declarations, including those of unavailable applications."""
import json

from scripts.batch import batch_items
from scripts.capabilities.media import ImageField, scene_images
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
            self.assertEqual(declared_inputs('stills').assets, (ImageField('still', False),))
        with self.registry.use():
            self.assertEqual(declared_inputs('stills').assets, (ImageField('preview', False),))

    def test_spelling_follows_each_provider_even_if_disabled(self):
        self.scene.write_text(json.dumps({'still': ' photo.png'}), encoding='utf-8')
        self.place('literal', views=[dict(view='main', assets=['still'])])
        self.place('trimmed', views=[dict(view='main', assets=['still'], trim_assets=['still'])])
        for disabled in ([], ['literal', 'trimmed']):
            self.state.write_text(json.dumps(disabled), encoding='utf-8')
            self.registry.refresh()
            with self.subTest(disabled=disabled), self.registry.use() as generation:
                self.assertFalse(generation.snapshot.issues)
                self.assertEqual(self.resources(app='literal'), {'scene.json', ' photo.png'})
                self.assertEqual(self.resources(app='trimmed'), {'scene.json', 'photo.png'})
                self.assertEqual(self.resources(app='unknown'), {'scene.json', ' photo.png', 'photo.png'})

    def test_trim_rule_must_refer_to_a_declared_asset(self):
        self.place('invalid', views=[dict(view='main', assets=['still'], trim_assets=['other'])])
        with self.registry.use() as state:
            issue, = state.snapshot.issues
            self.assertEqual(issue.id, 'invalid')
            self.assertIn('trim_assets', issue.error)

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

    def test_invalid_view_and_explicit_reset_have_different_asset_scopes(self):
        with self.registry.use():
            parser = make_parser()
            defaults = dict(app='win11', view='browser', input=self.scene.name)
            for view in (['browser'], [], {}, True, False, 0, 1.25, '', 'missing', None):
                with self.subTest(view=view):
                    data = dict(version=2, defaults=defaults, items=[dict(view=view, rows=-1)])
                    resource, = batch_items(self.root / 'jobs.json', parser, data=data, indexing=True)
                    self.assertEqual(resource.path, self.scene)
                    self.assertEqual(resource.assets, () if view is None else (ImageField('screen', False),))

    def test_unavailable_qualified_input_uses_only_its_own_declaration(self):
        options = [dict(name='sidecar', type='path'), dict(name='caption'),
                   dict(name='destination', type='path', exclusive='output')]
        self.place('stillbox', entry='raise AssertionError("imported")',
                   views=[dict(view='main', options=['sidecar', 'caption', 'destination'])],
                   option_groups=[dict(name='StillOptions', fields=options)])
        self.state.write_text('["stillbox"]', encoding='utf-8')
        with self.registry.use():
            for app in ('cmd', 'misspelled'):
                with self.subTest(app=app):
                    fields = {'stillbox.sidecar': 'photo.png', 'stillbox.caption': 'label.png',
                              'stillbox.destination': 'target.png', 'bogus.sidecar': 'other.png'}
                    expected = {'scene.json', 'photo.png'}
                    if app == 'misspelled':
                        expected.update(('preview.png', 'screen.png'))
                    self.assertEqual(self.resources(app=app, **fields), expected)

    def test_failed_mode_switch_combines_only_the_two_views(self):
        self.place('pictures', default='main', views=[
            dict(view='main', assets=['still']), dict(view='detail', assets=['still', 'preview'],
                                                    trim_assets=['still']), dict(view='unused', assets=['comments'])])
        with self.registry.use() as generation:
            self.assertFalse(generation.snapshot.issues)
            defaults = dict(app='pictures', view='detail', input=self.scene.name)
            parser = make_parser()
            for item in [dict(ansi=True), dict(mode='ansi', rows=-1), dict(lexer='python', input=self.scene.name)]:
                with self.subTest(item=item):
                    data = dict(version=2, defaults=defaults, items=[item])
                    resource, = batch_items(self.root / 'jobs.json', parser, data=data, indexing=True)
                    self.assertEqual(resource.path, self.scene)
                    self.assertCountEqual(resource.assets, [ImageField('still', False), ImageField('still', True),
                                                            ImageField('preview', False)])

    def test_malformed_scene_paths_do_not_hide_other_inputs(self):
        for invalid in ('bad\ud800.png', 'bad\udc80.png', 'bad\x00.png'):
            with self.subTest(invalid=invalid), self.registry.use():
                data = dict(preview=invalid, captions=[dict(image='still.png')])
                self.scene.write_text(json.dumps(data), encoding='utf-8')
                self.assertEqual(self.resources(app='jy'), {'scene.json', 'still.png'})
