import json
import math
import subprocess
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics.challenge_metrics import _axis

PLAN = ROOT / 'examples/control/inspect.json'


class DecimalLimits(unittest.TestCase):
    def test_inclusive_and_one_float_outside(self):
        limits = dict(axis='X', unit='弧度', target=0.12, tolerance=0.0001, start=0, end=1)
        for value, expected in [(0.1199, True), (0.1201, True), (math.nextafter(0.1199, 0), False),
                                (math.nextafter(0.1201, 1), False)]:
            for kind in ('axis_end', 'axis_window'):
                ok, actual = _axis(kind, limits, [dict(t=0, q=[value])], ['X'], {'X': 'revolute'})
                self.assertEqual(ok, expected)
                if expected:
                    self.assertEqual(actual['error'], 0.0001)


@unittest.skipUnless(find_spec('numpy'), '需要 NumPy')
class ScanCommit(unittest.TestCase):
    def test_invalid_packet_does_not_partially_commit(self):
        from robotics.feedback import Session

        session = Session.open(PLAN)
        image = session._bank.last.copy()
        output = session.step([dict(signal='Present', seq=1, t=0, value=True),
                               dict(signal='Mass', seq=2, t=1, value=2)])
        self.assertTrue(output['stopped'])
        self.assertEqual(session._bank.last, image)

    def test_guard_discards_pending_outputs_and_branch(self):
        from robotics import controller

        action = dict(op='set', signal='Enabled', value=True)
        raw = load(PLAN)
        raw['program'] = {'Set': [dict(op='if', signal='Present', value=True,
                                      then=[action], **{'else': [action]})],
                          'Pass': [dict(op='guard', joint='Ram', value=0, tolerance=0.001)],
                          'Fail': [dict(op='guard', joint='Ram', value=0.05, tolerance=0.001)]}
        raw['checks'] = [dict(kind='signal', signal='Enabled', value=True)]
        trace = controller.execute(*controller.prepare(raw, {}))
        self.assertFalse(trace['ok'])
        self.assertEqual(trace['events'], [])
        self.assertEqual(trace['frames'][0]['guards'], [])
        self.assertFalse(trace['frames'][0]['signals']['Enabled'])

    @unittest.skipUnless(find_spec('mujoco'), '需要 MuJoCo')
    def test_interrupted_motion_keeps_prior_collision_and_failure(self):
        from robotics.feedback import audit

        raw = load(PLAN)
        tasks = {'Move': [dict(op='line', tool='Face', target=[0.025, 0, 0.1], speed=0.2)],
                 'Stop': [dict(op='delay', seconds=0.1),
                          dict(op='guard', joint='Ram', value=0.04, tolerance=0.0001)]}
        raw['checks'] = raw['checks'][:1]
        raw['obstacles'] = [dict(kind='box', pose=[0.03, 0, 0.1, 0, 0, 0], size=[0.004, 0.04, 0.04])]
        records = []
        for order in (tasks, dict(reversed(list(tasks.items())))):
            with TemporaryDirectory() as tmp:
                plan, out = Path(tmp) / 'plan.json', Path(tmp) / 'out'
                plan.write_text(json.dumps(dict(raw, program=order)))
                proc = subprocess.run([sys.executable, '-B', str(ROOT / 'scripts/rsq.py'), 'control',
                                       str(plan), '--out', str(out)], capture_output=True)
                self.assertEqual(proc.returncode, 1, proc.stderr)
                self.assertEqual(len(list(out.iterdir())), 7)
                self.assertTrue(audit(plan, out)['reproduced'])
                verdict = load(out / 'verdict.json')
                self.assertEqual(verdict['first_unmet']['t'], 0.05)
                self.assertEqual(verdict['controller_failure']['t'], 0.10)
                self.assertEqual(verdict['controller_failure']['task'], 'Stop')
                trace = load(out / 'trace.json')
                self.assertTrue(all(e['end'] < len(trace['frames']) for e in trace['events']))
                commands = [r['command'] for r in load(out / 'samples.json')['records']]
                records.append((trace, commands, verdict, load(out / 'mujoco.json')))
        self.assertEqual(*records)
