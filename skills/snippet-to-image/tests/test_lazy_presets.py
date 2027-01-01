"""Check imports in fresh interpreters, independent of other GUI tests."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from textwrap import dedent


ROOT = Path(__file__).resolve().parents[1]


class LazyPresets(unittest.TestCase):
    def cold(self, code, *, disabled=()):
        setup = '''
import sys
sys.path.insert(0, sys.argv[1])

def gui_modules():
    return {name for name in sys.modules if name.startswith('gui.')}
'''
        with TemporaryDirectory() as home:
            if disabled:
                Path(home, 'disabled.json').write_text(json.dumps(disabled), encoding='utf-8')
            run = subprocess.run([sys.executable, '-I', '-B', '-c', setup + dedent(code), ROOT],
                                 env=dict(os.environ, SNIPPET_PLUGIN_HOME=home), capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)

    def test_cli_and_key_queries_need_no_gui(self):
        self.cold('''
            from scripts import cli, presets
            from scripts.console_styles import style_console

            styles = presets.PRESETS
            choices = cli.make_parser().option_specs['preset'].choices
            assert tuple(choices)[:len(styles)] == tuple(styles.keys())
            assert tuple(reversed(styles)) == tuple(styles)[::-1]
            assert 'vscode-dark' in styles and 'python-idle' in styles.keys()
            assert styles.get('unknown') is None
            assert 'NavicatStyle' in dir(presets)
            assert tuple(presets.DIAGNOSTIC_COLORS) == ('pycharm', 'keil')
            assert 'keil' in presets.DIAGNOSTIC_COLORS
            assert style_console([], 'cmd') == []
            assert presets.font_candidates('windows', 'cmd') == presets.SYSTEM_FONTS['windows']
            assert not gui_modules(), gui_modules()
        ''')

    def test_styles_and_callbacks_only_load_their_provider(self):
        self.cold('''
            from scripts import presets
            from scripts.presets import NavicatDarkStyle, PRESETS

            assert NavicatDarkStyle is PRESETS['navicat-dark'].code_style
            assert next(iter(PRESETS.items())) == ('navicat', PRESETS['navicat'])
            assert presets.NavicatStyle is PRESETS.get('navicat').code_style
            assert gui_modules() == {'gui.navicat', 'gui.navicat.document'}, gui_modules()

            style = PRESETS['python-idle']
            assert isinstance(style, presets.Preset)
            assert getattr(presets, style.code_style.__name__) is style.code_style
            assert PRESETS['python-idle'] is style
            assert presets.font_candidates('windows', 'pycharm')[0] == 'JetBrains Mono'
            assert presets.DIAGNOSTIC_COLORS.get('pycharm') is sys.modules['gui.pycharm.document'].diagnostic
            assert gui_modules() == {'gui.' + app + suffix for app in ('navicat', 'python-idle', 'pycharm')
                                     for suffix in ('', '.document')}, gui_modules()
        ''')

    def test_only_active_documents_are_indexed_in_declared_order(self):
        self.cold('''
            from scripts import cli, presets

            choices = cli.make_parser().option_specs['preset'].choices
            assert not set(choices).intersection(('navicat', 'navicat-dark', 'vscode-light', 'pycharm', 'python-idle'))
            assert tuple(presets.PRESETS) == ('idea', 'keil', 'cmd', 'devcpp', 'powershell', 'ubuntu', 'mysql')
            assert tuple(presets.DIAGNOSTIC_COLORS) == ('keil',)
            assert presets.PRESETS.get('navicat-dark') is None
            assert not hasattr(presets, 'NavicatStyle')
            assert not hasattr(presets, 'IDLEStyle')
            assert 'VSCodeDarkStyle' not in dir(presets)
            assert presets.font_candidates('windows', 'pycharm') == presets.SYSTEM_FONTS['windows']
            assert not gui_modules(), gui_modules()
            assert presets.PRESETS['keil'].code_style is presets.VSCodeLightStyle
            assert gui_modules() == {'gui.keil', 'gui.keil.document'}, gui_modules()
        ''', disabled=('navicat', 'pycharm', 'vscode', 'python-idle'))

    def test_missing_style_is_reported_only_when_requested(self):
        self.cold('''
            from unittest.mock import patch
            from types import SimpleNamespace
            from scripts import presets
            from scripts.plugins import discovery

            with patch.object(discovery, 'load_module', return_value=SimpleNamespace(PRESETS={})) as load:
                assert 'navicat' in presets.PRESETS
                load.assert_not_called()
                try:
                    presets.PRESETS.get('navicat')
                except ValueError as exc:
                    assert 'navicat' in str(exc)
                else:
                    raise AssertionError('missing declared preset treated as an unknown key')
            assert isinstance(presets.PRESETS['cmd'], presets.Preset)
            assert gui_modules() == {'gui.cmd', 'gui.cmd.document'}, gui_modules()
        ''')
