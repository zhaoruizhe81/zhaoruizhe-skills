import itertools
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import verification


def fixture(path):
    from logisim.builder import Circuit, Project

    mem = Circuit('Mem')
    a, b, sel = mem.inputs('A', 'B', 'SEL')
    for i, (data, enable) in enumerate(((a, mem.not_(sel)), (b, sel))):
        driver = mem.component('#Gates', 'Controlled Buffer', {'width': 1}, **{'in': data, 'ctrl': enable})
        mem.output(f'Dout{i}', driver)
    top, other = Circuit('Top'), Circuit('Other')
    project = Project(mem, top, other, main='Top')
    for parent, count in ((top, 2), (other, 1)):
        a, b, sel = parent.inputs('A', 'B', 'SEL')
        for i in range(count):
            unit = parent.instance(mem, A=a if not i else b, B=b if not i else a, SEL=sel)
            parent.output(f'P{i}', unit['Dout0'])
            parent.output(f'Q{i}', unit['Dout1'])
    project.save(path)


def vectors(merged):
    rows = []
    for a, b, sel in itertools.product(range(2), repeat=3):
        expected = {}
        for i, (x, y) in enumerate(((a, b), (b, a))):
            expected[f'P{i}'] = x if not sel else y if merged else 'U'
            expected[f'Q{i}'] = y if sel else x if merged else 'U'
        rows.append({'in': dict(A=a, B=b, SEL=sel), 'expect': expected})
    return rows


class EditingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = verification.tools()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.source = self.work / 'top.circ'
        self.dest = self.work / 'patched.circ'
        fixture(self.source)
        self.original = self.source.read_bytes()
        self.bus = dict(circuit='Mem', bus=dict(prefix='Dout', label='DOUT', count=2, width=1))

    def tearDown(self):
        self.assertEqual(self.source.read_bytes(), self.original)

    def cli(self, *args, status=0):
        run = subprocess.run([sys.executable, '-B', SCRIPTS / 'circq', *args], cwd=self.work,
                             text=True, capture_output=True, timeout=180)
        self.assertEqual(run.returncode, status, run.stderr or run.stdout)
        if status:
            self.assertFalse(run.stdout)
            return run.stderr
        return json.loads(run.stdout)

    def write(self, name, data):
        path = self.work / name
        path.write_text(json.dumps(data), encoding='utf-8')
        return path

    def test_native_split_and_reordered_components(self):
        from logisim import io
        from editing import diff

        project = io.load(self.source)
        mem = project.circuit('Mem')
        mem.components.reverse()
        wire = next(w for w in mem.wires if w.horizontal and w.length >= 40)
        point = min(wire.a[0], wire.b[0]) + 10, wire.a[1]
        mem.wires.remove(wire)
        mem.add_wire(wire.a, point)
        mem.add_wire(point, wire.b)
        split = io.save(project, self.work / 'split.circ')
        self.assertFalse(diff(self.source, split)['changed'])
        verification.check(split, self.dest, vectors(False), self.env)
        self.assertFalse(self.cli('diff', split, self.dest)['connectivityChanged'])

    def test_cut_swap_and_hierarchy(self):
        from logisim import geometry, io, netlist
        from editing import diff

        project = io.load(self.source)
        top = project.main_circuit
        output = top.find('Pin', 'P0')[0]
        wire = next(w for w in top.wires if output.loc in (w.a, w.b))
        top.wires.remove(wire)
        io.save(project, self.dest)
        cut = diff(self.source, self.dest)['circuits']['Top']['networks']
        self.assertIn('Dout0@', str(cut['removed']))
        self.assertIn([f"Pin 'P0'.p@{io.format_point(output.loc)}"], cut['added'])
        top.wires.append(wire)

        # Swap the two gate input nets, keeping both drivers and all components.
        mem = project.circuit('Mem')
        buffers = mem.find('Controlled Buffer')
        inputs = [geometry.port(project, c, 'in').pos for c in buffers]
        nl = netlist.extract(project, mem)
        removed = {w for c in buffers for w in nl.net_of(mem.components.index(c), 'in').wires}
        mem.wires = [w for i, w in enumerate(mem.wires) if i not in removed]
        for n, (name, dst) in enumerate(zip(('A', 'B'), reversed(inputs))):
            start = mem.find('Pin', name)[0].loc
            x, y = start[0] + 20 + n * 20, min(start[1], dst[1]) + 30 + n * 20
            bends = [start, (x, start[1]), (x, y), (x + 60, y), (x + 60, dst[1]), dst]
            for a, b in itertools.pairwise(bends):
                mem.add_wire(a, b)
        top.components.remove(top.find('Mem')[0])
        swap = io.save(project, self.work / 'swap.circ')
        result = diff(self.source, swap)['circuits']
        self.assertIn('Mem', str(result['Top']['hierarchy']))
        self.assertEqual(set(result['Mem']), {'networks'})
        for label, dst in zip(('A', 'B'), reversed(inputs)):
            pin = mem.find('Pin', label)[0]
            self.assertIn([f'Controlled Buffer.in@{io.format_point(dst)}',
                           f"Pin '{label}'.p@{io.format_point(pin.loc)}"], result['Mem']['networks']['added'])

    def test_missing_and_invalid_mapping(self):
        from editing import patch

        plan = self.cli('patch', self.source, self.write('bus.json', self.bus))
        self.assertFalse(plan['ready'])
        parents = plan['parents']
        self.assertCountEqual([p['circuit'] for p in parents], ['Top', 'Top', 'Other'])
        self.assertEqual(len(plan['issues']), 3)
        for row in parents:
            self.assertEqual(row['ports'], {'Dout0': 'Dout', 'Dout1': 'Dout'})
        missing = dict(self.bus, parents=parents[1:])
        error = self.cli('patch', self.source, self.write('missing.json', missing), '-o', self.dest, status=1)
        self.assertIn(parents[0]['loc'], error)
        for bad in [parents + parents[:1], [dict(parents[0], ports={'Dout0': 'Dout'}), *parents[1:]],
                    [dict(parents[0], loc='(0,0)'), *parents[1:]]]:
            with self.assertRaises(ValueError):
                patch(self.source, dict(self.bus, parents=bad), self.dest)
        self.assertFalse(self.dest.exists())

    def test_all_instances_and_verified_publication(self):
        from editing import patch

        spec = dict(self.bus, parents=patch(self.source, self.bus)['parents'])
        plan = patch(self.source, spec)
        self.assertTrue(plan['ready'])
        self.assertEqual(sum(c['before'].startswith('Dout') for c in plan['connections']), 6)
        self.assertTrue(all(c['peers'] for c in plan['connections']))
        self.assertFalse(self.dest.exists())
        rows = self.write('rows.json', vectors(True))
        result = self.cli('patch', self.source, self.write('bus.json', spec), '-o', self.dest, '--steps', rows)
        self.assertEqual(result['patch'], plan)
        self.assertEqual(result['assertions'], 32)
        self.assertEqual(self.cli('verify', self.dest, '--steps', rows)['simulation'], 'passed')
        changes = self.cli('diff', self.source, self.dest)['circuits']
        self.assertIn('interface', changes['Mem'])
        self.assertIn('components', changes['Mem'])
        for parent, count in [('Top', 2), ('Other', 1)]:
            joined = [n for n in changes[parent]['networks']['added'] if any('Mem.Dout@' in p for p in n)]
            self.assertEqual(len(joined), count)
            self.assertTrue(all(len(n) == 3 for n in joined))

    def test_pin_rename_and_failed_steps(self):
        from editing import diff, patch

        spec = dict(circuit='Mem', rename={'A': 'DataA'})
        spec['parents'] = patch(self.source, spec)['parents']
        patch(self.source, spec, self.dest)
        result = diff(self.source, self.dest)
        self.assertFalse(result['connectivityChanged'])
        self.assertIn('DataA', str(result['circuits']['Mem']['interface']))
        result = self.cli('verify', self.dest, '--steps', self.write('old.json', vectors(False)))
        self.assertEqual(result['assertions'], 32)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            patch(self.source, dict(circuit='Top', rename={'P0': 'P1'}))
        rename = self.write('top.json', dict(circuit='Top', rename={'P0': 'Data'}))
        bad = self.work / 'bad.circ'
        rows = [{'in': {'A': 1, 'B': 0, 'SEL': 0}, 'expect': {'Data': 0}}]
        error = self.cli('patch', self.source, rename, '-o', bad, '--steps', self.write('bad.json', rows), status=1)
        self.assertIn('Data expected 0, got 1', error)
        self.assertFalse(bad.exists())

    def test_direct_rename_keeps_wires_and_protects_source(self):
        from editing import diff, patch

        spec = dict(circuit='Top', rename={'P0': 'Data', 'Q0': 'Valid'})
        plan = patch(self.source, spec, self.dest)
        self.assertEqual(plan['parents'], [])
        result = diff(self.source, self.dest)
        self.assertFalse(result['connectivityChanged'])
        self.assertEqual(len(result['circuits']['Top']['interface']), 2)
        with self.assertRaises(FileExistsError):
            patch(self.source, spec, self.source)
