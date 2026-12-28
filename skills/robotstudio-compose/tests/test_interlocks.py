import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import audit, engine, model, project, requirements


class Stationary(unittest.TestCase):
    def test_fixed_base_does_not_imply_fixed_tool(self):
        plan = ROOT / 'examples/platform/transfer.json'
        with TemporaryDirectory() as folder:
            root = Path(folder)
            text = root / 'brief.md'
            contract = root / 'frozen.json'
            text.write_text(
                '验收 still：机器人 left 在 1～5 秒静止于 (2,2) 米，偏航 0 弧度，位置误差≤0 米，偏航误差≤0 弧度。',
                encoding='utf-8',
            )
            requirements.freeze(text, contract)
            result = project.run(load(plan), plan.read_bytes(), root / 'project', 'kinematic')
            self.assertTrue(result['ok'])
            report = requirements.judge(text, contract, plan, root / 'project/project.zip')
            self.assertFalse(report['ok'])
            actual = report['first_unmet']['actual']
            self.assertEqual(actual['max_wheel_change'], 0)
            self.assertAlmostEqual(actual['tcp_distance'], 1.9802945, 6)
            self.assertGreater(actual['max_joint_change'], 2)


class ProcessPermission(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = load(ROOT / 'examples/platform/p19/b.json')

    def assess(self, raw, block=None):
        p = model.normalize(deepcopy(raw))
        trace = engine.simulate(p, block)
        return p, trace, audit.assess(p, trace)

    def test_dry_request_and_block_have_no_effective_dose(self):
        _, ref, normal = self.assess(self.source)
        self.assertTrue(normal['ok'])
        p, blocked, verdict = self.assess(self.source, 'SupplyEnabled')
        self.assertFalse(verdict['ok'])
        self.assertEqual(verdict['injection']['status'], 'detected')
        self.assertEqual(len(verdict['checks']), 8)
        self.assertEqual(len(ref['frames']), len(blocked['frames']))
        rows = blocked['frames']
        self.assertFalse(any(f['robots']['Rinse']['tool'] for f in rows))
        self.assertEqual(sum(r['denied_frames'] for r in verdict['surfaces'].values()), 936)
        self.assertTrue(all(r['coverage'] == 0 for r in verdict['surfaces'].values()))
        self.assertEqual(verdict['issues'][0]['code'], 'process_interlock')
        raw = deepcopy(self.source)
        raw['tasks']['Wash']['steps'][0]['value'] = False
        _, low, result = self.assess(raw)
        self.assertEqual(low['frames'], rows)
        self.assertFalse(result['ok'])
        self.assertNotIn('injection', result)
        event = next(f['robots']['Rinse'] for f in rows if f['robots']['Rinse'].get('requested'))
        del event['requested']
        self.assertEqual(audit.assess(p, blocked)['injection']['status'], 'invalid_evidence')

    def test_separate_permit_read_interlock_and_initial_high(self):
        raw = deepcopy(self.source)
        raw['signals']['Coolant'] = True
        raw['tasks']['Wash']['steps'][1]['permit'] = 'Coolant'
        _, _, normal = self.assess(raw)
        self.assertTrue(normal['ok'])
        _, tr, report = self.assess(raw, 'Coolant')
        self.assertFalse(tr['frames'][0]['signals']['Coolant'])
        self.assertEqual(report['injection']['status'], 'detected')
        self.assertEqual(sorted(x['coverage'] for x in report['surfaces'].values()), [0, 1])
        self.assertFalse(report['ok'])
        del raw['signals']['Coolant']
        with self.assertRaises(ValueError):
            model.normalize(raw)

    def test_irrelevant_injection_is_not_detection(self):
        raw = deepcopy(self.source)
        raw['signals']['Unused'] = False
        _, _, report = self.assess(raw, 'Unused')
        self.assertEqual(report['injection']['status'], 'undetected')
        self.assertFalse(report['ok'])
        self.assertEqual(report['issues'][0]['code'], 'fault_undetected')
