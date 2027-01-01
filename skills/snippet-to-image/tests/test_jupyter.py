import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.cli import make_parser
from scripts.commands.render import manifest_requests, read_requests
from scripts.core.plan import make_plans


def text(lines):
    return '\n'.join(''.join(span['text'] for span in line) for line in lines)


class Notebook(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.path = self.folder / '中文.IPYNB'
        self.parser = make_parser()

    def notebook(self, *cells, **metadata):
        self.path.write_text(json.dumps(dict(nbformat=4, metadata=metadata, cells=cells)), encoding='utf-8')
        return ('--input', str(self.path))

    def plan(self, *args):
        req = next(read_requests([*args, '--output', str(self.folder / 'img.png')], self.parser))
        return next(make_plans(req))

    def config(self, *args):
        plan = self.plan(*args)
        return plan.spec.template.configure(plan)

    def batch(self, defaults, *items):
        file = self.folder / 'data.json'
        file.write_text(json.dumps(dict(version=2, defaults=defaults, items=items)), encoding='utf-8')
        return list(manifest_requests(file, self.parser))

    def test_file_dispatch_and_literal_override(self):
        args = self.notebook(dict(cell_type='code', source=['x = ', '1\n', 'x'], execution_count=18),
                             kernelspec={'display_name': '数据分析', 'language': 'python'})
        plan = self.plan(*args)
        self.assertEqual((plan.preset, plan.frame, plan.width), ('jupyter', 'workspace', 1120))
        config = self.config(*args)
        self.assertEqual((config['kernel'], config['title']), ('数据分析', '中文'))
        self.assertEqual(text(config['cells'][0]['lines']), 'x = 1\nx')
        self.assertEqual(config['cells'][0]['count'], 18)
        self.assertIsNone(self.plan(*args, '--plain-text').spec.template)
        self.assertIsNone(self.plan(*args, '--theme', 'dark').spec.template)
        self.assertEqual(self.plan(*args, '--view', 'notebook').spec.app, 'jupyter')

    def test_saved_results_and_streams(self):
        args = self.notebook(dict(cell_type='code', source='x', execution_count=0, outputs=[
            dict(output_type='stream', name='stdout', text=['\u001b[3', '2m你']),
            dict(output_type='stream', name='stdout', text='好\u001b[0m\n'),
            dict(output_type='stream', name='stderr', text='warning'),
            dict(output_type='execute_result', execution_count=7,
                 data={'text/html': '<script>bad()</script>', 'text/plain': ['a', 'b']}),
            dict(output_type='error', traceback=['line 1', 'ValueError: 错误'])]))
        cell = self.config(*args)['cells'][0]
        self.assertEqual(cell['count'], 0)
        out = cell['outputs']
        self.assertEqual([v['kind'] for v in out], ['text', 'stderr', 'text', 'error'])
        self.assertEqual([text(v['lines']) for v in out], ['你好', 'warning', 'ab', 'line 1\nValueError: 错误'])
        self.assertNotEqual(out[0]['lines'][0][0]['fg'], out[1]['lines'][0][0]['fg'])
        self.assertEqual([v['count'] for v in out], [None, None, 7, None])

    def test_selection_paging_and_unknown_kernel(self):
        args = self.notebook(dict(cell_type='raw', source='a'), dict(cell_type='broken'),
                             dict(cell_type='code', source='λ', execution_count=9),
                             dict(cell_type='markdown', source=['# 标题']),
                             language_info={'name': 'custom-kernel-without-lexer'})
        plan = self.plan(*args, '--cells', '4,1,3-4', '--active-cell', '4', '--split-cells', '2')
        template = plan.spec.template
        pages = list(template.paginate(plan, template.configure(plan)))
        self.assertEqual([(n, [c['index'] for c in p['cells']]) for n, p in pages], [(1, [1, 3]), (2, [4])])
        self.assertEqual(pages[0][1]['cells'][1]['count'], 9)
        self.assertFalse(any(c['active'] for c in pages[0][1]['cells']))
        self.assertTrue(pages[1][1]['cells'][0]['active'])
        self.assertEqual(pages[1][1]['cells'][0]['nodes'][0]['tag'], 'h1')

    def test_snippet_output_and_escape_boundaries(self):
        args = ('--app', 'jupyter', '--text', r'print("C:\new\test")')
        cell = self.config(*args)['cells'][0]
        self.assertEqual((cell['count'], cell['outputs'], text(cell['lines'])), (None, [], args[-1]))
        cfg = self.config('--view', 'notebook', '--text', r'x=3\nprint(x)', '--decode-escapes',
                          '--cell-output', r'3\n完成', '--notebook-name', '代码', '--execution-count', '1')
        cell = cfg['cells'][0]
        self.assertEqual((cfg['title'], cell['count'], text(cell['lines'])), ('代码', 1, 'x=3\nprint(x)'))
        self.assertEqual(text(cell['outputs'][0]['lines']), '3\n完成')

    def test_invalid_arguments_and_corrupt_cells(self):
        args = self.notebook(dict(cell_type='code', source='a', execution_count=True))
        for opts, msg in [(('--cells', '1-0'), 'cells'), (('--cells', '2-999999999'), 'cells'),
                          (('--active-cell', '2'), 'active-cell'), (('--split-cells', '0'), 'split-cells'),
                          (('--cell-output', 'a'), 'snippet'), (('--decode-escapes',), 'snippet'),
                          (('--app', 'jupyter', '--ansi'), 'Jupyter'), ((), 'cell 1: execution_count')]:
            with self.subTest(opts=opts), self.assertRaisesRegex(ValueError, msg):
                self.config(*args, *opts)
        args = self.notebook(dict(cell_type='code', source='', outputs=[
            dict(output_type='display_data', data={'application/javascript': 'alert()'})]))
        with self.assertRaisesRegex(ValueError, 'cell 1: no supported static output'):
            self.config(*args)
        self.path.write_text('{broken', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'invalid .ipynb JSON'):
            self.config(*args)
        with self.assertRaisesRegex(ValueError, 'no cells'):
            self.config(*self.notebook())

    def test_missing_optional_markdown_dependency(self):
        args = self.notebook(dict(cell_type='markdown', source='**标题**'))
        with patch.dict('sys.modules', {'markdown_it': None}), self.assertRaisesRegex(ValueError, r'requirements\.txt'):
            self.config(*args)

    def test_batch_routing_and_replaced_input(self):
        self.notebook(dict(cell_type='code', source='a'), dict(cell_type='code', source='b'))
        req, = self.batch({}, dict(input=self.path.name, cells=[2], output='auto.png'))
        self.assertEqual(next(make_plans(req)).preset, 'jupyter')
        self.assertEqual(req.cells, '2')
        changed, switched = self.batch(dict(preset='jupyter', cells='1', text='old', active_cell=1, decode_escapes=True,
                                            execution_count=9, cell_output='old', output='a.png'),
                                       dict(input=self.path.name, cells='2'), dict(preset='cmd', text='new'))
        self.assertEqual((changed.cell_output, changed.execution_count, changed.active_cell), (None, None, None))
        self.assertFalse(changed.decode_escapes)
        self.assertIsNone(switched.cells)
        with self.assertRaisesRegex(ValueError, 'cells'):
            self.batch({}, dict(preset='jupyter', cells=[True], text='x'))
