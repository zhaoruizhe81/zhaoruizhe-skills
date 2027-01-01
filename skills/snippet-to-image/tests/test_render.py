import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops
from pygments.lexers import get_lexer_by_name

from scripts import snip
from scripts.content.source import prepare_text
from scripts.core.output import save_png
from scripts.engines.browser import Browser
from scripts.fonts import FontSet
from scripts.parsers import Span, THEMES, parse_lines
from scripts.renderer import cells, crop_to_content, text_block


class InputTests(unittest.TestCase):
    def test_ansi_preserves_paths(self):
        path = r'C:\new\test.txt \\network\root'
        for escape in (r'\033', r'\e', r'\x1b', r'\u001b', '\x1b'):
            self.assertEqual(prepare_text(escape + '[32m' + path, ansi=True),
                             '\x1b[32m' + path)

    def test_explicit_decoding_once(self):
        self.assertEqual(prepare_text(r'中\t文\r\n\\n', decode=True), '中\t文\n\\n')
        self.assertEqual(prepare_text(r'\n\t'), r'\n\t')

    def test_file_and_inline(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            src = Path(tmp, 'example.py')
            src.write_text('print("中文")\n', encoding='utf-16')
            a, b = Path(tmp, 'a.png'), Path(tmp, 'b.png')
            self.assertEqual(snip.main(['render', str(src), '-o', str(a)]), 0)
            self.assertEqual(snip.main(['render', '--text', 'print("中文")', '--lexer', 'python', '-o', str(b)]), 0)
            self.assertEqual(a.read_bytes(), b.read_bytes())


class PixelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fonts = FontSet('中文ASCII', None, 21)
        cls.browser = Browser()
        cls.addClassCleanup(cls.browser.close)

    def test_tab_stops_across_styles(self):
        lines = parse_lines('中\x1b[32mA\x1b[0m\t|\ne\u0301\t|\nABCD\t|',
                            THEMES['dark'], ansi=True)
        for size, expected in [(4, [4, 4, 8]), (8, [8, 8, 8])]:
            self.assertEqual([list(cells(line, size))[-1][0] for line in lines], expected)
            with self.subTest(tab_size=size):
                theme = THEMES['dark']
                expanded = '\n'.join(text + ' ' * (stop - width) + '|'
                                     for text, width, stop in zip(('中\x1b[32mA\x1b[0m', 'e\u0301', 'ABCD'),
                                                                  (3, 1, 4), expected))
                actual = text_block(lines, self.fonts, theme, tab_size=size)
                reference = text_block(parse_lines(expanded, theme, ansi=True), self.fonts, theme)
                with self.browser.block_image(actual) as a, self.browser.block_image(reference) as b:
                    self.assertEqual(a.size, b.size)
                    self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_pixel_alignment(self):
        theme = THEMES['light']

        def draw(text):
            return self.browser.block_image(text_block(parse_lines(text, theme), self.fonts, theme))

        a, b = draw('中\t|'), draw('AB  |')
        self.assertEqual(a.size, b.size)
        self.assertEqual(a.crop((a.width // 2, 0, *a.size)).tobytes(),
                         b.crop((b.width // 2, 0, *b.size)).tobytes())
        self.assertEqual(draw('中\t|').tobytes(), draw('中  |').tobytes())

    def test_style_boundaries_do_not_change_code_or_wide_text(self):
        theme = THEMES['light']
        text = '中文日本語 ==> != <b>foo</b> -> 42 |'
        grouped = text_block(parse_lines(text, theme), self.fonts, theme)
        split = text_block([[Span(c, theme.foreground) for c in text]], self.fonts, theme)
        with self.browser.block_image(grouped) as a, self.browser.block_image(split) as b:
            self.assertEqual(a.size, b.size)
            self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_all_themes_and_modes(self):
        text = 'j中\tA}  \n  g_y0'
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, 'test.png')
            for name, theme in THEMES.items():
                reference = None
                for options in ({}, {'ansi': True}, {'lexer': get_lexer_by_name('text')}):
                    with self.subTest(theme=name, mode=options):
                        lines = parse_lines(text, theme, **options)
                        block = text_block(lines, self.fonts, theme, line_numbers=True)
                        canvas = self.browser.block_image(block)
                        self.assertEqual(canvas.size, (block['width'], block['height']))
                        blank = Image.new('RGB', canvas.size, theme.background)
                        box = ImageChops.difference(canvas, blank).getbbox()
                        self.assertGreater(min(box[0], box[1], canvas.width - box[2],
                                               canvas.height - box[3]), 0)
                        with self.browser.block_image(block, crop=True) as image:
                            save_png(image, output, 300)
                            self.assertEqual(image.tobytes(), crop_to_content(canvas, block['background']).tobytes())
                        with Image.open(output) as png:
                            self.assertAlmostEqual(png.info['dpi'][0], 300, delta=.02)
                            self.assertEqual(png.size, canvas.crop(box).size)
                            blank.paste(png, box[:2])
                            self.assertIsNone(ImageChops.difference(blank, canvas).getbbox())
                            if reference is None:
                                reference = png.tobytes()
                            self.assertEqual(reference, png.tobytes())

    def test_empty_and_ansi_background(self):
        theme = THEMES['dark']
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, 'test.png')
            for text in ('', '   ', '\x1b[48;2;1;2;3m  \x1b[0m'):
                block = text_block(parse_lines(text, theme, ansi=True), self.fonts, theme)
                with self.browser.block_image(block, crop=True) as drawn:
                    save_png(drawn, output, 300)
                with Image.open(output) as image:
                    if text.strip():
                        self.assertGreater(image.width, 1)
                        self.assertEqual(image.getcolors(), [(image.width * image.height, (1, 2, 3))])
                    else:
                        self.assertEqual(image.size, (1, 1))
