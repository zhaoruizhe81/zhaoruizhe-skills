"""Built-in GUI workspaces must be complete and expose public plugin modules."""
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
                    self.assertTrue(issubclass(style.code_style, presets.Style))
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

    def test_public_plugins_presets_and_patch_targets(self):
        providers = dict(plugins())
        for name in ('xshell', 'navicat', 'idea', 'eclipse', 'vmware', 'wireshark', 'jupyter', 'access',
                     'windows-client', 'windows-server', 'packet-tracer', 'ensp', 'ssms'):
            with self.subTest(plugin=name):
                self.assertIs(providers[name], import_module(f'gui.{name}.plugin'))
        self.assertLessEqual({'navicat', 'idea', 'vscode-dark', 'cmd', 'ubuntu', 'mysql'}, set(presets.PRESETS))
        for style in presets.PRESETS.values():
            self.assertIsInstance(style, presets.Preset)
        for group in Request.__bases__:
            self.assertIs(pickle.loads(pickle.dumps(group)), group)
        packet = import_module('gui.packet-tracer.content')
        with patch.object(packet, 'import_module') as reader:
            self.assertIs(import_module('gui.packet-tracer.plugin').pt.import_module, reader)
        xshell = import_module('gui.xshell.plugin')
        with patch.object(xshell, 'make_prompt') as prompt:
            self.assertIs(xshell.make_prompt, prompt)

    def test_cold_import_orders(self):
        orders = [('gui.python-idle.document', 'scripts.console_styles', 'gui.idea.plugin'),
                  ('scripts.presets', 'gui.navicat.plugin', 'scripts.apps.catalog'),
                  ('scripts.core.request', 'gui.qwen.plugin', 'scripts.apps.surfaces'),
                  ('gui.access.content', 'gui.idea.plugin', 'scripts.apps.catalog'),
                  ('gui.windows-client.plugin', 'gui.eclipse.plugin', 'gui.spark.plugin')]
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
