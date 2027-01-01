"""Admission, recovery and entry failures at the metadata / execution boundary."""
import json
import subprocess
import sys

from scripts import snip
from scripts.plugins.discovery import read_plugin, snapshot, validate_change
from scripts.plugins.schema import validate_one
from test_plugin_manager import PluginHome


class ResolutionTests(PluginHome):
    def render(self, *args, status=0):
        proc = subprocess.run([sys.executable, '-B', snip.__file__, 'render', '--text', 'OK',
                               '-o', 'out.png', *args, '--json'], cwd=self.root, text=True,
                              capture_output=True, timeout=60)
        self.assertEqual(proc.returncode, status, proc.stdout + proc.stderr)
        self.assertNotIn('Traceback', proc.stderr)
        return json.loads(proc.stdout)

    def test_broken_registry_metadata_never_reaches_the_global_catalog(self):
        cases = [dict(query={'unexpected': True}), dict(query=1), dict(document=True, framed=True),
                 dict(rules=False), dict(panel_flag=['grid']), dict(options=['text']),
                 dict(app='keil'), dict(log_frame='other'), dict(allow_empty=1)]
        for i, changes in enumerate(cases):
            path = self.place(f'bad-{i}', provider='registry', views=[dict(view='main', **changes)])
            path.with_name('surface.py').touch()
        result = self.render('--app', 'jy', '--width', '960')
        self.assertTrue(result['ok'])
        self.assertEqual({issue['id']: issue['stage'] for issue in result['issues']},
                         {f'bad-{i}': 'declaration' for i in range(len(cases))})
        self.assertTrue((self.root / 'out.png').is_file())

    def test_document_helpers_are_checked_without_importing_their_code(self):
        doc = dict(order=99, views_order=99, presets=['unwell'], diagnostics=False, system_fonts=False)
        path = self.place('unwell', provider='registry', document=doc, surfaces={},
                          views=[dict(view='main', document=True)])
        self.assertIn('document', snapshot().issues[0].error)
        builtin = read_plugin(path.parent, builtin=True)
        with self.assertRaisesRegex(ValueError, 'surface.py'):
            validate_one(builtin, [], {})
        path.with_name('surface.py').touch()
        with self.assertRaisesRegex(ValueError, 'document.py'):
            validate_one(builtin, [], {})
        path.with_name('document.py').write_text('raise SystemExit(0)\n', encoding='utf-8')
        validate_one(builtin, [], {})
        self.assertIn('document', self.render('--app', 'unwell', status=2)['error'])

    def test_failed_admission_releases_aliases_and_option_names(self):
        settings = dict(views=[dict(view='main', options=['badge'])],
                        option_groups=[dict(name='BadgeOptions', fields=[dict(name='badge')])])
        self.place('a-rejected', aliases=['alternate', 'jy'], **settings)
        self.place('z-accepted', aliases=['alternate'], **settings)
        state = snapshot()
        self.assertEqual([(e.id, e.stage) for e in state.issues], [('a-rejected', 'conflict')])
        self.assertIn('z-accepted', {p.id for p in state.active})
        self.assertEqual(self.render('--app', 'alternate', '--badge', 'ok')['count'], 1)

    def test_dependency_order_wins_over_display_order_and_disable_is_not_cascading(self):
        self.place('client', order=-5, requires={'library': '1.0.0'})
        self.place('library', order=900)
        good = snapshot()
        self.assertFalse(good.issues)
        self.assertEqual(good.active[0].id, 'client')
        proposed = snapshot(disabled={'library'})
        self.assertEqual([(e.id, e.stage) for e in proposed.issues], [('client', 'dependency')])
        with self.assertRaisesRegex(ValueError, 'client.*library'):
            validate_change(good, proposed)
        self.assertFalse(self.state.exists())

    def test_disabled_manifest_error_is_quiet_and_no_files_are_rewritten(self):
        path = self.place('invalid')
        path.write_bytes(b'{')
        self.state.write_bytes(b'["invalid"]')
        self.assertNotIn('issues', self.render())
        self.assertIn('已禁用', self.render('--app', 'invalid', status=2)['error'])
        self.assertEqual(path.read_bytes(), b'{')
        self.assertEqual(self.state.read_bytes(), b'["invalid"]')

    def test_corrupt_state_holds_external_providers_until_repaired(self):
        self.place('addon')
        self.state.write_bytes(b'{')
        before = snapshot()
        self.assertTrue(before.active)
        self.assertTrue(all(p.builtin for p in before.active))
        self.assertEqual({e.id for e in before.issues}, {'@state', 'addon'})
        self.state.write_bytes(b'[]')
        self.assertIn('addon', {p.id for p in snapshot().active})

    def test_entry_errors_have_an_app_and_recovery_command(self):
        for name, entry in [('bad-syntax', 'def invalid:\n'), ('bad-exit', 'raise SystemExit(0)'),
                            ('no-config', 'configure = None'),
                            ('bad-call', 'def configure(plan, clock=None): raise KeyError("bad")')]:
            with self.subTest(name=name):
                self.place(name, entry=entry)
                error = self.render('--app', name, status=2)['error']
                self.assertIn(f'snip plugin check {name}', error)
                self.assertFalse((self.root / 'out.png').exists())
