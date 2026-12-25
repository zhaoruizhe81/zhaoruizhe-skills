import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import generic


def alu():
    return json.loads((ROOT / 'examples/alu4.json').read_text(encoding='utf-8'))


def design(inputs, outputs, instances, **kwargs):
    top = dict(inputs=inputs, outputs={k: {'from': s, 'width': w} for k, (s, w) in outputs.items()},
               instances=instances, **kwargs)
    return {'kind': 'circuit', 'main': 'Top', 'circuits': {'Top': top}}


def cell(label, kind, pins, **kwargs):
    return {'id': label, 'type': kind, 'in': pins, **kwargs}


def hierarchy():
    top = design({'D': 4}, {'Y': ('pack.comb', 2), 'Upper': ('cut.s1', 2)}, [
        cell('pack', 'Merge', {'s1': 'bit1.Q', 's0': 'bit0.Q'}, widths=[1, 1]),
        {'id': 'bit{i}', 'repeat': 2, 'circuit': 'Bit', 'in': {'A': 'pair[{i}]'}},
        cell('cut', 'Splitter', {'comb': 'D'}, widths=[2, 2]),
    ], nets={'pair': 'window[1:0]', 'window': 'D[2:1]'})
    top['circuits']['Bit'] = design({'A': 1}, {'Q': ('flip.out', 1)}, [
        cell('flip', 'NOT', {'in': 'A'})])['circuits']['Top']
    return top


