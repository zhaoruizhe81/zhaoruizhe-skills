"""Run Orange subprocess checks with ORANGE_E2E=1."""
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
ORANGE = find_spec('Orange')
integration = unittest.skipUnless(os.getenv('ORANGE_E2E') == '1', 'requires ORANGE_E2E=1')


@unittest.skipUnless(ORANGE, 'requires Orange')
class WidgetTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.out = self.dir / 'widgets'
        self.ows = self.dir / 'main.ows'

    def test_blank_and_wrong_size(self):
        from scripts.export_widgets import QImage, save_png
        image = QImage(800, 500, QImage.Format_ARGB32)
        image.fill(0xffffffff)
        with self.assertRaisesRegex(ValueError, '空白'):
            save_png(image, self.dir / 'blank.png', image.size())
        with self.assertRaisesRegex(ValueError, '尺寸'):
            save_png(image, self.dir / 'bad.png', image.size() * 2)

    def test_protect_outputs_and_deadline(self):
        from scripts.export_widgets import export
        with self.assertRaisesRegex(ValueError, 'deadline'):
            export(self.ows, self.out, deadline_ms=0)
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            export(self.ows, self.out)
        link = self.dir / 'link'
        link.symlink_to(self.dir / 'missing')
        with self.assertRaises(FileExistsError):
            export(self.ows, link)
        self.assertTrue(link.is_symlink())

    def fixture(self):
        # Extend Orange's built-in File -> Data Table example independently of presets.
        base = Path(ORANGE.origin).parent / 'canvas/workflows/110-file-and-data-table-widget.ows'
        tree = ET.parse(base)
        nodes, links = tree.find('nodes'), tree.find('links')

        def add(name, widget, source='0', output='data', input_id='data'):
            index = str(len(nodes))
            ET.SubElement(nodes, 'node', id=index, title=name, name=name, project_name='Orange3',
                          qualified_name='Orange.widgets.' + widget, position=f'({index}00, 400)')
            connect(source, index, output, input_id)
            return index

        def connect(source, sink, output, input_id):
            ET.SubElement(links, 'link', id=str(len(links)), enabled='true', source_node_id=source,
                          sink_node_id=sink, source_channel_id=output, sink_channel_id=input_id,
                          source_channel=output, sink_channel=input_id)

        learner = add('Tree', 'model.owtree.OWTreeLearner')
        add('Tree Viewer', 'visualize.owtreeviewer.OWTreeGraph', learner, 'model', 'tree')
        score = add('Test and Score', 'evaluate.owtestandscore.OWTestAndScore', input_id='train_data')
        connect(learner, score, 'learner', 'learner')
        results = (score, 'evaluations_results', 'evaluation_results')
        matrix = add('Confusion Matrix', 'evaluate.owconfusionmatrix.OWConfusionMatrix', *results)
        add('ROC Analysis', 'evaluate.owrocanalysis.OWROCAnalysis', *results)
        add('Scatter Plot', 'visualize.owscatterplot.OWScatterPlot')
        add('Box Plot', 'visualize.owboxplot.OWBoxPlot')
        add('Distributions', 'visualize.owdistributions.OWDistributions')
        add('Waiting', 'data.owtable.OWTable', matrix, 'selected_data')
        nodes[1].set('title', '../数据/表')
        tree.write(self.ows, encoding='utf-8')

    def invoke(self, *options, status=0):
        proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/export_widgets.py', '--ows',
                               self.ows, '--out', self.out, *options], timeout=90,
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, status, proc.stderr[-1800:])
        if status:
            self.assertEqual(proc.stdout, '')
            self.assertEqual(list(self.dir.iterdir()), [self.ows])
            return proc.stderr
        return json.loads(proc.stdout)['widgets']

    @integration
    def test_all_native_widgets(self):
        from AnyQt.QtGui import QImage
        self.fixture()
        items = self.invoke()
        self.assertCountEqual([item['title'] for item in items], [
            '../数据/表', 'Tree Viewer', 'Test and Score', 'Confusion Matrix',
            'ROC Analysis', 'Scatter Plot', 'Box Plot', 'Distributions'])
        self.assertCountEqual([p.name for p in self.out.iterdir()], [i['file'] for i in items])
        for item in items:
            path = self.out / item['file']
            self.assertEqual(path.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
            image = QImage(str(path))
            self.assertGreaterEqual(image.width(), 640)
            self.assertGreaterEqual(image.height(), 400)
            self.assertEqual((image.width(), image.height()), (item['width'], item['height']))
            thumb = image.scaled(100, 60)
            self.assertGreater(len({thumb.pixel(x, y) for y in range(60) for x in range(100)}), 8)

    @integration
    def test_requested_order_and_alias(self):
        self.fixture()
        items = self.invoke('--widget', 'ROC Analysis', '--widget', 'Test & Score')
        self.assertEqual([item['title'] for item in items], ['ROC Analysis', 'Test and Score'])
        self.assertEqual(len(list(self.out.iterdir())), 2)

    @integration
    def test_partial_failure_discards_first_png(self):
        self.fixture()
        error = self.invoke('--widget', 'Tree Viewer', '--widget', 'Waiting', status=1)
        self.assertIn('Waiting 缺少', error)


if __name__ == '__main__':
    unittest.main()
