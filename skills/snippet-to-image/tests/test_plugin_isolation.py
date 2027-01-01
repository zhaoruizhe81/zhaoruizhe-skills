"""Exercise the real CLI in the temporary SNIPPET_PLUGIN_HOME supplied by PluginHome."""
import json
import subprocess
import sys
from pathlib import Path

from PIL import Image

from scripts import snip
from test_plugin_manager import ENTRY, PluginHome


BUILTINS = {p.parent.name for p in Path(snip.__file__).parents[1].glob('gui/*/plugin.json')}


class PluginIsolation(PluginHome):
    def setUp(self):
        super().setUp()
        self.plugins = self.home / 'plugins'
        self.plugins.mkdir(parents=True)
        # An external plugin sorting first must not become the doctor's GUI sample.
        self.place('healthy-addon', order=-100)

    def place(self, name, *, entry=ENTRY, **fields):
        marker = self.root / (name + '.loaded')
        probe = f'from pathlib import Path\nPath({str(marker)!r}).touch()\n'
        target = self.plugins / name
        self.package(name, entry=probe + entry, **fields).rename(target)
        return target / 'plugin.json'

    def loaded(self):
        return {p.stem for p in self.root.glob('*.loaded')}

    def broken_manifests(self):
        self.place('truncated-json').write_text('{', encoding='utf-8')
        self.place('empty-json').write_bytes(b'')
        self.place('wrong-default', default='missing')
        self.place('wrong-fields', option_groups=[{'name': 'FaultOptions', 'fields': [None]}])
        return {'truncated-json', 'empty-json', 'wrong-default', 'wrong-fields'}

    def command(self, *args, ok=True):
        run = subprocess.run([sys.executable, '-B', snip.__file__, *args, '--json'], cwd=self.root,
                             capture_output=True, text=True, timeout=90)
        self.assertEqual(run.returncode == 0, ok, (args, run.returncode, run.stdout[-1200:], run.stderr))
        result = json.loads(run.stdout)
        self.assertIs(result['ok'], ok, args)
        return result

    def assert_apps(self, *extra):
        apps = self.command('list')['apps']
        self.assertCountEqual([app['id'] for app in apps], BUILTINS | {'healthy-addon', *extra})
        self.assertTrue(next(app for app in apps if app['id'] == 'jianying')['builtin'])

    def assert_reported(self, report, expected):
        # Diagnostic details may be individual records or part of a combined error.
        text = json.dumps(report, ensure_ascii=False)
        self.assertEqual({name for name in expected if name not in text}, set())

    def test_broken_manifests_leave_queries_and_batch_rendering_usable(self):
        self.broken_manifests()
        self.assert_apps()
        self.assertEqual(self.command('info', 'jy')['id'], 'jianying')
        self.assertEqual(self.loaded(), set())

        jobs = [dict(app='jy', view='editor', playhead=7, width=960, output='editor.png'),
                dict(text='plain text', plain_text=True, output='text.png'),
                dict(app='healthy-addon', text='external', output='addon.png')]
        batch = self.root / 'batch.json'
        batch.write_text(json.dumps(dict(version=2, items=jobs)), encoding='utf-8')
        self.assertEqual(self.command('batch', batch)['count'], len(jobs))
        for job in jobs:
            with self.subTest(job=job), Image.open(self.root / job['output']) as image:
                self.assertEqual(image.format, 'PNG')
                self.assertIsNone(image.getcolors(1))
                if 'width' in job:
                    self.assertEqual(image.width, job['width'])
        self.assertEqual(self.loaded(), {'healthy-addon'})

    def test_diagnostics_are_lazy_and_check_collects_every_failure(self):
        broken = self.broken_manifests()
        self.place('entry-one', entry="raise RuntimeError('failure-one')")
        self.place('entry-two', entry="raise SystemExit('failure-two')")
        installed = self.command('plugin', 'list')['plugins']
        valid = BUILTINS | {'healthy-addon', 'entry-one', 'entry-two'}
        self.assertCountEqual([p['id'] for p in installed], broken | valid)
        self.assert_reported(self.command('doctor', ok=False)['errors'], broken)
        self.assertEqual(self.loaded(), set())

        report = self.command('plugin', 'check', ok=False)
        self.assert_reported(report, broken | valid | {'failure-one', 'failure-two'})
        self.assertEqual(self.loaded(), {'entry-one', 'entry-two', 'healthy-addon'})

    def test_dependency_failures_and_early_conflicts_preserve_builtins(self):
        self.place('healthy-child', requires={'healthy-addon': '1.0.0'})
        self.place('cycle-left', requires={'cycle-right': '1.0.0'})
        self.place('cycle-right', requires={'cycle-left': '1.0.0'})
        self.place('cycle-client', requires={'cycle-left': '1.0.0'})
        self.place('needs-newer', requires={'healthy-addon': '9.9.9'})
        self.place('needs-library', requires={'absent-library': '1.0.0'})
        self.place('indirect', requires={'needs-library': '1.0.0'})
        self.place('downstream', requires={'indirect': '1.0.0'})
        self.place('jianying', order=-10)
        self.place('takes-name', order=-10, aliases=['jianying'])
        self.place('takes-alias', order=-10, aliases=['jy'])
        self.place('takes-option', order=-10, views=[dict(view='main', options=['playhead'])],
                   option_groups=[dict(name='ShadowOptions', fields=[dict(name='playhead')])])

        self.assert_apps('healthy-child')
        result = self.command('options', 'jy', '--view', 'editor')
        self.assertEqual(result['id'], 'jianying')
        self.assertEqual(result['options']['playhead']['type'], 'float')
        self.assert_reported(self.command('doctor', ok=False)['errors'], {
            'cycle-left', 'cycle-right', 'cycle-client', 'needs-newer', '9.9.9', 'needs-library',
            'absent-library', 'indirect', 'downstream', 'jianying', 'takes-name', 'takes-alias', 'takes-option',
        })
        self.assertEqual(self.loaded(), set())

    def test_disable_by_directory_id_and_recover_after_repair(self):
        disabled = self.place('broken-json')
        disabled.write_bytes(b'{')
        damaged = self.place('repairable')
        original = damaged.read_bytes()
        damaged.write_bytes(b'')
        self.place('dependent', requires={'repairable': '1.0.0'})

        self.assertFalse(self.command('plugin', 'disable', 'broken-json')['enabled'])
        self.assertEqual(json.loads(self.state.read_text()), ['broken-json'])
        self.assertEqual(disabled.read_bytes(), b'{')
        self.assert_apps()
        damaged.write_bytes(original)
        self.assert_apps('repairable', 'dependent')
        self.assertIn('gui', self.command('doctor', '--gui'))
        self.assertEqual(self.loaded(), set())
