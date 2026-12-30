import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from scripts.content.notebook_rich import image_output
from scripts.content.scene import local_image
from scripts.content.source import read_source_text
from scripts.core import limits
from scripts.core.plan import make_plans
from scripts.core.request import Request
from scripts.engines.pillow import layout_pages
from scripts.grid import GRIDS, Grid
from scripts.parsers import Span, THEMES
from scripts.renderer import draw_canvas, raster_glyph
from scripts.sql_output import compose


class ResourceLimits(unittest.TestCase):
    def test_physical_pixels_and_gui_edges(self):
        limits.check_canvas(8000, 8000, gui=True)
        limits.check_canvas(16_384, 1, gui=True)
        limits.check_canvas(100, 640_000)
        for width, height, gui in [(8000.1, 7999.5, True), (1, 16_384.01, True), (100, 640_001, False),
                                   (float('inf'), 1, False), (1, float('nan'), True), (0, 1, False)]:
            with self.subTest(width=width, height=height), self.assertRaisesRegex(ValueError, 'image too large'):
                limits.check_canvas(width, height, gui=gui)

    def test_request_numbers(self):
        limits.validate_numbers(Request(dpi=109_092_169, line_gap=0, font_size=500, scale=4, tab_size=1024))
        for args, flag in [({'dpi': 109_092_170}, 'dpi'), ({'tab_size': 10**12}, 'tab-size'),
                           ({'font_size': 10**400}, 'font-size'), ({'font_size': 30, 'scale': 100}, 'font-size'),
                           ({'scale': float('nan')}, 'scale'), ({'scale': 1e308}, 'scale'),
                           ({'line_gap': -1}, 'line-gap'), ({'line_gap': 10**400}, 'line-gap'),
                           ({'max_columns': 1}, 'max-columns'), ({'split_lines': 0}, 'split-lines')]:
            with self.subTest(flag=flag), self.assertRaisesRegex(ValueError, '--' + flag):
                limits.validate_numbers(Request(**args))

    def test_scaled_default_rejected_before_font_loading(self):
        req = Request(text='x', scale=1000, output=Path('unused.png'))
        with patch('scripts.engines.pillow.FontSet', side_effect=AssertionError), \
                self.assertRaisesRegex(ValueError, '--scale'):
            next(layout_pages(next(make_plans(req))))

    @patch('PIL.Image.new', side_effect=AssertionError('unexpected allocation'))
    def test_oversize_canvases_never_allocate(self, allocate):
        fonts = Mock()
        fonts.primary.size = 18
        fonts.primary.getmetrics.return_value = (17, 7)
        fonts.primary.getlength.return_value = 10
        fonts.for_cluster.return_value = fonts.primary
        fonts.primary.getbbox.return_value = (0, 0, 8000, 8001)
        fonts.is_color.return_value = False
        theme = THEMES['light']
        # One styled tab measures 100 columns without allocating glyphs for the 3000 lines.
        lines = [[Span('\t', theme.foreground, theme.foreground)]] * 3000
        with self.assertRaisesRegex(ValueError, 'image too large'):
            draw_canvas(lines, fonts, theme, tab_size=100)
        with self.assertRaisesRegex(ValueError, 'image too large'):
            draw_canvas([[Span('x', theme.foreground)]], fonts, theme, line_gap=2_000_000)
        fonts.for_cluster.assert_not_called()
        with self.assertRaisesRegex(ValueError, 'image too large'):
            raster_glyph(fonts, 'x', 10)
        with patch('scripts.grid.raster_glyph', return_value=None):
            grid = Grid(['x'], [['1']], [True], fonts, GRIDS['navicat'], scale=1,
                        line_gap=1_000_000, tab_size=4, max_columns=None, selected=None)
        with self.assertRaisesRegex(ValueError, 'image too large'):
            grid.image(grid.rows, 1)
        panel = SimpleNamespace(width=8000, height=4000)
        with self.assertRaisesRegex(ValueError, 'image too large'):
            compose(panel, panel, theme, scale=1, grid=True, rule='black')
        allocate.assert_not_called()

    def test_text_budget_applies_to_each_page(self):
        req = Request(text='OK\n' * 100, split_lines=2, output=Path('unused.png'))
        with patch.object(limits, 'MAX_PIXELS', 20_000):
            pages = layout_pages(next(make_plans(req)))
            for n in (1, 2):
                page = next(pages)
                self.assertEqual(page.number, n)
                with page.draw() as image:
                    self.assertGreater(image.height, 1)
            pages.close()

    def test_first_log_page_does_not_decode_the_next_page(self):
        from scripts.parsers import iter_lines

        for ansi in (False, True):
            consumed = []

            def tracked(*args, **kwargs):
                for row in iter_lines(*args, **kwargs):
                    consumed.append(row)
                    yield row

            text = ('\x1b[31m' if ansi else '') + 'log\n' * 1000
            req = Request(text=text, ansi=ansi, split_lines=3, output=Path('unused.png'))
            with self.subTest(ansi=ansi), patch('scripts.engines.pillow.iter_lines', tracked):
                pages = layout_pages(next(make_plans(req)))
                self.assertEqual(next(pages).number, 1)
                self.assertEqual(len(consumed), 3)
                self.assertEqual(next(pages).number, 2)
                self.assertEqual(len(consumed), 6)
                self.assertEqual(consumed[0], consumed[-1])
                pages.close()

    def test_paginated_logs_match_whole_document_layout(self):
        from scripts.engines.pillow import _layout, _text_rows
        from scripts.renderer import text_image

        for flags, text in [({'ansi': True}, '中文\r\x1b[2K\x1b[32mok\n' + 'batch\t9\n' * 6),
                            ({'plain_text': True}, 'short\n' * 9 + '中文\r\n\n'),
                            ({'preset': 'keil'}, 'Build target 1\nmain.c: warning C1\n' * 3)]:
            req = Request(text=text, split_lines=3, line_numbers=True, max_columns=5,
                          output=Path('unused.png'), **flags)
            plan = next(make_plans(req))
            rows, fonts = _layout(list(_text_rows(plan)), plan)
            rendered = list(layout_pages(plan))
            self.assertEqual(len(rendered), (len(rows) + 2) // 3)
            for index, page in enumerate(rendered):
                start = index * 3
                with self.subTest(flags=flags, page=index + 1), page.draw() as image, \
                        text_image(rows[start:start + 3], fonts, plan.theme, start_line=start + 1,
                                   line_numbers=True, number_digits=len(str(len(rows))),
                                   line_gap=plan.line_gap) as expected:
                    self.assertEqual(image.size, expected.size)
                    self.assertEqual(image.tobytes(), expected.tobytes())

    def test_bounded_read_before_loading_or_decoding(self):
        with tempfile.TemporaryDirectory() as root, patch.object(limits, 'MAX_INPUT_BYTES', 4):
            path = Path(root, 'input.png')
            path.write_bytes(b'text')
            self.assertEqual(read_source_text(path), 'text')
            path.write_bytes(b'longer')
            with patch.object(Path, 'open', side_effect=AssertionError):
                with self.assertRaisesRegex(ValueError, 'input too large'):
                    read_source_text(path)
                with self.assertRaisesRegex(ValueError, 'screen: .*input too large'):
                    local_image(path.name, path.parent, 'screen')
            with patch.object(Path, 'stat', return_value=SimpleNamespace(st_size=1)), \
                    self.assertRaisesRegex(ValueError, 'input too large'):
                limits.read_bytes(path)
            with patch('base64.b64decode', side_effect=AssertionError), self.assertRaisesRegex(ValueError, 'too large'):
                image_output('image/png', 'AAAAAAAA', {})

    def test_notebook_defers_images_and_preserves_cell_errors(self):
        output = dict(output_type='display_data', data={'image/png': 'bad'})
        cells = [dict(cell_type='raw', source='first'), dict(cell_type='code', source='x', outputs=[output])]
        with tempfile.TemporaryDirectory() as root:
            path = Path(root, 'book.ipynb')
            path.write_text(json.dumps(dict(nbformat=4, cells=cells)), encoding='utf-8')
            req = Request(input=path, output=Path('unused.png'), split_cells=1)
            plan = next(make_plans(req))
        template = plan.spec.template
        with patch('scripts.content.notebook_rich.image_output', side_effect=ValueError('bad image')) as decode:
            pages = template.paginate(plan, template.configure(plan))
            number, page = next(pages)
            self.assertEqual((number, page['cells'][0]['index']), (1, 1))
            json.dumps(page)
            decode.assert_not_called()
            with self.assertRaisesRegex(ValueError, 'notebook cell 2: bad image'):
                next(pages)
            decode.assert_called_once()
