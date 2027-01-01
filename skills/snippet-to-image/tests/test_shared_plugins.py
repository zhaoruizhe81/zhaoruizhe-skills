"""Shared code and local assets must work without a neighbouring provider."""
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
GUI = ROOT / 'gui'


class SharedPlugins(unittest.TestCase):
    def test_disabled_peers_are_not_imported_by_workspaces(self):
        code = '''
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from scripts.apps import java_workspace
from scripts.apps.registry import Registry
from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.presets import PRESETS

def configure(preset, view, text, **kwargs):
    req = Request(preset=preset, view=view, text=text, output=Path('unused.png'), **kwargs)
    plan = next(make_plans(req))
    return plan.spec.template.configure(plan)

java, windows, network = sys.argv[2:]
assert 'vscode-light' not in PRESETS and 'navicat' not in PRESETS
assert configure('devcpp', 'editor', 'int i;')['code'][0][0]['fg'] == '#267f99'
assert configure('mysql', 'client', 'SELECT 1')['code'][0][0]['fg'] == '#0000ff'
rows = configure(java, 'project', 'src/main/java/a/b/Main.java')['projectTree']
assert rows[0]['kind'] == ('library' if java == 'eclipse' else 'folder')
assert rows[-1]['name'] == 'Main.java'
registry = Registry()
if java == 'idea':
    from gui.idea import document
    document.register(registry)
java_workspace.register(registry)
assert registry.applications == {java}
data = configure(windows, 'ipv4', '{"adapters":[{"name":"Ethernet"}]}', panel='connections')
assert data['selected'] == 'Ethernet'
assert configure(network, 'terminal', 'PC>')['panes'][0]['text'] == 'PC>'
loaded = {name.split('.')[1] for name in sys.modules if name.startswith('gui.')}
assert loaded == {'devcpp', 'mysql', java, windows, network}, loaded
'''
        first = ('idea', 'windows-client', 'ensp')
        second = ('eclipse', 'windows-server', 'packet-tracer')
        for selected, peers in ((first, second), (second, first)):
            with self.subTest(selected=selected), TemporaryDirectory() as home:
                disabled = ['vscode', 'navicat', *peers]
                Path(home, 'disabled.json').write_text(json.dumps(disabled), encoding='utf-8')
                run = subprocess.run([sys.executable, '-I', '-B', '-c', code, ROOT, *selected],
                                     env=dict(os.environ, SNIPPET_PLUGIN_HOME=home), capture_output=True, text=True)
                self.assertEqual(run.returncode, 0, run.stderr)

    def test_document_styles_keep_their_public_names_and_identity(self):
        from gui.navicat.document import NavicatStyle
        from gui.vscode.document import VSCodeLightStyle
        from scripts import presets
        from scripts.shared.themes import LIGHT_EDITOR, LIGHT_SQL

        self.assertIs(presets.PRESETS['navicat'], LIGHT_SQL)
        self.assertIs(presets.PRESETS['vscode-light'], LIGHT_EDITOR)
        self.assertIs(LIGHT_SQL.code_style, NavicatStyle)
        self.assertIs(LIGHT_EDITOR.code_style, VSCodeLightStyle)
        self.assertIs(presets.NavicatStyle, NavicatStyle)
        self.assertIs(presets.VSCodeLightStyle, VSCodeLightStyle)

    def test_legacy_parser_patches_reach_both_network_plugins(self):
        from scripts.content import ensp, packet_tracer

        self.assertIs(ensp.split_cidr, packet_tracer.split_cidr)
        addresses = dict(ip='192.0.2.1/30', ipv6='2001:db8::1/64')
        for module in (ensp, packet_tracer):
            with self.subTest(module=module), patch.object(module, 'split_cidr', wraps=module.split_cidr) as split:
                if module is ensp:
                    scene = {'devices': [dict(name='PC1', model='PC', terminal=addresses)]}
                    net = ensp.pc_config(scene, None)['network']
                else:
                    net = packet_tracer.network(addresses, None)
                split.assert_called_once()
                self.assertEqual((net['mask'], net['prefix']), ('255.255.255.252', '64'))
                self.assertEqual(addresses['ip'], '192.0.2.1/30')

    def test_static_assets_stay_in_their_plugin_or_shared_directories(self):
        for path in GUI.rglob('*'):
            owner = path.relative_to(GUI).parts[0]
            if owner == 'vendor' or path.suffix not in ('.html', '.js', '.css'):
                continue
            source = path.read_text(encoding='utf-8')
            if path.suffix == '.html':
                refs = re.findall(r'''(?:src|href)=["']([^#"']+)["']''', source)
            else:
                refs = re.findall(r'''["'`(](\.\./[^"'`)\s]+)''', source)
            for ref in refs:
                with self.subTest(path=path, ref=ref):
                    asset = (path.parent / ref).resolve()
                    self.assertTrue(asset.is_file(), asset)
                    self.assertIn(asset.relative_to(GUI).parts[0], (owner, 'components', 'vendor'))
