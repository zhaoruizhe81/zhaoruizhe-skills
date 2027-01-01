import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools import benchmark


class BenchmarkTests(unittest.TestCase):
    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(benchmark.main(args), 0, output.getvalue())
        return json.loads(output.getvalue())

    def test_single_text_and_one_batch_use_the_same_plain_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            args, names = benchmark.prepare(work, 'text', 1)
            self.assertEqual(names, {'text-1.png'})
            self.assertEqual(args[:3], ['render', '--plain-text', '--text'])
            self.assertEqual(args[4:], ['--output', work / 'text-1.png'])
            command, manifest = benchmark.prepare(work, 'text', 3)[0]
            self.assertEqual(command, 'batch')
            batch = json.loads(manifest.read_text(encoding='utf-8'))
            self.assertEqual(batch['version'], 2)
            jobs = batch['items']
            self.assertEqual([job['output'] for job in jobs], ['text-1.png', 'text-2.png', 'text-3.png'])
            self.assertEqual(jobs[0]['text'], args[3])
            self.assertTrue(all(job['plain_text'] and '\x1b' not in job['text'] for job in jobs))

    def test_defaults_and_optional_dependency(self):
        with patch.dict(sys.modules, {'psutil': None}), patch.object(benchmark, 'sample', return_value={'ok': True}) as run:
            result = self.run_cli()
            self.assertEqual([c.args[1:3] for c in run.call_args_list], [('log', 24), ('grid', 12), ('gui', 1)])
            self.assertIsNone(result['memory'])
            self.assertNotIn('tree_memory', result)
            for args, message in [(['--tree-memory'], 'requires psutil'), (['--text-count', '0'], 'positive integer')]:
                with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()) as err, \
                        self.assertRaises(SystemExit) as error:
                    benchmark.main(args)
                self.assertEqual(error.exception.code, 2)
                self.assertIn(message, err.getvalue())

    def test_tree_peak_sums_each_scan_before_taking_maximum(self):
        root = Mock()
        root.memory_info.side_effect = [SimpleNamespace(rss=100), SimpleNamespace(rss=20)]
        child, grandchild = Mock(), Mock()
        child.memory_info.side_effect = [SimpleNamespace(rss=8), SimpleNamespace(rss=70)]
        grandchild.memory_info.side_effect = [SimpleNamespace(rss=2), SimpleNamespace(rss=60)]
        transient = Mock()
        transient.memory_info.side_effect = [ProcessLookupError, PermissionError]
        root.children.return_value = [child, transient, grandchild]
        psutil = SimpleNamespace(Process=Mock(return_value=root), NoSuchProcess=ProcessLookupError,
                                 AccessDenied=PermissionError)
        stop = Mock()
        stop.is_set.side_effect = [False, False, True]
        peaks = benchmark.sample_tree(123, psutil, stop)
        psutil.Process.assert_called_once_with(123)
        self.assertEqual(root.children.call_args_list, [call(recursive=True)] * 2)
        self.assertEqual(peaks, dict(root_peak_rss_bytes=100, children_peak_rss_bytes=130,
                                     tree_peak_rss_bytes=150, tree_samples=2, tree_access_denied=1))

    def test_no_sample_is_distinct_from_zero_descendants(self):
        psutil = SimpleNamespace(Process=Mock(side_effect=ProcessLookupError), NoSuchProcess=ProcessLookupError)
        peaks = benchmark.sample_tree(123, psutil, Mock())
        self.assertEqual(peaks['tree_samples'], 0)
        for name in ('root', 'children', 'tree'):
            self.assertIsNone(peaks[f'{name}_peak_rss_bytes'])

    def test_text_cli_with_temporary_renderer_and_available_memory_counters(self):
        with tempfile.TemporaryDirectory() as tmp:
            entry = Path(tmp) / 'scripts' / 'snip.py'
            entry.parent.mkdir()
            entry.write_text('''import json, subprocess, sys
from pathlib import Path
from PIL import Image
work = Path.cwd()
if sys.argv[1] == 'batch':
    assert sys.argv[2:] == [str(work / 'batch.json')]
    batch = json.loads(Path(sys.argv[2]).read_text())
    jobs = batch['items']
    assert batch['version'] == 2 and len(jobs) == 3
    assert all(job['plain_text'] and job['output'] == f'text-{i}.png' for i, job in enumerate(jobs, 1))
    subprocess.run([sys.executable, '-c', 'import time; time.sleep(0.2)'], check=True)
else:
    assert sys.argv[1:] == ['render', '--plain-text', '--text', 'Job 000001\\nProcessed 24 records.',
                           '--output', str(work / 'text-1.png')]
    jobs = [{'output': sys.argv[-1]}]
for job in jobs:
    Image.new('RGB', (4, 4)).save(job['output'])
''', encoding='utf-8')
            args = ['--skill', tmp, '--case', 'text']
            single, = self.run_cli(*args)['samples']
            self.assertEqual((single['count'], single['pngs']), (1, 1))
            self.assertIsNone(single['max_rss_bytes'])
            self.assertNotIn('tree_peak_rss_bytes', single)
            if find_spec('psutil') is not None:
                args.append('--tree-memory')
                sampled = self.run_cli(*args)
                self.assertIsNone(sampled['memory'])
                row, = sampled['samples']
                self.assertIsNone(row['max_rss_bytes'])
                self.assertGreater(row['root_peak_rss_bytes'], 0)
                self.assertEqual(row['children_peak_rss_bytes'], 0)
                self.assertEqual(row['tree_peak_rss_bytes'], row['root_peak_rss_bytes'])
            if hasattr(os, 'wait4') and sys.platform in ('darwin', 'linux'):
                args.append('--memory')
            result = self.run_cli(*args, '--text-count', '3', '--repeat', '2')
            self.assertEqual(len(result['samples']), 2)
            for row in result['samples']:
                self.assertEqual((row['count'], row['pngs'], row['expected_pngs']), (3, 3, 3))
                if '--memory' in args:
                    self.assertGreater(row['max_rss_bytes'], 0)
                if '--tree-memory' in args:
                    self.assertIn('shared pages', result['tree_memory']['method'])
                    self.assertGreater(row['tree_samples'], 0)
                    self.assertGreater(row['root_peak_rss_bytes'], 0)
                    self.assertGreater(row['children_peak_rss_bytes'], 0)
                    self.assertGreaterEqual(row['tree_peak_rss_bytes'], row['root_peak_rss_bytes'])
                    self.assertGreaterEqual(row['tree_peak_rss_bytes'], row['children_peak_rss_bytes'])


if __name__ == '__main__':
    unittest.main()
