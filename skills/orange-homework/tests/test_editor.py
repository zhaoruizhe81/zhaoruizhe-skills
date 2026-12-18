"""Exercise static editing and a native readback of a controlled literal-only fixture."""
import ast
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
SAMPLE = os.environ.get('ORANGE_EDITOR_SAMPLE')
ORANGE = importlib.util.find_spec('Orange')
TABLE = 'Orange.widgets.data.owtable.OWTable'
CSV = 'Orange.widgets.data.owcsvimport.OWCSVFileImport'
FILE = 'Orange.widgets.data.owfile.OWFile'
LITERAL_XML = f'''<scheme version="2.0" title="test"><nodes>
<node id="0" qualified_name="{FILE}" title="File" position="(0, 1)"/>
<node id="1" qualified_name="{TABLE}" title="Table" position="(2, 3)"/></nodes>
<links/><node_properties><properties node_id="1" format="literal">
{{'__version__': 0, 'auto_commit': False}}</properties></node_properties></scheme>'''
LINK = dict(op='add_link', id='l', source_node_id='0', sink_node_id='1',
            source_channel='Data', sink_channel='Data')
XML = f'''<?xml version="1.0"?>
<!--before--><scheme version="2.0" title="标题&#10;第二行" xmlns:x="urn:extra">
<nodes><node id="0" qualified_name="{CSV}" position="(0, 1)"/>
<node id="1" qualified_name="{TABLE}" position="(2, 3)" x:attr="v"/></nodes>
<links><link id="l" source_node_id="0" sink_node_id="1" source_channel="Data" sink_channel="Data" enabled="true"/></links>
<annotations><text id="7">保留说明</text></annotations><?test hello?>
<x:extension ref="x:abc"><!--inside--><x:node id="other"/></x:extension>
<node_properties><properties node_id="0" format="literal" data="{{'__version__': 3, '_session_items_v2': [({{'type':'VarPath','name':'basedir','relpath':'data.csv'}}, {{'delimiter':','}})], 'extra': b'abc'}}"/>
<properties node_id="1" format="pickle">opaque+not/base64</properties></node_properties>
<session_state><window_groups><group><window_state node_id="1">state</window_state></group></window_groups></session_state>
</scheme><!--after-->'''


class EditorTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.file = self.base / 'input.ows'
        self.out = self.base / 'edited.ows'
        self.ops = self.base / 'ops.json'
        self.file.write_text(XML, encoding='utf-8')
        for name in ('data.csv', '新 数据.csv', '替换.csv'):
            (self.base / name).write_text('a,b\n1,2\n', encoding='utf-8')

    def cli(self, mode, *args, status=0):
        result = subprocess.run([sys.executable, '-B', str(SCRIPTS / f'{mode}_ows.py'), *args],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, status, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        if status:
            return json.loads(result.stderr.splitlines()[-1])['error']
        return json.loads(result.stdout) if result.stdout else None

    def patch(self, *ops, source=None, registry=False, status=0):
        self.ops.write_text(json.dumps(ops), encoding='utf-8')
        args = ['--registry'] if registry else []
        return self.cli('patch', source or self.file, '--ops', self.ops, '--out', self.out,
                        *args, status=status)

    def test_inspect_edit_and_preserve(self):
        report = self.cli('inspect', self.file)
        self.assertEqual(report['data_sources'][0]['path']['relpath'], 'data.csv')
        self.assertNotIn('opaque+not/base64', str(report))
        self.assertEqual(report['nodes'][1]['format'], 'pickle')
        self.patch(dict(op='set_params', id=0, params={'compatibility_mode': False}),
                   dict(op='move_node', id=1, position=[20, -10.5]),
                   dict(op='replace_csv', id='0', path='新 数据.csv'))
        self.assertEqual(self.file.read_text(encoding='utf-8'), XML)
        edited = self.out.read_text(encoding='utf-8')
        for token in ('<!--before-->', '<!--after-->', '<!--inside-->', '<?test hello?>',
                      '保留说明', 'opaque+not/base64', 'xmlns:x="urn:extra"', 'x:attr="v"'):
            self.assertIn(token, edited)
        root = ET.parse(self.out)
        self.assertEqual(root.getroot().get('title'), '标题\n第二行')
        params = ast.literal_eval(root.find('node_properties/properties').get('data'))
        self.assertEqual(params['__version__'], 3)
        self.assertEqual(params['extra'], b'abc')
        pair = params['_session_items_v2'][0]
        self.assertIsInstance(pair, tuple)
        self.assertEqual(pair[0]['relpath'], '新 数据.csv')
        self.assertEqual(pair[1]['delimiter'], ',')
        delta = self.cli('diff', self.file, self.out)
        self.assertTrue(delta['changed'])
        self.assertIn(dict(path=['nodes', '0', 'params', 'compatibility_mode'], after=False), delta['changes'])
        self.assertIn('新 数据.csv', str(delta))
        self.assertNotIn('sha256', str(delta))

    def test_diff_ignores_format_and_reports_opaque_change(self):
        copy = XML.replace("'extra': b'abc'", "'extra':   b'abc'").replace('<!--inside-->', '')
        self.out.write_text(copy, encoding='utf-8')
        self.assertFalse(self.cli('diff', self.file, self.out)['changed'])
        self.out.write_text(copy.replace('not/base64', 'different'), encoding='utf-8')
        changes = self.cli('diff', self.file, self.out)['changes']
        self.assertEqual([c['path'] for c in changes], [['nodes', '1', 'sha256']])

    def test_multi_input_order_only_within_same_sink_and_port(self):
        root = ET.fromstring(LITERAL_XML)
        for uid, kind in [('3', 'model.owtree.OWTreeLearner'), ('4', 'model.owrandomforest.OWRandomForest'),
                          ('6', 'evaluate.owtestandscore.OWTestAndScore')]:
            ET.SubElement(root.find('nodes'), 'node', id=uid, qualified_name='Orange.widgets.' + kind)
        links = root.find('links')
        for lid, src, dst, output, inp in [('1', '0', '1', 'data', 'data'),
                                           ('5', '0', '6', 'data', 'train_data'),
                                           ('6', '3', '6', 'learner', 'learner'),
                                           ('7', '4', '6', 'learner', 'learner')]:
            ET.SubElement(links, 'link', id=lid, source_node_id=src, sink_node_id=dst,
                          source_channel_id=output, sink_channel_id=inp, enabled='true')
        links[-1].attrib.pop('sink_channel_id')
        links[-1].set('sink_channel', 'Learner')
        tree = ET.ElementTree(root)
        tree.write(self.file)
        root.find('nodes')[:] = list(reversed(root.find('nodes')))
        table, data, tree_model, forest = links
        links[:] = [tree_model, data, forest, table]
        tree.write(self.out)
        self.assertEqual(self.cli('diff', self.file, self.out), dict(changed=False, changes=[]))
        links[:] = [forest, data, tree_model, table]
        tree.write(self.out)
        change = dict(path=['input_order', '6', 'learner'], before=['6', '7'], after=['7', '6'])
        self.assertEqual(self.cli('diff', self.file, self.out), dict(changed=True, changes=[change]))
        links.remove(forest)
        tree.write(self.out)
        self.assertEqual([c['path'] for c in self.cli('diff', self.file, self.out)['changes']], [['links', '7']])

    def test_zero_version_edit_matches_gate(self):
        self.file.write_text(LITERAL_XML, encoding='utf-8')
        for version in (1, False, -1):
            error = self.patch(dict(op='set_params', id=1, params={'__version__': version}), status=1)
            self.assertEqual(error['code'], 'version')
        self.patch(LINK, dict(op='set_params', id=1, params={'auto_commit': True}))
        params = self.cli('inspect', self.out)['nodes'][1]['params']
        self.assertEqual(params, {'__version__': 0, 'auto_commit': True})
        self.assertIs(type(params['__version__']), int)
        result = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'gate_ows.py'), self.out],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_fixed_version_cannot_be_zero(self):
        for kind in (CSV, 'Orange.widgets.model.owtree.OWTreeLearner', 'Orange.widgets.model.owtree.OWTree'):
            self.file.write_text(LITERAL_XML.replace(TABLE, kind), encoding='utf-8')
            error = self.patch(dict(op='set_params', id=1, params={'max_depth': 4}), status=1)
            self.assertEqual(error['code'], 'version')
            self.assertFalse(self.out.exists())

    def test_add_remove_and_layout(self):
        self.patch(dict(op='remove_link', id='l'), LINK, dict(op='remove_node', id=1),
                   dict(op='add_node', id='table', qualified_name=TABLE, params={'__version__': 1}),
                   dict(LINK, id='new', sink_node_id='table'), dict(op='auto_layout'))
        root = ET.parse(self.out)
        self.assertFalse(root.findall('.//window_state'))
        self.assertEqual([p.get('node_id') for p in root.findall('node_properties/properties')], ['0', 'table'])
        report = self.cli('inspect', self.out)
        self.assertEqual([link['id'] for link in report['links']], ['new'])
        self.assertLess(report['nodes'][0]['position'][0], report['nodes'][1]['position'][0])

    def test_invalid_operations_leave_nothing(self):
        for op, code in [
            (dict(op='remove_link', id='bad'), 'reference'),
            (dict(op='remove_node', id=8), 'reference'),
            (dict(op='set_params', id=1, params={'__version__': 1}), 'opaque'),
            (dict(op='set_params', id=0, params={'__version__': 4}), 'version'),
            (dict(op='add_node', id='n', qualified_name=TABLE, params={'test': 1}), 'version'),
            (dict(op='add_node', id='n', qualified_name=CSV, params={'__version__': 1}), 'version'),
            (dict(op='add_node', id=1, qualified_name=TABLE), 'id'),
            (dict(op='move_node', id=0, position=[True, 0]), 'position'),
            (dict(op='auto_layout', typo=1), 'operation'),
            (dict(LINK, id='broken', sink_node_id='absent'), 'reference'),
            (dict(LINK, id='duplicate'), 'link'),
            (dict(LINK, id='alias', source_channel_id='data', sink_channel_id='data'), 'link'),
            (dict(LINK, id='reverse', source_node_id=1, sink_node_id=0), 'cycle'),
            (dict(op='replace_csv', id=0, path='data.csv', index=-1), 'csv'),
            *((dict(op='replace_csv', id=0, path=path), 'csv') for path in
              ('missing.csv', '../data.csv', 'C:\\private.csv', str(self.base / 'data.csv'))),
        ]:
            with self.subTest(op=op):
                err = self.patch(dict(op='auto_layout'), op, status=1)
                self.assertEqual(err['code'], code, err)
                self.assertFalse(self.out.exists())
                self.assertFalse(list(self.base.glob('.ows-*')))
                self.assertEqual(self.file.read_text(encoding='utf-8'), XML)

    def test_csv_is_relative_to_destination(self):
        self.out = self.base / 'other' / 'out.ows'
        self.out.parent.mkdir()
        action = dict(op='move_node', id=1, position=[50, 60])
        self.assertEqual(self.patch(action, status=1)['code'], 'csv')
        self.out.with_name('data.csv').symlink_to(self.base / 'data.csv')
        self.assertEqual(self.patch(action, status=1)['code'], 'csv')
        self.assertFalse(self.out.exists())

    def test_bad_input_and_structured_errors(self):
        self.assertEqual(self.cli('patch', status=2)['code'], 'usage')
        for old, new in [('node_id="1" format', 'node_id="9" format'),
                         ('sink_node_id="1"', 'sink_node_id="9"'),
                         ('<node id="1"', '<node id="0"'),
                         ('<window_state node_id="1"', '<window_state node_id="9"'),
                         ("b'abc'", "__import__('sys').exit(5)"), ('</scheme>', '')]:
            with self.subTest(old=old):
                self.file.write_text(XML.replace(old, new), encoding='utf-8')
                self.cli('inspect', self.file, '--out', self.out, status=1)
                self.assertFalse(self.out.exists())

    def test_no_clobber(self):
        self.cli('inspect', self.file, '--out', self.out)
        original = self.out.read_bytes()
        self.assertIn('nodes', json.loads(original))
        self.assertEqual(self.patch(dict(op='auto_layout'), status=1)['code'], 'exists')
        self.cli('diff', self.file, self.file, '--out', self.out, status=1)
        self.cli('patch', self.file, '--ops', self.ops, '--out', self.file, status=1)
        self.assertEqual(self.out.read_bytes(), original)
        self.assertEqual(self.file.read_text(encoding='utf-8'), XML)
        dangling = self.base / 'dangling'
        dangling.symlink_to(self.base / 'absent')
        self.cli('inspect', self.file, '--out', dangling, status=1)
        self.assertTrue(dangling.is_symlink())
        self.assertFalse(dangling.exists())

    @unittest.skipUnless(ORANGE, '需要 Orange registry')
    def test_registry_rejects_unknown_port(self):
        error = self.patch(dict(op='remove_link', id='l'), dict(LINK, sink_channel_id='missing'),
                           registry=True, status=1)
        self.assertEqual(error['code'], 'channel')
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(ORANGE, '需要 Orange 原生 Scheme')
    def test_native_load_id_only_link(self):
        self.file.write_text(LITERAL_XML, encoding='utf-8')
        self.patch(dict(op='add_link', id='0', source_node_id=0, sink_node_id=1,
                        source_channel_id='data', sink_channel_id='data'))
        link = ET.parse(self.out).find('links/link')
        self.assertNotIn('source_channel', link.attrib)
        self.assertNotIn('sink_channel', link.attrib)
        # Isolate Qt state. This fixture contains no user content or pickle blocks.
        check = '''
import json, sys
from AnyQt.QtWidgets import QApplication
from Orange.canvas import config as orange
from orangecanvas import config
from orangecanvas.registry import WidgetRegistry
from orangecanvas.scheme import Scheme
app = QApplication([])
cfg = orange.Config()
config.set_default(cfg)
config.init()
registry = WidgetRegistry()
cfg.widget_discovery(registry).run(cfg.widgets_entry_points())
scheme = Scheme()
with open(sys.argv[1], 'rb') as stream:
    scheme.load_from(stream, registry=registry)
print(json.dumps([[l.source_node.title, l.source_channel.id, l.sink_node.title, l.sink_channel.id,
                   l.enabled] for l in scheme.links]))
'''
        result = subprocess.run([sys.executable, '-B', '-c', check, self.out], capture_output=True,
                                text=True, env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout), [['File', 'data', 'Table', 'data', True]])

    @unittest.skipUnless(SAMPLE, '设置 ORANGE_EDITOR_SAMPLE 后验证生成器样本')
    def test_generated_sample(self):
        original = Path(SAMPLE).read_bytes()
        info = self.cli('inspect', SAMPLE)
        self.assertEqual((len(info['nodes']), len(info['links'])), (8, 9))
        guide = (SCRIPTS.parent / 'references' / 'editing.md').read_text(encoding='utf-8')
        ops = json.loads(guide.split('```json\n', 1)[1].split('```', 1)[0])
        self.patch(*ops, source=SAMPLE, registry=bool(ORANGE))
        delta = self.cli('diff', SAMPLE, self.out)
        self.assertIn(dict(path=['nodes', '3', 'params', 'max_depth'], before=3, after=4), delta['changes'])
        saved = self.cli('inspect', self.out)
        self.assertEqual(saved['data_sources'][0]['path']['relpath'], '替换.csv')
        self.assertEqual((len(saved['nodes']), len(saved['links'])), (8, 9))
        positions = {node['id']: node['position'] for node in saved['nodes']}
        self.assertEqual(positions['4'], [600, 470])
        self.assertEqual(positions['8'], [600, 620])
        self.assertEqual(Path(SAMPLE).read_bytes(), original)
        self.assertNotIn('sha256', str(delta))


if __name__ == '__main__':
    unittest.main()
