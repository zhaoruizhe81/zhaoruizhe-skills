import json
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

from scripts.core import limits
from scripts.engines.browser import Browser
from scripts.fonts import FontSet
from scripts.parsers import Span, THEMES
from scripts.renderer import cells, crop_to_content, text_block


class GlyphTests(unittest.TestCase):
    theme = THEMES['bw']
    fg = theme.foreground

    @classmethod
    def setUpClass(cls):
        cls.fonts = FontSet('log', None, 20)
        cls.browser = Browser()
        cls.addClassCleanup(cls.browser.close)

    def draw(self, lines, **options):
        return self.browser.block_image(text_block(lines, self.fonts, self.theme, **options))

    def test_graphemes_cross_span_boundaries(self):
        parts = ['e', '\u0301', '👩', '🏽\u200d', '💻', '\t|']
        spans = [Span(part, (i, i, i)) for i, part in enumerate(parts)]
        result = list(cells(spans, 4))
        self.assertEqual([cell[:3] for cell in result], [
            (0, 1, 'e\u0301'), (1, 2, '👩🏽‍💻'), (3, 1, ' '), (4, 1, '|')])
        self.assertEqual(result[1][3], spans[2].fg)
        joined = [Span('e\u0301', spans[0].fg), Span('👩🏽‍💻', spans[2].fg), spans[-1]]
        with self.draw([spans]) as actual, self.draw([joined]) as expected:
            self.assertEqual(actual.size, expected.size)
            self.assertIsNone(ImageChops.difference(actual, expected).getbbox())

    def test_combining_mark_requires_coverage(self):
        fonts = FontSet('e', None, 20)
        fallback = object()
        key = next(iter(fonts._loaded))
        fonts._loaded[key] = fonts.primary, {ord('e')}
        with patch.object(fonts, '_find', return_value=fallback) as find:
            self.assertIs(fonts.for_cluster('e\u0301'), fallback)
            self.assertEqual(find.call_args.args[1], [ord('e'), 0x301])

    def test_color_emoji_nonempty_and_fitted(self):
        fonts = FontSet('A', None, 40)
        glyph = '👩🏽‍💻'
        if not fonts.is_color(fonts.for_cluster(glyph)):
            self.skipTest('No usable color emoji font')
        canvas = self.browser.block_image(text_block([[Span(glyph, self.fg)]], fonts, self.theme))
        ink = crop_to_content(canvas, self.theme.background)
        self.assertLessEqual(ink.width, round(fonts.primary.getlength('0') * 2))
        self.assertGreater(ink.height, 1)
        self.assertTrue(any(r != g or g != b for _, (r, g, b) in ink.getcolors(65536)))

    def test_styles_and_tab_decorations(self):
        def render(text, **style):
            return crop_to_content(self.draw([[Span(text, self.fg, **style)]]),
                                   self.theme.background)
        regular = render('Aj')
        self.assertGreater(sum(render('Aj', bold=True).tobytes()), sum(regular.tobytes()))
        self.assertNotEqual(render('Aj', italic=True).tobytes(), regular.tobytes())
        both = render('\t', underline=True, strike=True)
        self.assertEqual(both.width, round(self.fonts.primary.getlength('0') * 4))
        self.assertEqual(both.getpixel((0, 0)), self.fg)
        self.assertEqual(both.getpixel((both.width - 1, both.height - 1)), self.fg)
        self.assertEqual(both.getpixel((0, both.height // 2)), self.theme.background)

    def test_italic_overhang_survives_adjacent_background(self):
        fonts = FontSet('jf', None, 36)
        ink = Span('jf', self.fg, bold=True, italic=True)
        next_cell = Span(' ', self.fg, bg=self.theme.background)
        standalone = text_block([[ink]], fonts, self.theme)
        adjacent = text_block([[ink, next_cell]], fonts, self.theme)
        with self.browser.block_image(standalone) as a, self.browser.block_image(adjacent) as b:
            left, top, right, bottom = a.getbbox()
            self.assertGreater(min(left, top, a.width - right, a.height - bottom), 0)
            self.assertEqual(a.tobytes(), b.crop((0, 0, *a.size)).tobytes())

    def test_page_numbers_and_scaled_gap(self):
        lines = [[Span('x', self.fg)]] * 2
        options = dict(line_numbers=True, number_digits=3, scale=2)
        page = self.draw(lines, start_line=99, line_gap=0, **options)
        next_page = self.draw(lines[1:], start_line=100, line_gap=0, **options)
        self.assertEqual(page.width, next_page.width)
        self.assertEqual(self.draw(lines, line_gap=3, **options).height - page.height, 12)
        pad = self.fonts.primary.size
        height = next_page.height - 2 * pad
        last = page.crop((0, pad + height, page.width, pad + height * 2))
        first = next_page.crop((0, pad, page.width, pad + height))
        self.assertIsNone(ImageChops.difference(last, first).getbbox())
        self.assertIsNotNone(ImageChops.difference(page.crop((0, pad, page.width, pad + height)),
                                                  first).getbbox())

    def test_long_log_shares_styles_without_pillow_text(self):
        lines = [[Span('OK' * 30, (i % 3 * 100, 100, 100))] for i in range(240)]
        with patch('PIL.ImageDraw.ImageDraw.text', side_effect=AssertionError('Pillow drew text')), \
                patch('PIL.ImageFont.truetype', side_effect=AssertionError('Pillow loaded a font')):
            block = text_block(lines, FontSet('log', None, 20), self.theme)
            self.assertEqual(len(block['styles']), 3)
            self.assertTrue(all(len(row['runs']) == 1 for row in block['rows']))
            with self.browser.block_image(json.loads(json.dumps(block))) as canvas:
                self.assertIsNotNone(canvas.getbbox())
                for i in (0, 1, 2, len(lines) - 1):
                    top = block['padding'] + i * block['lineHeight']
                    row = canvas.crop((0, top, canvas.width, top + block['lineHeight']))
                    self.assertIn(lines[i][0].fg, {rgb for _, rgb in row.getcolors(65536)})

    def test_tall_log_slices_keep_page_coordinates(self):
        rows = [[Span('j\t中|', self.fg, italic=True)]] * 700
        block = text_block(rows, self.fonts, self.theme, line_numbers=True, start_line=99)
        pad, step = block['padding'], block['lineHeight']
        self.assertEqual(block['height'], len(rows) * step + 2 * pad)
        self.assertGreater(block['height'], limits.MAX_GUI_SIDE)
        index = (limits.MAX_GUI_SIDE - 2 * pad) // step - 1
        part = dict(block, rows=block['rows'][index:index + 3], height=3 * step + 2 * pad)
        with self.browser.block_image(block) as full, self.browser.block_image(part) as piece:
            self.assertEqual(full.size, (block['width'], block['height']))
            top = index * step + pad
            self.assertEqual(full.crop((0, top, full.width, top + 3 * step)).tobytes(),
                             piece.crop((0, pad, piece.width, pad + 3 * step)).tobytes())

    def test_canvas_budget_before_render(self):
        with patch.object(limits, 'MAX_PIXELS', 25000), self.assertRaisesRegex(ValueError, 'image too large'):
            text_block([[Span('\t', self.fg, bg=self.fg)]], self.fonts, self.theme, tab_size=100)
        with self.assertRaisesRegex(ValueError, '--max-columns'):
            text_block([[Span('X' * 40000, self.fg)]], self.fonts, self.theme)

    def test_crop_across_bands(self):
        canvas = Image.new('RGB', (1000, 1200), self.theme.background)
        canvas.putpixel((800, 10), self.fg)
        canvas.putpixel((10, 1100), self.fg)
        self.assertEqual(crop_to_content(canvas, self.theme.background).size, (791, 1091))