class ValidationTests(unittest.TestCase):
    def test_no_toolkit_and_serializable(self):
        proc = subprocess.run([sys.executable, '-BS', '-c',
                               'import json,sys,generic; print(json.dumps(generic.validate(json.load(sys.stdin)))); '
                               'assert "logisim" not in sys.modules'], cwd=ROOT / 'scripts',
                              input=json.dumps(alu()['design']), text=True, capture_output=True, check=True)
        summary = json.loads(proc.stdout)
        self.assertEqual(summary['version'], '3.9.0')
        self.assertEqual(summary['pins'], [['A', 'in', 4], ['B', 'in', 4], ['Sel', 'in', 1], ['Y', 'out', 4]])
        self.assertEqual(summary['circuits']['ALU4']['nets'], {'sum': 4, 'mask': 4})
        self.assertEqual(generic.validate(hierarchy())['circuits']['Top']['instances'], 4)

    def test_invalid_connections(self):
        for expected, change in [
            ('unknown input ports.*select', lambda b: b['instances'][2]['in'].update(select='Sel')),
            ('missing input ports.*cin', lambda b: b['instances'][0]['in'].pop('cin')),
            ('unknown output port.*add.bad', lambda b: b['nets'].update(sum='add.bad')),
            ('unknown signal.*S1', lambda b: b['instances'][2]['in'].update(sel='S1')),
            ('duplicate instance.*add', lambda b: b['instances'].append(b['instances'][0])),
            ('ALU4.pick.sel: width mismatch', lambda b: b['instances'][2]['in'].update(sel='A')),
            ('ALU4.Y: width mismatch', lambda b: b['outputs']['Y'].update(width=1)),
            ('slice.*outside', lambda b: b['nets'].update(mask='A[4:1]')),
            ('slice.*reversed', lambda b: b['nets'].update(mask='A[0:3]')),
            ('recursive net', lambda b: b['nets'].update(mask='sum', sum='mask')),
            ('combinational cycle', lambda b: b['nets'].update(mask='pick.out')),
            ('duplicate pin', lambda b: b['inputs'].update(y=1)),
            ('integer', lambda b: b['inputs'].update(A=True)),
            ('integer', lambda b: b['instances'][0]['in'].update(cin=2)),
            ('power of two', lambda b: b['instances'][2].update(inputs=3)),
            ('unknown fields', lambda b: b['instances'][2].update(typo=1)),
            ('unknown component', lambda b: b['instances'][2].update(type='Bogus')),
        ]:
            with self.subTest(expected=expected):
                d = alu()['design']
                change(d['circuits']['ALU4'])
                with self.assertRaisesRegex(ValueError, expected):
                    generic.validate(d)

    def test_hierarchy_errors(self):
        for expected, change in [
            ('recursive circuit.*Top.*Bit|recursive circuit.*Bit.*Top',
             lambda t, b: b.update(instances=[{'id': 'nested', 'circuit': 'Top', 'in': {}}])),
            ('duplicate instance', lambda t, b: t['instances'][1].update(id='bit')),
            ('unknown circuit', lambda t, b: t['instances'][1].update(circuit='Lost')),
            ('bit0.*unknown input ports', lambda t, b: t['instances'][1]['in'].update(B=1)),
            ('unknown output port', lambda t, b: t['instances'][0]['in'].update(s0='bit1.A')),
            ('slice.*outside', lambda t, b: t['nets'].update(pair='window[2:1]')),
        ]:
            with self.subTest(expected=expected):
                d = hierarchy()
                change(d['circuits']['Top'], d['circuits']['Bit'])
                with self.assertRaisesRegex(ValueError, expected):
                    generic.validate(d)

    def test_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('optional jsonschema not installed')
        schema = json.loads((ROOT / 'schemas/manifest.schema.json').read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        for path in (ROOT / 'examples').glob('*.json'):
            spec = json.loads(path.read_text(encoding='utf-8'))
            if 'design' in spec:
                validator.validate(spec)
        validator.validate({'design': hierarchy()})
        validator.validate({'design': {'kind': 'source', 'file': 'top.circ'}})
        spec = alu()
        spec['design']['circuits']['ALU4']['instances'][0]['typo'] = 1
        self.assertFalse(validator.is_valid(spec))


class NativeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)

    def cli(self, *args, status=0):
        proc = subprocess.run([sys.executable, '-B', ROOT / 'scripts/circq', *args], cwd=self.work,
                              text=True, capture_output=True, timeout=180)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        return json.loads(proc.stdout) if not status else proc.stderr

    def compose(self, d, rows):
        path = self.work / 'case.json'
        path.write_text(json.dumps({'design': d, 'steps': rows}), encoding='utf-8')
        result = self.cli('compose', path, '-o', 'out.circ')
        self.assertEqual(result['native'], 'reopened')
        self.assertEqual(result['simulation'], 'passed')
        self.assertEqual(result['assertions'], sum(len(row.get('expect', {})) for row in rows))
        return result['circuits']['Top']['components']

    def test_cli_alu_and_exhaustive_verify(self):
        example = ROOT / 'examples/alu4.json'
        self.assertEqual(self.cli('validate', example)['pins'], generic.validate(alu()['design'])['pins'])
        report = self.cli('compose', example, '-o', 'alu.circ', '--png', 'alu.png')
        self.assertEqual(report['assertions'], len(alu()['steps']))
        self.assertEqual(report['rendered'], 'ALU4')
        self.assertEqual((self.work / 'alu.png').read_bytes()[:8], b'\x89PNG\r\n\x1a\n')
        rows = [{'in': {'A': a, 'B': b, 'Sel': sel}, 'expect': {'Y': a & b if sel else (a + b) % 16}}
                for a in range(16) for b in range(16) for sel in (0, 1)]
        (self.work / 'rows.json').write_text(json.dumps(rows), encoding='utf-8')
        report = self.cli('verify', 'alu.circ', '--steps', 'rows.json')
        self.assertEqual(report['assertions'], 512)
        self.assertEqual(report['simulation'], 'passed')

    def test_cli_rejects_before_build(self):
        spec = alu()
        spec['design']['circuits']['ALU4']['outputs']['Y']['from'] = 'pick.bad'
        (self.work / 'bad.json').write_text(json.dumps(spec), encoding='utf-8')
        for args in [('validate', 'bad.json'), ('compose', 'bad.json', '-o', 'out.circ', '--png', 'out.png')]:
            self.assertIn('pick.bad', self.cli(*args, status=1))
        self.assertFalse((self.work / 'out.circ').exists())
        self.assertFalse((self.work / 'out.png').exists())

    def test_repeated_child_and_slices(self):
        rows = [{'in': {'D': d}, 'expect': {'Y': (~(d >> 1)) & 3, 'Upper': d >> 2}} for d in range(16)]
        components = self.compose(hierarchy(), rows)
        self.assertEqual(components['Bit'], 2)
        self.assertEqual(components['Splitter'], 3)

    def test_overlapping_unequal_slices(self):
        d = design({'D': 5}, {'A': ('D[3:1]', 3), 'B': ('D[3:0]', 4), 'C': ('D[4:3]', 2)}, [])
        self.compose(d, [{'in': {'D': n}, 'expect': {'A': (n >> 1) & 7, 'B': n & 15, 'C': n >> 3}}
                         for n in range(32)])

    def test_unequal_splitter_round_trip(self):
        d = design({'D': 4}, {'A': ('cut.s1', 3), 'B': ('cut.s0', 1), 'Y': ('pack.comb', 4)}, [
            cell('cut', 'Splitter', {'comb': 'D'}, widths=[1, 3]),
            cell('pack', 'Merge', {'s0': 'cut.s0', 's1': 'cut.s1'}, widths=[1, 3]),
        ])
        self.compose(d, [{'in': {'D': n}, 'expect': {'A': n >> 1, 'B': n & 1, 'Y': n}} for n in range(16)])

    def test_gates_and_four_way_mux(self):
        gates = ['AND', 'OR', 'XOR', 'NAND', 'NOR', 'XNOR']
        units = [cell(f'g{i}', kind, {'in0': 'A', 'in1': 'B'}) for i, kind in enumerate(gates)]
        units.extend([
            cell('buf', 'Buffer', {'in': 'B'}),
            cell('inv', 'TriStateNot', {'in': 'A', 'ctrl': 'B'}),
            cell('pick', 'MUX', dict(in0='A', in1='B', in2='g0.out', in3='g1.out', sel='Sel'), inputs=4),
        ])
        outputs = {f'Y{i}': (f'g{i}.out', 1) for i in range(len(gates))}
        outputs.update(Copy=('buf.out', 1), Inverted=('inv.out', 1), M=('pick.out', 1))
        rows = []
        for a in range(2):
            for b in range(2):
                for sel in range(4):
                    expected = dict(Y0=a & b, Y1=a | b, Y2=a ^ b, Y3=1 - (a & b), Y4=1 - (a | b),
                                    Y5=1 - (a ^ b), Copy=b, Inverted=1 - a if b else 'U',
                                    M=[a, b, a & b, a | b][sel])
                    rows.append({'in': dict(A=a, B=b, Sel=sel), 'expect': expected})
        self.compose(design({'A': 1, 'B': 1, 'Sel': 2}, outputs, units), rows)

    def test_ram_and_tristate(self):
        self.assertEqual(generic.COMPONENTS['RAM']['ports'],
                         dict(addr='p0', dout='p1', din='p2', oe='p3', we='p4', clk='p5'))
        d = design({'A': 2, 'D': 8, 'WE': 1, 'OE': 1, 'clk': 1}, {'Q': ('buf.out', 8)}, [
            cell('mem', 'RAM', dict(addr='A', din='D', we='WE', oe='OE', clk='clk'), addressBits=2, width=8),
            cell('buf', 'TriState', {'in': 'mem.dout', 'ctrl': 'OE'}, width=8)])
        rows = []
        for address, value in [(0, 165), (1, 7)]:
            for clk in (0, 1):
                rows.append({'in': dict(A=address, D=value, WE=1, OE=0, clk=clk), 'expect': {'Q': 'U' * 8}})
        for address, expected in [(0, 165), (1, 7), (0, 165)]:
            rows.append({'in': dict(A=address, D=99, WE=0, OE=1, clk=0), 'expect': {'Q': expected}})
        self.compose(d, rows)

    def test_register_feedback_and_control(self):
        d = design({'en': 1, 'clr': 1, 'clk': 1}, {'Q': ('state.out', 4)}, [
            cell('state', 'Register', {'in': 'add.out', 'clk': 'clk', 'en': 'en', 'clr': 'clr'}, width=4),
            cell('add', 'Adder', {'a': 'state.out', 'b': 1, 'cin': 0}, width=4)])
        self.compose(d, [{'in': dict(clk=clk, en=en, clr=clr), 'expect': {'Q': q}}
                         for clk, en, clr, q in [(0, 1, 1, 0), (0, 1, 0, 0), (1, 1, 0, 1),
                                                (0, 0, 0, 1), (1, 0, 0, 1), (1, 0, 1, 0)]])
