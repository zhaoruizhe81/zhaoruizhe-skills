import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageColor

from scripts.grid import GRIDS, cell_lines
from scripts.render_snippet import main


class GridTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def invoke(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main(list(args))

    def image(self, name='grid.png'):
        with Image.open(self.root / name) as image:
            return image.copy()

    def render(self, *args):
        self.invoke('--grid', *args, '--output', str(self.root / 'grid.png'))
        return self.image()

    def test_borders_selection_and_alignment(self):
        for preset, colors in GRIDS.items():
            with self.subTest(preset=preset):
                image = self.render('--text', 'value,description\n1,A\n1000,ABCD\n2,NULL',
                                    '--preset', preset, '--select-cell', '3,1')
                rule = ImageColor.getrgb(colors.rule)
                xs = [x for x in range(image.width) if image.getpixel((x, 1)) == rule]
                ys = [y for y in range(image.height) if image.getpixel((1, y)) == rule]
                self.assertEqual((len(xs), len(ys)), (4, 5))
                self.assertEqual((xs[0], ys[0], xs[-1], ys[-1]), (0, 0, image.width - 1, image.height - 1))
                for r, c, color in [(0, 1, colors.header), (1, 0, colors.gutter),
                                    (2, 1, colors.body), (3, 1, colors.selection)]:
                    self.assertEqual(image.getpixel((xs[c]+1, ys[r]+1)), ImageColor.getrgb(color))

                def ink(r, c):
                    cell = image.crop((xs[c]+1, ys[r]+1, xs[c+1], ys[r+1]))
                    return ImageChops.difference(cell, Image.new('RGB', cell.size, colors.body)).getbbox()

                self.assertLessEqual(abs(ink(1, 1)[2] - ink(2, 1)[2]), 3)
                self.assertEqual(ink(1, 2)[0], ink(2, 2)[0])
                self.assertIsNotNone(ink(3, 2))

    def test_formats_and_empty_result(self):
        csv = self.render('--text', 'id,备注\n001,中文\n002,NULL')
        for name, content in [('x.tsv', 'id\t备注\n001\t中文\n002\t\\N'),
                              ('x.json', '[{"id":"001","备注":"中文"},{"id":"002","备注":null}]')]:
            path = self.root / name
            path.write_text(content, encoding='utf-8')
            image = self.render('--input', str(path), '--preset', 'navicat')
            self.assertEqual((image.size, image.tobytes()), (csv.size, csv.tobytes()))
        self.invoke('--grid', '--text', 'id,备注', '--split-lines', '2', '--output', str(self.root / 'empty.png'))
        self.assertLess(self.image('empty-001.png').height, csv.height)

    def test_batch_pages_and_selection(self):
        manifest = self.root / 'jobs.json'
        manifest.write_text(json.dumps({'defaults': {'mode': 'grid', 'select_cell': '2,1'}, 'items': [
            {'text': 'msg\nOK\nlongest string', 'split_lines': 1, 'output': 'page.png'},
            {'mode': 'plain', 'text': 'ok', 'output': 'text.png'}]}))
        self.invoke('--batch', str(manifest))
        first, last = self.image('page-001.png'), self.image('page-002.png')
        self.assertEqual(first.size, last.size)
        self.assertEqual(first.crop((0, 0, first.width, first.height//2)).tobytes(),
                         last.crop((0, 0, last.width, last.height//2)).tobytes())
        selected = ImageColor.getrgb(GRIDS['navicat'].selection)
        self.assertNotIn(selected, {color for _, color in first.getcolors(10000)})
        self.assertIn(selected, {color for _, color in last.getcolors(10000)})
        self.assertTrue((self.root / 'text.png').is_file())

    def test_wrap_and_errors(self):
        self.assertEqual(cell_lines('中a\u0301B\nC', 4, 3), ['中a\u0301', 'B', 'C'])
        self.assertEqual(cell_lines('中\tA', 4, None), ['中  A'])
        for args in [('--select-cell', '0,1'), ('--select-cell', '1,2'), ('--select-cell', 'x'),
                     ('--preset', 'mysql'), ('--decode-escapes',), ('--ansi',)]:
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.render('--text', 'a\nx', *args)
