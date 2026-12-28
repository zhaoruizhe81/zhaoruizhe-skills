import json
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'coupled'
sys.path.insert(0, str(ROOT / 'scripts'))

if not (find_spec('mujoco') and find_spec('numpy')):
    raise unittest.SkipTest('闭环实测需要 numpy 和 mujoco')

from robotics import coupled
from robotics.execution import execute
from robotics.project import encode, sha
from robotics.workcell import load_cell


def example():
    return json.loads((EX / 'align.json').read_bytes())


def press():
    raw = json.loads((EX / 'press.json').read_bytes())
    raw['mechanism']['dt'] = 0.001
    raw['mechanism']['program']['Press'] = [dict(op='delay', seconds=0.001)]
    raw['checks'] = raw['checks'][2:]
    return raw


class ClosedLoop(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.plan = self.root / 'test.json'
        self.out = self.root / 'run'

    def replay(self, source):
        if isinstance(source, dict):
            self.plan.write_bytes(encode(source))
        else:
            self.plan = EX / (source + '.json')
        result = coupled.run(self.plan, self.out)
        self.assertEqual(coupled.audit(self.plan, self.out), dict(result, reproduced=True))
        return result

    def read(self, name):
        return json.loads((self.out / name).read_bytes())

    def test_measured_guard_and_delayed_input(self):
        raw = example()
        mech = raw['mechanism']
        raw['bindings'] = {'Seen': 'Gap'}
        mech['inputs'] = {'Seen': dict(source='analog', initial=0, threshold=0.18, max_age=0.05)}
        mech['program']['Adjust'].extend([
            dict(op='guard', joint='Lift', value=0.03, tolerance=0.0001),
            {'op': 'if', 'signal': 'Seen', 'value': True,
             'then': [dict(op='set', signal='Arrived', value=True)],
             'else': [dict(op='set', signal='Arrived', value=False)]},
        ])
        raw['checks'].append(dict(kind='signal', signal='Arrived', value=True))
        result = self.replay(raw)
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(result['recovery']['attempts'], 1)
        commands = self.read('scans.json')['frames']
        self.assertEqual(commands[-1]['q'], [0])
        self.assertAlmostEqual(self.read('actual.json')[-1]['q'][0], 0.03, places=4)
        first = commands[1]['inputs']['Seen']
        self.assertEqual(first['seq'], 7)
        self.assertAlmostEqual(first['t'], 0.007)
        raw['samples'] = [dict(tick=1, samples=[dict(signal='Seen', seq=900, t=0.01, value=0)])]
        with self.assertRaisesRegex(ValueError, '绑定冲突'):
            coupled.validate(raw, self.root)

    def test_failed_guard_reads_plant_not_reference(self):
        raw = example()
        raw['mechanism']['program']['Adjust'].append(
            dict(op='guard', joint='Lift', value=0, tolerance=0.0001))
        result = self.replay(raw)
        self.assertEqual(result['first_unmet']['code'], 'controller')
        self.assertEqual(result['steps'], 900)
        self.assertFalse(self.read('scans.json')['ok'])

    def test_diagnostic_channel_cannot_feed_release(self):
        raw = press()
        raw['sensors']['Travel'] = dict(kind='position', axis='Jaw', required=False,
                                        faults=[dict(kind='drop', start=0, steps=5)])
        raw['bindings'] = {'Permit': 'Travel'}
        raw['mechanism']['inputs'] = {'Permit': dict(source='analog', threshold=0.001,
                                                    initial=0.002, max_age=0.01)}
        with self.assertRaisesRegex(ValueError, 'required=true'):
            coupled.validate(raw, self.root)
        raw['sensors']['Travel']['required'] = True
        result = self.replay(raw)
        self.assertEqual(result['steps'], 0)
        self.assertEqual(result['first_unmet']['code'], 'sensor_failure')

    def test_search_travel_includes_final_step(self):
        raw = press()
        raw['servo']['axes']['Jaw']['travel'] = 1e-5
        result = self.replay(raw)
        self.assertEqual(result['steps'], 1)
        self.assertEqual(result['first_unmet']['code'], 'force_travel')
        self.assertGreater(result['first_unmet']['actual'], 1e-5)
        self.assertFalse((self.out / 'stop.json').exists())

    def test_overtravel_interlock_keeps_failure_endpoint(self):
        raw = press()
        raw['mechanism']['assembly']['links'][0]['limits'][1] = 4e-5
        raw['mechanism']['program']['Press'].insert(0, dict(op='set', signal='Holding', value=True))
        raw['checks'].append(dict(kind='interlock', signal='Holding', tool='Tip',
                                  target=[0.02, 0, 0], tolerance=0.0001))
        result = self.replay(raw)
        self.assertEqual(result['first_unmet']['code'], 'limit')
        self.assertEqual(result['steps'], 2)
        actual = self.read('actual.json')[-1]['q'][0]
        self.assertGreater(actual, 4e-5)
        self.assertAlmostEqual(result['checks'][-1]['actual'], actual)
        self.assertAlmostEqual(result['checks'][-1]['worst_at'], 0.002)

    def test_extreme_turn_retains_first_failure_when_interpolation_is_unresolved(self):
        raw = press()
        joint = raw['mechanism']['assembly']['links'][0]
        joint.update(joint='revolute', axis=[0, 0, 1], limits=[-0.02, 4e-5])
        joint['shapes'][0]['size'] = [0.002, 0.002, 0.04]
        raw['physics']['links']['Jaw']['mass'] = 0.00135
        raw['sensors']['Contact']['delay'] = 1
        raw['mechanism']['program']['Press'].insert(0, dict(op='set', signal='Holding', value=True))
        baseline = self.replay(raw)
        self.assertEqual(baseline['first_unmet']['code'], 'limit')
        self.assertEqual(baseline['steps'], 2)
        self.out = self.root / 'locked'
        raw['checks'].append(dict(kind='interlock', signal='Holding', tool='Tip',
                                  target=[0.02, 0, 0], tolerance=0.0001))
        result = self.replay(raw)
        self.assertEqual(result['first_unmet'], baseline['first_unmet'])
        self.assertEqual(result['trace'], baseline['trace'])
        check = result['checks'][-1]
        self.assertFalse(check['ok'])
        self.assertEqual(check['status'], 'unresolved')
        self.assertEqual(check['interval'], [0.001, 0.002])
        self.assertIn('子步预算', check['detail'])

    def test_full_turn_does_not_disappear_at_loop_closure(self):
        def hinge(name, z, limit, speed):
            p = [0, 0, z, 0, 0, 0]
            return dict(id=name, kind='revolute', a=dict(body='base', pose=p), b=dict(body='Rotor', pose=p),
                        limits=[-limit, limit], speed=speed, axis=[0, 0, 1])

        topology = dict(version=1, name='Coaxial', dt=0.01,
                        bodies={'Rotor': [dict(kind='cylinder', size=[0.1, 0.1], pose=[0] * 6)]},
                        connections=[hinge('Motor', 0, 8, 700), hinge('Pin', 0.05, 0.1, 1)],
                        tools={'Tip': dict(link='Rotor', pose=[0, 0, 0.05, 0, 0, 0])},
                        drives={'Motor': dict(law='linear', points=[[0, 0], [0.01, 0]])})
        force = dict(mode='force', sensor='Reaction', target=-100 * math.pi, kp=0, kd=0, travel=8)
        raw = dict(version=4, topology=topology, servo=dict(axes={'Motor': force}),
                   physics=dict(dt=0.01, motors={'Motor': dict(limit=500)}, links={'Motor': dict(mass=1)}),
                   sensors={'Reaction': dict(kind='force', axis='Motor')},
                   checks=[dict(kind='speed', axis='Motor', maximum=650)])
        result = self.replay(raw)
        self.assertAlmostEqual(self.read('actual.json')[-1]['q'][0], math.tau)
        self.assertEqual(result['first_unmet']['code'], 'limit')
        self.assertLess(result['first_unmet']['t'], 0.01)
        self.assertGreater(result['first_unmet']['actual'], 0.1)

    def test_first_contact_stops_at_initial_state(self):
        raw = example()
        raw['mechanism']['obstacles'][0]['pose'][2] = 0.034
        result = self.replay(raw)
        self.assertFalse(result['ok'])
        self.assertEqual(result['steps'], 0)
        self.assertEqual(result['first_unmet']['t'], 0)
        self.assertEqual(len(self.read('actual.json')), 1)
        self.assertTrue(self.read('steps.jsonl')['state']['contacts'])

    def test_mid_scan_failure_and_changed_step(self):
        raw = example()
        del raw['servo']['recovery']
        result = self.replay(raw)
        self.assertEqual(result['first_unmet']['code'], 'sensor_failure')
        self.assertEqual(result['steps'], 122)
        self.assertEqual(len(self.read('actual.json')), 13)
        self.assertEqual(self.read('stop.json')['efforts']['Lift'], 0)
        with (self.out / 'steps.jsonl').open('r+b') as fp:
            fp.seek(200)
            fp.write(b'!')
        with self.assertRaisesRegex(ValueError, '物理步'):
            coupled.audit(self.plan, self.out)

    def test_closure_and_drives(self):
        result = self.replay('fourbar')
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(result['drives'], ['Crank'])
        self.assertTrue(result['closure']['peaks'])
        self.assertGreater(result['closure']['minimum_area'], 0.06)
        for k in set(result['axes']) - {'Crank'}:
            self.assertEqual(result['peaks']['effort'][k], 0)
        (self.out / 'graph.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError, 'graph.json'):
            coupled.audit(self.plan, self.out)

    def test_search_to_driven_rigid_body(self):
        result = self.replay('generated')
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(result['drives'], ['Motor'])
        self.assertEqual(result['peaks']['effort']['J1'], 0)
        self.assertEqual(result['peaks']['effort']['J2'], 0)
        self.assertTrue(self.read('search.json'))

    def test_pinned_model_and_physics_clock(self):
        raw = example()
        origin = self.root / 'source.json'
        origin.write_bytes(encode(raw['mechanism']) + b'\n')
        raw['mechanism'] = dict(path=origin.name, sha256=sha(origin.read_bytes()))
        self.plan.write_bytes(encode(raw))
        cell = load_cell(self.plan)
        self.assertEqual(cell.family, 'coupled')
        self.assertIn('sensor/Gap', cell.graph['nodes'])
        cell.save(self.root / 'model')
        copy = load_cell(self.root / 'model/cell.json')
        self.assertEqual(copy.fingerprint, cell.fingerprint)
        raw['physics']['dt'] = 0.0007
        with self.assertRaisesRegex(ValueError, '整数倍'):
            coupled.validate(raw, self.root)
        origin.write_bytes(origin.read_bytes().rstrip())
        with self.assertRaisesRegex(ValueError, '指纹'):
            load_cell(self.plan)
        copy.check_inputs()

    def test_execute_model_and_audit_directory(self):
        raw = example()
        raw['mechanism']['program']['Adjust'][0]['seconds'] = 0.05
        raw['mechanism']['checks'] = [dict(kind='duration', maximum=0.05)]
        self.plan.write_bytes(encode(raw))
        cell = load_cell(self.plan).save(self.root / 'cell')
        result = execute(cell, action='run', out=self.out)
        self.assertTrue(result['ok'], result)
        proof = execute(cell, action='audit', project=self.out)
        self.assertTrue(proof['ok'], proof)
        self.assertEqual(result['model'], proof['model'])
        self.assertEqual(proof['backend'], 'mujoco')
        with self.assertRaises(ValueError):
            execute(cell, backend='kinematic')
