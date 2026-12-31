import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import ImageChops

from scripts.core.plan import make_plans
from scripts.core.presentation import Annotation
from scripts.core.request import Request
from scripts.engines.browser import Browser, RenderPage
from scripts.engines.document import layout_pages
from scripts.fonts import application_font


EXAMPLES = Path(__file__).resolve().parents[1] / 'examples'


class DocumentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.browser = Browser()
        cls.addClassCleanup(cls.browser.close)

    def pages(self, **options):
        req = Request(output=Path('unused.png'), **options)
        plan = next(make_plans(req))
        return [RenderPage(n, None, block, req) for n, block in layout_pages(plan, self.browser.measure_grid)]

    def capture(self, page, region=None, marks=()):
        req = replace(page.request, region=region, annotations=marks)
        return self.browser.render(replace(page, request=req))

    def same(self, first, second):
        self.assertEqual(first.size, second.size)
        self.assertIsNone(ImageChops.difference(first, second).getbbox())

    def test_line_region_and_annotations_are_local_to_one_capture(self):
        page, = self.pages(text='one\ntwo lines of text\nthree', scale=2)
        full = self.capture(page)
        line = self.capture(page, 'line-2')
        self.assertEqual(line.size, (full.width, page.config['lineHeight']))
        marked = self.capture(page, 'line-2', (Annotation('line-2'),))
        self.assertIn((230, 0, 18), {rgb for _, rgb in marked.getcolors(100000)})
        with self.assertRaisesRegex(ValueError, 'not visible'):
            self.capture(page, 'line-4')
        with self.assertRaisesRegex(ValueError, 'not visible'):
            self.capture(page, 'line-1', (Annotation('line-3'),))
        self.same(full, self.capture(page, 'text'))
        self.same(full, self.capture(page))

    def test_split_canvas_and_cdp_tile_seams(self):
        text = '\n'.join(f'\x1b[44mrow {i:02d} 中文\x1b[0m' for i in range(12))
        page, = self.pages(text=text, ansi=True, line_numbers=True)
        normal = self.capture(page)
        with patch('scripts.engines.browser.MAX_GUI_SIDE', 128):
            tiled = self.capture(page)
            self.assertGreater(self.browser._document.locator('canvas').count(), 1)
        self.same(tiled, normal)

    def test_private_ide_font_is_loaded_once_when_available(self):
        if not application_font('JetBrains Mono'):
            return
        page, = self.pages(text='public static void main', preset='idea')
        self.capture(page)
        self.capture(page)
        self.assertEqual(self.browser._document.evaluate('''() => [...document.fonts].filter(
            f => f.family.replaceAll('"', '') === 'JetBrains Mono' && f.status === 'loaded').length'''), 1)

    def test_grid_measured_once_and_query_region_reused(self):
        with patch.object(self.browser, 'measure_grid', wraps=self.browser.measure_grid) as measure:
            pages = self.pages(text='SELECT id FROM scores;', result=(EXAMPLES / 'result.csv',),
                               layout='query-result', split_lines=1, preset='navicat')
            measure.assert_called_once()
        self.assertGreater(len(pages), 1)
        query = self.capture(pages[0], 'query')
        grid = self.capture(pages[0], 'grid')
        pair = self.capture(pages[0])
        self.same(grid, pair.crop((0, pair.height - grid.height, pair.width, pair.height)))
        for page in pages[1:]:
            self.assertIs(page.config['query'], pages[0].config['query'])
            self.same(query, self.capture(page, 'query'))
            self.assertEqual(self.capture(page, 'grid').width, grid.width)

    def test_paginated_grid_export_matches_full_browser_capture(self):
        pages = self.pages(text='id,title\n1,"中文 & <tag>"\n2,"a\nb"\n3,42', grid=True,
                           split_lines=2, select_cell='2,2', scale=1.5, preset='navicat-dark')
        for page in pages:
            with patch.object(self.browser, '_tiles', side_effect=AssertionError('unexpected screenshot')):
                image = self.capture(page)
            self.same(image, self.capture(page, 'grid'))

    def test_document_is_offline_and_replaces_previous_content(self):
        grid, = self.pages(text='id,label\n1,<img src=example.png>', grid=True)
        self.capture(grid)
        doc = self.browser._document
        self.assertFalse(doc.evaluate('navigator.onLine'))
        self.assertEqual(doc.locator('img').count(), 0)
        self.assertIn('<img src=example.png>', doc.locator('#grid').inner_text())
        page, = self.pages(text='fresh')
        self.capture(page)
        self.assertIs(self.browser._document, doc)
        self.assertEqual(doc.locator('#grid, #snippet-capture').count(), 0)
        self.assertEqual(len(self.browser.browser.contexts), 1)

    def test_combined_document_cannot_exceed_budget(self):
        page, = self.pages(text='SELECT 1;', result=(EXAMPLES / 'result.csv',), layout='query-result')
        query = page.config['query']
        grid = self.capture(page, 'grid')
        budget = max(query['width'] * query['height'], grid.width * grid.height)
        with patch('scripts.engines.browser.MAX_PIXELS', budget), self.assertRaisesRegex(ValueError, 'too large'):
            self.capture(page)
