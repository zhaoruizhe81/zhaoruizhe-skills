import json
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import pipeline

ROOT = Path(__file__).resolve().parents[1]


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.config = self.root / 'assignment.yaml'
        self.dataset = self.root / '样本.csv'
        self.dataset.write_text('x,类别,y\n1,A,2\n2,B,1\n3,A,2\n4,B,3\n', encoding='utf-8')
        self.config.write_text('dataset: 样本.csv\ntarget: 类别\nfolds: 2\n', encoding='utf-8')
        self.dest = self.root / 'result'

    def test_relative_path_and_middle_target(self):
        cfg = pipeline.load_config(self.config)
        self.assertEqual(pipeline.prepare_csv(cfg, self.root / 'data.csv'), {'A': 2, 'B': 2})

    def test_invalid_configuration(self):
        for overrides in [dict(folds=4), dict(max_pages=True), dict(target=''), dict(fold=5)]:
            with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                self.config.write_text(json.dumps(dict(dataset='builtin:iris', target='class') | overrides))
                pipeline.load_config(self.config)
        self.config.write_text('dataset: builtin:iris\ntarget: a\ntarget: b')
        with self.assertRaisesRegex(ValueError, '重复'):
            pipeline.load_config(self.config)

    def test_invalid_data(self):
        cfg = pipeline.load_config(self.config)
        for row in ['1,A,nan', '1,,2', '1,B', '1,B,2', '1,A,2']:
            self.dataset.write_text(f'x,类别,y\n{row}\n2,A,1\n', encoding='utf-8')
            with self.subTest(row=row), self.assertRaises(ValueError):
                pipeline.prepare_csv(cfg, self.root / 'data.csv')

    def test_existing_output_protected(self):
        self.dest.mkdir()
        with self.assertRaisesRegex(ValueError, '已存在'):
            pipeline.build(self.config, self.dest)

    def test_failure_does_not_publish(self):
        with patch.object(pipeline, 'run', side_effect=RuntimeError('gate failed')):
            with self.assertRaisesRegex(RuntimeError, 'gate failed'):
                pipeline.build(self.config, self.dest)
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.root.glob('.orange-*')))

    def test_subprocess_timeout(self):
        error = subprocess.TimeoutExpired(['script'], 2)
        with patch.object(subprocess, 'run', side_effect=error) as child:
            with self.assertRaisesRegex(TimeoutError, 'gen_workflow.py.*2 秒'):
                pipeline.build(self.config, self.dest, timeout=2)
        self.assertEqual(child.call_args.kwargs['timeout'], 2)
        self.assertFalse(self.dest.exists())
        self.assertFalse(list(self.root.glob('.orange-*')))

    def test_machine_readable_error(self):
        self.dest.mkdir()
        proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/pipeline.py', '--json',
                               '--config', self.config, '--out', self.dest], capture_output=True,
                              text=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        result = json.loads(proc.stdout)
        self.assertFalse(result['ok'])
        self.assertIn('已存在', result['error'])

    def test_cli_error_json(self):
        proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/pipeline.py', '--json'],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(json.loads(proc.stdout)['ok'])

    def test_evaluator_alias_uses_node_folds(self):
        cfg = pipeline.load_config(ROOT / 'examples/regression.yaml')
        score = next(n for n in cfg['nodes'] if n['type'] == 'TestAndScore')
        score.update(type='Test & Score', params={'folds': 3})
        self.config.write_text(json.dumps(cfg))
        self.assertEqual(pipeline.load_config(self.config)['folds'], 3)

    def test_graph_presets(self):
        for task in ('classification', 'regression', 'clustering', 'visualization', 'preprocessing'):
            with self.subTest(task=task):
                cfg = pipeline.load_config(ROOT / 'examples' / f'{task}.yaml')
                self.assertEqual(cfg['task'], task)
                self.assertTrue(cfg['nodes'] and cfg['links'])

    def test_impute_missing_features_only(self):
        cfg = pipeline.load_config(ROOT / 'examples/preprocessing.yaml')
        cfg.update(dataset=str(self.dataset), target='类别')
        self.dataset.write_text('x,类别,y\n,A,1\n1,B,2\n', encoding='utf-8')
        pipeline.prepare_csv(cfg, self.root / 'data.csv')
        self.dataset.write_text('x,类别,y\n1,,1\n1,B,2\n', encoding='utf-8')
        with self.assertRaisesRegex(ValueError, '目标'):
            pipeline.prepare_csv(cfg, self.root / 'data.csv')

    @unittest.skipUnless(os.getenv('ORANGE_E2E') == '1', '需 Orange')
    def test_workflow_outputs(self):
        config = ROOT / 'examples/iris.yaml'
        pipeline.build(config, self.dest)
        self.assertEqual({p.name for p in self.dest.iterdir()},
                         {'main.ows', 'data.csv', 'workflow.png', 'metrics.json'})
        self.assertEqual(json.loads((self.dest / 'metrics.json').read_text())['rows'], 150)

    @unittest.skipUnless(os.getenv('ORANGE_E2E') == '1', '需 Orange')
    def test_real_presets(self):
        env = pipeline.doctor()
        self.assertEqual(env['platform'], 'offscreen')
        self.assertGreaterEqual(env['widgets'], 21)
        for task, figures in [('classification', 5), ('regression', 0), ('clustering', 0),
                              ('visualization', 3), ('preprocessing', 0)]:
            with self.subTest(task=task):
                dest = self.dest / task
                result = pipeline.build(ROOT / 'examples' / f'{task}.yaml', dest,
                                        widgets=[] if figures else None)
                self.assertEqual(result['warnings'], [])
                self.assertEqual((dest / 'workflow.png').read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(len(list((dest / 'widgets').glob('*.png'))), figures)
                metrics = dest / 'metrics.json'
                if task not in pipeline.SUPERVISED:
                    self.assertFalse(metrics.exists())
                    continue
                data = json.loads(metrics.read_text())
                self.assertEqual(data['csv_sha256'], hashlib.sha256((dest / 'data.csv').read_bytes()).hexdigest())
                self.assertEqual(data['rows'], 506 if task == 'regression' else 150)
                self.assertEqual(len(data['model_scores']), 2 if task == 'regression' else 5)
                for name, scores in data['model_scores'].items():
                    self.assertEqual(len(data['fold_scores'][name]), 5)
                    self.assertIsNotNone(scores['R2' if task == 'regression' else 'AUC'])
