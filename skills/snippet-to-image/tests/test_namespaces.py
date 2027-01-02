"""Real plugin manifests with deliberately incompatible private declarations."""
import json
import pickle
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path

from scripts import cli
from scripts.commands import inspect
from scripts.core import manifest, request
from scripts.plugins.lifecycle import PluginRegistry
from scripts.plugins.namespaces import private_names


def install(home, app, fields, alias):
    folder = home / 'plugins' / app
    folder.mkdir(parents=True)
    data = dict(id=app, name=app, aliases=[alias], api_version=1, version='1.0.0', entry='plugin.py',
                default='main', views=[dict(view='main', options=[f['name'] for f in fields])],
                option_groups=[dict(name='LocalOptions', fields=fields)])
    (folder / 'plugin.json').write_text(json.dumps(data), encoding='utf-8')
    (folder / 'plugin.py').write_text('raise AssertionError("unexpected import")', encoding='utf-8')
    (folder / 'index.html').write_text('<div id="workspace"></div>', encoding='utf-8')


class Namespaces(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        install(self.home, 'lab-log', [
            dict(name='local_value', type='int', bounds=[0, 3], aliases=['lv', 'only-logs'], help='Number'),
            dict(name='toggle', type='bool'), dict(name='asset', type='path'),
            dict(name='caption', aliases=['marker']), dict(name='app'), dict(name='json'),
        ], 'logs')
        install(self.home, 'lab_two', [
            dict(name='local_value', choices=['x', 'y'], aliases=['lv'], help='Letter'),
            dict(name='toggle', type='strings'), dict(name='asset', parse='names'),
            dict(name='marker', type='int'), dict(name='app', type='bool'), dict(name='json', type='int'),
        ], 'second')
        self.registry = PluginRegistry(self.home)
        self.assertFalse(self.registry.snapshot.issues)
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(self.registry.use())
        self.parser = cli.make_parser()

    def parse(self, *args):
        values = vars(self.parser.parse_args(args))
        return manifest.cli_values(values, self.parser.option_specs)

    def layer(self, **raw):
        return manifest.layer(raw, self.parser.option_specs, self.home, 'item')

    def jobs(self, defaults, *items):
        from scripts.batch import batch_items
        data = dict(version=2, defaults=defaults, items=list(items))
        return list(batch_items(self.home / 'example.json', self.parser, data=data))

    def test_cli_choices_types_aliases_and_order(self):
        for key in ('--local-value', '--lv'):
            self.assertEqual(self.parse(key, '0', '--app=logs', '--toggle', '--marker', 'X'),
                             dict(preset='logs', local_value=0, toggle=True, caption='X'))
            self.assertEqual(self.parse('--app', 'second', f'{key}=y', '--marker=4', '--toggle', 'A', '--toggle=B'),
                             dict(preset='second', local_value='y', marker=4, toggle=['A', 'B']))
            with self.assertRaisesRegex(ValueError, '--app'):
                self.parse(key, '0')
        for args in (('--lab-log.local-value', '4'), ('--lab_two.local-value=z',),
                     ('--app', 'lab-log', '--lab_two.local-value=y'), ('--app', 'idea', '--lv=9'),
                     ('--lab-log.toggle', '--lab_two.marker=2'), ('--app=second', '--only-logs=1')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                self.parse(*args)
        self.assertEqual(self.parse('--lab-log.local-value=2', '--lab-log.asset', 'file'),
                         dict(preset='lab-log', local_value=2, asset=Path('file')))
        self.assertEqual(self.parse('--lv=x', '--lab_two.toggle=A'),
                         dict(preset='lab_two', local_value='x', toggle=['A']))
        self.assertEqual(vars(self.parser.parse_args(['--', '--lab-log.toggle'])), {'_file': Path('--lab-log.toggle')})

    def test_v2_normalization_is_strict_and_owner_specific(self):
        self.assertEqual(self.layer(**{'lab-log.local_value': 1, 'lab-log.asset': 'a'}),
                         dict(preset='lab-log', local_value=1, asset=self.home / 'a'))
        self.assertEqual(self.layer(app='second', local_value='x', asset=['a', 'b']),
                         dict(preset='second', local_value='x', asset='a,b'))
        for raw in (dict(local_value=1), dict(app='logs', local_value=True), dict(app='logs', local_value=4),
                    dict(app='second', local_value=3), dict(app='second', local_value='z'),
                    {'app': 'logs', 'lab_two.toggle': None}, {'lab-log.lv': 1}, {'lab-log.text': 'x'},
                    {'app': 'logs', 'local_value': 1, 'lab-log.local_value': 2}, {'lab-log.local-value': 2}):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, 'item[.]'):
                self.layer(**raw)

    def test_legacy_app_and_json_are_scoped_to_the_selected_software(self):
        legacy = dict(preset='lab-log', app='v1', json='abc')
        self.assertEqual(self.layer(**legacy), legacy)
        for prefix in ('plugin', 'lab-log'):
            args = self.parser.parse_args(['--app', 'lab-log', f'--{prefix}.app=v1', f'--{prefix}.json=abc', '--json'])
            self.assertEqual(vars(args), dict(legacy, _json=True))
            self.assertEqual(self.layer(**{'app': 'lab-log', f'{prefix}.app': 'v1', f'{prefix}.json': 'abc'}), legacy)
        self.assertEqual(self.parse('--app', 'second', '--plugin.app', '--plugin.json=2'),
                         dict(preset='second', app=True, json=2))
        with self.assertRaisesRegex(ValueError, 'app conflicts with preset'):
            self.layer(preset='idea', app='jy')
        self.assertEqual(self.jobs(dict(preset='idea'), dict(app='jy', playhead=2))[0][1]['preset'], 'jy')
        self.assertEqual(self.jobs(dict(preset='lab-log'), dict(app='v1', json='abc'))[0][1], legacy)
        self.assertEqual(self.jobs(legacy, dict(app='jy'))[0][1], dict(preset='jy'))

    def test_batch_switch_drops_foreign_defaults_but_keeps_the_next_item_independent(self):
        defaults = {'app': 'logs', 'lab-log.local_value': 2, 'toggle': True, 'asset': 'a'}
        other = {'app': 'second', 'lab_two.local_value': 'x', 'toggle': ['b']}
        first, switched, explicit, reset, last = self.jobs(
            defaults, {}, dict(app='second'), other, {'lab-log.toggle': None}, {})
        self.assertEqual(first[1], dict(preset='logs', local_value=2, toggle=True, asset=self.home / 'a'))
        self.assertEqual(switched[1], dict(preset='second'))
        self.assertEqual(explicit[1], dict(preset='second', local_value='x', toggle=['b']))
        self.assertEqual(explicit[2]['local_value'], 'item')
        self.assertNotIn('toggle', reset[1])
        self.assertEqual(first[1:], last[1:])
        with self.assertRaisesRegex(ValueError, 'item 2: item[.]lab_two'):
            self.jobs(defaults, {}, {'lab_two.toggle': ['b']})

    def test_render_and_batch_keep_only_short_fields_and_protect_only_paths(self):
        from scripts.commands.render import manifest_requests, read_requests
        from scripts.core.resources import dependencies

        source = self.home / 'sample.txt'
        manifest_file = self.home / 'jobs.json'
        items = [{'app': 'logs', 'lab-log.asset': source.name, 'lab-log.local_value': 2, 'output': 'a.png'},
                 {'app': 'second', 'lab_two.asset': source.name, 'lab_two.local_value': 'x', 'output': 'b.png'}]
        manifest_file.write_text(json.dumps(dict(version=2, items=items)), encoding='utf-8')
        first, second = manifest_requests(manifest_file, self.parser)
        args = ['--app=logs', '--lab-log.asset', str(source), '--lv=2', '-o', str(self.home / 'a.png')]
        direct = next(read_requests(args, self.parser))
        self.assertEqual(first.supplied(), direct.supplied())
        self.assertEqual(set(first.supplied()), {'preset', 'asset', 'local_value', 'output'})
        self.assertEqual(second.asset, source.name)
        self.assertEqual([r.path for r in dependencies(first.supplied())], [source])
        self.assertFalse(list(dependencies(second.supplied())))

    def test_invalid_later_item_protects_namespaced_paths_without_app(self):
        from scripts.commands.render import _manifest_inputs, main

        path = self.home / 'jobs.json'
        target = self.home / 'original.png'
        target.write_bytes(b'original')
        first = dict(text='keep', output=target.name)
        for owner, expected in [('lab-log', [target]), ('lab_two', [])]:
            for item in ({f'{owner}.asset': target.name}, {f'{owner}.toggle': None, 'asset': target.name}):
                with self.subTest(item=item):
                    data = dict(version=2, items=[first, dict(item, rows=-1, output='other.png')])
                    resources = _manifest_inputs(path, data, self.parser)
                    self.assertEqual([r.path for r in resources], expected)
        path.write_text(json.dumps(dict(version=2, items=[first, {
            'lab-log.asset': target.name, 'rows': -1, 'output': 'other.png'}])), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'item 1: output would overwrite an input file'):
            main([str(path)], batch=True)
        self.assertEqual(target.read_bytes(), b'original')

    def test_invalid_item_keeps_owner_specific_path_semantics(self):
        from scripts.commands.render import _manifest_inputs

        path = self.home / 'jobs.json'
        source = self.home / 'still.png'
        for defaults, item, paths in [
            ({'app': 'second', 'asset': source.name}, {'app': 'logs'}, []),
            ({'app': 'logs', 'asset': source.name}, {'app': 'second', 'asset': source.name}, []),
            ({'app': 'logs', 'asset': source.name}, {'lab-log.asset': None}, []),
            ({'app': 'logs'}, {'lab-log.asset': source.name, 'asset': 'copy.png'}, [source, self.home / 'copy.png']),
            ({'app': 'logs'}, {'lab-log.asset': [None, source.name, 'bad\0path']}, [source]),
            ({'preset': 'logs'}, {'app': 'v1', 'asset': source.name}, [source]),
            ({'preset': 'logs'}, {'app': 'jy', 'input': source.name}, [source]),
            ({}, {'lab-log.local_value': -1, 'asset': source.name}, [source]),
            ({}, {'lab_two.local_value': 'bad', 'asset': source.name}, []),
            ({}, {'lab_two.asset': source.name, 'lab-log.toggle': True}, []),
            ({}, {'lab-log.asset': source.name, 'lab_two.toggle': ['x']}, [source]),
        ]:
            with self.subTest(defaults=defaults, item=item):
                data = dict(version=2, defaults=defaults, items=[dict(item, rows=-1)])
                self.assertEqual([r.path for r in _manifest_inputs(path, data, self.parser)], paths)

    def test_foreign_field_cannot_hide_an_uncleared_input_on_a_failed_switch(self):
        from scripts.commands.render import _manifest_inputs

        install(self.home, 'source-app', [dict(name='slot', type='path', clear_explicitly='requires source')], 'src')
        install(self.home, 'other-app', [dict(name='slot', type='int')], 'dest')
        self.registry.refresh()
        with self.registry.use():
            parser = cli.make_parser()
            source = self.home / 'source.png'
            scene = self.home / 'scene.json'
            for fields, expected in [({}, [source, scene]), ({'slot': None}, [scene]), ({'slot': 2}, [scene])]:
                with self.subTest(fields=fields):
                    item = dict(fields, app='dest', input=scene.name, rows=-1)
                    data = dict(version=2, defaults=dict(app='src', slot=source.name), items=[item])
                    inputs = _manifest_inputs(self.home / 'jobs.json', data, parser)
                    self.assertCountEqual([r.path for r in inputs], expected)

    def test_theme_conflict_retains_the_type_of_the_bound_field(self):
        from scripts.commands.render import _manifest_inputs

        for app, key, expected in [('logs', 'lab-log.asset', ['a.png']), ('second', 'lab_two.asset', [])]:
            for spelling in (key, 'asset'):
                with self.subTest(app=app, spelling=spelling):
                    item = {spelling: 'a.png', 'theme': 'light'}
                    data = dict(version=2, defaults=dict(app=app), items=[item])
                    inputs = _manifest_inputs(self.home / 'jobs.json', data, self.parser)
                    self.assertEqual([r.path for r in inputs], [self.home / name for name in expected])
        for app, foreign, expected in [('logs', 'cmd.right_input', ['a.png', 'b.png']),
                                       ('second', 'lab-log.asset', ['b.png'])]:
            with self.subTest(app=app, foreign=foreign):
                item = {'asset': 'a.png', foreign: 'b.png', 'theme': 'light'}
                data = dict(version=2, defaults=dict(app=app), items=[item])
                inputs = _manifest_inputs(self.home / 'jobs.json', data, self.parser)
                self.assertCountEqual([r.path for r in inputs], [self.home / name for name in expected])

    def test_conflicting_qualified_paths_keep_their_own_types_and_resets(self):
        from scripts.commands.render import _manifest_inputs

        for defaults, item, expected in [
            ({'app': 'second'}, {'lab-log.asset': ['a', None, 'bad\0path', 'b'], 'asset': 'label'}, ['a', 'b']),
            ({'app': 'logs', 'asset': 'old'}, {'lab_two.asset': 'label'}, ['old']),
            ({'app': 'logs', 'asset': 'old'}, {'lab_two.asset': 'label', 'lab-log.asset': None}, []),
            ({'app': 'cmd', 'right_input': 'old'}, {'xshell.right_input': 'a', 'cmd.right_input': None}, ['a']),
            ({'app': 'cmd', 'right_input': 'old'}, {'xshell.right_input': 'a', 'cmd.right_text': 'log'}, ['a']),
            ({}, {'cmd.right_input': 'a', 'xshell.right_input': 'b', 'lab-log.asset': 'c',
                  'lab_two.asset': 'label', 'unknown.right_input': 'bogus'}, ['a', 'b', 'c']),
            ({}, {'app': 'second', 'lab-log.asset': 'a', 'lab_two.asset': 'label',
                  'input': ['one', 'two']}, ['a', 'one', 'two']),
        ]:
            with self.subTest(defaults=defaults, item=item):
                data = dict(version=2, defaults=defaults, items=[dict(item, rows=-1)])
                inputs = _manifest_inputs(self.home / 'jobs.json', data, self.parser)
                self.assertCountEqual([r.path for r in inputs], [self.home / name for name in expected])

    def test_request_defaults_pickle_and_inspection_use_each_group(self):
        for app, default, kind, help_text in [('lab-log', False, 'int', 'Number'), ('lab_two', (), 'str', 'Letter')]:
            req = request.Request.from_values({'preset': app})
            self.assertEqual(req.toggle, default)
            self.assertEqual(req.supplied(), {'preset': app})
            self.assertEqual(pickle.loads(pickle.dumps(req)), req)
            data = inspect._query('options', inspect._parse('options', [app]))['options']
            info = data['local_value']
            self.assertEqual((info['type'], info['help'], info['group']), (kind, help_text, 'LocalOptions'))
            self.assertEqual(info['qualified_name'], app + '.local_value')
            self.assertEqual(info['qualified_flag'], f'--{app}.local-value')
            self.assertIn('--lv', info['aliases'])
            self.assertEqual(data['app']['flag'], '--app')
            self.assertEqual(data['plugin.app']['qualified_flag'], f'--{app}.app')
        for group in cli.SECTIONS:
            if getattr(group, 'cli_group', None) == 'LocalOptions':
                self.assertIs(pickle.loads(pickle.dumps(group)), group)

    def test_registry_refresh_changes_both_syntax_and_metadata(self):
        with tempfile.TemporaryDirectory() as other, PluginRegistry(other).use():
            self.assertNotIn('local_value', cli.make_parser().option_specs)
            self.assertFalse(private_names('lab-log'))
            self.assertNotIn('local_value', manifest.options_for('lab-log').metadata)
        self.assertTrue(private_names('lab-log'))
        (self.home / 'disabled.json').write_text('["lab-log", "xshell"]', encoding='utf-8')
        self.registry.refresh()
        with self.registry.use():
            parser = cli.make_parser()
            self.assertEqual(vars(parser.parse_args(['--lv=x'])), {'local_value': 'x'})
            self.assertFalse(private_names('lab-log'))
            self.assertNotIn('clock', manifest.GROUPS[3])
            self.assertEqual(cli.CHOICES['local_value'], ('x', 'y'))
            self.assertEqual(cli.ALIASES['local_value'], ('lv',))
        self.assertIn('clock', manifest.GROUPS[3])
        self.assertTrue(private_names('lab-log'))
