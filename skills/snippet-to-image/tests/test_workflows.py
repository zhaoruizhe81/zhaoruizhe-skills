import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops
from wcwidth import wcswidth

from scripts.fonts import FontSet
from scripts.pages import pages, wrap_line
from scripts.parsers import Span, THEMES, parse_lines
from scripts.presets import PRESETS, font_candidates
from scripts.render_snippet import main


class Workflows(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def invoke(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main(list(args))

    def image(self, *args):
        path = self.root / 'check.png'
        self.invoke(*args, '--output', str(path))
        with Image.open(path) as image:
            return image.copy()

    def test_auto(self):
        for raw in ['0%\r100%\x1b[K', '10x\b0%', r'\033[32m100%\033[0m']:
            auto = self.image('--text', raw)
            explicit = self.image('--text', raw, '--ansi')
            self.assertEqual(auto.tobytes(), explicit.tobytes())
            self.assertEqual(auto.size, self.image('--text', '100%').size)
        source = self.root / 'test.py'
        source.write_text(r'print("\033[32mOK")')
        self.assertEqual(self.image('--input', str(source)).tobytes(),
                         self.image('--input', str(source), '--lexer', 'python').tobytes())

    def test_wrap(self):
        row = parse_lines('A\x1b[1m中e\u0301👩‍💻B', THEMES['light'], ansi=True)[0]
        rows = list(wrap_line(row, 4, 4))
        self.assertEqual([''.join(s.text for s in r) for r in rows], ['A中e\u0301', '👩‍💻B'])
        self.assertTrue(rows[-1][0].bold)
        split = parse_lines('A👩\x1b[1m‍💻B', THEMES['dark'], ansi=True)[0]
        self.assertEqual([''.join(s.text for s in r) for r in wrap_line(split, 3, 4)],
                         ['A👩‍💻', 'B'])
        self.assertEqual([wcswidth(r[0].text) for r in wrap_line([Span('中\t|', (0,0,0))], 4, 4)], [4, 1])
        self.assertEqual([(start, page) for start, page, _ in pages([[]] * 9, 4)], [(1, 1), (5, 2), (9, 3)])

    def test_batch(self):
        manifest = self.root / 'manifest.json'
        (self.root / 'log.txt').write_bytes(b'Initial\rDONE\x1b[K')
        config = {'defaults': {'theme': 'dark', 'line_numbers': True}, 'items': [
            {'input': 'log.txt', 'output': 'sub/log.png'},
            {'text': 'abcdefghij', 'max_columns': 4, 'split_lines': 2,
             'preset': 'cmd', 'mode': 'plain', 'output': 'pages.png'}]}
        manifest.write_text(json.dumps(config))
        self.invoke('--batch', str(manifest))
        self.assertEqual(sorted(p.name for p in self.root.rglob('*.png')),
                         ['log.png', 'pages-001.png', 'pages-002.png'])
        with Image.open(self.root / 'sub/log.png') as result:
            self.assertEqual(result.tobytes(), self.image('--text', 'DONE', '--theme', 'dark',
                                                         '--line-numbers').tobytes())
        config['items'].append(config['items'][0])
        manifest.write_text(json.dumps(config))
        with self.assertRaises(SystemExit):
            self.invoke('--batch', str(manifest))

    def test_environment_fonts_and_log_preservation(self):
        font = FontSet('abc', None, 14).primary.getname()[0]
        for system, family in [('windows', 'Consolas'), ('linux', 'Ubuntu Mono'), ('macos', 'Menlo')]:
            self.assertEqual(font_candidates(system, 'vscode-dark')[0], family)
            self.assertEqual(font_candidates(system, 'idea')[:2], ('JetBrains Mono', family))
            log = ['--text', 'PS C:\\new\\test> echo OK\nOK', '--preset', 'idea', '--font', font]
            self.assertEqual(self.image(*log, '--os', system).tobytes(), self.image(*log).tobytes())

    def test_system_defaults_and_overrides(self):
        for system, shell, default in [('windows', 'cmd', 'cmd'), ('windows', 'powershell', 'powershell'),
                                       ('linux', 'bash', 'ubuntu'), ('macos', 'zsh', 'light')]:
            opts = ['--os', system, '--command', 'java Main', '--shell', shell]
            actual = self.image(*opts)
            explicit = self.image(*opts, '--theme' if default == 'light' else '--preset', default)
            self.assertEqual(actual.tobytes(), explicit.tobytes())
            custom = self.image(*opts, '--theme', 'graphite')
            self.assertEqual(max(custom.getcolors(10000))[1], THEMES['graphite'].background)

    def test_prompt_separate_from_decoding(self):
        opts = ['--os', 'windows', '--preset', 'idea', '--ansi']
        actual = self.image(*opts, '--command', r'type C:\new\test', '--cwd', r'D:\temp',
                            '--decode-escapes', '--text', r'0%\r\033[32mOK\033[0m\n完成')
        expected = self.image(*opts, '--text', r'PS D:\temp> type C:\new\test' + '\n\x1b[32mOK\x1b[0m\n完成')
        self.assertEqual(actual.tobytes(), expected.tobytes())

    def test_environment_batch(self):
        manifest = self.root / 'env.json'
        config = {'defaults': {'preset': 'idea', 'username': 'dev', 'command': 'java Main'},
                  'items': [{'os': 'linux', 'hostname': 'vm', 'shell': 'bash', 'cwd': '/home/dev/demo',
                             'output': 'linux.png', 'text': 'OK'},
                            {'os': 'windows', 'shell': 'cmd', 'output': 'win.png', 'split_lines': 1}]}
        manifest.write_text(json.dumps(config))
        self.invoke('--batch', str(manifest))
        self.assertFalse((self.root / 'win-002.png').exists())
        for name, system, text in [('linux.png', 'linux', 'dev@vm:~/demo$ java Main\nOK'),
                                   ('win-001.png', 'windows', r'C:\Users\dev>java Main')]:
            with Image.open(self.root / name) as result:
                self.assertEqual(result.tobytes(), self.image('--os', system, '--preset', 'idea',
                                                              '--text', text).tobytes())

    def test_environment_errors(self):
        for args in [(), ('--text', 'ok', '--cwd', '/tmp'), ('--command', 'ls'),
                     ('--os', 'linux', '--command', 'ls\nid')]:
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.image(*args)

    def test_navicat_sql(self):
        sql = "-- 统计\nSELECT COUNT(*), `姓名`, '张三', 42 FROM students;"
        path = self.root / 'query.sql'
        path.write_text(sql, encoding='utf-8')
        for preset, background, keyword, function in [
            ('navicat', 'ffffff', '0000ff', '800080'),
            ('navicat-dark', '252526', '70b7ff', 'd6a6ff'),
        ]:
            with self.subTest(preset=preset):
                opts = ['--preset', preset, '--scale', '2']
                image = self.image(*opts, '--text', sql)
                colors = {color for count, color in image.getcolors(100000)}
                for color in (background, keyword, function):
                    self.assertIn(tuple(bytes.fromhex(color)), colors)
                self.assertEqual(image.tobytes(), self.image(*opts, '--input', str(path)).tobytes())
                self.assertEqual(image.tobytes(), self.image(*opts, '--text', sql, '--lexer', 'mysql').tobytes())
                plain = self.image(*opts, '--text', sql, '--plain-text')
                self.assertNotEqual(image.tobytes(), plain.tobytes())
                self.assertEqual(plain.tobytes(), self.image(*opts, '--text', sql, '--lexer', 'text').tobytes())

    def test_presets_and_gap(self):
        for name, preset in PRESETS.items():
            img = self.image('--text', 'print(42)\nprint(43)', '--lexer', 'python', '--preset', name)
            self.assertEqual(max(img.getcolors(10000))[1], preset.background)
            diff = ImageChops.difference(img, Image.new('RGB', img.size, preset.background))
            self.assertEqual(diff.getbbox(), (0, 0, *img.size))
        args = ['--text', 'A\nB', '--scale', '2']
        self.assertEqual(self.image(*args, '--line-gap', '7').height -
                         self.image(*args, '--line-gap', '0').height, 14)
