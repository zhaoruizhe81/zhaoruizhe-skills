import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from scripts.core import limits
from scripts.engines.browser import Browser
from scripts.grid import GRIDS, Grid


def grid(rows, *, selected=None, scale=1):
    primary = SimpleNamespace(size=14 * scale, getname=lambda: ('Arial', 'Regular'),
                              getmetrics=lambda: (13 * scale, 3 * scale))
    return Grid(['id', 'text'], rows, [True, False], SimpleNamespace(primary=primary),
                GRIDS['navicat'], scale=scale, line_gap=2, tab_size=4, max_columns=None,
                selected=selected)


class DocumentGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = Browser()
        cls.addClassCleanup(cls.browser.close)

    def test_measure_once_and_send_only_current_rows(self):
        table = grid([['1', 'a\na'], ['2', 'a'], ['3', 'WWWWWWWW'], ['4', 'iiiiiiiiiii']])
        sample = table.measure_block()
        self.assertEqual(sample['samples'][1], ['text', 'a', 'WWWWWWWW', 'iiiiiiiiiii'])
        self.assertNotIn('rows', sample)
        widths = self.browser.measure_grid(sample)
        whole = table.block(table.rows, 1)
        self.assertNotIn('samples', whole)
        self.assertEqual(widths, self.browser.measure_grid(whole))
        page = table.block(table.rows[:2], 1, widths=widths)
        self.assertEqual(page['kind'], 'grid')
        self.assertNotIn('samples', page)
        self.assertNotIn('WWWWWWWW', json.dumps(page))
        standalone = table.block(table.rows[:2], 1)
        with self.browser.block_image(page) as measured, self.browser.block_image(standalone) as direct:
            self.assertEqual(measured.size, direct.size)
            self.assertEqual(measured.tobytes(), direct.tobytes())

    def test_multiline_null_selection_and_literal_markup(self):
        markup = '<img src="missing.png">'
        table = grid([['1', 'x'], ['2', None], ['3', '(NULL)'], ['4', '\n' + markup + '\n']],
                     selected=(2, 2), scale=2)
        page = table.block(table.rows[1:], 2)
        with self.browser.block_image(page) as result:
            self.assertEqual(result.height, page['height'])
        root = self.browser._document_page().locator('.datagrid')
        self.assertEqual(root.locator('.gutter').all_text_contents(), ['2', '3', '4'])
        self.assertEqual(root.locator('.null').count(), 1)
        self.assertEqual(root.locator('.selected.null').text_content(), '(NULL)')
        self.assertEqual(root.locator('img').count(), 0)
        self.assertEqual(root.locator('span').all_text_contents(), ['', markup, ''])
        self.assertEqual(root.locator('span').first.bounding_box()['height'], page['lineHeight'])

    def test_fit_extends_only_last_column(self):
        table = grid([['1', 'short']])
        widths = self.browser.measure_grid(table.measure_block())
        target = sum(widths) + 401
        table.fit_width(target - .25)
        table.fit_width(10)
        with self.browser.block_image(table.block(table.rows, 1, widths=widths)) as result:
            self.assertEqual(result.width, target)
            rule = bytes.fromhex(table.colors.rule[1:])
            self.assertEqual(result.crop((0, result.height - 1, target, result.height)).tobytes(), rule * target)
        cells = self.browser._document_page().locator('.datagrid > .header')
        actual = cells.evaluate_all('nodes => nodes.map(n => n.offsetWidth)')
        self.assertEqual(actual[:-1], widths[:-1])
        self.assertGreater(actual[-1], widths[-1])

    def test_page_budget_before_and_after_browser_measurement(self):
        table = grid([['1', 'W' * 200], ['2', 'ok']])
        widths = self.browser.measure_grid(table.measure_block())
        with patch.object(limits, 'MAX_PIXELS', 20_000):
            with self.assertRaisesRegex(ValueError, 'image too large'):
                table.block(table.rows[:1], 1, widths=widths)
            with self.assertRaisesRegex(ValueError, 'image too large'):
                self.browser.block_image(table.block(table.rows, 1))
            table.fit_width(50_000)
            with self.assertRaisesRegex(ValueError, 'image too large'):
                table.block(table.rows, 1)

    def test_tall_grid_survives_screenshot_tiling(self):
        table = grid([['1', 'x']] * 700)
        with self.browser.block_image(table.block(table.rows, 1)) as image:
            self.assertGreater(image.height, limits.MAX_GUI_SIDE)
            rule = bytes.fromhex(table.colors.rule[1:])
            self.assertEqual(image.crop((0, 0, 1, image.height)).tobytes(), rule * image.height)
            self.assertEqual(image.crop((0, image.height - 1, image.width, image.height)).tobytes(),
                             rule * image.width)
