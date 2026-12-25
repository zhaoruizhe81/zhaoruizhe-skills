from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import layout
import models
import verification
sys.path.pop(0)


def hierarchy():
    return {'kind': 'circuit', 'main': 'Top', 'circuits': {
        'Top': {
            'inputs': {'D': 3, 'Mask': 1},
            'outputs': {'Y': {'width': 3, 'from': 'pack.comb'},
                        'Mid': {'width': 1, 'from': 'lane1.Q'}},
            'instances': [
                {'id': 'lane{i}', 'repeat': 3, 'circuit': 'Lane',
                 'in': {'A': 'D[{i}]', 'B': 'Mask'}},
                {'id': 'pack', 'type': 'Merge', 'widths': [1, 1, 1],
                 'in': {f's{i}': f'lane{i}.Q' for i in range(3)}},
            ],
        },
        'Lane': {
            'inputs': {'A': 1, 'B': 1}, 'outputs': {'Q': {'width': 1, 'from': 'gate.out'}},
            'instances': [
                {'id': 'flip', 'circuit': 'Invert', 'in': {'X': 'B'}},
                {'id': 'gate', 'type': 'AND', 'in': {'in0': 'A', 'in1': 'flip.Z'}},
            ],
        },
        'Invert': {
            'inputs': {'X': 1}, 'outputs': {'Z': {'width': 1, 'from': 'inv.out'}},
            'instances': [{'id': 'inv', 'type': 'NOT', 'in': {'in': 'X'}}],
        },
    }}


class GeneralLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, 'path', sys.path[:])
        sys.path.insert(0, str(SCRIPTS))
        cls.env = verification.tools()

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.raw = self.work / 'raw.circ'

    def test_repeated_children_after_native_save(self):
        from editing import diff
        from logisim import io, netlist

        models.build(hierarchy(), self.work, self.raw)
        rows = [{'in': {'D': d, 'Mask': mask},
                 'expect': {'Y': 0 if mask else d, 'Mid': 0 if mask else (d >> 1) & 1}}
                for d in range(8) for mask in range(2)]
        source = self.work / 'native.circ'
        verification.check(self.raw, source, rows, self.env)
        original = source.read_bytes()
        before = io.load(source)
        positions = set()
        self.assertIn('layered', layout.general_strategies())
        for name in layout.general_strategies():
            candidate = self.work / f'{name}.circ'
            shutil.copyfile(source, candidate)
            layout.apply_general(candidate, name)
            if name == 'layered':
                self.assertEqual(candidate.read_bytes(), original)
                continue
            after = io.load(candidate)
            for circuit in before.circuits:
                new = after.circuit(circuit.name)
                self.assertEqual(netlist.extract(before, circuit).signature(),
                                 netlist.extract(after, new).signature())
                self.assertNotEqual([c.loc for c in circuit.components], [c.loc for c in new.components])
            lanes = after.main_circuit.find('Lane')
            self.assertEqual(len(lanes), 3)
            self.assertEqual(len({c.loc[0] for c in lanes}), 1)
            positions.add(tuple(c.loc[1] - lanes[0].loc[1] for c in lanes))
            saved = self.work / f'{name}-saved.circ'
            result = verification.check(candidate, saved, rows, self.env)
            self.assertEqual(result['connectivity'], 'passed')
            self.assertEqual(result['simulation'], 'passed')
            self.assertEqual(result['assertions'], 32)
            self.assertFalse(diff(candidate, saved)['connectivityChanged'])
        self.assertGreaterEqual(len(positions), 2)
        self.assertEqual(source.read_bytes(), original)

    def test_alu_and_carry_chain(self):
        for example in ('alu4', 'adder'):
            spec = verification.load(ROOT / 'examples' / f'{example}.json')
            for name in ('flow', 'rows'):
                with self.subTest(example=example, name=name):
                    candidate = self.work / f'{example}-{name}.circ'
                    models.build(spec['design'], self.work, candidate)
                    layout.apply_general(candidate, name)
                    saved = candidate.with_suffix('.saved.circ')
                    result = verification.check(candidate, saved, spec['steps'], self.env)
                    self.assertEqual(result['connectivity'], 'passed')
                    self.assertEqual(result['simulation'], 'passed')
                    self.assertEqual(result['steps'], len(spec['steps']))

    def test_reject_lost_wire_before_saving(self):
        import relayout

        models.build(hierarchy(), self.work, self.raw)
        original = self.raw.read_bytes()
        route = relayout._route

        def cut(project, circuit, trees):
            route(project, circuit, trees)
            if circuit.name == 'Lane':
                circuit.wires.pop()

        with patch.object(relayout, '_route', cut):
            with self.assertRaisesRegex(ValueError, 'changed port connectivity in Lane'):
                layout.apply_general(self.raw, 'flow')
        with self.assertRaisesRegex(ValueError, 'unknown general layout'):
            layout.apply_general(self.raw, 'array')
        self.assertEqual(self.raw.read_bytes(), original)

    def test_tunnel_drops_and_dangling_segment(self):
        from logisim import io, netlist
        from logisim.model import Component

        spec = verification.load(ROOT / 'examples/xor.json')
        models.build(spec['design'], self.work, self.raw)
        project = io.load(self.raw)
        circuit = project.main_circuit
        output, = circuit.find('Pin', 'Y')
        wire, = [w for w in circuit.wires if output.loc in (w.a, w.b)]
        circuit.wires.remove(wire)
        left, right = sorted((wire.a, wire.b))
        for point, dx, facing in [(left, 20, 'west'), (right, -20, 'east')]:
            tap = (point[0] + dx, point[1])
            circuit.add(Component('Tunnel', tap, dict(label='Link', facing=facing), output.lib))
            circuit.add_wire(point, tap)
        source = io.save(project, self.work / 'tunnels.circ')
        layout.apply_general(source, 'flow')
        saved = self.work / 'tunnels-saved.circ'
        verification.check(source, saved, spec['steps'], self.env)
        project = io.load(saved)
        circuit = project.main_circuit
        for i, comp in enumerate(circuit.components):
            if comp.name == 'Tunnel':
                local = netlist.extract(project, circuit, isolate=i)
                self.assertEqual(len(local.net_of(i, 'io').ports), 2)

        circuit.add_wire((10, 10), (20, 10))
        bad = io.save(project, self.work / 'dangling.circ')
        before = bad.read_bytes()
        with self.assertRaisesRegex(ValueError, 'dangling-wire'):
            layout.apply_general(bad, 'rows')
        self.assertEqual(bad.read_bytes(), before)
