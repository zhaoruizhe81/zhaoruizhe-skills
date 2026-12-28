"""控制器、阻抗指爪、三维自由负载与接触许可共同参与的搬运试验。"""

import json
import math
import sys
import tempfile
import unittest
from collections import deque
from pathlib import Path

try:
    import mujoco
    import numpy
except ImportError:
    raise unittest.SkipTest('三指搬运需要 numpy 与 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import coupled

PLAN = ROOT / 'examples/coupled/grasp.json'


def variants(directory):
    """从同一份工程产生两个单变量反例，供 CLI 或测试分别重放。"""
    for key in ('slip', 'forbidden'):
        spec = load(PLAN)
        if key == 'slip':
            spec['physics']['loads']['Slug']['friction'] = 0.02
        else:
            spec['physics']['allow'].remove(['C', 'Slug'])
        with (directory / f'{key}.json').open('x', encoding='utf-8') as fp:
            json.dump(spec, fp, indent=2, allow_nan=False)


def trace(out):
    with (out / 'steps.jsonl').open(encoding='utf-8') as fp:
        for line in fp:
            yield json.loads(line)


def check(result, kind):
    return next(c for c in result['checks'] if c['check']['kind'] == kind)


class ThreeFingerTransfer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        variants(cls.root)

    def trial(self, key):
        plan = PLAN if key == 'pass' else self.root / f'{key}.json'
        out = self.root / key
        result = coupled.run(plan, out)
        self.assertEqual(coupled.audit(plan, out), dict(result, reproduced=True))
        return result, out

    def test_lift_transfer_hold_and_force_measurements(self):
        result, out = self.trial('pass')
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertTrue(result['sweep']['ok'])
        self.assertEqual(result['sweep']['steps'], result['steps'])
        self.assertTrue(check(result, 'load')['ok'])
        self.assertTrue(all(c['ok'] for c in result['checks'] if c['check']['kind'] == 'force'))
        events = load(out / 'scans.json')['events']
        self.assertIn('wait', [event['op'] for event in events])
        count = 0
        previous = None
        for row in trace(out):
            s, cmd = row['state'], row['command']
            self.assertIsNone(s['failure'])
            if previous is not None:
                for k in 'ABC':
                    self.assertEqual(cmd['samples']['Finger' + k]['value'], previous['force'][k])
            previous = s
            if 0.64 <= s['t'] <= 1.02:
                count += 1
                self.assertGreater(s['loads']['Slug'][2], 0.228)
                self.assertLess(math.dist(s['loads']['Slug'][:3], s['tools']['Grip'][:3]), 0.001)
                self.assertEqual({c[k] for c in s['contacts'] for k in ('a', 'b')}, set('ABC') | {'Slug'})
                shear = sum((1 if c['b'] == 'Slug' else -1) * c['friction'][2] for c in s['contacts'])
                self.assertAlmostEqual(shear, 0.15 * 9.81, delta=0.03)
                self.assertAlmostEqual(-s['force']['Lift'], shear, delta=0.001)
        self.assertGreater(count, 370)
        self.assertGreater(s['loads']['Slug'][0], 0.079)
        self.assertGreater(s['loads']['Slug'][2] - 0.16, 0.069)

    def test_low_friction_misses_load_despite_tool_arrival(self):
        result, out = self.trial('slip')
        self.assertFalse(result['ok'])
        self.assertTrue(check(result, 'at')['ok'])
        self.assertEqual(result['first_unmet']['check']['kind'], 'load')
        self.assertGreater(check(result, 'load')['actual'], 0.1)
        self.assertFalse(any(c['ok'] for c in result['checks'] if c['check']['kind'] == 'force'))
        final = deque(trace(out), maxlen=1)[0]['state']
        self.assertLess(math.dist(final['loads']['Slug'][:3], [0, 0, 0.16]), 0.0001)
        self.assertEqual(final['force']['Lift'], 0)

    def test_forbidden_contact_retains_the_offending_step(self):
        result, out = self.trial('forbidden')
        self.assertFalse(result['ok'])
        failure = result['first_unmet']
        self.assertEqual(failure['code'], 'contact')
        self.assertEqual({failure['a'], failure['b']}, {'C', 'Slug'})
        self.assertFalse(failure['allowed'])
        rows = list(trace(out))
        self.assertEqual(len(rows), result['steps'] + 1)
        self.assertLessEqual(failure['t'], rows[-1]['state']['t'])
        self.assertIsNone(rows[-2]['state']['failure'])
        hit = rows[-1]['state']['failure']
        self.assertEqual(hit['code'], 'contact')
        self.assertGreater(hit['normal'], 0)
        self.assertEqual(set(hit['geoms']), {'shape/C/0', 'load/Slug/0'})
