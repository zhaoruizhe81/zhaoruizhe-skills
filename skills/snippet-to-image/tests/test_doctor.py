import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import __version__, diagnostics, snip
from scripts.apps.catalog import ALL_SPECS, REGISTRY
from scripts.apps.surfaces import SURFACES
from scripts.cli import make_parser
from tools.capabilities import inventory, markdown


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
        run = subprocess.run([sys.executable, '-I', '-S', '-B', entry, 'doctor', '--json', '--gui'],
                             text=True, capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertNotIn('Traceback', run.stderr)
        result = json.loads(run.stdout)
        self.assertFalse(result['ok'])
        self.assertIn('requirements.txt', result['install'])
        self.assertIn('install chromium', result['browser_install'])
        self.assertTrue(any('Pillow' in message for message in result['errors']))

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
