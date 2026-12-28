"""Control library validation, task timing, physical limits and scoped measurements."""

import hashlib
import importlib.util
import json
import math
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import behaviors

HAVE_NUMPY = importlib.util.find_spec('numpy') is not None
if HAVE_NUMPY:
    from robotics import assembly_audit, controller, machine

EX = ROOT / 'examples' / 'mechanisms'


class ControlLibrary(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'tool.json'
        self.module = load(EX / 'indexer.json')

    def save(self):
        data = json.dumps(self.module).encode()
        self.path.write_bytes(data)
        return dict(path=self.path.name, sha256=hashlib.sha256(data).hexdigest())

    def test_discover_and_pin(self):
        ref = self.save()
        found = behaviors.discover([self.path])
        self.assertEqual(found['modules'][0]['sha256'], ref['sha256'])
        self.assertEqual(found['modules'][0]['exports'], self.module['exports'])
        self.assertIn('guard', found['operations'])
        self.assertIn('pulse', found['checks'])
        self.assertFalse(found['native']['virtual_controller'])
        self.assertEqual(found['native']['native_choice']['reads'], 1)
        self.assertEqual(set(found['input']['sensors']), {'digital', 'analog', 'joint', 'tool'})
        self.assertIn('inputs', found['input']['optional'])
        self.assertIn('audit-control', found['entrypoints'])
        self.path.write_bytes(self.path.read_bytes() + b' ')
        with self.assertRaisesRegex(ValueError, '指纹'):
            behaviors.registry([ref], self.path.parent)

    def test_reject_uninvoked_exports_on_discovery(self):
        sample = self.module['exports']['ProbeAt']
        for update in [
            {'steps': [dict(op='unknown')]},
            {'checks': [dict(kind='okay')]},
            {'steps': [dict(op='guard', joint='Slide', value='$hold', tolerance=-1)]},
            {'steps': [dict(op='call', name='Missing', args={})]},
            {'steps': [dict(op='set', signal='$channel', value='$hold')]},
            {'steps': [dict(op='repeat', count=2, steps=[dict(op='delay', seconds='$undefined')])]},
            {
                'steps': [
                    {'op': 'if', 'signal': 'Pulse', 'value': True, 'then': sample['steps'], 'else': []}
                ]
            },
            {'steps': [dict(op='call', name='Unused', args={k: '$' + k for k in sample['params']})]},
        ]:
            with self.subTest(update=update):
                self.module['exports']['Unused'] = {**sample, **update}
                self.save()
                with self.assertRaises(ValueError):
                    behaviors.discover([self.path])

    def test_distinct_modules_can_compose(self):
        entry = self.module['exports'].pop('ProbeAt')
        self.module['exports']['Batch'] = {
            **entry,
            'steps': [dict(op='call', name='ProbeAt', args={k: '$' + k for k in entry['params']})],
        }
        self.save()
        self.assertEqual(len(behaviors.discover([self.path, EX / 'indexer.json'])['modules']), 2)
        self.module['exports']['probeat'] = entry
        self.save()
        with self.assertRaisesRegex(ValueError, '冲突'):
            behaviors.discover([self.path, EX / 'indexer.json'])

    def test_internal_cycle_and_unsafe_paths(self):
        ref = self.save()
        for bad in ['../tool.json', '/tool.json', 'plan.json', 'run.json', 'x/y/../../tool.json']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                behaviors.registry([dict(ref, path=bad)], self.path.parent)
        for i, j in [('A', 'B'), ('B', 'A')]:
            self.module['exports'][i] = dict(
                params={},
                steps=[dict(op='call', name=j, args={})],
                checks=[dict(kind='duration', maximum=1)],
            )
        with self.assertRaisesRegex(ValueError, '递归'):
            behaviors.registry([self.save()], self.path.parent)


@unittest.skipUnless(HAVE_NUMPY, '需要 NumPy')
class Controller(unittest.TestCase):
    def setUp(self):
        self.raw = load(EX / 'gauge.json')
        self.a, self.p, _ = machine.resolve(self.raw, EX)

    def test_scoped_calls(self):
        tr = controller.execute(self.a, self.p)
        self.assertEqual(len(tr['frames']), 164)
        self.assertEqual([r['branch'] for r in tr['events'] if r['op'] == 'if'], ['then'])
        calls = tr['calls']
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]['end'], calls[1]['start'])
        result = assembly_audit.inspect(self.a, self.p, tr)
        self.assertTrue(result['ok'])
        self.assertEqual(len(result['checks']), 12)
        calls[0]['checks'][0]['minimum'] = 0.39
        failed = assembly_audit.inspect(self.a, self.p, tr)
        self.assertFalse(failed['ok'])
        self.assertEqual(failed['first_unmet']['module'], 'ProbeAt')
        self.assertTrue(all(row['ok'] for row in failed['checks'][1:]))

    def test_read_previous_tick_regardless_of_task_order(self):
        yes = [dict(op='set', signal='Latch', value=True)]
        no = [dict(op='set', signal='Latch', value=False)]
        observe = {'op': 'if', 'signal': 'X', 'value': True, 'then': yes, 'else': no}
        self.raw.update(
            program={'Source': [dict(op='set', signal='X', value=True)], 'Logic': [observe, observe]},
            checks=[dict(kind='signal', signal='Latch', value=True)],
        )
        for _ in range(2):
            a, p, _ = machine.resolve(self.raw, EX)
            tr = controller.execute(a, p)
            self.assertEqual([r['signals']['Latch'] for r in tr['frames']], [False, False, True])
            self.raw['program'] = dict(reversed(self.raw['program'].items()))

    def test_block_guard_and_timeout(self):
        failure = controller.execute(self.a, self.p, 'Permit')['first_unmet']
        self.assertEqual((failure['task'], failure['t']), ('Arm', 2.0))
        self.assertIn('超时', failure['reason'])
        with self.assertRaisesRegex(ValueError, '未知屏蔽'):
            controller.execute(self.a, self.p, 'Unknown')
        guard = next(s for s in self.p['program']['Arm'] if s['op'] == 'guard')
        guard['value'] += 0.005
        tr = controller.execute(self.a, self.p)
        self.assertIn('联锁', tr['first_unmet']['reason'])
        self.assertFalse(any(f['signals']['Acquire'] for f in tr['frames']))

    def test_reject_wrong_types_owners_and_unreachable_refs(self):
        for extra in [
            dict(op='set', signal='Acquire', value=True),
            dict(op='joint', to={'Swing': 0}),
            dict(op='guard', joint='missing', value=1, tolerance=0.1),
            dict(op='wait', signal='missing', value=True, timeout=1),
            dict(op='set', signal='rsq_hold', value=False),
            dict(op='delay', seconds=True),
            dict(op='repeat', count=4096, steps=[dict(op='delay', seconds=0.01)]),
            dict(op='call', name='ProbeAt', args={}),
        ]:
            raw = deepcopy(self.raw)
            raw['program']['Gate'][-1]['else'].append(extra)
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                machine.resolve(raw, EX)

    def test_motion_speed_and_evidence(self):
        tr = controller.execute(self.a, self.p)
        for key in ('q', 'signals', 'tools', 't', 'guards'):
            frames = deepcopy(tr['frames'])
            if key == 'q':
                frames[1][key][0] = 1.2
            elif key == 't':
                frames[1][key] += 0.01
            elif key == 'guards':
                next(f for f in frames if f[key])[key][0]['value'] = 0.155
            else:
                frames[1][key].clear()
            with self.subTest(key=key), self.assertRaises(ValueError):
                assembly_audit.inspect(self.a, self.p, dict(tr, frames=frames))

    def test_linear_equivalent_heading_does_not_spin(self):
        self.raw['assembly']['tools']['Probe']['pose'][-1] = math.pi
        goal = [0.58, 0.10, 0.15, 0, 0, -math.pi]
        self.raw.update(
            program={'Arm': [dict(op='line', tool='Probe', target=goal, speed=0.05)]},
            checks=[dict(kind='at', tool='Probe', target=goal, tolerance=1e-5)],
        )
        a, p, _ = machine.resolve(self.raw, EX)
        tr = controller.execute(a, p)
        self.assertTrue(assembly_audit.inspect(a, p, tr)['ok'], tr['first_unmet'])
        self.assertLess(max(abs(row['q'][0]) for row in tr['frames']), 1e-6)

    def test_linear_and_unreachable(self):
        s = dict(op='line', tool='Probe', target=[0.58, 0.10, 0.15], speed=0.05)
        self.raw.update(
            program={'A': [s]},
            checks=[dict(kind='at', tool='Probe', target=s['target'], tolerance=1e-5)],
        )
        a, p, _ = machine.resolve(self.raw, EX)
        result, _ = machine.simulate(a, p, 'kinematic')
        self.assertTrue(result['ok'], result)
        self.assertGreaterEqual(result['duration'], 2)
        for action in [
            dict(op='joint', to={'Slide': 1}),
            dict(s, target=[20.0, 0, 0]),
            dict(s, target=[0.58, 0.1, 0.15, 0, 1.0, 0]),
        ]:
            a, p, _ = machine.resolve(dict(self.raw, program={'A': [action]}), EX)
            self.assertFalse(controller.execute(a, p)['ok'])

    def test_interlock_includes_the_tick_before_reset(self):
        self.raw.update(
            dt=0.25,
            program={
                'Arm': [dict(op='delay', seconds=0.25), dict(op='joint', to={'Swing': 0.1})],
                'Gate': [dict(op='set', signal='Latch', value=v) for v in [True, False]],
            },
            checks=[
                dict(
                    kind='interlock',
                    tool='Probe',
                    signal='Latch',
                    target=[0.58, 0.1, 0.25],
                    tolerance=0.001,
                )
            ],
        )
        a, p, _ = machine.resolve(self.raw, EX)
        proof, data = machine.simulate(a, p, 'kinematic')
        self.assertFalse(proof['ok'])
        self.assertEqual(proof['first_unmet']['worst_at'], 0.5)
        self.assertFalse(data['trace.json']['frames'][-1]['signals']['Latch'])
        self.assertAlmostEqual(proof['checks'][0]['actual'], 0.76 * math.sin(0.05))

    def test_instantaneous_tool_speed_limits_swing(self):
        angle = 1.2
        end = [0.2 + 0.38 * math.cos(angle), 0.10 + 0.38 * math.sin(angle), 0.25]
        self.raw['assembly']['links'][1]['speed'] = 10
        self.raw.update(
            dt=0.25,
            program={'Arm': [dict(op='move', tool='Probe', target=end, speed=1.81)]},
            checks=[dict(kind='at', tool='Probe', target=end, tolerance=1e-5)],
        )
        # The half-tick secant gives 1.797 m/s, but a single-tick turn would reach 1.824.
        a, p, _ = machine.resolve(self.raw, EX)
        proof, data = machine.simulate(a, p, 'kinematic')
        self.assertTrue(proof['ok'])
        self.assertEqual(proof['duration'], 0.5)
        self.assertAlmostEqual(proof['max_tcp_speeds']['Probe'], 0.912, places=5)
        tr = data['trace.json']
        tr['events'][0]['action']['speed'] = 0.91
        with self.assertRaisesRegex(ValueError, '末端超速'):
            assembly_audit.inspect(a, p, tr)
