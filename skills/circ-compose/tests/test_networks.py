import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import generic


def body(inputs, outputs, instances, **nets):
    return dict(inputs=inputs, outputs={p: {'from': s, 'width': w} for p, (s, w) in outputs.items()},
                instances=instances, nets=nets)


def design(top, **children):
    return dict(kind='circuit', main='Top', circuits=dict(Top=top, **children))


def unit(name, kind, pins, **kwargs):
    return {'id': name, 'type': kind, 'in': pins, **kwargs}


def mixed(feedback='u.Stored'):
    leaf = body({'A': 1, 'B': 1, 'clk': 1, 'clr': 1},
                {'Q': ('r.out', 1), 'Y': ('inv.out', 1), 'Copy': ('B', 1)}, [
                    unit('r', 'Register', {'in': 'A', 'clk': 'clk', 'en': 1, 'clr': 'clr'}),
                    unit('inv', 'NOT', {'in': 'A'})])
    mid = body(leaf['inputs'], {'Stored': ('v.Q', 1), 'Comb': ('v.Y', 1), 'Other': ('v.Copy', 1)},
               [{'id': 'v', 'circuit': 'Leaf', 'in': {k: k for k in leaf['inputs']}}])
    top = body({'D': 1, 'clk': 1, 'clr': 1}, {'Y': ('u.Comb', 1), 'Q': ('u.Stored', 1)}, [
        {'id': 'u', 'circuit': 'Mid', 'in': dict(A='fb', B='D', clk='clk', clr='clr')},
        unit('x', 'XOR', dict(in0=feedback, in1='D'))], fb='x.out')
    return design(top, Mid=mid, Leaf=leaf)


def shared():
    return body({'A': 4, 'B': 4, 'Ea': 1, 'Eb': 1},
                {'Y': ('BUS', 4), 'Lo': ('low', 2), 'Hi': ('a.out[3:2]', 2)}, [
                    unit('a', 'TriState', {'in': 'A', 'ctrl': 'Ea'}, width=4),
                    unit('b', 'TriStateNot', {'in': 'B', 'ctrl': 'Eb'}, width=4)],
                low='BUS[1:0]', BUS={'drivers': ['a.out', 'b.out']})


class StaticTests(unittest.TestCase):
    def test_cell_feedback_reports_input_and_internal_inverter(self):
        cell = body({'D': 1, 'clk': 1}, {'Y': ('inv.out', 1), 'Q': ('r.out', 1)}, [
            unit('inv', 'NOT', {'in': 'D'}),
            unit('r', 'Register', {'in': 'D', 'clk': 'clk', 'en': 1, 'clr': 0})])
        pins = dict(D='u.Q', clk='clk')
        top = body({'clk': 1}, {'Out': ('u.Y', 1)}, [{'id': 'u', 'circuit': 'Cell', 'in': pins}])
        d = design(top, Cell=cell)
        generic.validate(d)
        pins['D'] = 'u.Y'
        with self.assertRaises(ValueError) as error:
            generic.validate(d)
        self.assertEqual(str(error.exception),
                         'Top: combinational cycle: u.Y -> u.D -> u.inv.in -> u.inv.out -> u.Y')

    def test_cross_level_port_dependencies(self):
        generic.validate(mixed())
        generic.validate(mixed('u.Other'))
        with self.assertRaisesRegex(ValueError, r'Top: combinational cycle.*u.Comb') as error:
            generic.validate(mixed('u.Comb'))
        self.assertIn('u.A -> u.v.A -> u.v.inv.in -> u.v.inv.out -> u.v.Y -> u.Comb', str(error.exception))
        self.assertIn('x.in0 -> x.out', str(error.exception))
        d = mixed()
        d['circuits']['Top']['instances'][0]['in']['clr'] = 'fb'
        with self.assertRaisesRegex(ValueError, r'Top: combinational cycle.*u.Stored') as error:
            generic.validate(d)
        self.assertIn('u.clr -> u.v.clr -> u.v.r.clr -> u.v.r.out -> u.v.Q -> u.Stored', str(error.exception))

    def test_ram_asynchronous_read_and_synchronous_write(self):
        pins = dict(addr='A', din='m.dout', we=1, clk='clk', oe=1)
        d = design(body({'A': 2, 'clk': 1}, {'Y': ('m.dout', 2)}, [
            unit('m', 'RAM', pins, width=2, addressBits=2)]))
        generic.validate(d)
        for key, value in [('addr', 'm.dout'), ('oe', 'm.dout[1]')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'combinational cycle.*m.dout'):
                d['circuits']['Top']['instances'][0]['in'] = {**pins, key: value}
                generic.validate(d)

    def test_dff_feedback_and_asynchronous_controls(self):
        pins = dict(d='f.nq', clk='clk', reset=0, preset=0)
        d = design(body({'clk': 1}, {'Y': ('f.q', 1)}, [unit('f', 'DFlipFlop', pins)]))
        generic.validate(d)
        for key, source in [('reset', 'f.q'), ('preset', 'f.nq')]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'combinational cycle.*' + source):
                d['circuits']['Top']['instances'][0]['in'] = {**pins, key: source}
                generic.validate(d)

    def test_bad_bus_declarations(self):
        for spec, message in [({}, 'missing fields'), ({'drivers': [], 'width': 4}, 'unknown fields'),
                              ({'drivers': 'a.out'}, 'at least two'), ({'drivers': ['a.out']}, 'at least two'),
                              ({'drivers': ['a.out', 'a.out']}, 'duplicate driver')]:
            b = shared()
            b['nets']['BUS'] = spec
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, message):
                generic.validate(design(b))
        for ref in ('A', 'a.in', 'unknown.out', 'a.out[3:0]', 'low', 'BUS', 1, []):
            b = shared()
            b['nets']['BUS']['drivers'][0] = ref
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, 'whole local output port'):
                generic.validate(design(b))
        b = shared()
        b['instances'][0]['width'] = 3
        with self.assertRaisesRegex(ValueError, 'drivers.*width mismatch'):
            generic.validate(design(b))
        b = shared()
        b['nets']['Other'] = {'drivers': ['b.out', 'a.out']}
        with self.assertRaisesRegex(ValueError, 'duplicate driver.*already on BUS'):
            generic.validate(design(b))

    def test_only_controlled_gates_can_drive_a_bus(self):
        for cell, ref in [(unit('a', 'Buffer', {'in': 'A'}, width=4), 'a.out'),
                          (unit('a', 'RAM', dict(addr=0, din='A', oe='Ea', we=0, clk=0),
                                width=4, addressBits=2), 'a.dout')]:
            b = shared()
            b['instances'][0] = cell
            b['nets']['BUS']['drivers'][0] = ref
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, 'TriState.out or TriStateNot.out'):
                generic.validate(design(b))

    def test_bus_dependencies_include_every_enable_and_data_input(self):
        for pin, ref in [('in', 'BUS'), ('ctrl', 'low[0]'), ('in', 'a.out')]:
            b = shared()
            b['instances'][1]['in'][pin] = ref
            with self.subTest(ref=ref), self.assertRaisesRegex(ValueError, 'combinational cycle.*BUS'):
                generic.validate(design(b))

    def test_child_path_through_multiple_gates_and_bus(self):
        child = shared()
        child['instances'].append(unit('inv', 'NOT', {'in': 'A'}, width=4))
        child['instances'][0]['in']['in'] = 'inv.out'
        top = body({'B': 4}, {'Data': ('u.Y', 4)}, [
            {'id': 'u', 'circuit': 'Child', 'in': dict(A='u.Y', B='B', Ea=1, Eb=0)}])
        with self.assertRaises(ValueError) as error:
            generic.validate(design(top, Child=child))
        self.assertEqual(str(error.exception), 'Top: combinational cycle: u.Y -> u.A -> u.inv.in -> '
                         'u.inv.out -> u.a.in -> u.a.out -> u.BUS -> u.Y')


