"""Exercise capability combinations at the public plan and document boundaries."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.core import request
from scripts.core.plan import make_plans
from scripts.engines.document import layout_pages


def plan(**values):
    req = request.Request.from_values(dict(output=Path('unused.png'), **values))
    return next(make_plans(req))


class CapabilityRendering(unittest.TestCase):
    def test_prompt_is_literal_and_ansi_color_continues_across_pages(self):
        log = plan(preset='cmd', os='windows', shell='cmd', cwd=r'C:\new\test', command='dir',
                   text=r'\e[32mA\nB', decode_escapes=True, ansi=True, split_lines=1, line_numbers=True)
        pages = list(layout_pages(log))
        self.assertEqual([n for n, _ in pages], [1, 2, 3])
        rows = [block['rows'][0] for _, block in pages]
        self.assertEqual([r['number'] for r in rows], ['1', '2', '3'])
        self.assertEqual([''.join(run[-1] for run in r['runs']) for r in rows], [r'C:\new\test>dir', 'A', 'B'])
        plain, first, second = (block['styles'][0]['fg'] for _, block in pages)
        self.assertNotEqual(plain, first)
        self.assertEqual(first, second)

    def test_message_pages_number_standalone_lines_and_repeat_the_paired_query(self):
        text = 'one\ntwo\nthree'
        options = dict(messages=True, split_lines=2, line_numbers=True)
        standalone = plan(text=text, **options)
        self.assertEqual(standalone.boundary, 'ink')
        pages = list(layout_pages(standalone))
        self.assertEqual([(n, b['role'], [r['number'] for r in b['rows']]) for n, b in pages],
                         [(1, 'messages', ['1', '2']), (2, 'messages', ['3'])])
        with TemporaryDirectory() as tmp:
            result = Path(tmp, 'status.txt')
            result.write_text(text, encoding='utf-8')
            pair = plan(text='SELECT 1', layout='query-result', result=[result], **options)
            self.assertEqual(pair.boundary, 'combined')
            (_, first), (_, second) = layout_pages(pair)
        self.assertIs(first['query'], second['query'])
        self.assertEqual(first['query']['rows'][0]['number'], '1')
        for page in (first, second):
            self.assertEqual(page['result']['role'], 'messages')
            self.assertTrue(all(not r['number'] for r in page['result']['rows']))

    def test_binary_input_is_deferred_to_the_selected_view(self):
        with TemporaryDirectory() as tmp:
            image = Path(tmp, 'frame.PNG')
            still = plan(preset='jy', input=image)
            self.assertEqual((still.boundary, still.raw, still.source), ('viewport', '', None))
            self.assertEqual(still.request.input, image)
            with self.assertRaises(FileNotFoundError):
                plan(input=image, plain_text=True)

    def test_conflict_order_is_stable_when_several_rules_apply(self):
        with self.assertRaisesRegex(ValueError, '--mysql-table is unsupported by this GUI'):
            plan(preset='jy', mysql_table=True)
        with self.assertRaisesRegex(ValueError, '--command requires a system terminal'):
            plan(preset='jy', command='dir', select_cell='1,1')
