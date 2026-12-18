import importlib.util
from pathlib import Path
import tempfile
import unittest

from scripts.layout import auto_layout
from scripts.workflow_spec import load_config, normalize


class LayoutTest(unittest.TestCase):
    def test_branches_join_shortcut_and_isolate(self):
        ids = ['out', 'detached', 'a', 'b', 'in']
        edges = [('in', 'out'), ('in', 'b'), ('in', 'a'), ('a', 'out'), ('b', 'out')]
        pos = auto_layout(ids, edges)
        self.assertEqual(pos, auto_layout(iter(ids), reversed(edges + edges)))
        self.assertEqual(set(ids), set(pos))
        self.assertEqual(len(set(pos.values())), len(ids))
        self.assertEqual(pos['a'][0], pos['b'][0])
        for a, b in edges:
            self.assertLess(pos[a][0], pos[b][0])

    def test_bad_graph(self):
        for ids, edges in [(['x', 'x'], []), (['x'], [('z', 'x')]), (['x'], [('x', 'x')]),
                           (['x', 'y'], [('x', 'y'), ('y', 'x')])]:
            with self.subTest(edges=edges), self.assertRaises(ValueError):
                auto_layout(ids, edges)

    def test_independent_learner_stays_next_to_score(self):
        pos = auto_layout(['file', 'select', 'knn', 'score'],
                          [('file', 'select'), ('select', 'score'), ('knn', 'score')])
        self.assertEqual(pos['select'][0], pos['knn'][0])


class SpecTest(unittest.TestCase):
    def setUp(self):
        self.cfg = dict(task='visualization', nodes=[dict(id='in', type='CSVFileImport'),
                                                     dict(id='out', type='DataTable')],
                        links=[['in.data', 'out.data']])

    def test_mixed_positions_do_not_mutate_input(self):
        self.cfg['nodes'][0]['position'] = [350, 100]
        src, dst = normalize(self.cfg)['nodes']
        self.assertEqual(src['position'], (350, 100))
        self.assertNotEqual(src['position'], dst['position'])
        self.assertNotIn('position', self.cfg['nodes'][1])

    def test_invalid_graph_and_fields(self):
        nodes, links = self.cfg['nodes'], self.cfg['links']
        for override in [dict(folds=True), dict(folds=4), dict(task='classification'),
                         dict(task='regression'), dict(layout='manual'), dict(layout='x'),
                         dict(nodes=nodes * 2), dict(links=links * 2), dict(foo=3),
                         dict(links=[['in', 'out.data']]), dict(links=[['missing.data', 'out.data']]),
                         dict(links=links + [['out.selected_data', 'in.data']]),
                         dict(nodes=[nodes[0], nodes[1] | {'position': [float('nan'), 1]}]),
                         dict(nodes=[nodes[0], nodes[1] | {'params': []}])]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                normalize(self.cfg | override)

    @unittest.skipUnless(importlib.util.find_spec('yaml'), '需 PyYAML')
    def test_duplicate_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, content in [('a.json', '{"params":{"k":2,"k":3}}'),
                                  ('b.yaml', 'params: {k: 2, k: 3}')]:
                path = Path(tmp) / name
                path.write_text(content, encoding='utf-8')
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, '重复'):
                    load_config(path)


if __name__ == '__main__':
    unittest.main()
