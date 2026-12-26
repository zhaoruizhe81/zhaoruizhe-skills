import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import layout
import merge_pins
import models
import verification
sys.path.pop(0)


class LayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(setattr, sys, 'path', sys.path[:])
        sys.path.insert(0, str(SCRIPTS))
        cls.env = verification.tools()
        cls.spec = verification.load(ROOT / 'examples/ram.json')

    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def test_metric_identity_and_priority(self):
        from logisim.lint import Issue

        a = Issue('wire-spacing', 'warning', 'Bank', 'vertical', (40, 50))
        b = Issue('wire-spacing', 'warning', 'Bank', 'horizontal', (40, 50))
        c = Issue('wire-spacing', 'warning', 'Memory', 'vertical', (40, 50))
        cross = Issue('crossings', 'warning', 'Bank', '100 wire crossings (limit 0)')
        result = layout.metrics([a, a, b, c, cross, cross])
        self.assertEqual(result['raw'], {'wire-spacing': 4, 'crossings': 2})
        self.assertEqual(result['unique'], {'wire-spacing': 3, 'crossings': 1})
        self.assertEqual(result['byCircuit']['Bank']['unique']['wire-spacing'], 2)
        self.assertEqual(result['crossings'], 100)
        for code in ('label-overlap', 'wire-through-component', 'overlap'):
            hidden = layout.metrics([Issue(code, 'warning', 'Bank', 'obscured')])
            self.assertLess(layout.score(result), layout.score(hidden))

    def test_pin_label_geometry_is_scoped_and_restored(self):
        from guards import pin_label_geometry
        from logisim.model import Component, Project

        project = Project.new()
        circuit = project.add_circuit('Top')
        circuit.add(Component('Pin', (100, 100), {'labelloc': 'east'}, '0'))
        circuit.add(Component('Pin', (200, 100), {'facing': 'west'}, '0'))
        circuit.add(Component('Pin', (300, 100), {'facing': 'north'}, '0'))
        circuit.add(Component('Pin', (400, 100), {'facing': 'south'}, '0'))
        circuit.add(Component('Clock', (500, 100), {'facing': 'west'}, '0'))
        circuit.add(Component('Pin', (600, 100), {'facing': 'west'}))
        before = [dict(c.attrs) for c in circuit.components]
        with self.assertRaisesRegex(RuntimeError, 'route failed'):
            with pin_label_geometry(project):
                self.assertEqual([c.get('labelloc') for c in circuit.components],
                                 ['west', 'east', 'south', 'north', None, None])
                raise RuntimeError('route failed')
        self.assertEqual([c.attrs for c in circuit.components], before)

    def test_native_output_labels_clear_their_incoming_wires(self):
        from logisim import io, lint

        for example in ('xor', 'alu4'):
            with self.subTest(example=example):
                spec = verification.load(ROOT / 'examples' / f'{example}.json')
                raw = self.work / f'{example}.circ'
                saved = self.work / f'{example}-saved.circ'
                models.build(spec['design'], self.work, raw)
                result = verification.check(raw, saved, spec['steps'], self.env)
                before = saved.read_bytes()
                project = io.load(saved)
                pin, = project.main_circuit.find('Pin', 'Y')
                self.assertEqual(pin.facing, 'west')
                self.assertNotIn('labelloc', pin.attrs)
                original = [str(i) for i in lint.lint(project) if i.code == 'label-overlap']
                self.assertEqual(len(original), 1)
                self.assertIn("label 'Y' overlaps a wire", original[0])
                for report in (result, verification.diagnose(saved)):
                    stats = report['layout']
                    self.assertEqual(stats['toolkitLabelWarnings'], original)
                    self.assertFalse(any('[label-overlap]' in w for w in report['warnings']))
                    self.assertNotIn('label-overlap', stats['raw'])
                    self.assertNotIn('label-overlap', stats['byCircuit'][result['main']]['unique'])
                    self.assertEqual(layout.score(stats)[1], 0)
                self.assertEqual(saved.read_bytes(), before)

    def test_wire_through_actual_output_label_still_scores(self):
        from logisim import io
        from logisim.model import Component, Project

        project = Project.new()
        circuit = project.add_circuit('Clearance')
        for label, loc, facing, output in [('A', (100, 100), 'east', 'false'),
                                           ('Yout', (200, 100), 'west', 'true'),
                                           ('B', (230, 50), 'south', 'false'),
                                           ('Z', (230, 150), 'north', 'true')]:
            attrs = dict(label=label, facing=facing, output=output, appearance='classic')
            circuit.add(Component('Pin', loc, attrs, '0'))
        circuit.add_wire((100, 100), (200, 100))
        # The vertical net crosses the text to the right of Yout, clear of its body.
        circuit.add_wire((230, 50), (230, 150))
        raw = io.save(project, self.work / 'cross.circ')
        report = verification.check(raw, self.work / 'saved.circ', None, self.env)
        stats = report['layout']
        self.assertIn('(100,100)', stats['toolkitLabelWarnings'][0])
        self.assertEqual(report['warnings'], [
            "Clearance: warning [label-overlap] at (230,50): label 'Yout' overlaps a wire"])
        self.assertEqual(stats['raw']['label-overlap'], 1)
        self.assertEqual(stats['byCircuit']['Clearance']['unique']['label-overlap'], 1)
        self.assertEqual(layout.score(stats)[1], 1)

    def test_native_baseline_and_winner(self):
        raw = self.work / 'memory.circ'
        models.build(self.spec['design'], self.work, raw)
        before = raw.read_bytes()
        layout.apply(raw, 'layered')
        self.assertEqual(raw.read_bytes(), before)
        baseline = verification.check(raw, self.work / 'baseline.circ', self.spec['steps'], self.env)
        stats = baseline['layout']
        self.assertEqual(stats['byCircuit']['Memory']['crossings'], 86)
        self.assertEqual(stats['byCircuit']['Bank']['crossings'], 17)
        self.assertEqual(stats['raw']['wire-spacing'], 30)
        self.assertEqual(stats['unique']['wire-spacing'], 25)
        self.assertNotIn('label-overlap', stats['raw'])
        self.assertEqual(layout.score(stats), (0, 0, 103, 27, 32))
        self.assertEqual(len(stats['toolkitLabelWarnings']), 4)
        for name in ('Memory', 'Bank'):
            self.assertEqual(sum(w.startswith(name + ':') for w in stats['toolkitLabelWarnings']), 2)
            self.assertNotIn('label-overlap', stats['byCircuit'][name]['raw'])

        layout.apply(raw, 'hierarchical')
        winner = verification.check(raw, self.work / 'winner.circ', self.spec['steps'], self.env)
        self.assertEqual(winner['assertions'], baseline['assertions'])
        self.assertLess(layout.score(winner['layout']), layout.score(stats))
        self.assertEqual(winner['layout']['raw'], {'crossings': 2})
        for name, limit in [('Bank', 12), ('Memory', 42)]:
            self.assertLessEqual(winner['layout']['byCircuit'][name]['crossings'], limit)
            for key in ('pins', 'components'):
                self.assertEqual(winner['circuits'][name][key], baseline['circuits'][name][key])

    def test_seeds_produce_identical_candidates(self):
        # Build in fresh interpreters so a set iteration order cannot select a different bank.
        script = '''
import sys
from pathlib import Path
import layout, models, verification
verification.tools()
spec = verification.load(Path(sys.argv[1]))
for name in layout.STRATEGIES[1:]:
    path = Path(sys.argv[2]) / (name + '.circ')
    models.build(spec['design'], path.parent, path)
    layout.apply(path, name)
'''
        snapshots = []
        for seed in ('1', '31415'):
            folder = self.work / seed
            folder.mkdir()
            proc = subprocess.run([sys.executable, '-B', '-c', script, ROOT / 'examples/ram.json', folder],
                                  cwd=SCRIPTS, env=dict(os.environ, PYTHONHASHSEED=seed),
                                  text=True, capture_output=True, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            snapshot = {}
            for name in layout.STRATEGIES[1:]:
                file = folder / f'{name}.circ'
                text = file.read_text(encoding='utf-8')
                merge_pins.check(text, 'Dout', 4, 'DOUT', circuit='Memory')
                self.assertEqual(verification.diagnose(file)['layout']['raw'], {'crossings': 2})
                snapshot[name] = text
            self.assertEqual(len(set(snapshot.values())), 3)
            snapshots.append(snapshot)
        self.assertEqual(*snapshots)

    def test_reject_changed_network_before_saving(self):
        from logisim import io

        raw = self.work / 'disconnected.circ'
        models.build(self.spec['design'], self.work, raw)
        project = io.load(raw)
        top = project.main_circuit
        pin, = top.find('Pin', 'Dout')
        top.wires = [w for w in top.wires if pin.loc not in (w.a, w.b)]
        io.save(project, raw, overwrite=True, backup=False)
        before = raw.read_bytes()
        with self.assertRaisesRegex(ValueError, 'changed port connectivity in Memory'):
            layout.apply(raw, 'hierarchical')
        self.assertEqual(raw.read_bytes(), before)
