"""通过命令行验证 G1–G6，安装 Orange 时同时验证官方样例。"""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'gate_ows.py'
ORANGE = importlib.util.find_spec('Orange')
EXAMPLE = 'Orange/canvas/workflows/110-file-and-data-table-widget.ows'
STRICT = '--strict-classification'


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'main.ows'
        self.data = self.path.with_name('data.csv')
        self.header = 'x;species;y\n'
        self.rows = ''.join(f'{i};{i % 2};{i * i}\n' for i in range(20))
        self.data.write_text(self.header + self.rows, encoding='utf-8-sig')
        self.root = ET.fromstring('''<scheme version="2.0"><nodes>
          <node id="0" qualified_name="Orange.widgets.data.owcsvimport.OWCSVFileImport"/>
          <node id="1" title="决策树" qualified_name="Orange.widgets.model.owtree.OWTreeLearner"/>
          <node id="2" qualified_name="Orange.widgets.evaluate.owtestandscore.OWTestAndScore"/>
          </nodes><links>
          <link id="0" source_node_id="0" sink_node_id="2" source_channel="Data" sink_channel="Data" enabled="true"/>
          <link id="1" source_node_id="1" sink_node_id="2" source_channel="Learner" sink_channel="Learner" enabled="true"/>
          <link id="2" source_node_id="0" sink_node_id="1" source_channel="Data" sink_channel="Data" enabled="true"/>
          </links><node_properties/></scheme>''')
        self.location = dict(type='VarPath', name='basedir', relpath='data.csv')
        self.options = dict(encoding='utf-8', delimiter=';', quotechar='"', doublequote=True,
                            skipinitialspace=False, quoting=0,
                            rowspec=[dict(start=0, stop=1, value='Header')],
                            columntypes=[dict(start=i, stop=i + 1, value=t) for i, t in
                                         enumerate(('Numeric', 'Categorical', 'Numeric'))])
        self.csv = dict(__version__=3, _session_items_v2=[(self.location, self.options)])
        self.tree = dict(__version__=1, limit_depth=True, binary_trees=True, max_depth=3)
        self.cv = dict(__version__=4, resampling=0, cv_stratified=True, n_folds=2)
        self.blocks = [ET.SubElement(self.root.find('node_properties'), 'properties',
                                     node_id=str(i), format='literal') for i in range(3)]

    def run_gate(self, *args, status=0, code=None):
        result = subprocess.run([sys.executable, '-B', str(SCRIPT), *args], capture_output=True, text=True)
        log = result.stdout + result.stderr
        self.assertEqual(result.returncode, status, log)
        self.assertNotIn('Traceback', log)
        if code:
            self.assertIn(code + ' FAIL', log)
        return log

    def save(self):
        for block, props in zip(self.blocks, (self.csv, self.tree, self.cv)):
            block.text = repr(props)
        ET.ElementTree(self.root).write(self.path)

    def verify(self, code=None, *args):
        self.save()
        self.run_gate(self.path, *args, status=int(bool(code)), code=code)

    def test_good_and_overrides(self):
        self.verify(None, '--target', 'species', '--folds', '5')
        self.tree['max_depth'] = 4
        self.cv['n_folds'] = 3
        self.verify(None, '--max-depth', '4', '--folds', '10')

    def test_empty_args_and_bad_xml(self):
        self.run_gate(status=2)
        self.path.write_text('<scheme>')
        self.run_gate(self.path, status=1, code='G1')

    def test_structure(self):
        for tag, key, value, code in [('node', 'id', '1', 'G1'), ('link', 'id', '1', 'G1'),
                                      ('link', 'sink_node_id', '99', 'G1'),
                                      ('properties', 'node_id', '99', 'G1'),
                                      ('link', 'enabled', 'false', 'G2'),
                                      ('link', 'source_channel', '', 'G2')]:
            with self.subTest(tag=tag, key=key):
                el = self.root.find('.//' + tag)
                old = el.get(key)
                el.set(key, value)
                self.verify(code)
                el.set(key, old)

    def test_literal_version(self):
        for version in (True, 0, '3', 2, 4):
            self.csv['__version__'] = version
            self.verify('G3')
        del self.csv['__version__']
        self.csv['nested'] = {'__version__': 3}
        self.verify('G3')
        self.blocks[0].text = "{'__version__': 3, bad}"
        ET.ElementTree(self.root).write(self.path)
        self.run_gate(self.path, status=1, code='G3')

    def test_csv(self):
        for mapping, key, value in [(self.location, 'name', 'wrong'),
                                    (self.location, 'relpath', 'missing.csv'),
                                    (self.location, 'relpath', str(self.path.with_name('data.csv'))),
                                    (self.location, 'relpath', '../' + self.path.parent.name + '/data.csv'),
                                    (self.options, 'columntypes', [dict(value='Categorical')]),
                                    (self.csv, '_session_items_v2', [(self.location, None)]),
                                    (self.csv, '_session_items_v2', [])]:
            with self.subTest(key=key, value=value):
                old = mapping[key]
                mapping[key] = value
                self.verify('G4')
                mapping[key] = old
        self.options['columntypes'][1]['value'] = 'Auto'
        self.options['columntypes'][0]['value'] = 'Categorical'
        self.verify('G4', '--target', 'species')
        self.data.write_text(self.header + 'A;a;1\nB;b;2\n' * 5)
        self.verify(None, '--target', 'x')
        self.csv['_session_items'] = []
        self.verify('G4')

    def test_tree_and_cv(self):
        self.add_forest()
        for settings, code, key, value in [(self.tree, 'G5', 'max_depth', 4),
                                           (self.tree, 'G5', 'binary_trees', False),
                                           (self.tree, 'G5', 'limit_depth', False),
                                           (self.cv, 'G6', 'resampling', 1),
                                           (self.cv, 'G6', 'cv_stratified', False),
                                           (self.cv, 'G6', 'n_folds', 5),
                                           (self.cv, 'G6', 'n_folds', '2')]:
            with self.subTest(key=key, value=value):
                old = settings[key]
                settings[key] = value
                self.verify(code, STRICT)
                self.verify(code if key == 'n_folds' else None)
                settings[key] = old
        self.verify('G6', '--folds', '2')
        self.verify('G5', '--max-depth', '4')
        self.tree = {'__version__': 1}
        self.verify('G5', STRICT)
        self.verify()

    def test_invalid_optional_settings(self):
        for props, key, value, code in [(self.cv, 'resampling', 6, 'G6'),
                                        (self.cv, 'cv_stratified', 1, 'G6'),
                                        (self.cv, 'n_folds', -1, 'G6'),
                                        (self.cv, 'n_folds', True, 'G6'),
                                        (self.tree, 'binary_trees', 'false', 'G5'),
                                        (self.tree, 'max_depth', 0, 'G5'),
                                        (self.tree, '__version__', 0, 'G3'),
                                        (self.cv, '__version__', 3, 'G3')]:
            with self.subTest(key=key, value=value):
                old = props[key]
                props[key] = value
                self.verify(code)
                props[key] = old

    def add_forest(self, nid='3'):
        ET.SubElement(self.root.find('nodes'), 'node', id=nid, title='随机森林',
                      qualified_name='Orange.widgets.model.owrandomforest.OWRandomForest')
        ET.SubElement(self.root.find('links'), 'link', id='data' + nid, source_node_id='0',
                      sink_node_id=nid, source_channel='Data', sink_channel='Data', enabled='true')
        ET.SubElement(self.root.find('links'), 'link', id=nid, source_node_id=nid,
                      sink_node_id='2', source_channel='Learner', sink_channel='Learner', enabled='true')
        block = ET.SubElement(self.root.find('node_properties'), 'properties', node_id=nid, format='literal')
        block.text = repr(dict(__version__=1, n_estimators=50))
        return block

    def test_missing_forest_evaluation(self):
        self.add_forest()
        self.verify(None, STRICT, '--expect-model', '决策树', '--expect-model', '随机森林')
        self.verify('G1', '--expect-model', 'OWRandomForest')
        self.root.find('links').remove(self.root.find('links/link[@id="3"]'))
        self.verify('G1', STRICT)
        self.verify('G1', '--expect-model', '随机森林')
        self.verify(None, '--expect-model', '决策树')

    def test_header_only(self):
        self.data.write_text(self.header)
        self.verify('G4')

    def test_csv_last_row_and_header(self):
        for tail in ('1;A', '1;A;2;3', '1;A;NaN', 'inf;A;1', 'bad;A;2', ';A;1',
                     '1;;1', '1;?;1', '1;"A;2'):
            with self.subTest(tail=tail):
                self.data.write_text(self.header + self.rows + tail)
                self.verify('G4')
        for header in ('x;species;x', ';species;y', ' x;species;y'):
            with self.subTest(header=header):
                self.data.write_text(header + '\n' + self.rows)
                self.verify('G4')

    def test_csv_dialect_and_skipped_rows(self):
        self.options.update(decimal_separator=',', group_separator='.', rowspec=[
            dict(start=0, stop=1, value='Skipped'), dict(start=1, stop=2, value='Header')])
        self.data.write_text('说明\n' + self.header + '1.000,23;A;3,1\n2,1;B;4,2\n' * 5)
        self.verify(None, '--task', 'classification', '--target', 'species')
        self.options['columntypes'][1]['start'] = 0
        self.verify('G4')

    def test_classes_and_folds(self):
        self.add_forest()
        self.data.write_text(self.header + '1;A;1\n' * 10)
        self.verify('G4', '--task', 'classification')
        self.verify(None, '--task', 'visualization')
        self.data.write_text(self.header + '1;A;1\n' * 10 + '2;B;1\n' * 4)
        self.verify('G4', STRICT)
        self.cv['cv_stratified'] = False
        self.verify(None, '--task', 'classification', '--folds', '5')
        self.cv['cv_stratified'] = True
        self.cv['n_folds'] = 1
        self.verify(None, STRICT)

    def test_regression(self):
        self.cv['cv_stratified'] = False
        regression = ('--task', 'regression', '--target', 'species', '--folds', '5')
        self.verify('G4', *regression)
        self.options['columntypes'][1]['value'] = 'Numeric'
        self.verify(None, *regression)
        self.verify('G4', '--task', 'classification', '--target', 'species')
        self.run_gate(self.path, *regression, STRICT, status=2)

    def data_chain(self, *widgets):
        self.root.find('nodes')[:] = [self.root.find('nodes/node')]
        self.root.find('links').clear()
        self.root.find('node_properties')[:] = [self.blocks[0]]
        self.options['columntypes'][1]['value'] = 'Numeric'
        output = 'Data'
        for i, widget in enumerate(widgets, 1):
            ET.SubElement(self.root.find('nodes'), 'node', id=str(i), qualified_name='Orange.widgets.' + widget)
            ET.SubElement(self.root.find('links'), 'link', id=str(i), source_node_id=str(i - 1),
                          sink_node_id=str(i), source_channel=output, sink_channel='Data', enabled='true')
            output = 'Preprocessed Data' if widget.endswith('OWPreprocess') else 'Data'

    def test_general_workflows(self):
        self.data_chain('unsupervised.owkmeans.OWKMeans')
        self.verify(None, '--task', 'clustering')
        self.data_chain('visualize.owscatterplot.OWScatterPlot')
        self.verify(None, '--task', 'visualization')
        self.root.find('nodes/node').set('qualified_name', 'Orange.widgets.data.owfile.OWFile')
        parent = self.root.find('node_properties')
        parent.clear()
        self.verify()
        self.verify('G1', '--target', 'species')
        block = ET.SubElement(parent, 'properties', node_id='1', format='literal')
        block.text = repr(dict(__version__=0))
        self.verify()
        block.text = repr(dict(__version__=-1))
        self.verify('G3')

    def test_imputation_is_on_data_path(self):
        self.data_chain('data.owimpute.OWImpute', 'data.owpreprocess.OWPreprocess', 'unsupervised.owpca.OWPCA')
        self.data.write_text(self.header + self.rows + ';1;4\n')
        self.verify(None, '--task', 'preprocessing')
        self.verify('G4', '--task', 'regression', '--target', 'x')
        self.data.write_text(self.header + self.rows + 'inf;1;4\n')
        self.verify('G4', '--task', 'preprocessing')
        self.data.write_text(self.header + self.rows + ';1;4\n')
        self.data_chain('data.owpreprocess.OWPreprocess', 'unsupervised.owpca.OWPCA')
        self.verify('G4', '--task', 'preprocessing')
        ET.SubElement(self.root.find('nodes'), 'node', id='4', qualified_name='Orange.widgets.data.owfile.OWFile')
        ET.SubElement(self.root.find('nodes'), 'node', id='5', qualified_name='Orange.widgets.data.owimpute.OWImpute')
        ET.SubElement(self.root.find('links'), 'link', id='5', source_node_id='4',
                      sink_node_id='5', source_channel='Data', sink_channel='Data', enabled='true')
        self.verify('G4', '--task', 'preprocessing')

    def test_duplicate_link(self):
        attrs = dict(self.root.find('links/link[@id="1"]').attrib, id='other')
        edge = ET.SubElement(self.root.find('links'), 'link', **attrs)
        self.verify('G2')
        edge.set('source_channel_id', 'learner')
        edge.set('sink_channel_id', 'learner')
        self.verify('G2')

    def test_single_input_and_cycle(self):
        ET.SubElement(self.root.find('nodes'), 'node', id='4', qualified_name='Orange.widgets.data.owfile.OWFile')
        edge = ET.SubElement(self.root.find('links'), 'link', id='4', source_node_id='4',
                             sink_node_id='2', source_channel='Data', sink_channel='Data',
                             sink_channel_id='train_data', enabled='true')
        self.verify('G2')
        edge.set('sink_channel', 'Test Data')
        edge.set('sink_channel_id', 'test_data')
        self.cv['resampling'] = 5
        self.verify()
        self.root.find('links').remove(edge)
        self.verify('G1')
        self.data_chain('data.owimpute.OWImpute', 'data.owcontinuize.OWContinuize')
        self.root.find('links/link').set('source_node_id', '2')
        self.verify('G1')

    def test_required_inputs(self):
        self.root.find('links').remove(self.root.find('links/link[@id="1"]'))
        self.verify('G1')
        self.data_chain('data.owtable.OWTable')
        self.root.find('links/link').set('sink_channel', 'Data Subset')
        self.verify('G1')

    def test_strict_data_flow(self):
        self.add_forest()
        link = self.root.find('links/link[@id="data3"]')
        link.set('sink_channel', 'Preprocessor')
        link.set('source_channel', 'Preprocessor')
        self.verify('G1', STRICT)
        self.root.find('links').remove(link)
        self.verify(None, '--expect-model', '随机森林')
        self.verify('G1', STRICT)
        link = self.root.find('links/link[@id="3"]')
        link.set('source_channel', 'Model')
        self.verify('G2')

    def test_json(self):
        self.save()
        self.assertTrue(json.loads(self.run_gate(self.path, '--json'))['ok'])
        other = self.path.with_name('broken.ows')
        other.write_text('<scheme>')
        self.data.write_text(self.header)
        result = json.loads(self.run_gate(self.path, other, '--json', status=1))
        self.assertFalse(result['ok'])
        self.assertEqual([(e['file'], e['code']) for e in result['errors']],
                         [(str(self.path), 'G4'), (str(other), 'G1')])
        args = json.loads(self.run_gate('--json', '--task', 'bad', self.path, status=2))
        self.assertEqual(args['errors'][0]['code'], 'CLI')

    def test_model_output_needs_training(self):
        ET.SubElement(self.root.find('nodes'), 'node', id='4',
                      qualified_name='Orange.widgets.visualize.owtreeviewer.OWTreeGraph')
        edge = ET.SubElement(self.root.find('links'), 'link', id='4', source_node_id='1',
                             sink_node_id='4', source_channel='Model', sink_channel='Tree', enabled='true')
        self.verify()
        self.root.find('links').remove(self.root.find('links/link[@id="2"]'))
        self.verify('G1')
        edge.set('source_channel', 'Learner')
        self.verify('G2')

    def test_explicit_parameters_need_literal(self):
        for block, option, value in zip(self.blocks, ('--target', '--max-depth', '--folds'), ('species', '3', '5')):
            with self.subTest(option=option):
                block.set('format', 'pickle')
                self.verify('G3', option, value)
                self.save()
                report = json.loads(self.run_gate(self.path, '--json'))
                self.assertEqual([s['code'] for s in report['skipped']], ['G3'])
                block.set('format', 'literal')

    def test_strict_counts(self):
        self.verify('G1', STRICT)
        self.add_forest()
        self.verify(None, STRICT, '--n-estimators', '50', '--target', 'species', '--folds', '5')
        self.add_forest('4')
        self.verify('G1', STRICT)
        self.verify()

    def test_strict_properties(self):
        forest = self.add_forest()
        parent = self.root.find('node_properties')
        for block in [*self.blocks, forest]:
            with self.subTest(node=block.get('node_id')):
                block.set('format', 'pickle')
                self.verify('G3', STRICT)
                self.verify()
                block.set('format', 'literal')
                parent.remove(block)
                self.verify('G3', STRICT)
                parent.append(block)

    def test_strict_orphans(self):
        self.add_forest()
        ET.SubElement(self.root.find('nodes'), 'node', id='4', qualified_name='Orange.widgets.data.owtable.OWTable')
        ET.SubElement(self.root.find('node_properties'), 'properties', node_id='4', format='pickle').text = 'opaque'
        self.verify('G1')
        self.verify('G1', STRICT)
        ET.SubElement(self.root.find('links'), 'link', id='4', source_node_id='0',
                      sink_node_id='4', source_channel='Data', sink_channel='Data', enabled='true')
        self.verify(None, STRICT)
        self.root.find('links').remove(self.root.find('links/link'))
        self.verify('G1', STRICT)

    def test_forest_size(self):
        forest = self.add_forest()
        self.verify('G5', STRICT, '--n-estimators', '10')
        self.verify('G5', '--n-estimators', '10')
        self.run_gate(self.path, STRICT, '--n-estimators', '0', status=2)
        for value in (True, '50', 0, -1, None):
            with self.subTest(value=value):
                props = {'__version__': 1}
                if value is not None:
                    props['n_estimators'] = value
                forest.text = repr(props)
                self.verify('G5', STRICT)
        self.verify()

    def test_official_example(self):
        if ORANGE:
            path = Path(ORANGE.origin).parent.parent / EXAMPLE
        else:
            path = next(Path.home().glob('miniconda3/envs/orange/lib/python*/site-packages/' + EXAMPLE), None)
        if not path or not path.is_file():
            self.skipTest('未安装官方样例')
        self.assertIn('G3 SKIP', self.run_gate(path))
        if ORANGE:
            tree = ET.parse(path)
            link = tree.find('links/link')
            link.set('sink_channel', 'missing')
            link.set('sink_channel_id', 'missing')
            tree.write(self.path)
            log = self.run_gate('--registry', path, self.path, status=1, code='G2')
            self.assertIn('G2 PASS link 0 Data -> Data', log)
            self.assertIn('missing', log)


if __name__ == '__main__':
    unittest.main()
