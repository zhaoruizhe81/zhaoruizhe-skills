import contextlib
import io
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageChops

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans
from scripts.core.session import RenderSession


class WindowsConsole(unittest.TestCase):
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

    def render(self, text, *options, app='navicat'):
        args = ['--app', app, '--view', 'terminal', '--text', text, '--output', 'unused.png', *options]
        plan = next(make_plans(next(read_requests(args, make_parser()))))
        template = plan.spec.template
        with self.gui.image(template, template.configure(plan), plan.request.scale) as image:
            return image.convert('RGB')

    def test_session_only_adds_chrome(self):
        text = 'mysql> SELECT 1;\n\n1 row in set\nmysql> '
        plain = self.render(text)
        full = self.render(text, '--frame', 'session')
        self.assertEqual(full.size, (600, plain.height + 58))
        self.assertIsNone(ImageChops.difference(plain, full.crop((0, 58, 600, full.height))).getbbox())
        self.assertEqual(plain.getpixel((0, 0)), (255, 255, 255))
        self.assertEqual(plain.getpixel((584, 0)), (241, 241, 241))
        dark = self.render(text, '--scale', '2', '--width', '480', app='navicat-dark')
        self.assertEqual(dark.size, (960, plain.height * 2))
        self.assertEqual(dark.getpixel((0, 0)), (32, 33, 36))

    def test_text_nodes_tabs_and_cell_positions(self):
        original = self.gui.browser.new_page
        rows = []
        urls = []

        def open_page(**options):
            self.assertTrue(options['offline'])
            self.assertEqual(options['service_workers'], 'block')
            page = original(**options)
            page.on('request', lambda request: urls.append(request.url))
            evaluate = page.evaluate

            def inspect(*args):
                warnings = evaluate(*args)
                self.assertEqual(page.locator('#transcript img').count(), 0)
                rows.extend(page.locator('#transcript > div').all_text_contents())
                positions = page.locator('#transcript > div').evaluate_all('''lines => lines.slice(0,3).map(line => {
                    const range = document.createRange();
                    range.selectNodeContents(line.lastChild);
                    range.setStart(line.lastChild, line.lastChild.length - 1);
                    return range.getBoundingClientRect().left;
                })''')
                self.assertAlmostEqual(max(positions), min(positions), delta=0.25)
                return warnings
            page.evaluate = inspect
            return page

        with patch.object(self.gui.browser, 'new_page', side_effect=open_page):
            self.render('中文|\r\nABCD|\ne\u0301\t|\n\n<img src="https://example.invalid/">\n')
        self.assertEqual(rows, ['中文|', 'ABCD|', 'e\u0301   |', '', '<img src="https://example.invalid/">'])
        self.assertCountEqual(urls, [f'https://snippet.invalid/{path}' for path in (
            'navicat/index.html', 'navicat/toolbar.css', 'navicat/console.css',
            'components/font.js', 'navicat/toolbar.js', 'navicat/console.js',
        )])

    def test_line_gap_and_wrap(self):
        text = 'abc\n\nxyz'
        short = self.render(text)
        self.assertEqual(self.render(text, '--line-gap', '3').height, short.height + 9)
        self.assertGreater(self.render('姓名' * 12, '--width', '240').height, self.render('姓名' * 12).height)

    def test_failed_page_leaves_no_context(self):
        with self.assertRaisesRegex(ValueError, 'font not found'):
            self.render('test', '--font', 'SnippetFakeFont404')
        self.assertFalse(self.gui.browser.contexts)
        self.assertEqual(self.render('ok').width, 600)
        self.assertFalse(self.gui.browser.contexts)

    def test_mixed_manifest_reuses_process_and_closes_pages(self):
        manifest = Path(__file__).resolve().parents[1] / 'examples' / 'windows.json'
        requests = manifest_requests(manifest, make_parser())
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(self.gui, '_launch', side_effect=AssertionError), \
                patch.object(self.gui.browser, 'new_page', wraps=self.gui.browser.new_page) as open_page:
            documents = 0
            for request in requests:
                self.session.render(replace(request, output=Path(tmp) / request.output.name))
                documents += int(next(make_plans(request)).spec.template is None)
                self.assertEqual(len(self.gui.browser.contexts), min(1, documents))
            self.assertEqual(open_page.call_count, 5)
            self.assertEqual(len(list(Path(tmp).glob('*.png'))), 5)
            with Image.open(Path(tmp) / 'navicat-session.png') as image:
                self.assertAlmostEqual(image.info['dpi'][0], 300, delta=.02)
