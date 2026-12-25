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
        self.assertEqual(stats['raw']['label-overlap'], 4)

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
