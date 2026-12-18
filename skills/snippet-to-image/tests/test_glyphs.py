import unittest
from unittest.mock import patch

from PIL import Image, ImageChops, ImageDraw

from scripts.fonts import FontSet
from scripts.parsers import Span, THEMES
from scripts.renderer import cells, crop_to_content, draw_canvas


class GlyphTests(unittest.TestCase):
    theme = THEMES['bw']
    fg = theme.foreground

    @classmethod
    def setUpClass(cls):
        cls.fonts = FontSet('log', None, 20)

    def draw(self, lines, **options):
        return draw_canvas(lines, self.fonts, self.theme, **options)

    def test_graphemes_cross_span_boundaries(self):
        parts = ['e', '\u0301', '👩', '🏽\u200d', '💻', '\t|']
        spans = [Span(part, (i, i, i)) for i, part in enumerate(parts)]
        result = list(cells(spans, 4))
        self.assertEqual([cell[:3] for cell in result], [
            (0, 1, 'e\u0301'), (1, 2, '👩🏽‍💻'), (3, 1, ' '), (4, 1, '|')])
        self.assertEqual(result[1][3], spans[2].fg)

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
        canvas = draw_canvas([[Span(glyph, self.fg)]], fonts, self.theme)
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

    def test_log_reuses_raster_across_colors(self):
        lines = [[Span('OK' * 30, (i, 100, 100))] for i in range(100)]
        with patch.object(ImageDraw.ImageDraw, 'text', autospec=True,
                          side_effect=ImageDraw.ImageDraw.text) as draw:
            canvas = self.draw(lines)
        self.assertIsNotNone(canvas.getbbox())
        self.assertEqual(draw.call_count, 2)

    def test_crop_across_bands(self):
        canvas = Image.new('RGB', (1000, 1200), self.theme.background)
        canvas.putpixel((800, 10), self.fg)
        canvas.putpixel((10, 1100), self.fg)
        self.assertEqual(crop_to_content(canvas, self.theme.background).size, (791, 1091))
