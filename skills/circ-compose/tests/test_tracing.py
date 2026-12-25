import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]


class TracingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def cli(self, *args, rows=None, status=0):
        cmd = [sys.executable, '-B', ROOT / 'scripts/circq', *args]
        if rows is not None:
            path = self.work / 'rows.json'
            path.write_text(json.dumps(rows))
            cmd.extend(['--steps', path])
        proc = subprocess.run(cmd, cwd=self.work, capture_output=True, text=True, timeout=150)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        if status:
            self.assertFalse(proc.stdout)
            return proc.stderr
        return json.loads(proc.stdout)

    def test_old_combinational_feedback_reopens_then_oscillates(self):
        source = ROOT / 'tests/fixtures/loop.circ'
        before = source.read_bytes()
        report = self.cli('verify', source)
        self.assertEqual((report['native'], report['simulation']), ('reopened', 'unchecked'))
        error = self.cli('simulate', source, rows=[{'in': {'Clock': 0}}], status=1)
        self.assertIn('Oscillation at row 1', error)
        self.assertEqual(before, source.read_bytes())

    def test_trace_distinguishes_instances_and_local_simulation(self):
        child = dict(inputs={'D': 1}, outputs={'Y': {'width': 1, 'from': 'inv.out'}},
                     instances=[{'id': 'inv', 'type': 'NOT', 'in': {'in': 'D'}}])
        top = dict(inputs={'A': 1, 'B': 1},
                   outputs={k: {'width': 1, 'from': f'u{k}.Y'} for k in 'LR'},
                   instances=[{'id': f'u{k}', 'circuit': 'Cell', 'in': {'D': 'A'}} for k in 'LR'])
        spec = self.work / 'fault.json'
        spec.write_text(json.dumps({'design': dict(kind='circuit', main='Top', circuits=dict(Top=top, Cell=child))}))
        source = self.work / 'pair.circ'
        self.cli('compose', spec, '-o', source)
        before = source.read_bytes()
        local = self.cli('simulate', source, '--circuit', 'Cell',
                         rows=[{'in': {'D': d}, 'expect': {'Y': 1-d}} for d in (0, 1)])
        self.assertEqual((local['main'], local['testedCircuit'], local['assertions']), ('Top', 'Cell', 2))
        failure = json.loads(self.cli('simulate', source, '--circuit', 'Cell', status=1,
                                     rows=[{'in': {'D': d}, 'expect': {'Y': 1}} for d in (0, 1)]))
        self.assertEqual(failure['firstFailure']['step'], 2)
        rows = [{'in': {'A': 0, 'B': 1}, 'expect': {'L': 1, 'R': 0}}]
        report = json.loads(self.cli('trace', source, '--output', 'R', rows=rows, status=1))
        self.assertEqual(report['trace'][0]['actual'], {'L': 1, 'R': 1})
        graph = report['upstream']
        nets = graph['networks']
        right = nets[graph['start']]['drivers'][0]
        self.assertEqual((right['component'], right['port']), ('Cell', 'Y'))
        inv = nets[right['childOutput']]['drivers'][0]
        pin = nets[inv['inputs']['in']['network']]['drivers'][0]
        self.assertEqual((pin['label'], nets[pin['parentInput']]['drivers'][0]['label']), ('D', 'A'))
        paths = {c.get('loc') for c in ET.fromstring(before).findall("circuit[@name='Top']/comp[@name='Cell']")}
        left, = paths - {right['path']}
        self.assertTrue(inv['path'].startswith(right['path'] + '/'))
        observed = self.cli('probe', source, '--watch', left + '/D', '--watch', right['path'] + '/D',
                            rows=[{'in': row['in']} for row in rows])
        self.assertEqual(observed['simulation'], 'unchecked')
        self.assertEqual(observed['trace'][0]['probes'], {p + '/D': 0 for p in paths})
        self.assertEqual(source.read_bytes(), before)
