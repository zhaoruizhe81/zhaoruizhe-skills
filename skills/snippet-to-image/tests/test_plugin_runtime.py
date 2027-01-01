"""Exercise external rendering in new processes, as the public CLI would."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from PIL import Image

from scripts.plugins.discovery import read_plugin, validate_enabled


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'references' / 'lab-log'


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.plugin = self.work / 'plugins' / EXAMPLE.name
        shutil.copytree(EXAMPLE, self.plugin)

    def python(self, *args, ok=True):
        p = subprocess.run([sys.executable, '-B', *args], env=dict(os.environ, SNIPPET_PLUGIN_HOME=str(self.work)),
                           cwd=ROOT, capture_output=True, text=True, timeout=90)
        self.assertEqual(p.returncode == 0, ok, p.stderr or p.stdout)
        return p

    def cli(self, *args, ok=True):
        return self.python('scripts/snip.py', *args, ok=ok)

    def test_cli_batch_shared_component_and_crop(self):
        data = read_plugin(self.plugin).data['sample']
        args = ['--app', 'lab-log', '--width', str(data['width']), '--decode-escapes',
                '--text', data['text'].replace('\n', r'\n'),
                '--log-caption', '校准 <b> A & B']
        self.cli('render', *args, '--output', self.work / 'direct.png')
        batch = self.work / 'batch.json'
        defaults = dict(data, preset='lab-log', log_caption=args[-1])
        batch.write_text(json.dumps(dict(version=2, defaults=defaults, items=[
            dict(output='full.png'), dict(output='region.png', region='events'),
        ])), encoding='utf-8')
        self.cli('batch', batch)
        self.assertEqual((self.work / 'direct.png').read_bytes(), (self.work / 'full.png').read_bytes())
        with Image.open(self.work / 'full.png') as full, Image.open(self.work / 'region.png') as region:
            self.assertEqual(full.width, data['width'])
            self.assertLess(region.height, full.height)
            self.assertEqual(full.crop((0, full.height - region.height, full.width, full.height)).tobytes(),
                             region.tobytes())

    def test_existing_plugin_fields_named_like_unified_flags(self):
        data = read_plugin(self.plugin).data
        for field in ('app', 'json'):
            data['option_groups'][0]['fields'].append(dict(name=field, help='Existing option'))
            data['views'][0]['options'].append(field)
        (self.plugin / 'plugin.json').write_text(json.dumps(data))
        (self.plugin / 'plugin.py').write_text('''def configure(plan, clock=None):
    assert (plan.request.app, plan.request.json) == ('v1', 'abc')
    return dict(caption=plan.request.app, events=[['', plan.request.json]], size=plan.font_size)
''')
        batch = self.work / 'legacy.json'
        item = dict(preset='lab-log', app='v1', json='abc', text='x', output='old.png')
        batch.write_text(json.dumps(dict(version=2, items=[item])))
        self.cli('batch', batch)
        result = self.cli('render', '--app', 'lab-log', '--plugin.app', 'v1',
                          '--plugin.json', 'abc', '--json', '--text', 'x', '-o', self.work / 'new.png')
        self.assertTrue(json.loads(result.stdout)['ok'])
        self.assertEqual((self.work / 'old.png').read_bytes(), (self.work / 'new.png').read_bytes())

    def test_disabled_or_undeclared_cannot_change_other_views(self):
        command = ('render', '--text', 'log', '--log-caption', 'X', '--output', self.work / 'x.png')
        self.assertIn('not supported', self.cli(*command, ok=False).stderr)
        self.assertFalse((self.work / 'x.png').exists())
        (self.work / 'disabled.json').write_text('["lab-log"]')
        help_text = self.cli('render', '--help').stdout
        self.assertNotIn('lab-log', help_text)
        self.assertNotIn('--log-caption', help_text)

    def test_self_test_reads_a_typed_sample_relative_to_the_plugin(self):
        data = read_plugin(self.plugin).data
        data['sample'] = dict(input='events.txt', width=420)
        (self.plugin / 'events.txt').write_text('09:12:01 OK')
        manifest = self.plugin / 'plugin.json'
        manifest.write_text(json.dumps(data))
        args = ('plugin', 'test', 'lab-log', '--json')
        preview = self.work / 'sample.png'
        report = json.loads(self.cli(*args, '-o', preview).stdout)
        self.assertEqual(report['output'], str(preview.resolve()))
        self.assertEqual(report['width'], 420)
        with Image.open(preview) as image:
            self.assertEqual(image.size, (report['width'], report['height']))
        asset = self.plugin / 'sample.png'
        self.assertIn('重叠', json.loads(self.cli(*args, '-o', asset, ok=False).stdout)['error'])
        self.assertFalse(asset.exists())
        self.assertFalse((self.plugin / 'unused.png').exists())
        data['sample']['width'] = '420'
        manifest.write_text(json.dumps(data))
        self.assertIn('width', json.loads(self.cli(*args, ok=False).stdout)['error'])

    def test_plugin_path_option_protects_existing_input(self):
        data = read_plugin(self.plugin).data
        data['option_groups'][0]['fields'].append(dict(name='legend', type='path'))
        data['views'][0]['options'].append('legend')
        (self.plugin / 'plugin.json').write_text(json.dumps(data))
        path = self.work / 'legend.png'
        path.write_bytes(b'original')
        result = self.cli('render', '--app', 'lab-log', '--legend', path,
                          '--text', 'A', '--output', path, ok=False)
        self.assertIn('input', result.stderr.splitlines()[-1])
        self.assertEqual(path.read_bytes(), b'original')

    def test_metadata_rejects_bad_routes_and_host_field_capture(self):
        plugin = read_plugin(self.plugin)
        for key, value in [('components', ['components/../vscode/index.html']),
                           ('targets', {'workspace': 'body'}), ('locales', ['xx']),
                           ('defualt', 'events'), ('views', [dict(view='events', options=['text', 'log_caption'])]),
                           ('views', [dict(view='events', options=['log_caption'], template=dict(folder='../test'))]),
                           ('views', [dict(view='events', options=['log_caption'], allow_empty='yes')]),
                           ('views', [dict(view='events')])]:
            with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, 'lab-log'):
                validate_enabled([replace(plugin, data={**plugin.data, key: value})], set())

    def test_dependency_cycle_has_a_named_error(self):
        plugin = read_plugin(self.plugin)
        other = replace(plugin, id='charts', data=dict(plugin.data, requires={'lab-log': '1.0.0'}))
        plugin = replace(plugin, data=dict(plugin.data, requires={'charts': '1.0.0'}))
        with self.assertRaisesRegex(ValueError, 'cyclic.*lab-log'):
            validate_enabled([plugin, other], set())

    def test_metadata_and_single_plugin_load_only_target(self):
        self.python('-c', '''import sys
from scripts.plugins.discovery import active, by_id, load_module
active()
assert 'chat' in {view['view'] for view in by_id()['qwen'].data['views']}
assert 'stage_id' in next(view for view in by_id()['spark'].data['views'] if view['view'] == 'stage')['options']
assert not any(n.startswith(('gui.', '_snippet_provider_')) for n in sys.modules)
hadoop = load_module(by_id()['hadoop'], 'plugin')
assert callable(hadoop.hadoop_snapshot)
loaded = {n for n in sys.modules if n.startswith(('gui.', '_snippet_provider_'))}
assert loaded == {'gui.hadoop', 'gui.hadoop.content', 'gui.hadoop.plugin'}, loaded
assert not any(n.startswith('gui.spark') for n in sys.modules)
''')
