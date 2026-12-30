import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from scripts import __version__, doctor
from scripts.apps.surfaces import SURFACES
from scripts.cli import make_parser


class DoctorTests(unittest.TestCase):
    def test_no_site_packages_still_reports_installation_steps(self):
        entry = Path(doctor.__file__).resolve()
        run = subprocess.run([sys.executable, '-I', '-S', '-B', entry, '--json', '--gui'],
                             text=True, capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, 1, run.stderr)
        self.assertNotIn('Traceback', run.stderr)
        result = json.loads(run.stdout)
        self.assertFalse(result['ok'])
        self.assertIn('requirements-gui.txt', result['install'])
        self.assertIn('install chromium', result['browser_install'])
        self.assertTrue(any('Pillow' in message for message in result['errors']))

    def test_catalog_covers_public_presets_and_gui_variants(self):
        options = make_parser().option_specs
        result = doctor.capabilities()
        self.assertEqual(set(result['presets']), set(options['preset'].choices))
        self.assertEqual(set(result['templates']), set(SURFACES))
        editors = {(r['engine'], r['default_frame']) for r in doctor.capabilities('idea')['views']
                   if r['view'] == 'editor'}
        self.assertEqual(editors, {('pillow', 'none'), ('browser', 'session')})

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
