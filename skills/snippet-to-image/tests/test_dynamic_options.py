"""Option discovery must work before any plugin code or request class is loaded."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.plugins.discovery import GUI_ROOT, Plugin, read_plugin
from scripts.plugins.options import export_groups, option_groups, option_names, validate_groups


def plugin(name, *entries):
    group = dict(name=name.title() + 'Options', heading=name.title(), fields=list(entries))
    return Plugin(name, Path(name), {'option_groups': [group]})


class DynamicOptions(unittest.TestCase):
    def test_new_builtin_exports_its_own_order_and_shared_fields(self):
        import gui

        with tempfile.TemporaryDirectory() as tmp, patch.dict(sys.modules), patch.dict(vars(gui), __path__=[tmp]), \
                patch('scripts.plugins.discovery.GUI_ROOT', Path(tmp)), \
                patch.dict('scripts.plugins.options.SHARED_FIELDS', {('plot-demo', 'chart', 'PlotOptions'): ('plot_axis',)}):
            folder = Path(tmp) / 'plot-demo'
            folder.mkdir()
            (folder / 'options.py').write_text('''
from dataclasses import dataclass
from scripts.core.options import option

@dataclass(frozen=True, kw_only=True)
class PlotOptions:
    cli_heading = 'Plots'
    cli_order = 65
    plot_axis: str | None = option(choices=('x', 'y'))
    plot_grid: bool = option(default=False)
''', encoding='utf-8')
            primary = export_groups('plot-demo')
            shared = export_groups('chart')
            self.assertEqual(export_groups('unrelated'), [])
        self.assertEqual(primary, [dict(name='PlotOptions', heading='Plots', order=65, fields=[
            dict(name='plot_axis', type='str', choices=['x', 'y']), dict(name='plot_grid', type='bool')])])
        self.assertEqual(shared, [{**primary[0], 'shared': True, 'fields': primary[0]['fields'][:1]}])
        plot = Plugin('plot-demo', folder, {'option_groups': primary}, builtin=True)
        chart = Plugin('chart', folder, {'option_groups': shared}, builtin=True)
        sections = [g.__name__ for g in option_groups([plot, chart], __name__)]
        index = sections.index('PlotOptions')
        self.assertEqual(sections[index - 1:index + 2], ['DatabaseOptions', 'PlotOptions', 'JavaOptions'])
        self.assertEqual(option_names([chart, plot]) - option_names(()), {'plot_axis', 'plot_grid'})
        self.assertEqual(option_names([chart]) - option_names(()), {'plot_axis'})
        shared[0]['fields'][0]['choices'] = ['z']
        with self.assertRaisesRegex(ValueError, 'conflicting shared option'):
            validate_groups([chart, plot])

    def test_builtin_declarations_match_sources_and_share_subsets(self):
        plugins = {p.parent.name: read_plugin(p.parent, builtin=True) for p in GUI_ROOT.glob('*/plugin.json')}
        for name, provider in plugins.items():
            with self.subTest(plugin=name):
                self.assertEqual(provider.data.get('option_groups', []), export_groups(name))
        self.assertIsNone(validate_groups(()))
        common = option_names(())
        self.assertIsInstance(common, frozenset)
        self.assertTrue({'text', 'project_tree', 'connection', 'show_ports'} <= common)
        self.assertFalse({'batch', 'mode', 'index', 'origins', 'base', 'in', 'job_id', 'clock'} & common)
        split = {'right_input', 'right_text', 'focus', 'split', 'right_box'}
        for shell in ('cmd', 'powershell'):
            self.assertEqual(option_names([plugins[shell]]) - common, split)
        self.assertEqual(option_names([plugins['ssms']]) - common, {'query_id'})
        self.assertEqual(option_names(plugins.values()), option_names(reversed(tuple(plugins.values()))))

    def test_conflicts_cover_reserved_keys_fields_and_cli_spellings(self):
        one = plugin('one', dict(name='demo_value', aliases=['dv']))
        keys = ('text', 'mode', 'help', 'batch', 'base', 'index', 'origins', 'supplied', 'origin',
                'from_values', 'cli_heading', 'cli_plugin', 'cli_group', 'cli_owners')
        entries = [dict(name=key) for key in keys]
        entries.extend(dict(name='another', aliases=[a]) for a in ('input', 'pro', 'help', 'app', 'json'))
        for entry in entries:
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, 'two.*duplicate option'):
                validate_groups([one, plugin('two', entry)])
        with self.assertRaisesRegex(ValueError, 'duplicate option group'):
            validate_groups([one, plugin('one', dict(name='another'))])
        with self.assertRaisesRegex(ValueError, 'duplicate option group'):
            validate_groups([plugin('database', dict(name='another'))])
        with self.assertRaisesRegex(ValueError, 'duplicate option'):
            validate_groups([plugin('two', dict(name='first', aliases=['second']), dict(name='second'))])
        builtin = Plugin(one.id, one.path, one.data, builtin=True)
        for name in ('dv', 'demo_value'):
            with self.assertRaisesRegex(ValueError, 'two.*duplicate option'):
                validate_groups([plugin('two', dict(name=name)), builtin])

    def test_external_groups_flags_and_aliases_are_local(self):
        one = plugin('one', dict(name='demo_value', aliases=['dv']))
        two = plugin('two', dict(name='demo_value', type='bool', aliases=['dv']))
        two.data['option_groups'][0]['name'] = 'OneOptions'
        for plugins in ([one, two], [two, one]):
            self.assertEqual(option_names(plugins) - option_names([]), {'demo_value'})
            groups = [g for g in option_groups(plugins, __name__) if hasattr(g, 'cli_plugin')]
            self.assertEqual({g.cli_group for g in groups}, {'OneOptions'})
            self.assertEqual(len({g.__name__ for g in groups}), 2)
            self.assertEqual({g.cli_plugin: g().demo_value for g in groups}, {'one': None, 'two': False})

    def test_invalid_json_declarations_fail_before_argparse(self):
        for value in (None, {}, [None], [{}], [dict(name='Bad', fields=[])],
                      [dict(name='Shared', fields=[dict(name='test')], shared=True)]):
            with self.subTest(groups=value), self.assertRaisesRegex(ValueError, 'example'):
                validate_groups([Plugin('example', Path('.'), {'option_groups': value})])
        for attrs in (dict(name='not-valid'), dict(name='class'), dict(type='module.Class'), dict(parse='os.system'),
                      dict(aliases=['--key']), dict(choices='cpu'), dict(type='bool', choices=['x']),
                      dict(type='int', bounds=[True, None]), dict(type='int', bounds=[4, 3]),
                      dict(type='int', tab_names='missing'), dict(action='append'), dict(unknown='ignored')):
            with self.subTest(field=attrs), self.assertRaisesRegex(ValueError, 'example'):
                option_names([plugin('example', {'name': 'test', **attrs})])

    def test_cold_cli_and_v2_with_external_fields_and_disabled_builtins(self):
        demo = plugin('demo', dict(name='demo_count', type='int', aliases=['dc'], bounds=[0, 4]),
                      dict(name='demo_color', choices=['blue', 'gray']), dict(name='demo_mark', type='bool'),
                      dict(name='demo_file', type='path'), dict(name='demo_list', type='strings'),
                      dict(name='demo_scale', type='float', help='100% scale'), dict(name='demo_rows', parse='positions'))
        keys = [entry['name'] for entry in demo.data['option_groups'][0]['fields']]
        data = dict(id='demo', name='Demo', api_version=1, version='1.0.0', entry='plugin.py', default='main',
                    views=[dict(view='main', options=keys)], **demo.data)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'plugins/demo'
            folder.mkdir(parents=True)
            (folder / 'plugin.json').write_text(json.dumps(data), encoding='utf-8')
            (folder / 'plugin.py').write_text('raise AssertionError("eager import")\n', encoding='utf-8')
            (folder / 'index.html').write_text('<div id="workspace"></div>', encoding='utf-8')
            (Path(tmp) / 'disabled.json').write_text('["xshell", "spark", "keil"]', encoding='utf-8')
            run = subprocess.run([sys.executable, '-I', '-B', '-c', _PROBE, GUI_ROOT.parent],
                                 env={**os.environ, 'SNIPPET_PLUGIN_HOME': tmp},
                                 capture_output=True, text=True, timeout=30)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)


_PROBE = '''
import pickle
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.plugins.options import option_names
from scripts.plugins.discovery import active
available = option_names(active())
assert 'scripts.core.request' not in sys.modules
from scripts.cli import make_parser
from scripts.batch import batch_items
from scripts.core.manifest import cli_values, layer
from scripts.core.request import Request, DemoOptions
parser = make_parser()
actions = parser.option_specs
assert set(actions) == available
assert {'right_text', 'split', 'query_id', 'demo_count'} <= available
assert not {'clock', 'job_id', 'register', 'dc'} & available
assert 'cpu' in actions['vm_device'].choices
assert '100% scale' in parser.format_help()
argv = ['--dc', '0', '--demo-color', 'gray', '--demo-mark', '--demo-file', 'input.txt',
        '--demo-list', 'A', '--demo-list', 'B', '--demo-scale', '1.5', '--demo-rows', '2,4']
cli = cli_values(vars(parser.parse_args(argv)), actions)
raw = dict(demo_count=0, demo_color='gray', demo_mark=True, demo_file='input.txt',
           demo_list=['A', 'B'], demo_scale=1.5, demo_rows=[2, 4])
assert layer(raw, actions, Path('.'), 'item') == cli
assert layer(raw, actions, Path('base'), 'item')['demo_file'] == Path('base/input.txt')
data = dict(version=2, defaults=dict(preset='demo', demo_count=3), items=[raw])
_, values, origins = next(batch_items(Path('jobs.json'), parser, data=data))
assert values == dict(preset='demo', **cli) and origins['demo_count'] == 'item'
for item in (dict(dc=1), dict(demo_count=5), dict(demo_color='red'), dict(demo_count=True), dict(register=['A'])):
    try:
        layer(item, actions, Path('.'), 'item')
    except ValueError:
        continue
    raise AssertionError(item)
req = Request.from_values(cli)
assert req.demo_list == ('A', 'B') and req.demo_count == 0 and req.origin('demo_count') == 'cli'
assert pickle.loads(pickle.dumps(req)) == req
assert pickle.loads(pickle.dumps(DemoOptions)) is DemoOptions
loaded = [m for m in sys.modules if m.startswith(('gui.', '_snippet_provider_'))]
assert not loaded, loaded
'''
