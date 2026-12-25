import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import merge_pins
import verification


def driver(cell, data, enable, name, invert=False, width=1):
    kind = 'Controlled Inverter' if invert else 'Controlled Buffer'
    return cell.component('#Gates', kind, {'width': width, 'label': name}, **{'in': data, 'ctrl': enable})


class NativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = verification.tools()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / 'input.circ'
        self.copy = self.work / 'normalized.circ'

    def simulate(self, data, circuit=None, probes=None, status=0):
        before = self.source.read_bytes()
        cmd = [self.env['java'], '-Djava.awt.headless=true', '-cp', self.env['jar'],
               verification.CHECKER, self.source, self.copy]
        if circuit is not None or probes is not None:
            cmd.append(circuit or '')
        if probes is not None:
            path = self.work / 'probes.txt'
            path.write_text('\n'.join(probes) + '\n', encoding='utf-8')
            cmd.append(path)
        proc = subprocess.run(cmd, input=data, encoding='utf-8', capture_output=True, timeout=60)
        self.assertEqual(proc.returncode, status, proc.stderr or proc.stdout)
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(ET.parse(self.copy).find('main').get('name'), ET.fromstring(before).find('main').get('name'))
        return proc

    def test_register_paths_and_selected_definition(self):
        from logisim import geometry, io
        from logisim.builder import Circuit, Project
        cell, unit, top = Circuit('Cell'), Circuit('Unit'), Circuit('Top')
        project = Project(cell, unit, top, main='Top')
        cell.output('Q', cell.register(cell.input('D', 4), cell.input('CLK'), label='Storage'))
        child = unit.instance(cell, D=unit.input('X', 4), CLK=unit.input('Tick'))
        child.attrs['label'] = 'Inner'
        unit.output('Y', child['Q'])
        clock = top.input('Clock')
        for label in ('Left', 'Right'):
            instance = top.instance(unit, X=top.input('Data' + label, 4), Tick=clock)
            instance.attrs['label'] = label
            top.output('Out' + label, instance['Y'])
        project.save(self.source)
        tree = ET.parse(self.source)
        locs = [tree.find(f"circuit[@name='{c}']/comp[@name='{part}']").get('loc')
                for c, part in [('Unit', 'Cell'), ('Cell', 'Register')]]
        model = io.load(self.source)
        reg = model.circuit('Cell').find('Register')[0]
        physical_d = io.format_point(geometry.port(model, reg, 'in').pos)
        proc = self.simulate('Clock=0\tDataLeft=13\tDataRight=6\nClock=1\tDataLeft=13\tDataRight=6\n',
                             probes=['Right/Inner/Storage', 'Left/Inner/Storage:p1',
                                     'Left/' + '/'.join(locs) + ':p0', 'Left/Inner/Storage:p2'])
        self.assertEqual(proc.stdout.splitlines(), [
            'RESULT\tOutLeft=0\tOutRight=0\t@0=0\t@1=13\t@2=0\t@3=0',
            'RESULT\tOutLeft=13\tOutRight=6\t@0=6\t@1=13\t@2=13\t@3=1'])
        proc = self.simulate('Tick=0\tX=9\nTick=1\tX=9\n', 'Unit',
                             ['Inner/Storage', f'{locs[0]}/@{physical_d}', f'Inner/{locs[1]}:p1'])
        self.assertEqual(proc.stdout, 'RESULT\tY=0\t@0=0\t@1=9\t@2=9\nRESULT\tY=9\t@0=9\t@1=9\t@2=9\n')

    def test_wire_interior_is_not_an_endpoint(self):
        from logisim import io
        from logisim.builder import Circuit, Project
        top = Circuit('Top')
        top.output('Y', top.input('X'))
        Project(top).save(self.source)
        wire = next(w for w in io.load(self.source).main_circuit.wires if w.horizontal and w.length >= 20)
        mid = min(wire.a[0], wire.b[0]) + 10, wire.a[1]
        proc = self.simulate('X=1\n', probes=['@' + io.format_point(mid)], status=1)
        self.assertIn('Unknown probe endpoint', proc.stderr)
        self.assertFalse(proc.stdout)

    def test_nested_tunnel_conflict_without_probes(self):
        from logisim import io
        from logisim.builder import Circuit, Project
        cell, top = Circuit('Cell'), Circuit('Top')
        a, b = cell.inputs('A', 'B')
        first = driver(cell, cell.const(1), a, 'BufA')
        second = driver(cell, cell.const(0), b, 'InvB', invert=True)
        cell.output('Y0', first)
        cell.output('Y1', second)
        base = Project(cell).save(self.work / 'cell.circ')
        merged = merge_pins.merge(base.read_text(encoding='utf-8'), 'Y', 2, 'Shared', 1, 70)
        base.write_text(merged, encoding='utf-8')
        project = Project(top, base=io.load(base), main='Top')
        x, y = top.inputs('X', 'Y')
        for label, left, right in [('Left', x, y), ('Right', y, x)]:
            instance = top.instance(cell, A=left, B=right)
            instance.attrs['label'] = label
            top.output('Out' + label, instance['Y'])
        project.save(self.source)
        rows = 'X=0\tY=0\nX=1\tY=0\nX=0\tY=1\n'
        proc = self.simulate(rows, probes=['Left/Shared', 'Right/BufA:p2', 'Left/InvB:p1'])
        self.assertEqual(proc.stdout.splitlines(), [
            'RESULT\tOutLeft=U\tOutRight=U\t@0=U\t@1=0\t@2=0',
            'RESULT\tOutLeft=1\tOutRight=1\t@0=1\t@1=0\t@2=0',
            'RESULT\tOutLeft=1\tOutRight=1\t@0=1\t@1=1\t@2=0'])
        proc = self.simulate(rows + 'X=1\tY=1\n', status=1)
        self.assertEqual(len(proc.stdout.splitlines()), 3)
        for detail in ('Row 4: tri-state conflict', 'BufA', 'InvB', 'Top/'):
            self.assertIn(detail, proc.stderr)

    def test_splitter_bits_and_parent_bus(self):
        from logisim.builder import Circuit, Project
        cell, top = Circuit('Cell'), Circuit('Top')
        project = Project(cell, top, main='Top')
        cell.output('Z', driver(cell, cell.const(1), cell.input('Enable'), 'Local'))
        parts = [top.instance(cell, Enable=top.input(name))['Z'] for name in ('A', 'B')]
        top.output('Bus0', top.merge(parts))
        top.output('Bus1', driver(top, top.const(3, 2), top.input('C'), 'Wide', width=2))
        project.save(self.source)
        merged = merge_pins.merge(self.source.read_text(encoding='utf-8'), 'Bus', 2, 'Joined', 2, 70)
        self.source.write_text(merged, encoding='utf-8')
        proc = self.simulate('A=1\tB=1\tC=0\nA=0\tB=0\tC=1\nA=0\tB=1\tC=1\n', status=1)
        self.assertEqual(proc.stdout, 'RESULT\tBus=3\nRESULT\tBus=3\n')
        for detail in ('Row 3: tri-state conflict', 'Local', 'Wide'):
            self.assertIn(detail, proc.stderr)

    def test_unknown_target_and_invalid_paths(self):
        from logisim.builder import Circuit, Project
        top = Circuit('Top')
        top.output('Y', top.input('X'))
        Project(top).save(self.source)
        for circuit, probes, detail in [('Lost', None, 'Unknown circuit'), ('Top', ['X:p1'], 'Invalid probe port'),
                                        ('Top', ['X/Y'], 'Expected subcircuit'), ('Top', ['Missing'], 'Unknown probe')]:
            with self.subTest(circuit=circuit, probes=probes):
                proc = self.simulate('X=0\n', circuit, probes, status=1)
                self.assertEqual(proc.stdout, '')
                self.assertIn(detail, proc.stderr)
