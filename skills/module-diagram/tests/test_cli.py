"""Exercise the public command in fresh processes, including failed PNG exports."""

import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'draw_module_diagram.py'


class CommandTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.config = self.root / 'tree.json'
        self.svg = self.root / 'svg' / '图 #1.svg'
        self.png = self.root / 'image' / '图 #1.png'

    def invoke(self, tree, *options, isolated=True):
        self.config.write_text(json.dumps(tree), encoding='utf-8-sig')
        env = os.environ.copy()
        command = [sys.executable, '-B']
        if isolated:
            command.append('-S')
            env.pop('PYTHONPATH', None)
            env['PATH'] = str(self.root)
        return subprocess.run([*command, SCRIPT, '--config', self.config, '--output', self.svg,
                               *options], cwd=self.root, env=env, text=True, capture_output=True)

    def test_svg_without_dependencies_and_style_overrides(self):
        tree = {'label': '系统', 'children': ['管理'],
                'style': {'layout': 'left-right', 'background': 'transparent', 'font_size': 20}}
        result = self.invoke(tree, '--layout', 'classic', '--background', 'white')
        self.assertEqual(result.returncode, 0, result.stderr)
        doc = ET.parse(self.svg).getroot()
        self.assertEqual(doc.find('{*}rect').get('fill'), 'white')
        self.assertEqual(doc.find('{*}g[@font-size]').get('font-size'), '20')
        self.assertEqual([x.text for x in doc.findall('.//{*}text')], ['系统', '管', '理'])

    def test_error_exit_and_stale_png(self):
        self.png.parent.mkdir()
        self.png.write_bytes(b'stale')
        result = self.invoke('系统', '--png', self.png)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('rsvg-convert', result.stderr)
        self.assertNotIn('saved', result.stdout)
        self.assertFalse(self.svg.exists())
        self.assertEqual(self.png.read_bytes(), b'stale')

    def test_invalid_input_no_traceback(self):
        for tree, reason in [({'label': '系统', 'children': ['']}, '$.children[0]'),
                             ({'label': '系统', 'childen': ['登录']}, '$.childen'),
                             ({'label': '系统', 'style': {'typo': 42}}, 'typo'),
                             ({'label': '系统', 'style': {'font_size': 1e308}}, 'overflow')]:
            with self.subTest(reason=reason):
                result = self.invoke(tree)
                self.assertEqual(result.returncode, 2)
                self.assertIn(reason, result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                self.assertFalse(self.svg.exists())

    def test_output_cannot_overwrite_measured_font(self):
        try:
            from PIL import ImageFont
        except ImportError:
            self.skipTest('Pillow unavailable')
        candidates = ('/System/Library/Fonts/Supplemental/Arial.ttf',
                      '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', 'C:/Windows/Fonts/arial.ttf')
        source = next((Path(p) for p in candidates if Path(p).is_file()), None)
        if not source:
            self.skipTest('no known test font installed')
        font = self.root / 'test.ttf'
        shutil.copyfile(source, font)
        tree = {'label': 'Test', 'style': {'font_path': font.name}}
        result = self.invoke(tree, isolated=False)
        self.assertEqual(result.returncode, 0, result.stderr)
        old_svg = self.svg.read_bytes()
        for flag in ('--output', '--png'):
            with self.subTest(flag=flag):
                result = self.invoke(tree, flag, font, isolated=False)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('font_path', result.stderr)
                self.assertNotIn('saved', result.stdout)
                self.assertEqual(font.read_bytes(), source.read_bytes())
                self.assertEqual(self.svg.read_bytes(), old_svg)

    def test_wide_warning(self):
        result = self.invoke({'label': '系统', 'children': ['管理'] * 60})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('拆图', result.stderr)

    def test_png_dimensions(self):
        try:
            import cairosvg
        except (ImportError, OSError):
            if not shutil.which('rsvg-convert'):
                self.skipTest('no PNG backend installed')
        for scale in (2, 3, 4):
            with self.subTest(scale=scale):
                result = self.invoke('系统', '--png', self.png, '--png-scale', str(scale),
                                     isolated=False)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(struct.unpack('>II', self.png.read_bytes()[16:24]),
                                 (100 * scale, 68 * scale))
