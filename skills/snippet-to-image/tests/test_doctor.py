import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import __version__, doctor
from scripts.apps.catalog import ALL_SPECS, REGISTRY
from scripts.apps.surfaces import SURFACES
from scripts.cli import make_parser
from tools.capabilities import inventory, markdown


class DoctorTests(unittest.TestCase):
    def test_inventory_matches_parser_and_registered_inputs(self):
        data = inventory()
        options = data['options']
        self.assertEqual(set(options), set(make_parser().option_specs) | {'batch'})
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
        for info in options.values():
            self.assertIn(f"`{info['flag']}`", page)

    def test_no_site_packages_still_reports_installation_steps(self):
        entry = Path(doctor.__file__).resolve()
        run = subprocess.run([sys.executable, '-I', '-S', '-B', entry, '--json', '--gui'],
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
        result = doctor.capabilities()
        self.assertEqual(set(result['presets']), set(options['preset'].choices))
        self.assertEqual(set(result['templates']), set(SURFACES))
        editors = {(r['engine'], r['default_frame']) for r in doctor.capabilities('idea')['views']
                   if r['view'] == 'editor'}
        self.assertEqual(editors, {('browser', 'none'), ('browser', 'session')})
        self.assertEqual({spec.engine for spec in ALL_SPECS}, {'browser'})
        self.assertIn('line-N', doctor.capabilities('cmd')['document_targets'])
        self.assertFalse(doctor.capabilities('vm')['document_targets'])

    def test_alias_query_and_unknown_preset_do_not_start_chromium(self):
        with patch.object(doctor, '_gui', side_effect=AssertionError), \
                patch.object(doctor, '_fonts', return_value={}), patch.object(doctor.shutil, 'which', return_value='fc'):
            for preset, status in [('vm', 0), ('missing', 1)]:
                with self.subTest(preset=preset), contextlib.redirect_stdout(io.StringIO()) as stream:
                    self.assertEqual(doctor.main(['--json', '--preset', preset]), status)
                    result = json.loads(stream.getvalue())
                    self.assertEqual(result['version'], __version__)
                    if status:
                        self.assertIn('missing', result['errors'][0])
                    else:
                        self.assertEqual(result['presets'][preset]['default_view'], 'console')
                        self.assertIn('start-button', result['templates']['vmware']['targets'])

    def test_missing_fontconfig_returns_a_diagnostic(self):
        with patch.object(doctor.shutil, 'which', return_value=None), \
                patch.object(doctor, '_fonts', side_effect=AssertionError):
            status = doctor.inspect()
        self.assertTrue(any('fc-match' in message for message in status['errors']))
        self.assertTrue(any('fc-list' in message for message in status['errors']))
