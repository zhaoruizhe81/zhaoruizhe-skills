import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import coverage_report
import verification


GOALS = {'branches': {'add': {'when': {'Sel': 0}, 'outputs': ['Y']},
                      'and': {'when': {'Sel': 1}, 'outputs': ['Y']}}}


def alu_row(a, b, sel):
    result = (a + b) & 15 if sel == 0 else a & b
    return {'in': {'A': a, 'B': b, 'Sel': sel}, 'expect': {'Y': result}}


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        verification.tools()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)

    def write(self, name, data):
        path = self.work / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def cli(self, *args, status=0):
        run = subprocess.run([sys.executable, '-B', ROOT / 'scripts/circq', *args], cwd=self.work,
                             text=True, capture_output=True, timeout=180)
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        if status:
            self.assertFalse(run.stdout)
        return json.loads(run.stderr if status else run.stdout)

    def test_alu_fault_and_exhaustive_replay(self):
        example = ROOT / 'examples/alu4.json'
        spec = verification.load(example)
        add_only = [alu_row(5, 3, 0), alu_row(10, 12, 0)]
        spec['steps'] = add_only
        good = self.work / 'good.circ'
        bad = self.work / 'bad.circ'
        goals = self.write('goals.json', GOALS)
        normal = self.cli('compose', self.write('good.json', spec), '-o', good, '--coverage', goals)
        cells = spec['design']['circuits']['ALU4']['instances']
        next(cell for cell in cells if cell['id'] == 'pick')['in']['sel'] = 0
        mutant = self.cli('compose', self.write('bad.json', spec), '-o', bad, '--coverage', goals)
        for report, unused in [(normal, []), (mutant, ['Sel'])]:
            self.assertEqual(report['native'], 'reopened')
            self.assertEqual(report['simulation'], 'passed')
            self.assertEqual(report['coverageGoals'], GOALS)
            coverage = report['coverage']
            self.assertEqual(coverage['inputConnectivity'], 'measured')
            self.assertEqual(coverage['unconnectedInputs'], unused)
            self.assertEqual(coverage['untoggledBits'], {'Sel': [0]})
            self.assertEqual(coverage['uncoveredBranches'], ['and'])
            self.assertEqual(coverage['branchHits'], {'add': 2, 'and': 0})

        case = self.write('case.json', [alu_row(5, 3, 1)])
        failed = self.cli('simulate', bad, '--steps', case, status=1)
        self.assertEqual(failed['firstFailure']['step'], 1)
        self.assertEqual(failed['trace'][0]['expect'], {'Y': 1})
        self.assertEqual(failed['trace'][0]['actual'], {'Y': 8})
        self.assertEqual(failed['coverage']['unconnectedInputs'], ['Sel'])
        self.assertEqual(failed['coverage']['branchHits'], {})

        rows = [alu_row(a, b, sel) for a in range(16) for b in range(16) for sel in (0, 1)]
        vectors = self.write('rows.json', rows)
        passed = self.cli('verify', good, '--steps', vectors, '--coverage', goals)
        self.assertEqual(passed['simulation'], 'passed')
        self.assertEqual(passed['assertions'], 512)
        coverage = passed['coverage']
        self.assertEqual(coverage['distinctInputs'], 512)
        self.assertEqual(coverage['branchHits'], {'add': 256, 'and': 256})
        self.assertEqual(coverage['uncoveredBranches'], [])
        self.assertEqual(coverage['untoggledBits'], {})
        failed = self.cli('simulate', bad, '--steps', vectors, '--coverage', goals, status=1)
        self.assertEqual(failed['steps'], 512)
        self.assertEqual(failed['firstFailure']['step'], 4)
        self.assertEqual(failed['trace'][3]['in'], {'A': 0, 'B': 1, 'Sel': 1})
        self.assertEqual(failed['trace'][3]['expect'], {'Y': 0})
        self.assertEqual(failed['trace'][3]['actual'], {'Y': 1})
        self.assertEqual(failed['coverage']['unconnectedInputs'], ['Sel'])
        self.assertEqual(failed['coverage']['branchHits'], coverage['branchHits'])
        self.assertEqual(failed['coverage']['untoggledBits'], {})

    def test_selected_circuit_tunnels_and_fixed_inputs(self):
        path = self.work / 'local.circ'
        path.write_text('''<project source="3.9.0"><lib name="7" desc="#Wiring"/><main name="Top"/>
          <circuit name="Top"><comp lib="7" name="Pin" loc="(10,10)"><a name="label" val="A"/></comp></circuit>
          <circuit name="Local">
            <comp lib="7" name="Pin" loc="(10,10)"><a name="label" val="A"/><a name="width" val="4"/></comp>
            <comp lib="7" name="Pin" loc="(10,60)"><a name="label" val="Sel"/></comp>
            <comp lib="7" name="Tunnel" loc="(90,10)"><a name="label" val="net"/><a name="width" val="4"/></comp>
            <comp lib="7" name="Tunnel" loc="(20,100)"><a name="label" val="net"/><a name="width" val="4"/></comp>
            <comp lib="7" name="Pin" loc="(90,100)"><a name="label" val="Y"/><a name="output" val="true"/><a name="width" val="4"/></comp>
            <comp lib="7" name="Pin" loc="(90,120)"><a name="label" val="Z"/><a name="output" val="true"/><a name="width" val="4"/></comp>
            <wire from="(10,10)" to="(90,10)"/><wire from="(20,100)" to="(90,100)"/>
            <wire from="(90,100)" to="(90,120)"/>
          </circuit></project>''', encoding='utf-8')
        pins = verification.read_project(path)['circuits']['Local']['pins']
        goals = {'fixedInputs': {'Sel': {'value': 0, 'reason': 'reserved'}},
                 'branches': {'both': {'when': {'A': 3}, 'outputs': ['Y', 'Z']},
                              'observe': {'when': {'A': 1}}, 'any': {'when': {'Sel': 0, 'A': 3}}}}
        steps = [{'in': {'A': 3, 'Sel': 0}, 'expect': {'Y': 3}}, {'in': {'A': 1, 'Sel': 0}},
                 {'in': {'A': 3, 'Sel': 0}, 'expect': {'Z': 3}}]
        result = coverage_report.analyze(path, 'Local', steps, pins, goals)
        self.assertEqual(result['unconnectedInputs'], ['Sel'])
        self.assertEqual(result['untoggledBits'], {'Sel': [0], 'A': [0, 2, 3]})
        self.assertEqual(result['fixedInputs'], goals['fixedInputs'])
        self.assertEqual(result['branchHits'], {'both': 0, 'observe': 0, 'any': 2})
        empty = coverage_report.analyze(path, 'Local', None, pins, goals)
        self.assertEqual(empty['unconnectedInputs'], ['Sel'])
        self.assertEqual(empty['untoggledBits'], {})
        self.assertEqual(empty['uncoveredBranches'], ['any', 'both', 'observe'])
        steps[1]['in']['Sel'] = 1
        with self.assertRaisesRegex(ValueError, r'step 2: fixedInputs.Sel'):
            coverage_report.analyze(path, 'Local', steps, pins, goals)

    def test_invalid_goals(self):
        pins = [('Sel', 'in', 1), ('Y', 'out', 4)]
        invalid = [[], {'branch': {}}, {'branches': []}, {'fixedInputs': {'Y': {}}},
                   {'fixedInputs': {'Sel': {'value': 0, 'reason': ' '}}},
                   {'fixedInputs': {'Sel': {'value': 2, 'reason': 'reserved'}}}]
        for branch in [{'when': {}}, {'when': {'Y': 0}}, {'when': {'Sel': True}}, {'when': {'Sel': 2}},
                       *[{'when': {'Sel': 0}, 'outputs': v} for v in ([], 'Y', ['Sel'], ['Y', 'Y'])]]:
            invalid.append({'branches': {'bad': branch}})
        for goals in invalid:
            with self.subTest(goals=goals), self.assertRaises(ValueError):
                coverage_report.analyze(self.work / 'unused.circ', 'Local', None, pins, goals)
