"""用真实 Orange 组件检查工作流生成与恢复。"""
import ast
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'


@unittest.skipUnless(importlib.util.find_spec('Orange'), 'requires Orange 3.41')
class GeneratorTest(unittest.TestCase):
    def run_script(self, name, *args):
        result = subprocess.run([sys.executable, '-B', SCRIPTS / name, *args], timeout=90,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_yaml_clustering_without_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data.csv').write_text('x,y\n1,\n2,3\n8,9\n9,10\n', encoding='utf-8')
            config = root / 'cluster.yaml'
            config.write_text('''task: clustering
nodes:
  - {id: src, type: CSVFileImport}
  - {id: fill, type: Impute}
  - {id: norm, type: Normalize}
  - {id: project, type: PCA, params: {ncomponents: 2}}
  - {id: km, type: KMeans, title: 分组, position: [1111, 45], params: {k: 2}}
  - {id: table, type: DataTable}
links:
  - [src.data, fill.data]
  - [fill.data, norm.data]
  - [norm.preprocessed_data, project.data]
  - [project.transformed_data, km.data]
  - [km.annotated_data, table.data]
''', encoding='utf-8')
            workflow = root / 'main.ows'
            result = self.run_script('gen_workflow.py', '--config', config, '--out', workflow, '--json')
            self.assertTrue(json.loads(result)['ok'])
            xml = ET.parse(workflow)
            km = xml.find("nodes/node[@title='分组']")
            self.assertEqual(ast.literal_eval(km.get('position')), (1111, 45))
            props = [ast.literal_eval(p.text) for p in xml.findall('node_properties/properties')]
            self.assertEqual(props[4]['k'], 2)
            columns = props[0]['_session_items_v2'][0][1]['columntypes']
            self.assertEqual({c['value'] for c in columns}, {'Numeric'})
            self.run_script('render_workflow.py', '--ows', workflow, '--out', root / 'cluster.png')

    def test_moved_workflow_evaluates_middle_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            stage = root / 'stage'
            stage.mkdir()
            config = root / 'normalized.json'
            config.write_text(json.dumps(dict(target='类别', folds=3, max_depth=2,
                                              n_estimators=7)), encoding='utf-8')
            rows = ''.join(f'{i},{i % 2},{i * i}\n' for i in range(18))
            (stage / 'data.csv').write_text('x,类别,y\n' + rows, encoding='utf-8-sig')
            self.run_script('gen_workflow.py', '--config', config, '--out', stage / 'main.ows')
            moved = stage.rename(root / '移动目录')
            workflow = moved / 'main.ows'
            self.run_script('gate_ows.py', workflow, '--registry', '--target', '类别',
                            '--folds', '3', '--max-depth', '2')
            metrics = root / 'metrics.json'
            self.run_script('render_workflow.py', '--ows', workflow, '--out', root / 'flow.png',
                            '--metrics', metrics, '--expect-target', '类别', '--expect-rows', '18')
            data = json.loads(metrics.read_text(encoding='utf-8'))
            self.assertEqual(set(data['model_scores']), {'Tree', 'Random Forest'})
            self.assertEqual(len(data['classes']), 2)
            self.assertEqual(sum(map(sum, data['confusion_matrix'])), 18)


@unittest.skipUnless(importlib.util.find_spec('Orange'), '需 Orange 3.41')
class SchemeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from scripts import gen_workflow
        cls.gen = gen_workflow

    def setUp(self):
        self.cfg = dict(target='y', nodes=[dict(id='input', type='CSVFileImport'),
                                           dict(id='knn', type='KNN', params={'n_neighbors': 7})],
                        links=[['input.data', 'knn.data']])

    def scheme(self, cfg):
        return self.gen.build_scheme(self.gen.normalize(cfg), ['x', 'y', 'z'])

    def test_regression_numeric_role_and_fold_override(self):
        cfg = dict(task='regression', target='y', folds=10, nodes=[
            dict(id='input', type='CSVFileImport'), dict(id='sel', type='SelectColumns'),
            dict(id='lr', type='LinearRegression', params={'fit_intercept': False}),
            dict(id='ts', type='TestAndScore', params={'folds': 3})],
            links=[['input.data', 'sel.data'], ['sel.data', 'ts.train_data'], ['lr.Learner', 'ts.learner']])
        source, sel, lr, ts = self.scheme(cfg).nodes
        types = source.properties['_session_items_v2'][0][1]['columntypes']
        self.assertEqual(types[1]['value'], 'Numeric')
        roles = sel.properties['context_settings'][0].values['domain_role_hints'][0]
        self.assertEqual([name for (name, _), (role, _) in roles.items() if role == 'class'], ['y'])
        self.assertIs(lr.properties['fit_intercept'], False)
        self.assertEqual(ts.properties['n_folds'], 1)
        self.assertIs(ts.properties['cv_stratified'], False)

    def test_multi_input_and_registry_aliases(self):
        cfg = self.cfg
        cfg['nodes'].extend([dict(id='score', type='TestAndScore'), dict(id='roc', type='ROCAnalysis')])
        cfg['links'].extend([['knn.learner', 'score.learner'],
                             ['score.evaluations_results', 'roc.evaluation_results']])
        for name in ['SVM', 'NaiveBayes', 'LogisticRegression']:
            cfg['nodes'].append(dict(id=name, type=name))
            cfg['links'].append([name + '.learner', 'score.learner'])
        for name in ['BoxPlot', 'ScatterPlot', 'Distributions', 'Rank']:
            cfg['nodes'].append(dict(id=name, type=name))
            cfg['links'].append(['input.data', name + '.data'])
        scheme = self.scheme(cfg)
        self.assertEqual(scheme.nodes[1].properties['n_neighbors'], 7)
        self.assertEqual(len(scheme.input_links(scheme.nodes[2])), 4)
        self.assertTrue(all(node.properties['__version__'] > 0 for node in scheme.nodes))

    def test_invalid_widget_settings_and_registry_channels(self):
        src, sink = self.cfg['nodes']
        for override in [dict(nodes=[src, dict(id='knn', type='MissingWidget')]),
                         dict(nodes=[src, sink | {'params': {'n_neighbors': True}}]),
                         dict(nodes=[src, sink | {'params': {'n_neighbors': 101}}]),
                         dict(nodes=[src, sink | {'params': {'unknown': 1}}]),
                         dict(nodes=[src, sink | {'params': {'__version__': 7}}]),
                         dict(links=[['input.missing', 'knn.data']]),
                         dict(links=[['input.data', 'knn.preprocessor']]),
                         dict(links=[['input.data', 'knn.data'], ['input.Data', 'knn.Data']]),
                         dict(nodes=[src, sink, dict(id='src2', type='CSVFileImport')],
                              links=[['input.data', 'knn.data'], ['src2.data', 'knn.data']])]:
            with self.subTest(override=override), self.assertRaises(ValueError):
                self.scheme(self.cfg | override)

    def test_atomic_publication_preserves_competing_file_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'data.csv').write_text('x,y\n1,A\n', encoding='utf-8')
            out = root / 'main.ows'
            save = self.gen.scheme_to_ows_stream

            def competing_writer(*args, **kwargs):
                out.write_bytes(b'keep')
                save(*args, **kwargs)

            with patch.object(self.gen, 'scheme_to_ows_stream', side_effect=OSError('disk full')):
                with self.assertRaisesRegex(OSError, 'disk full'):
                    self.gen.generate(self.cfg, out)
            self.assertEqual(list(root.iterdir()), [root / 'data.csv'])
            with patch.object(self.gen, 'scheme_to_ows_stream', competing_writer):
                with self.assertRaises(FileExistsError):
                    self.gen.generate(self.cfg, out)
            with self.assertRaises(FileExistsError):
                self.gen.generate(self.cfg, out)
            self.assertEqual(out.read_bytes(), b'keep')
            self.assertEqual(set(root.iterdir()), {root / 'data.csv', out})


if __name__ == '__main__':
    unittest.main()
