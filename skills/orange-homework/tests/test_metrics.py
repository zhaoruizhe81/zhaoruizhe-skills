"""用真实 Orange 表和逐模型预测测试指标，独立于 .ows 生成和 Qt 事件循环。"""
import hashlib
import json
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock

if find_spec('Orange'):
    import numpy as np
    import Orange
    from Orange.data import ContinuousVariable, DiscreteVariable, Domain, Table
    from Orange.evaluation import Results
    from Orange.modelling import TreeLearner
    from scripts.workflow_metrics import OWCSVFileImport, OWTestAndScore, evaluation_metrics


@unittest.skipUnless(find_spec('Orange'), 'requires Orange')
class MetricsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.csv = Path(tmp.name) / 'data.csv'
        self.args = NS(ows=self.csv.with_suffix('.ows'), expect_target='y', expect_rows=4,
                       expect_model=None, expect_csv=None)
        self.widget = Mock(spec=OWTestAndScore, learners={}, cv_stratified=True)
        self.widget.KFold = self.widget.resampling = OWTestAndScore.KFold
        self.node = NS(widget=self.widget, links=[])
        self.model = NS(nodes=[self.node], widget_for_node=lambda n: n.widget,
                        find_links=lambda sink_node: sink_node.links)
        self.manager = NS(link_contents=lambda link: {None: link.value})
        self.x = ContinuousVariable('x')
        self.y = DiscreteVariable('y', values=('a', 'b'))
        self.table = Table.from_numpy(Domain([self.x], self.y), np.arange(4.).reshape(-1, 1),
                                      np.array([0., 0., 1., 1.]))

    def add_model(self, title, predictions, probabilities=None, depth=3):
        learner = TreeLearner(max_depth=depth)
        # 连线枚举顺序故意与输入槽顺序相反。
        self.node.links.insert(0, NS(sink_channel=NS(id='learner'), source_node=NS(title=title),
                                     value=learner))
        result = Results(data=self.table, actual=self.table.Y, predicted=np.array([predictions]),
                         learners=[learner], row_indices=np.arange(4), score_by_folds=False,
                         folds=[slice(0, 2), slice(2, 4)])
        result.probabilities = None if probabilities is None else np.array([probabilities])
        self.widget.learners[title] = NS(learner=learner, results=NS(success=True, value=result))
        return result

    def evaluate(self):
        metrics = evaluation_metrics(self.model, self.manager, self.args)
        return json.loads(json.dumps(metrics, allow_nan=False))

    def test_identity_weighting_and_degenerate_folds(self):
        self.add_model('A', [0, 0, 0, 1], [[1, 0], [.6, .4], [.8, .2], [0, 1]])
        self.add_model('B', [0, 0, 0, 0], depth=1)
        self.args.expect_model = ['B', 'A']
        data = self.evaluate()
        self.assertEqual(data['orange_version'], Orange.__version__)
        self.assertEqual(data['model_params']['B']['max_depth'], 1)
        self.assertEqual(data['confusion_model'], 'A')
        self.assertEqual(data['confusion_matrix'], [[2, 0], [1, 1]])
        self.assertEqual(data['confusion_matrices']['B'], [[2, 0], [2, 0]])
        self.assertEqual(data['dataset']['class_counts'], {'a': 2, 'b': 2})
        scores = data['model_scores']['A']
        self.assertEqual(scores['CA'], .75)
        self.assertEqual(scores['AUC'], .75)
        self.assertAlmostEqual(scores['F1'], (.8 + 2 / 3) / 2)
        self.assertEqual(scores['weighted_F1'], scores['F1'])
        self.assertAlmostEqual(scores['MCC'], 1 / np.sqrt(3))
        self.assertAlmostEqual(scores['Precision'], 5 / 6)
        self.assertEqual(scores['Recall'], .75)
        self.assertEqual(data['per_class']['A']['b']['Recall'], .5)
        self.assertIsNone(data['per_class']['B']['b']['Precision'])
        self.assertIsNone(data['model_scores']['B']['AUC'])
        self.assertIsNone(data['model_scores']['B']['MCC'])
        self.assertEqual([fold['CA'] for fold in data['fold_scores']['A']], [1, .5])
        self.assertIsNone(data['fold_scores']['A'][0]['AUC'])
        self.assertIn('A.fold.1.AUC', data['undefined'])
        self.assertIn('B.per_class.b.Precision', data['undefined'])

    def test_regression_and_undefined_scores(self):
        target = ContinuousVariable('y')
        self.table = Table.from_numpy(Domain([self.x], target), self.table.X, np.array([0., 0., 2., 4.]))
        self.add_model('R', [1, 0, 1, 6])
        self.attach_csv('x,y\n0,0\n1,0\n2,2\n3,4\n', [self.x, target],
                        np.column_stack((self.table.X, self.table.Y)))
        data = self.evaluate()
        self.assertEqual(data['task'], 'regression')
        self.assertFalse(data['evaluation']['stratified'])
        self.assertEqual((data['dataset']['target_min'], data['dataset']['target_max']), (0, 4))
        self.assertNotIn('confusion_matrix', data)
        scores = data['model_scores']['R']
        self.assertEqual(scores['MAE'], 1)
        self.assertEqual(scores['MSE'], 1.5)
        self.assertAlmostEqual(scores['RMSE'], np.sqrt(1.5))
        self.assertAlmostEqual(scores['R2'], 1 - 6 / 11)
        self.assertIsNone(scores['MAPE'])
        self.assertIsNone(data['fold_scores']['R'][0]['R2'])
        self.assertEqual(data['fold_scores']['R'][1]['MAPE'], 50)
        self.assertIn('R.fold.1.R2', data['undefined'])
        self.csv.write_text('x,y\n0,0\n1,0\n2,2\n3,\n')
        with self.assertRaisesRegex(ValueError, 'CSV row 4'):
            self.evaluate()

    def attach_csv(self, text, variables, values):
        self.csv.write_text(text, encoding='utf-8')
        self.args.expect_csv = self.csv
        widget = Mock(spec=OWCSVFileImport)
        widget.current_item.return_value.path.return_value = str(self.csv)
        source = NS(widget=widget, links=[])
        raw = Table.from_numpy(Domain(variables), np.asarray(values, dtype=float))
        link = NS(source_node=source, value=raw, sink_channel=NS(id='data'))
        transform = NS(widget=object(), links=[link])
        self.node.links.append(NS(source_node=transform, value=self.table,
                                  sink_channel=NS(id='train_data')))
        self.model.nodes.extend([source, transform])
        return link

    def test_csv_import_before_imputation_and_column_selection(self):
        result = self.add_model('T', [0, 1, 0, 1])
        result.row_indices = np.array([0, 2, 1, 3])
        result.actual = self.table.Y[result.row_indices]
        text = 'x,y,z\n,a,1\n1,a,2\n2,b,3\n3,b,4\n'
        link = self.attach_csv(text, [self.x, self.y, ContinuousVariable('z')],
                               [[np.nan, 0, 1], [1, 0, 2], [2, 1, 3], [3, 1, 4]])
        data = self.evaluate()
        self.assertEqual(data['csv_sha256'], hashlib.sha256(text.encode()).hexdigest())
        self.assertEqual(data['dataset']['features'], [{'name': 'x', 'type': 'continuous'}])
        for change in ('x,y,w', '0,a,1', '1,a,8', '2,a,3', '3,,4', '3,b,', '3,b,?', '3,b,4\n4,b,5'):
            with self.subTest(change=change):
                lines = text.splitlines()
                index = 0 if change.startswith('x') else int(change[0]) + 1
                lines[index] = change
                self.csv.write_text('\n'.join(lines))
                with self.assertRaisesRegex(ValueError, 'CSV'):
                    self.evaluate()
        self.csv.write_text(text)
        result.actual = self.table.Y
        with self.assertRaisesRegex(ValueError, 'CSV target values'):
            self.evaluate()
        wrong = DiscreteVariable('z', values=('1', '2', '3', '4'))
        link.value = Table.from_numpy(Domain([self.x, self.y, wrong]), link.value.X)
        with self.assertRaisesRegex(ValueError, 'unexpected imported type'):
            self.evaluate()

    def test_nonfinite_probabilities_and_invalid_predictions(self):
        result = self.add_model('T', [0., 0., 1., 1.], [[1, 0], [1, 0], [0, 1], [np.nan, 1]])
        result.folds = np.arange(4)
        self.widget.resampling = self.widget.LeaveOneOut = OWTestAndScore.LeaveOneOut
        data = self.evaluate()
        self.assertIsNone(data['model_scores']['T']['AUC'])
        self.assertEqual([f['rows'] for f in data['fold_scores']['T']], [1] * 4)
        result.predicted[0, 0] = np.nan
        with self.assertRaisesRegex(ValueError, 'missing or invalid class values'):
            self.evaluate()

    def test_expectations_and_inconsistent_results(self):
        self.add_model('A', [0, 0, 1, 1])
        second = self.add_model('B', [1, 1, 0, 0])
        for key, value, message in [('expect_rows', 5, 'rows: expected'),
                                    ('expect_target', 'z', 'target: expected'),
                                    ('expect_model', ['A'], 'models: expected'),
                                    ('expect_model', ['A', 'A', 'B'], 'models: expected'),
                                    ('expect_csv', self.csv, 'upstream CSV')]:
            with self.subTest(key=key, value=value):
                original = getattr(self.args, key)
                setattr(self.args, key, value)
                with self.assertRaisesRegex(ValueError, message):
                    self.evaluate()
                setattr(self.args, key, original)
        second.row_indices = np.array([1, 0, 2, 3])
        with self.assertRaisesRegex(ValueError, 'inconsistent evaluation data'):
            self.evaluate()
        second.learners = [self.widget.learners['A'].learner]
        with self.assertRaisesRegex(ValueError, 'inconsistent evaluation learner'):
            self.evaluate()


if __name__ == '__main__':
    unittest.main()
