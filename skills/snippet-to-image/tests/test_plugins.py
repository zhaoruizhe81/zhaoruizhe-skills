"""Built-in GUI workspaces must be complete and share legacy module identities."""
import pickle
import subprocess
import sys
import unittest
from importlib import import_module
from pathlib import Path
from unittest.mock import patch

from scripts.apps._plugins import documents, plugins, surfaces
from scripts.apps.catalog import ALL_SPECS, DIAGNOSTICS, REGISTRY, resolve
from scripts.apps.registry import Registry
from scripts.apps.surfaces import SURFACES
from scripts.core.request import Request
from scripts import presets


ROOT = Path(__file__).resolve().parents[1]


class Plugins(unittest.TestCase):
    def test_documents_preserve_both_orders_and_public_styles(self):
        entries = list(documents())
        self.assertCountEqual((app for app, _ in entries),
                              (p.parent.name for p in (ROOT / 'gui').glob('*/document.py')))
        self.assertEqual(list(presets.PRESETS), [
            'navicat', 'navicat-dark', 'idea', 'pycharm', 'keil', 'vscode-dark', 'vscode-light',
            'cmd', 'devcpp', 'powershell', 'ubuntu', 'mysql', 'python-idle',
        ])
        for app, provider in entries:
            with self.subTest(app=app):
                self.assertEqual(provider.__name__, f'gui.{app}.document')
                self.assertTrue(provider.PRESETS)
                for key, style in provider.PRESETS.items():
                    self.assertIs(presets.PRESETS[key], style)
                    self.assertIsInstance(style, presets.Preset)
                    self.assertIs(getattr(presets, style.code_style.__name__), style.code_style)
        registry = Registry()
        for app, provider in documents(views=True):
            self.assertEqual(provider.register.__module__, provider.__name__)
            provider.register(registry)
        self.assertEqual(list(registry.views), [key for key, spec in REGISTRY.views.items()
                                                if not spec.template and spec.app not in (None, 'navicat')])
        self.assertEqual(list(dict.fromkeys(app for app, _ in registry.views)), [
            'vscode', 'idea', 'pycharm', 'devcpp', 'keil', 'python-idle', 'cmd', 'powershell', 'ubuntu', 'mysql',
        ])
        self.assertEqual(DIAGNOSTICS, {'pycharm': 'run', 'devcpp': 'run', 'keil': 'build'})
        self.assertEqual(set(presets.DIAGNOSTIC_COLORS), {'pycharm', 'keil'})

    def test_one_provider_per_workspace_including_nested_templates(self):
        gui = ROOT / 'gui'
        pages = {p.parent.relative_to(gui).as_posix() for p in gui.rglob('index.html')}
        entries = list(plugins())
        self.assertCountEqual((name for name, _ in entries), {p.split('/')[0] for p in pages})
        self.assertCountEqual((name for name, _ in surfaces()), pages)
        self.assertEqual(set(SURFACES), pages)
        self.assertEqual({s.template.folder for s in ALL_SPECS if s.template}, pages)
        for name, plugin in entries:
            with self.subTest(name=name):
                self.assertEqual(Path(plugin.__file__).resolve(), gui / name / 'plugin.py')
                self.assertEqual(plugin.register.__module__, plugin.__name__)
                registry = Registry()
                # Framed variants of document views require their text registrations first.
                for folder, document in documents(views=True):
                    if name == folder:
                        document.register(registry)
                plugin.register(registry)
                self.assertEqual(registry.applications, {name})
                specs = (*registry.views.values(), *registry.framed.values())
                self.assertEqual({s.app for s in specs}, {name})
                self.assertEqual({s.template.folder for s in specs if s.template},
                                 {p for p in pages if p.split('/')[0] == name})
                self.assertCountEqual(((s.view, s.frames) for s in specs if s.template),
                                      ((s.view, s.frames) for s in ALL_SPECS if s.template and s.app == name))

    def test_request_strings_do_not_load_code(self):
        with patch('scripts.plugins.discovery.import_module', side_effect=AssertionError('late import')):
            for preset in ('gui.access.plugin', '../other', 'unknown', 'win10', 'pt', 'qwen'):
                self.assertIsNone(resolve({'preset': preset, 'view': 'other.plugin'})[2])
            self.assertEqual(resolve({'preset': 'pt'})[2].app, 'packet-tracer')

    def test_old_paths_and_patches_use_the_plugin_objects(self):
        for name in ('xshell', 'navicat', 'idea', 'eclipse', 'vmware', 'wireshark', 'jupyter', 'access',
                     'windows_client', 'windows_server', 'packet_tracer', 'ensp', 'ssms'):
            self.assertIs(import_module('scripts.apps.' + name), import_module(f"gui.{name.replace('_', '-')}.plugin"))
        for name in ('access', 'ensp', 'hadoop', 'packet_tracer', 'spark', 'ssms', 'windows_client', 'windows_server'):
            self.assertIs(import_module('scripts.content.' + name), import_module(f"gui.{name.replace('_', '-')}.content"))
        for old, new in [('content.showplan', 'ssms.showplan'), ('content.access_native', 'access.access_native'),
                         ('apps.idea_project', 'idea.project'), ('apps.eclipse_project', 'eclipse.project')]:
            self.assertIs(import_module('scripts.' + old), import_module('gui.' + new))
        for name in ('jupyter', 'spark', 'vmware', 'wireshark', 'xshell'):
            self.assertIs(import_module(f'scripts.apps.{name}_options'), import_module(f'gui.{name}.options'))
        for group in Request.__bases__:
            self.assertIs(pickle.loads(pickle.dumps(group)), group)
        with patch('scripts.content.packet_tracer.import_module') as reader:
            self.assertIs(import_module('gui.packet-tracer.plugin').pt.import_module, reader)
        with patch('scripts.apps.xshell.make_prompt') as prompt:
            self.assertIs(import_module('gui.xshell.plugin').make_prompt, prompt)

    def test_cold_import_orders(self):
        orders = [('gui.python-idle.document', 'scripts.console_styles', 'gui.idea.plugin'),
                  ('scripts.presets', 'gui.navicat.plugin', 'scripts.apps.catalog'),
                  ('scripts.core.request', 'scripts.apps.creative', 'scripts.apps.surfaces'),
                  ('scripts.content.access', 'scripts.apps.idea', 'scripts.apps.catalog'),
                  ('gui.windows-client.plugin', 'gui.eclipse.plugin', 'scripts.apps.bigdata')]
        code = '''
import sys
from importlib import import_module
sys.path.insert(0, sys.argv[1])
for module in sys.argv[2:]:
    import_module(module)
from scripts.apps.catalog import ALL_SPECS
from scripts.apps.surfaces import SURFACES
from scripts.cli import make_parser
assert make_parser().option_specs
assert {s.template.folder for s in ALL_SPECS if s.template} == set(SURFACES)
assert 'playwright.sync_api' not in sys.modules
'''
        for order in orders:
            with self.subTest(first=order[0]):
                run = subprocess.run([sys.executable, '-I', '-B', '-c', code, ROOT, *order],
                                     capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)
