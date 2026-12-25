import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples'


class CliTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def cli(self, *args, status=0):
        proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/circq', *args], cwd=self.work,
                              text=True, capture_output=True, timeout=180)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        if status:
            self.assertFalse(proc.stdout)
            return proc.stderr
        return json.loads(proc.stdout)

    def write(self, name, data):
        path = self.work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_examples(self):
        for kind, expected in [('xor', 4), ('adder', 8), ('counter', 9), ('ram', 11)]:
            with self.subTest(kind=kind):
                spec = EXAMPLES / f'{kind}.json'
                output = self.work / f'{kind}.circ'
                png = self.work / f'{kind}.png'
                result = self.cli('compose', spec, '-o', output, '--png', png)
                self.assertEqual(result['native'], 'reopened')
                self.assertEqual(result['simulation'], 'passed')
                self.assertEqual(result['assertions'], expected)
                self.assertEqual(result['steps'], len(json.loads(spec.read_text())['steps']))
                self.assertEqual(png.read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
                circuits = self.cli('inspect', output)['circuits']
                self.assertEqual(circuits, result['circuits'])
                if kind == 'ram':
                    top = circuits['Memory']
                    self.assertEqual(circuits['Bank']['components']['RAM'], 2)
                    for component in ('Bank', 'Controlled Buffer', 'Tunnel'):
                        self.assertEqual(top['components'][component], 4)
                    self.assertEqual([p for p in top['pins'] if p[1] == 'out'], [['Dout', 'out', 8]])
                    report = self.cli('verify', output, '--png', 'bank.png', '--circuit', 'Bank')
                    self.assertEqual(report['rendered'], 'Bank')
                    self.assertEqual(report['simulation'], 'unchecked')

    def test_failure_never_publishes(self):
        spec = json.loads((EXAMPLES / 'xor.json').read_text())
        spec['steps'][1]['expect']['Y'] = 0
        manifest = self.write('bad.json', spec)
        args = ('compose', manifest, '-o', 'out.circ', '--png', 'out.png')
        self.assertIn('Y expected 0, got 1', self.cli(*args, status=1))
        self.assertFalse((self.work / 'out.circ').exists())
        self.assertFalse((self.work / 'out.png').exists())
        old = self.work / 'out.png'
        old.write_bytes(b'old')
        self.assertIn('choose a new', self.cli(*args, status=1))
        self.assertEqual(old.read_bytes(), b'old')
        self.assertFalse((self.work / 'out.circ').exists())

    def test_source_roundtrip_and_wrong_width(self):
        raw = self.work / 'inputs' / 'gate.circ'
        self.cli('compose', EXAMPLES / 'xor.json', '-o', raw)
        original = raw.read_bytes()
        manifest = self.write('inputs/from-file.json', {'design': {'kind': 'source', 'file': raw.name}})
        self.assertEqual(self.cli('compose', manifest, '-o', 'copy.circ')['simulation'], 'unchecked')
        steps = self.write('rows.json', json.loads((EXAMPLES / 'xor.json').read_text())['steps'])
        self.assertEqual(self.cli('verify', 'copy.circ', '--steps', steps)['assertions'], 4)
        self.assertIn('choose a new', self.cli('compose', manifest, '-o', raw, status=1))
        self.assertEqual(raw.read_bytes(), original)
        root = ET.fromstring(original)
        pin = root.find("./circuit/comp[@name='Pin']/a[@val='Y']/..")
        ET.SubElement(pin, 'a', name='width', val='2')
        ET.ElementTree(root).write(self.work / 'wrong.circ', encoding='utf-8')
        self.assertIn('Width mismatch', self.cli('verify', 'wrong.circ', status=1))

    def test_invalid_spec(self):
        spec = json.loads((EXAMPLES / 'xor.json').read_text())
        spec['steps'][0]['in']['A'] = True
        bad = self.write('invalid.json', spec)
        self.assertIn('integer', self.cli('compose', bad, '-o', 'invalid.circ', status=1))
        bad.write_text('{"design":{}, "design":{}}')
        self.assertIn('duplicate JSON key', self.cli('compose', bad, '-o', 'invalid.circ', status=1))
        self.assertFalse((self.work / 'invalid.circ').exists())

    def test_trace_and_unasserted_outputs(self):
        self.cli('compose', EXAMPLES / 'adder.json', '-o', 'adder.circ')
        inputs = {'A': 15, 'B': 0, 'Cin': 1}
        rows = [{'in': inputs}, {'in': inputs, 'expect': {'S': 1}}, {'in': inputs, 'expect': {'S': 2}}]
        args = ('simulate', 'adder.circ', '--steps', 'rows.json')
        self.write('rows.json', rows)
        report = json.loads(self.cli(*args, status=1))
        self.assertEqual(report['firstFailure']['step'], 2)
        self.assertEqual(report['simulation'], 'failed')
        self.assertEqual(report['coverage']['unasserted'], ['Cout'])
        self.assertEqual(report['coverage']['distinctInputs'], 1)
        self.assertEqual(len(report['trace']), 3)
        for step, row in zip(report['trace'], rows):
            self.assertEqual(step['actual'], {'S': 0, 'Cout': 1})
            self.assertEqual(step['in'], inputs)
            self.assertEqual(step['expect'], row.get('expect', {}))
        self.write('rows.json', rows[:1])
        observed = self.cli(*args)
        self.assertEqual(observed['simulation'], 'unchecked')
        self.assertIsNone(observed['firstFailure'])
        self.assertIn('at least one', self.cli('verify', 'adder.circ', '--steps', 'rows.json', status=1))
        lint = self.cli('lint', 'adder.circ')
        self.assertEqual(lint['connectivity'], 'passed')
        for key in ('native', 'simulation', 'visual'):
            self.assertEqual(lint[key], 'unchecked')
        self.assertEqual(lint['coverage']['unasserted'], ['Cout', 'S'])
        self.assertEqual(lint['compatibility']['gui'], 'unchecked')

    def test_export_all_render_and_replay(self):
        spec = EXAMPLES / 'ram.json'
        self.cli('testgen', spec, '-o', 'rows.json')
        bundle = self.work / 'memory.zip'
        result = self.cli('export', spec, '--layout', 'auto', '--steps', 'rows.json', '-o', bundle)
        self.assertEqual(set(result['candidates']), {'array', 'datapath', 'hierarchical', 'layered'})
        for name, candidate in result['candidates'].items():
            self.assertEqual(candidate.get('assertions'), 340, (name, candidate))
            metrics = candidate['metrics']
            self.assertEqual(metrics['wireLength'], sum(c['wireLength'] for c in metrics['byCircuit'].values()))
            self.assertGreater(metrics['wireLength'], 0)
        best = min(c['score'] for c in result['candidates'].values())
        self.assertEqual(result['candidates'][result['selectedLayout']]['score'], best)
        self.assertLess(result['layout']['byCircuit']['Memory']['crossings'], 86)
        with ZipFile(bundle) as archive:
            self.assertIsNone(archive.testzip())
            self.assertEqual(set(archive.namelist()), {'report.json', 'manifest.json', 'rows.json',
                                                       'result.circ', *result['images'].values()})
            report = json.loads(archive.read('report.json'))
            self.assertEqual(report['assertions'], 340)
            self.assertEqual(report['images'].keys(), {'Bank', 'Memory'})
            self.assertEqual(json.loads(archive.read('manifest.json'))['steps'], json.loads(archive.read('rows.json')))
            for name in report['images'].values():
                self.assertTrue(archive.read(name).startswith(b'\x89PNG\r\n\x1a\n'))
            archive.extractall(self.work / 'replay')
        source = 'replay/result.circ'
        self.assertEqual(self.cli('verify', source, '--steps', 'replay/rows.json')['assertions'], 340)
        images = self.cli('render', source, '--all', '-o', 'layers')['images']
        self.assertEqual(images.keys(), {'Bank', 'Memory'})
        for path in images.values():
            self.assertTrue((self.work / path).is_file())
        self.assertEqual(self.cli('render', source, '--circuit', 'Bank', '-o', 'bank.png')['rendered'], 'Bank')
        self.assertIn('unknown circuit', self.cli('render', source, '--circuit', 'bogus', '-o', 'bad.png', status=1))
        self.assertFalse((self.work / 'bad.png').exists())

    def test_export_fresh_files_only(self):
        spec = EXAMPLES / 'xor.json'
        self.cli('compose', spec, '-o', 'original.circ', '--png', 'old.png')
        result = self.cli('export', 'original.circ', '--images', 'none', '-o', 'old.zip')
        self.assertEqual(result['simulation'], 'unchecked')
        old = self.work / 'old.zip'
        previous = old.read_bytes()
        with ZipFile(old) as archive:
            self.assertEqual(set(archive.namelist()), {'result.circ', 'manifest.json', 'report.json'})
            self.assertEqual(json.loads(archive.read('manifest.json'))['design']['file'], 'result.circ')
            archive.extractall(self.work / 'old')
        self.assertTrue(self.cli('validate', 'old/manifest.json')['valid'])
        self.assertIn('choose a new', self.cli('export', spec, '-o', old, status=1))
        rows = self.write('wrong.json', [{'in': {'A': 0, 'B': 0}, 'expect': {'Y': 1}}])
        self.assertIn('Y expected 1, got 0', self.cli('export', spec, '-o', 'new.zip', '--steps', rows, status=1))
        self.assertFalse((self.work / 'new.zip').exists())
        self.assertEqual(old.read_bytes(), previous)
