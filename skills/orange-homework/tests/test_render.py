"""Set ORANGE_E2E=1 to include the Orange 3.41 subprocess tests."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
ORANGE = find_spec('Orange')
integration = unittest.skipUnless(os.getenv('ORANGE_E2E') == '1', 'requires ORANGE_E2E=1')


@unittest.skipUnless(ORANGE, 'requires Orange')
class RenderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.orange = Path(ORANGE.origin).parent
        self.examples = self.orange / 'canvas/workflows'
        self.out = self.dir / 'workflow.png'
        self.metrics = self.dir / 'metrics.json'

    def invoke(self, workflow, *extra, status=0):
        proc = subprocess.run([sys.executable, ROOT / 'scripts/render_workflow.py',
                               '--ows', workflow, '--out', self.out, *extra],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, status, proc.stderr[-1500:])
        if '--json' in extra:
            report = json.loads(proc.stdout)
            self.assertEqual(report['ok'], status == 0, report)
            self.assertIsInstance(report['warnings'], list)
            if status:
                self.assertTrue(report['error'])
        if status:
            self.assertNotIn('saved', proc.stdout)
            self.assertFalse(self.out.exists())
            self.assertFalse(self.metrics.exists())
        else:
            self.assertEqual(self.out.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
        return report if '--json' in extra else proc.stderr

    @integration
    def test_official_example_and_suffix(self):
        workflow = self.examples / '110-file-and-data-table-widget.ows'
        result = self.invoke(workflow, '--strict-links', '--json')
        self.assertEqual((result['links'], result['empty'], result['warnings']), (1, 0, []))
        self.out = self.out.with_suffix('.invalid')
        self.assertIn('.png suffix', self.invoke(workflow, status=1))

    @integration
    def test_official_selection_and_strict(self):
        workflow = self.examples / '450-cross-validation.ows'
        result = self.invoke(workflow, '--json')
        self.assertEqual((result['links'], result['empty']), (7, 1))
        warning, = result['warnings']
        self.assertIn('Confusion Matrix', warning)
        self.assertIn('Selected Data', warning)
        self.out = self.dir / 'strict.png'
        error = self.invoke(workflow, '--json', '--strict', status=1)
        self.assertIn('Selected Data', error['error'])

    @integration
    def test_expectations_alone_require_evaluation(self):
        workflow = self.examples / '110-file-and-data-table-widget.ows'
        for flag, value in (('--expect-model', 'Tree'), ('--expect-csv', self.dir / 'data.csv')):
            with self.subTest(flag=flag):
                result = self.invoke(workflow, '--json', flag, value, status=1)
                self.assertIn('Test & Score', result['error'])

    def test_source_paths_and_aliases(self):
        from scripts import render_workflow as rw
        workflow = self.dir / 'main.ows'
        source = self.dir / 'data.csv'
        workflow.write_bytes(b'workflow')
        source.write_bytes(b'source')
        alias = self.dir / 'alias.json'
        alias.symlink_to(source)
        hardlink = self.dir / 'hardlink.png'
        hardlink.hardlink_to(workflow)
        for args in [('--metrics', workflow), ('--metrics', source),
                     ('--metrics', alias, '--expect-csv', source), ('--out', hardlink),
                     ('--metrics', self.out), ('--metrics', self.out / 'data.json')]:
            with self.subTest(args=args):
                argv = ['--ows', str(workflow), '--out', str(self.out), '--json', *map(str, args)]
                with patch.object(sys, 'stdout', StringIO()) as output:
                    self.assertEqual(rw.main(argv), 1)
                result = json.loads(output.getvalue())
                self.assertFalse(result['ok'])
                self.assertRegex(result['error'], r'paths must differ|\.json suffix|contain one another')
                self.assertFalse(self.out.exists())
                self.assertEqual(workflow.read_bytes(), b'workflow')
                self.assertEqual(source.read_bytes(), b'source')
                self.assertTrue(alias.is_symlink())
                self.assertTrue(hardlink.samefile(workflow))

    @staticmethod
    def graph(*edges):
        from scripts import render_workflow as rw
        model, scene = Mock(nodes=[]), Mock()
        items = {}
        for source, channel, sink, state in edges:
            link = Mock(enabled=True, source_node=source, sink_node=sink)
            link.source_channel.id = channel
            link.source_channel.name = channel
            link.runtime_state.return_value = state
            items[link] = Mock(spec=rw.LinkItem)
            items[link].runtimeState.return_value = state
        model.find_links.return_value = list(items)
        scene.items.return_value = list(items.values())
        scene.item_for_link.side_effect = items.__getitem__
        return model, scene

    def test_only_empty_selection_and_its_dependents_warn(self):
        from scripts import render_workflow as rw
        source, selection, middle, target = [Mock(title=name) for name in ('A', 'B', 'C', 'D')]
        active, empty = rw.SchemeLink.Active, rw.SchemeLink.Empty
        edges = [(middle, 'data', target, empty), (selection, 'selected-data', middle, empty),
                 (source, 'data', selection, active)]
        pending, warnings = rw.check_links(*self.graph(*edges))
        self.assertFalse(pending)
        self.assertEqual([w.split(':')[0] for w in warnings], ['Selection', 'Downstream'])
        pending, warnings = rw.check_links(*self.graph(*edges, (source, 'data', middle, active)))
        self.assertEqual(len(warnings), 1)
        self.assertIn('C [data] -> D Empty', pending)
        for state in (empty | rw.SchemeLink.Pending, active | rw.SchemeLink.Pending, 0):
            pending, warnings = rw.check_links(*self.graph((selection, 'selected_data', middle, state)))
            self.assertTrue(pending)
            if state & rw.SchemeLink.Pending:
                self.assertIn('Pending', pending[0])
            self.assertFalse(warnings)

    def test_pending_empty_and_idle_deadline(self):
        from scripts import render_workflow as rw
        active = rw.SchemeLink.Active
        model, scene = self.graph((Mock(), 'data', Mock(), active))
        link, = model.find_links()
        item = scene.item_for_link(link)
        for state in (rw.SchemeLink.Empty, active | rw.SchemeLink.Pending, 0, active):
            for left, right in ((state, active), (active, state), (state, state)):
                link.runtime_state.return_value = left
                item.runtimeState.return_value = right
                with self.assertRaisesRegex(TimeoutError, 'deadline'):
                    rw.wait_ready(Mock(), model, scene, 1, [])

    def test_widget_errors_override_selection(self):
        from scripts import render_workflow as rw
        node = Mock(title='Confusion Matrix')
        node.state_messages.return_value = [Mock(severity=3, Error=3, contents='broken')]
        model, scene = self.graph((node, 'selected_data', Mock(), rw.SchemeLink.Empty))
        model.nodes = [node]
        with self.assertRaisesRegex(RuntimeError, 'Confusion Matrix: broken'):
            rw.wait_ready(Mock(), model, scene, 100, [])

    def test_failed_save_preserves_previous_file(self):
        from scripts.render_workflow import publish
        self.out.write_bytes(b'previous')
        image = Mock()
        image.save.return_value = False
        with self.assertRaisesRegex(OSError, 'PNG save failed'):
            publish(image, self.out, self.metrics, {})
        self.assertEqual(self.out.read_bytes(), b'previous')
        self.assertEqual(list(self.dir.iterdir()), [self.out])

    def test_second_replace_rolls_back_pair(self):
        from scripts.render_workflow import publish, QImage
        image = QImage(2, 2, QImage.Format_ARGB32)
        image.fill(0)
        replace = Path.replace

        def fail_png(src, dest):
            if dest == self.out:
                self.assertEqual(json.loads(self.metrics.read_text()), {'new': True})
                raise OSError('injected second replace failure')
            return replace(src, dest)

        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    self.out.write_bytes(b'previous png')
                    self.metrics.write_bytes(b'previous metrics')
                with patch.object(Path, 'replace', fail_png), self.assertRaisesRegex(OSError, 'second'):
                    publish(image, self.out, self.metrics, {'new': True})
                expected = {self.out: b'previous png', self.metrics: b'previous metrics'} if existing else {}
                self.assertEqual({p: p.read_bytes() for p in self.dir.iterdir()}, expected)

    def generate(self):
        rows = (self.orange / 'datasets/iris.tab').read_text().splitlines()
        csv = '\n'.join([rows[0], *rows[3:]]).replace('\t', ',')
        (self.dir / 'data.csv').write_text(csv + '\n')
        config = self.dir / 'config.json'
        config.write_text(json.dumps(dict(target='iris', folds=5, max_depth=3, n_estimators=10)))
        workflow = self.dir / 'main.ows'
        proc = subprocess.run([sys.executable, ROOT / 'scripts/gen_workflow.py', '--config', config,
                               '--out', workflow], capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])
        return workflow

    @integration
    def test_generated_metrics(self):
        workflow = self.generate()
        options = ('--metrics', self.metrics, '--expect-target', 'iris', '--expect-rows', '150',
                   '--expect-model', 'Tree', '--expect-model', 'Random Forest',
                   '--expect-csv', self.dir / 'data.csv')
        self.invoke(workflow, *options)
        data = json.loads(self.metrics.read_text())
        self.assertEqual(data['classes'], ['Iris-setosa', 'Iris-versicolor', 'Iris-virginica'])
        self.assertEqual((data['target'], data['rows']), ('iris', 150))
        self.assertEqual(list(data['model_scores']), ['Tree', 'Random Forest'])
        self.assertEqual(data['confusion_model'], 'Tree')
        self.check_scores(data)
        tree = ET.parse(workflow)
        links = tree.find('links')
        a, b = links.findall("link[@sink_channel_id='learner']")
        links.remove(b)
        links.insert(list(links).index(a), b)
        tree.write(workflow, encoding='utf-8')
        self.invoke(workflow, *options)
        reversed_data = json.loads(self.metrics.read_text())
        self.assertEqual(reversed_data['model_scores'], data['model_scores'])
        self.assertEqual(reversed_data['confusion_model'], 'Random Forest')
        self.check_scores(reversed_data)

    def check_scores(self, data):
        matrix = data['confusion_matrix']
        self.assertEqual(list(map(sum, matrix)), [50, 50, 50])
        scores = data['model_scores'][data['confusion_model']]
        self.assertAlmostEqual(scores['CA'], sum(matrix[i][i] for i in range(3)) / 150)
        f1 = [2 * matrix[i][i] / (50 + sum(col)) for i, col in enumerate(zip(*matrix))]
        self.assertAlmostEqual(scores['weighted_F1'], sum(f1) / 3)

    @integration
    def test_expectations_and_runtime_error(self):
        workflow = self.generate()
        for key, value in [('rows', '149'), ('target', 'species')]:
            error = self.invoke(workflow, '--metrics', self.metrics, '--expect-' + key, value, status=1)
            self.assertIn(key + ': expected', error)
        text = workflow.read_text()
        self.assertIn("'n_folds': 2", text)
        workflow.write_text(text.replace("'n_folds': 2", "'n_folds': 5"))
        self.assertIn('IndexError', self.invoke(workflow, '--deadline-ms', '3000', status=1))


if __name__ == '__main__':
    unittest.main()
