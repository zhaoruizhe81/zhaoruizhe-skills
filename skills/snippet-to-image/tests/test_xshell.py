import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from gui.xshell import plugin as xshell
from scripts import snip
from scripts.apps.catalog import lookup
from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from scripts.core.session import RenderSession
from scripts.engines.browser import Browser, GUI_ROOT


TEMPLATE = lookup('xshell', 'terminal').template


def configuration(*options, clock=datetime.now):
    args = ['--app', 'xshell', '--output', 'unused.png', *options]
    request = next(read_requests(args, make_parser()))
    return xshell.configuration(next(make_plans(request)), clock)


class XshellOptions(unittest.TestCase):
    def test_single_command_and_paths(self):
        config = configuration('--tabs', 'master,slave1', '--active-tab', '2', '--username', 'root',
                               '--command', r'echo C:\new\test', '--text', r'\033[32mOK\033[0m\n完成',
                               '--decode-escapes')
        self.assertEqual(config['focus'], 0)
        self.assertEqual(config['panes'], [dict(tabs=['master', 'slave1'], active=1, boxes=[],
                         text='[root@slave1 ~]# echo C:\\new\\test\n\x1b[32mOK\x1b[0m\n完成')])

    def test_clock_is_explicit_and_uses_local_time(self):
        config = configuration('--text', 'op', '--clock', '--right-tabs', 'n1,n2', '--right-active-tab', '2',
                               clock=lambda: datetime(2026, 11, 19, 9, 43, 8))
        self.assertEqual(config['focus'], 1)
        right = config['panes'][1]
        self.assertEqual(right['text'], '[root@n2 ~]# date\n2026年 11月 19日 星期四 09:43:08\n[root@n2 ~]# ')
        self.assertTrue(right['boxes'])
        raw = configuration('--text', 'op', '--right-text', r'C:\new\test')['panes'][1]
        self.assertEqual(raw['text'], r'C:\new\test')
        self.assertEqual(raw['boxes'], [])

    def test_batch_overrides_and_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / 'jobs.json'
            (manifest.parent / 'date.txt').write_bytes('星期四\r\n12:15'.encode('gb18030'))
            data = {'defaults': {'preset': 'xshell', 'clock': True, 'tabs': ['n1', 'n2'], 'width': 900},
                    'items': [{'text': 'a\nb', 'right_input': 'date.txt', 'box': ['1', '2'], 'output': 'a.png'},
                              {'text': 'b', 'preset': 'cmd', 'output': 'b.png'}]}
            manifest.write_text(json.dumps(data), encoding='utf-8')
            left, plain = manifest_requests(manifest, make_parser())
            panes = xshell.configuration(next(make_plans(left)), datetime.now)['panes']
            self.assertEqual(panes[0]['boxes'], ['1', '2'])
            self.assertEqual(panes[0]['tabs'], ['n1', 'n2'])
            self.assertEqual(panes[1]['text'], '星期四\n12:15')
            self.assertIsNone(plain.width)
            self.assertIsNone(next(make_plans(plain)).spec.template)

    def test_invalid_options_before_browser_start(self):
        with patch.object(Browser, '_launch', side_effect=AssertionError), \
                contextlib.redirect_stderr(io.StringIO()):
            for options in [('--tabs', 'node'), ('--clock',), ('--rows', '2'), ('--box', '1')]:
                with self.subTest(options=options):
                    self.assertEqual(snip.main(['render', '--text', 'test', '-o', 'unused.png', *options]), 2)
            for options in [('--right-input', 'a', '--clock'), ('--right-box', 'date'), ('--active-tab', '2'),
                            ('--tabs', 'a,,b'), ('--rows', '0'), ('--split', '81', '--clock'), ('--focus', 'right'),
                            ('--width', '10'), ('--scale', 'nan'), ('--split-lines', '4'), ('--grid',),
                            ('--lexer', 'python'), ('--plain-text',), ('--font-size', '0'), ('--box', '')]:
                with self.subTest(options=options):
                    args = ['render', '--app', 'xshell', '--text', 'test', '-o', 'unused.png', *options]
                    self.assertEqual(snip.main(args), 2)

    def test_missing_playwright_diagnosed_for_both_page_types(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict('sys.modules', {'playwright.sync_api': None}), \
                contextlib.redirect_stdout(io.StringIO()):
            path = Path(tmp) / 'plain.png'
            with contextlib.redirect_stderr(io.StringIO()) as err:
                args = ['render', '--text', 'OK', '--app', 'cmd', '--frame', 'none', '-o', str(path)]
                self.assertEqual(snip.main(args), 2)
            self.assertIn('requirements.txt', err.getvalue())
            self.assertIn('install chromium', err.getvalue())
            self.assertFalse(path.exists())
            with Browser() as gui, self.assertRaisesRegex(ValueError, 'requirements.txt'):
                gui.screenshot(TEMPLATE, configuration('--text', 'OK'), 1)


class XshellBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.session = RenderSession()
        cls.gui = cls.session.gui
        cls.addClassCleanup(cls.session.close)
        try:
            cls.gui._launch()
        except ValueError as exc:
            if 'requirements.txt' in str(exc) or "Executable doesn't exist" in str(exc):
                raise unittest.SkipTest(str(exc).splitlines()[0]) from exc
            raise

    def image(self, *options, scale=1):
        png = self.gui.screenshot(TEMPLATE, configuration(*options), scale)
        with Image.open(io.BytesIO(png)) as image:
            return image.convert('RGB')

    def test_example_dual_and_single(self):
        manifest = Path(__file__).resolve().parents[1] / 'examples' / 'xshell.json'
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            for request in manifest_requests(manifest, make_parser()):
                args = replace(request, output=Path(tmp) / request.output.name)
                self.session.render(args)
            self.assertEqual(len(self.session.output.written), 2)
            with Image.open(Path(tmp) / 'xshell.png') as image:
                self.assertEqual(image.width, 1440)
                self.assertAlmostEqual(image.info['dpi'][0], 300, delta=0.02)
                self.assertEqual(image.getpixel((3, 9)), (145, 145, 145))
                self.assertEqual(image.getpixel((1040, 9)), (0, 139, 213))
                self.assertEqual(image.getpixel((1027, 40)), (237, 237, 237))
                red = (224, 0, 0)
                left = [y for y in range(26, image.height) if image.getpixel((1, y)) == red]
                right = [y for y in range(26, image.height) if image.getpixel((1038, y)) == red]
                self.assertLess(max(left), min(right))
                self.assertGreater(len(left), len(right))
                prompt = image.crop((1037, max(right) + 1, 1440, image.height))
                self.assertIn((0, 255, 0), {rgb for _, rgb in prompt.getcolors(10000)})
            with Image.open(Path(tmp) / 'xshell-single.png') as image:
                self.assertEqual(image.width, 820)
                self.assertEqual(image.getpixel((3, 9)), (255, 255, 255))
            with self.assertRaisesRegex(ValueError, 'duplicate batch output'):
                self.session.render(args)

    def test_ansi_and_terminal_cursor_movement(self):
        actual = self.image('--text', 'old\nwait\x1b[1A\r\x1b[2K\x1b[91m完成\x1b[0m\nOK\x1b[K')
        expected = self.image('--text', '\x1b[91m完成\x1b[0m\nOK')
        self.assertEqual(actual.tobytes(), expected.tobytes())
        self.assertIn((255, 0, 0), {rgb for _, rgb in actual.getcolors(10000)})

    def test_frame_scale_and_wrap(self):
        text = '开始 ' + '中文' * 20 + ' done'
        options = ('--text', text + '\nnext', '--width', '270')
        bare = self.image(*options, '--frame', 'none', '--box', text)
        numbered = self.image(*options, '--frame', 'none', '--box', '1')
        self.assertEqual(bare.tobytes(), numbered.tobytes())
        self.assertGreater(bare.height, 50)
        framed = self.image(*options, '--box', '开始..done')
        self.assertEqual(framed.height, bare.height + 26)
        self.assertEqual(framed.crop((0, 26, 270, framed.height)).tobytes(), bare.tobytes())
        self.assertEqual(self.image(*options, scale=2).width, 540)

    def test_explicit_tail_and_missing_targets(self):
        lines = '\n'.join(f'line{i}' for i in range(520))
        with self.assertRaisesRegex(ValueError, '512 rows'):
            self.image('--text', lines)
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            cropped = self.image('--rows', '2', '--text', lines)
        self.assertIn('--rows', errors.getvalue())
        self.assertEqual(cropped.tobytes(), self.image('--text', 'line518\nline519').tobytes())
        for args in [('--box', 'line0'), ('--box', '2-1'), ('--box', 'line518..missing'),
                     ('--right-text', 'date', '--right-box', 'absent')]:
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, 'does not match'):
                self.image('--rows', '2', '--text', lines, *args)

    def test_literal_html_and_offline_assets(self):
        page = self.gui.browser.new_page(offline=True)
        self.addCleanup(page.close)
        urls = []
        page.on('request', lambda request: urls.append(request.url))
        page.goto((GUI_ROOT / TEMPLATE.folder / 'index.html').as_uri())
        literal = '<img src="https://example.org/a.png">'
        config = configuration('--text', literal, '--tabs', literal, '--clock', '--focus', 'left')
        page.evaluate('renderXshell', config)
        self.assertEqual(page.locator('.xs-title').first.text_content(), literal)
        self.assertIn(literal, page.locator('.xterm-rows').first.text_content())
        self.assertEqual(page.locator('img').count(), 0)
        self.assertEqual(page.locator('.xs-pane').first.locator('.is-focused').count(), 1)
        self.assertTrue(urls and all(url.startswith('file:') for url in urls))
