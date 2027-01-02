import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import __version__, diagnostics, snip
from scripts.apps.catalog import ALL_SPECS, REGISTRY
from scripts.apps.surfaces import SURFACES
from scripts.cli import make_parser
from tools.capabilities import inventory, markdown


ROOT = Path(snip.__file__).resolve().parents[1]


class DoctorTests(unittest.TestCase):
    def test_inventory_matches_parser_and_registered_inputs(self):
        data = inventory()
        options = data['options']
        specs = make_parser().option_specs
        self.assertEqual(set(options), (set(specs) - {'preset'}) | {'app'})
        self.assertEqual(options['app']['flag'], '--app')
        self.assertEqual(set(options['app']['choices']), set(data['plugins']) | set(data['presets']))
        self.assertEqual(specs['preset'].option_strings, ['--app'])
        self.assertEqual(options['annotations']['type'], 'json')
        self.assertEqual(options['stage_id']['minimum'], 0)
        self.assertEqual(options['rows']['maximum'], 512)
        self.assertEqual(options['right_active_tab']['tab_names'], 'right_tabs')
        self.assertTrue(options['editor_input']['clear_explicitly'])
        self.assertEqual(options['input']['aliases'], ['--i', '--in'])
        self.assertEqual(len(data['views']), len(ALL_SPECS))
        for view, spec in zip(data['views'], ALL_SPECS):
            self.assertEqual((view['app'], view['view'], view['assets']), (spec.app, spec.view, spec.assets))
            self.assertTrue(set(view['options']) <= options.keys())
            self.assertTrue(set(view.get('alternate_inputs', ())) <= set(spec.options))
        for name, version in REGISTRY.versions.items():
            self.assertEqual(data['presets'][name]['ui_version'], version)
        self.assertEqual(data['suffixes'], REGISTRY.suffixes)
        self.assertEqual(data['implicit_views'], REGISTRY.implicit)
        page = markdown(data)
        for name in options['app']['choices']:
            self.assertIn(f'| `{name}` |', page)
        for info in options.values():
            self.assertIn(f"`{info['flag']}`", page)

    def test_no_site_packages_still_reports_installation_steps(self):
        entry = Path(snip.__file__).resolve()
        with tempfile.TemporaryDirectory() as home:
            run = subprocess.run([sys.executable, '-I', '-S', '-B', entry, 'doctor', '--json', '--gui'],
                                 text=True, capture_output=True, encoding='utf-8',
                                 env=dict(os.environ, SNIPPET_PLUGIN_HOME=home))
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertNotIn('Traceback', run.stderr)
        result = json.loads(run.stdout)
        self.assertFalse(result['ok'])
        self.assertIn('requirements.txt', result['install'])
        self.assertIn('install chromium', result['browser_install'])
        self.assertTrue(any('Pillow' in message for message in result['errors']))
        self.assertIn('keil', result['plugins']['healthy'])

    def test_catalog_covers_public_presets_and_gui_variants(self):
        options = make_parser().option_specs
        result = diagnostics.capabilities()
        self.assertEqual(set(result['presets']), set(options['preset'].choices))
        self.assertEqual(set(result['templates']), set(SURFACES))
        editors = {(r['engine'], r['default_frame']) for r in diagnostics.capabilities('idea')['views']
                   if r['view'] == 'editor'}
        self.assertEqual(editors, {('browser', 'none'), ('browser', 'workspace')})
        self.assertEqual({spec.engine for spec in ALL_SPECS}, {'browser'})
        self.assertIn('line-N', diagnostics.capabilities('cmd')['document_targets'])
        self.assertFalse(diagnostics.capabilities('vm')['document_targets'])

    def test_alias_query_and_unknown_preset_do_not_start_chromium(self):
        with patch.object(diagnostics, '_gui', side_effect=AssertionError), \
                patch.object(diagnostics, '_fonts', side_effect=AssertionError):
            result = diagnostics.capabilities('vm')
            self.assertEqual(result['presets']['vm']['default_view'], 'console')
            self.assertIn('start-button', result['templates']['vmware']['targets'])
            with self.assertRaisesRegex(ValueError, 'missing'):
                diagnostics.capabilities('missing')

    def test_doctor_checks_environment_and_only_renders_on_request(self):
        with patch.object(diagnostics, '_gui', return_value={'chromium': 'test'}) as gui, \
                patch.object(diagnostics, '_fonts', return_value={}), \
                patch.object(diagnostics.shutil, 'which', return_value='fc'):
            for args in ([], ['--gui']):
                with self.subTest(args=args), contextlib.redirect_stdout(io.StringIO()) as stream:
                    self.assertEqual(snip.main(['doctor', '--json', *args]), 0, stream.getvalue())
                    result = json.loads(stream.getvalue())
                    self.assertTrue(result['ok'])
                    self.assertEqual(result['version'], __version__)
                    self.assertEqual(result['options'], len(make_parser().option_specs))
                    self.assertNotIn('presets', result)
                    if args:
                        gui.assert_called_once_with()
                        self.assertEqual(result['gui']['chromium'], 'test')
                    else:
                        gui.assert_not_called()
                        self.assertNotIn('gui', result)

    def test_doctor_rejects_retired_queries_before_environment_checks(self):
        with patch.object(diagnostics, 'inspect', side_effect=AssertionError):
            for args in (['--preset', 'vm'], ['--list'], ['--version']):
                with self.subTest(args=args), contextlib.redirect_stdout(io.StringIO()) as stream:
                    self.assertEqual(snip.main(['doctor', '--json', *args]), 2)
                    self.assertIn(args[0], json.loads(stream.getvalue())['error'])

    def test_missing_fontconfig_returns_a_diagnostic(self):
        with patch.object(diagnostics.shutil, 'which', return_value=None), \
                patch.object(diagnostics, '_fonts', side_effect=AssertionError):
            status = diagnostics.inspect()
        self.assertTrue(any('fc-match' in message for message in status['errors']))
        self.assertTrue(any('fc-list' in message for message in status['errors']))

    def test_missing_sample_glyph_is_an_error_without_emitting_a_warning(self):
        from scripts.fonts import FontSet

        def missing(fonts, char):
            return fonts.for_cluster('\U0010ffff')

        with patch.object(FontSet, 'for_char', missing), patch('scripts.fonts.warnings.warn') as warn:
            with self.assertRaisesRegex(ValueError, r'Missing glyph for U\+10FFFF'):
                diagnostics._fonts()
            warn.assert_not_called()


class PluginDoctorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        plugin = self.home / 'plugins' / 'lab-log'
        shutil.copytree(ROOT / 'references' / 'lab-log', plugin)
        manifest = plugin / 'plugin.json'
        data = json.loads(manifest.read_text(encoding='utf-8'))
        manifest.write_text(json.dumps(dict(data, order=-100)), encoding='utf-8')
        (plugin / 'plugin.py').write_text("raise AssertionError('unexpected external import')\n", encoding='utf-8')
        self.broken = self.home / 'plugins' / 'broken'
        self.broken.mkdir()
        (self.broken / 'plugin.json').write_text('{', encoding='utf-8')

    def doctor(self, *args, status=0):
        code = '''import sys
from scripts.snip import main
status = main(['doctor', *sys.argv[1:]])
forbidden = ('_snippet_provider_',)
if '--gui' not in sys.argv:
    forbidden += ('gui.', 'playwright', 'scripts.engines.')
loaded = [name for name in sys.modules if name.startswith(forbidden)]
assert not loaded, loaded
raise SystemExit(status)
'''
        run = subprocess.run([sys.executable, '-B', '-c', code, *args], cwd=ROOT, capture_output=True, text=True,
                             env=dict(os.environ, SNIPPET_PLUGIN_HOME=str(self.home)), timeout=90)
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        if '--json' in args:
            self.assertEqual(run.stderr, '')
            result = json.loads(run.stdout)
            self.assertEqual(result['ok'], status == 0)
            return result
        return run

    def test_manifest_diagnostics_preserve_environment_checks_and_skip_disabled(self):
        state = self.home / 'disabled.json'
        state.write_text('["keil"]', encoding='utf-8')
        result = self.doctor('--json', status=1)
        self.assertIn('fonts', result)
        self.assertNotIn('install', result)
        self.assertNotIn('gui', result)
        health = result['plugins']
        self.assertIn('lab-log', health['healthy'])
        self.assertNotIn('keil', health['healthy'])
        self.assertEqual(health['disabled'], ['keil'])
        self.assertEqual(health['quarantined'], ['broken'])
        issue, = health['issues']
        self.assertEqual((issue['id'], issue['stage'], issue['path']), ('broken', 'manifest', str(self.broken)))
        self.assertFalse(issue['builtin'] or issue['disabled'])
        self.assertIn('plugin.json', issue['error'])
        self.assertTrue(issue['hint'])
        text = self.doctor(status=1)
        self.assertIn('健康', text.stdout)
        self.assertIn('隔离 1', text.stdout)
        self.assertIn('跳过已禁用插件  keil', text.stdout)
        for key in ('id', 'stage', 'path', 'error', 'hint'):
            self.assertIn(issue[key], text.stderr)
        state.write_text('["broken"]', encoding='utf-8')
        clean = self.doctor('--json')
        self.assertEqual(clean['plugins']['disabled'], ['broken'])
        self.assertEqual(clean['plugins']['issues'], [])
        self.assertEqual(clean['errors'], [])

    def test_invalid_disabled_file_is_a_configuration_error_not_a_plugin(self):
        state = self.home / 'disabled.json'
        state.write_text('{', encoding='utf-8')
        health = self.doctor('--json', status=1)['plugins']
        self.assertIn('keil', health['healthy'])
        self.assertEqual(health['quarantined'], ['broken', 'lab-log'])
        issue, = (i for i in health['issues'] if i['path'] == str(state))
        self.assertEqual(issue['stage'], 'state')
        self.assertIn('disabled.json', issue['hint'])

    def test_gui_uses_only_builtins_and_keeps_the_document_probe(self):
        state = self.home / 'disabled.json'
        state.write_text('["xshell"]', encoding='utf-8')
        result = self.doctor('--gui', '--json', status=1)
        self.assertEqual(result['plugins']['quarantined'], ['broken'])
        builtins = {p.parent.name for p in ROOT.glob('gui/*/plugin.json')}
        self.assertIn(result['gui']['plugin'], builtins - {'xshell'})
        for key in ('test_image', 'text', 'grid'):
            self.assertGreater(min(result['gui'][key]), 1)
        state.write_text(json.dumps([*builtins, 'broken']), encoding='utf-8')
        result = self.doctor('--gui', '--json')
        self.assertEqual(result['plugins']['healthy'], ['lab-log'])
        self.assertNotIn('plugin', result['gui'])
        self.assertNotIn('grid', result['gui'])
        self.assertGreater(min(result['gui']['text']), 1)

    def test_failed_window_and_grid_preserve_text_and_try_another_builtin(self):
        from scripts.plugins import discovery

        with patch.dict(os.environ, SNIPPET_PLUGIN_HOME=str(self.home)):
            state = discovery.snapshot(disabled={'broken'})

        def window(plugin):
            if plugin.id == 'xshell':
                print('window startup', file=sys.stderr)
                raise SystemExit('sample failure')
            return plugin.id

        out, err = io.StringIO(), io.StringIO()
        with patch.object(discovery, 'report', return_value=state), patch('scripts.engines.browser.Browser') as browser, \
                patch.object(diagnostics, '_document_size', side_effect=[(62, 18), RuntimeError('grid failure')]), \
                patch.object(diagnostics, '_window_page', side_effect=window), \
                patch.object(diagnostics, '_fonts', return_value={}), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            gui = browser.return_value.__enter__.return_value
            gui.browser.version = 'test'
            gui.render.return_value.__enter__.return_value.size = (600, 50)
            self.assertEqual(snip.main(['doctor', '--gui', '--json']), 1)
        self.assertIn('window startup', err.getvalue())
        result = json.loads(out.getvalue())
        self.assertNotIn('install', result)
        self.assertEqual(result['gui']['text'], [62, 18])
        self.assertNotIn(result['gui']['plugin'], {'xshell', 'navicat', 'lab-log'})
        self.assertEqual(result['plugins']['quarantined'], ['navicat', 'xshell'])
        issues = {i['id']: i['error'] for i in result['plugins']['issues'] if i['stage'] == 'gui'}
        self.assertEqual(issues, {'xshell': 'sample failure', 'navicat': 'grid failure'})
