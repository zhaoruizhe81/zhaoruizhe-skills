import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = str(ROOT / 'scripts')
sys.path.insert(0, SCRIPTS)
from testgen import check_expressions, generate
sys.path.pop(0)


def setUpModule():
    # models.validate imports the pin-name guards lazily.
    sys.path.insert(0, SCRIPTS)
    unittest.addModuleCleanup(sys.path.remove, SCRIPTS)


def example(name):
    return json.loads((ROOT / 'examples' / f'{name}.json').read_text(encoding='utf-8'))['design']


class GeneratorTests(unittest.TestCase):
    def test_logic_precedence_constants_and_names(self):
        design = dict(kind='logic', name='gate', inputs=['A', 'Ab', 'X_2'], outputs={
            'Y': 'A | Ab ^ X_2 & ~A', 'Z': "(A + Ab)' X_2", 'W': 'not (A AND true) xor False'})
        rows = generate(design)
        self.assertEqual(len(rows), 8)
        for i, row in enumerate(rows):
            a, b, x = i // 4, i // 2 % 2, i % 2
            self.assertEqual(row['in'], dict(A=a, Ab=b, X_2=x))
            self.assertEqual(row['expect'], dict(Y=1 if a else b ^ x, Z=0 if a or b else x, W=1 - a))

    def test_expression_validation_does_not_enumerate(self):
        design = dict(kind='logic', name='many', inputs=[f'A{i}' for i in range(11)], outputs={'Y': 'A0'})
        check_expressions(design)
        with self.assertRaisesRegex(ValueError, '10 inputs'):
            generate(design)
        for expr in ('A', 'a0', 'A0 &', '()', '(A0', 'A0)', 'A0 ^ | A1', '2', 'A0 ~A1', 'A0; A1'):
            with self.subTest(expr=expr), self.assertRaisesRegex(ValueError, 'output Y'):
                check_expressions(dict(design, outputs={'Y': expr}))
        design.update(inputs=design['inputs'][:10], outputs={f'Y{i}': 'A0' for i in range(65)})
        with self.assertRaisesRegex(ValueError, '65536 assertions'):
            generate(design)

    def test_invalid_design(self):
        for design in (None, {}, {'kind': 'source', 'file': 'a.circ'}, {'kind': 'circuit'},
                       {'kind': 'adder', 'width': True}, {'kind': 'counter', 'width': 33},
                       dict(example('ram'), banks=3)):
            with self.subTest(design=design), self.assertRaises(ValueError):
                generate(design)

    def test_wide_templates_are_bounded(self):
        rows = generate(dict(kind='adder', width=32))
        self.assertLess(len(rows), 400)
        cases = {(r['in']['A'], r['in']['B'], r['in']['Cin']): r['expect'] for r in rows}
        self.assertEqual(cases[0xffffffff, 0, 1], {'S': 0, 'Cout': 1})
        for i in range(32):
            self.assertEqual(cases[1 << i, 1 << i, 0]['Cout'], int(i == 31))
            self.assertIn(((2 << i) - 1, 1, 0), cases)
        rows = generate(dict(kind='counter', width=32))
        self.assertLess(len(rows), 530)
        self.assertEqual(rows[-1]['expect'], {'Q': 256})
        rows = generate(dict(example('ram'), addressBits=16, chipWidth=8, lanes=4))
        self.assertLess(len(rows), 1024)

    def test_ram_aliases_and_data_lines(self):
        for width in (1, 8):
            with self.subTest(width=width):
                rows = generate(dict(example('ram'), addressBits=16, chipWidth=width, lanes=1))
                self.assertLess(len(rows), 1600)
                signatures = {}
                patterns = set()
                for row in rows:
                    pins = row['in']
                    if pins['WE'] or not pins['OE']:
                        self.assertEqual(row['expect']['Dout'], 'U' * width)
                    if pins['WE'] and pins['clk']:
                        if pins['OE']:
                            patterns.add(pins['Din'])
                        else:
                            signatures.setdefault(pins['A'], []).append(pins['Din'])
                self.assertEqual(len(set(map(tuple, signatures.values()))), len(signatures))
                self.assertTrue({0, 65535, 196608, 262143}.issubset(signatures))
                for bit in range(18):
                    address = 1 << bit
                    self.assertIn(address, signatures)
                    # A stuck-low address line must corrupt a later read, even at width 1.
                    memory = {}
                    for row in rows:
                        pins = row['in']
                        addr = pins['A'] & ~address
                        if pins['WE'] and pins['clk']:
                            memory[addr] = pins['Din']
                        if not pins['WE'] and pins['OE'] and memory[addr] != row['expect']['Dout']:
                            break
                    else:
                        self.fail(f'undetected stuck address bit {bit}')
                for bit in range(width):
                    self.assertIn(1 << bit, patterns)
                    self.assertIn(((1 << width) - 1) ^ (1 << bit), patterns)


class ReplayTests(unittest.TestCase):
    def replay(self, design, rows, assertions):
        with TemporaryDirectory() as tmp:
            def cli(*args):
                result = subprocess.run([sys.executable, '-B', ROOT / 'scripts/circq', *args], cwd=tmp,
                                        text=True, capture_output=True, timeout=180)
                self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
                return json.loads(result.stdout)

            (Path(tmp) / 'manifest.json').write_text(json.dumps({'design': design}), encoding='utf-8')
            summary = cli('testgen', 'manifest.json', '-o', 'rows.json')
            self.assertEqual(summary['steps'], len(rows))
            self.assertEqual(summary['assertions'], assertions)
            self.assertEqual(json.loads((Path(tmp) / 'rows.json').read_text(encoding='utf-8')), rows)
            cli('compose', 'manifest.json', '-o', 'test.circ')
            report = cli('verify', 'test.circ', '--steps', 'rows.json')
            self.assertEqual(report['native'], 'reopened')
            self.assertEqual(report['simulation'], 'passed')
            self.assertEqual(report['steps'], len(rows))
            self.assertEqual(report['assertions'], assertions)

    def test_four_bit_adder_exhaustive(self):
        design = dict(kind='adder', width=4)
        rows = generate(design)
        self.assertEqual(len(rows), 512)
        seen = set()
        for row in rows:
            a, b, cin = (row['in'][key] for key in ('A', 'B', 'Cin'))
            seen.add((a, b, cin))
            self.assertEqual(row['expect'], {'S': (a + b + cin) & 15, 'Cout': int(a + b + cin >= 16)})
        self.assertEqual(seen, {(a, b, c) for a in range(16) for b in range(16) for c in (0, 1)})
        self.replay(design, rows, 1024)

    def test_four_bit_counter_clear_hold_wrap(self):
        design = dict(kind='counter', width=4)
        rows = generate(design)
        cycles = []
        for setup, edge in zip(rows[::2], rows[1::2]):
            self.assertEqual(setup['in']['clk'], 0)
            self.assertEqual(edge['in'], dict(setup['in'], clk=1))
            cycles.append((setup.get('expect', {}).get('Q'), edge['in']['en'], edge['in']['clr'],
                           edge['expect']['Q']))
        self.assertIn((1, 0, 0, 1), cycles)
        self.assertIn((1, 1, 1, 0), cycles)
        self.assertEqual(cycles[-16:], [(q, 1, 0, (q + 1) % 16) for q in range(16)])
        self.replay(design, rows, len(rows) - 1)

    def test_logic(self):
        design = dict(example('xor'), outputs={'Y': 'A ^ B', 'C': 'A & B'})
        self.replay(design, generate(design), 8)

    def test_banked_ram(self):
        design = example('ram')
        rows = generate(design)
        self.replay(design, rows, len(rows))