class NativeTests(unittest.TestCase):
    def compose(self, d, rows, error=None):
        with tempfile.TemporaryDirectory() as folder:
            spec = Path(folder) / 'design.json'
            output = Path(folder) / 'result.circ'
            spec.write_text(json.dumps(dict(design=d, steps=rows)), encoding='utf-8')
            proc = subprocess.run([sys.executable, '-B', SCRIPTS / 'circq', 'compose', spec, '-o', output],
                                  cwd=folder, capture_output=True, text=True, timeout=180)
            if error:
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertIn(error, proc.stderr)
                self.assertFalse(output.exists())
                return
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertEqual(report['native'], 'reopened')
            self.assertEqual(report['simulation'], 'passed')
            self.assertEqual(report['connectivity'], 'passed')
            for name, summary in generic.validate(d)['circuits'].items():
                self.assertEqual(report['circuits'][name]['pins'], sorted(summary['pins']))
            return report

    def test_registered_feedback_through_mixed_hierarchy(self):
        self.compose(mixed(), [{'in': dict(D=1, clk=clk, clr=clr), 'expect': dict(Q=q, Y=q)}
                               for clk, clr, q in [(0, 1, 0), (0, 0, 0), (1, 0, 1), (0, 0, 1), (1, 0, 0)]])

    def test_bus_round_trip_slices_and_idle(self):
        rows = [{'in': dict(A=9, B=12, Ea=ea, Eb=eb), 'expect': dict(Y=y, Lo=lo, Hi=hi)}
                for ea, eb, y, lo, hi in [(1, 0, 9, 1, 2), (0, 1, 3, 3, 0), (0, 0, 'UUUU', 'UU', 'UU')]]
        report = self.compose(design(shared()), rows)
        self.assertGreaterEqual(report['circuits']['Top']['components']['Tunnel'], 2)

    def test_independent_buses_with_repeated_drivers(self):
        top = body({'D': 5, 'E': 5}, {'Y': ('packed.comb', 2)}, [
            unit('packed', 'Merge', dict(s0='Left', s1='Right'), widths=[1, 1]),
            unit('gate{i}', 'TriState', {'in': 'D[{i}]', 'ctrl': 'E[{i}]'}, repeat=5)],
            Left={'drivers': ['gate0.out', 'gate1.out', 'gate2.out']},
            Right={'drivers': ['gate3.out', 'gate4.out']})
        self.compose(design(top), [{'in': dict(D=0b10101, E=(1 << i) | (1 << j)),
                                    'expect': dict(Y=int(i != 1) + 2 * int(j == 4))}
                                   for i in range(3) for j in (3, 4)])

    def test_nested_contention_even_for_equal_data(self):
        child = shared()
        top = body(child['inputs'], {'Data': ('unit.Y', 4)}, [
            {'id': 'unit', 'circuit': 'Child', 'in': {k: k for k in child['inputs']}}])
        for value in (6, 9):
            with self.subTest(B=value):
                rows = [{'in': dict(A=9, B=value, Ea=1, Eb=eb), 'expect': dict(Data=9)} for eb in (0, 1)]
                self.compose(design(top, Child=child), rows, 'Row 2: tri-state conflict')
