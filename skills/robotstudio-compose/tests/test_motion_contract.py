import hashlib
import json
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from robotics import process_window

if find_spec('numpy') and find_spec('mujoco'):
    from robotics import coupled, controller
    from robotics.project import encode


class ProcessWindow(unittest.TestCase):
    def test_open_left_closed_right_clock(self):
        spec = dict(kind='window', metric='force', axis='X', minimum=-6, maximum=-4,
                    start=0.009, end=0.018)
        process_window.validate(spec, ['X'])
        window = process_window.Window(spec)
        for i in range(21):
            window.record(dict(t=i * 0.001, force={'X': -5 if 10 <= i < 18 else 0}), {})
        result = window.result(0.02)
        self.assertFalse(result['ok'])
        self.assertEqual(result['actual']['samples'], 9)
        self.assertEqual(result['actual']['failed'], 1)
        self.assertAlmostEqual(result['actual']['first_unmet']['t'], 0.018)
        self.assertFalse(process_window.Window(spec).result(.03)['ok'])
        self.assertFalse(window.result(.017)['actual']['complete'])

    def test_sum_force_is_not_contact_presence(self):
        c = dict(kind='window', a='Jaw', b='Slug', metric='normal', minimum=1, maximum=5,
                 start=0, end=.02)
        process_window.validate(c, bodies={'Jaw', 'Slug'})
        state = dict(contacts=[dict(a='Slug', b='Jaw', normal=2), dict(a='Jaw', b='Slug', normal=1),
                               dict(a='Slug', b='Table', normal=5)])
        self.assertEqual(process_window.sample(c, state, {}), 3)
        state['contacts'] = [dict(a='Slug', b='Jaw', normal=0)]
        self.assertEqual(process_window.sample(c, state, {}), 0)
        self.assertEqual(process_window.sample(dict(c, metric='gap'), state, {}), 0)
        self.assertEqual(process_window.sample(dict(c, metric='gap'), dict(contacts=[]), {}), 1)
        for change in [dict(a='Slug'), dict(a='Missing'), dict(start=.02), dict(minimum=6)]:
            with self.assertRaises(ValueError):
                process_window.validate(dict(c, **change), bodies={'Jaw', 'Slug'})


@unittest.skipUnless(find_spec('numpy') and find_spec('mujoco'), '实测需要 NumPy 和 MuJoCo')
class ActualMotion(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.raw = json.loads((ROOT / 'examples/coupled/align.json').read_bytes())
        self.raw.pop('sensors')
        self.raw['servo'] = {}
        self.raw['physics']['gravity'] = [0, 0, 0]
        self.m = self.raw['mechanism']
        self.m['checks'][0]['value'] = 0
        self.m['program']['Adjust'] = [dict(op='delay', seconds=.02)]

    def replay(self):
        plan, out = self.root / 'test.json', self.root / 'out'
        plan.write_bytes(encode(self.raw))
        result = coupled.run(plan, out)
        self.assertEqual(coupled.audit(plan, out), dict(result, reproduced=True))
        return result

    def round_trip(self):
        self.m['program']['Adjust'] = [dict(op='line', speed=.2, target=[0, 0, z], tool='TCP')
                                       for z in [.05, .03]] + [dict(op='delay', seconds=.1)]
        self.raw['checks'] = [dict(kind='at', tool='TCP', target=[0, 0, .03], tolerance=.0001)]

    def test_tool_and_joint_include_same_decimal_boundary(self):
        self.m['assembly']['links'][0].update(home=.1201, limits=[-.2, .2])
        self.m['assembly']['tools']['TCP']['pose'][2] = 0
        self.m['checks'][0]['value'] = .12
        self.raw['checks'] = [dict(kind='at', tool='TCP', target=[0, 0, .12], tolerance=.0001)]
        self.m['inputs'] = dict(ByAxis=dict(source='joint', joint='Lift', value=.12, tolerance=.0001),
                                ByTool=dict(source='tool', tool='TCP', target=[0, 0, .12], tolerance=.0001))
        self.assertTrue(self.replay()['ok'])
        signals = json.loads((self.root / 'out/scans.json').read_bytes())['frames'][0]['signals']
        self.assertTrue(signals['ByTool'] and signals['ByAxis'])
        for j in (0, 1, 2, 3, 4, 5):
            value, goal = [0] * 6, [0] * 6
            value[j], goal[j] = .1201, .12
            self.assertEqual(controller.difference(value, goal), .0001)
            value[j] = math.nextafter(value[j], math.inf)
            self.assertGreater(controller.difference(value, goal), .0001)

    def test_late_packet_cannot_disappear(self):
        self.m['inputs'] = dict(Part=dict(source='digital', max_age=.5, initial=False))
        self.raw['samples'] = [dict(tick=3, samples=[dict(signal='Part', seq=1, t=.03, value=True)])]
        result = self.replay()
        self.assertEqual(result['first_unmet']['code'], 'unused_input')
        self.assertEqual(result['unused_ticks'], [3])

    def test_missing_return_trip_despite_correct_endpoint(self):
        self.round_trip()
        self.raw['servo'] = dict(axes=dict(Lift=dict(mode='pid', kp=0, kd=0, ki=0)))
        result = self.replay()
        self.assertTrue(all(x['ok'] for x in result['checks']))
        self.assertEqual(result['first_unmet']['code'], 'motion')
        self.assertEqual([x['axes'][0]['measured'] for x in result['motion']], [0, 0])

    def test_orthogonal_ik_residual_is_not_a_stroke(self):
        self.round_trip()
        links = self.m['assembly']['links']
        links.append(dict(id='Side', parent='Lift', joint='prismatic', axis=[0, 0, 1],
                          origin=[0, 0, .03, 0, math.pi/2, 0], limits=[-.1, .1], speed=.5,
                          shapes=[dict(kind='box', pose=[0]*6, size=[.01]*3)]))
        self.m['assembly']['tools']['TCP'].update(link='Side', pose=[0]*6)
        self.raw['physics']['motors']['Side'] = dict(limit=12, frictionloss=.1)
        result = self.replay()
        self.assertTrue(result['ok'], result['first_unmet'])
        trace = json.loads((self.root / 'out/scans.json').read_bytes())
        peak = max(abs(f['q'][1]) for f in trace['frames'])
        self.assertLess(peak, 1e-12)
        for row in result['motion']:
            self.assertEqual([a['axis'] for a in row['axes']], ['Lift'])
            self.assertTrue(row['tool']['ok'])

    def test_explicit_sub_picometre_stroke_still_requires_progress(self):
        self.m['program']['Adjust'] = [dict(op='joint', to={'Lift': 5e-13})]
        self.raw['servo'] = dict(axes=dict(Lift=dict(mode='pid', kp=0, kd=0, ki=0)))
        result = self.replay()
        self.assertEqual(result['first_unmet']['code'], 'motion')
        self.assertEqual(result['motion'][0]['axes'][0]['measured'], 0)

    def test_visits_only_on_scan_boundaries(self):
        self.round_trip()
        self.m['checks'].append(dict(kind='visits', tool='TCP', tolerance=.00007,
                                     targets=[[0, 0, .0346], [0, 0, .0355]]))
        result = self.replay()
        self.assertTrue(all(x['ok'] for x in result['motion']))
        self.assertEqual(result['first_unmet']['check']['kind'], 'visits')
        self.assertEqual(result['first_unmet']['actual'], [])
        rows = (self.root / 'out/steps.jsonl').read_bytes().splitlines()
        for i, z in [(23, .0346), (27, .0355)]:
            self.assertLess(abs(json.loads(rows[i])['state']['tools']['TCP'][2] - z), .00007)

    def test_position_only_line_allows_rotation(self):
        link = self.m['assembly']['links'][0]
        link.update(joint='revolute', axis=[0, 0, 1], origin=[0]*6, limits=[-1, 1], speed=2)
        self.m['assembly']['tools']['TCP']['pose'] = [.1, 0, 0, 0, 0, 0]
        goal = [.1 * math.cos(.04), .1 * math.sin(.04), 0]
        self.m.update(dt=.05, obstacles=[], checks=[dict(kind='duration', maximum=1)],
                      program=dict(Draw=[dict(op='line', tool='TCP', target=goal, speed=.1),
                                         dict(op='delay', seconds=.1)]))
        self.raw['checks'] = [dict(kind='at', tool='TCP', target=goal, tolerance=.0001)]
        result = self.replay()
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertGreater(result['motion'][0]['axes'][0]['measured'], .03)

    def test_window_force_recognizes_impedance_contact(self):
        self.raw = json.loads((ROOT / 'examples/coupled/impedance.json').read_bytes())
        self.raw['checks'][0] = dict(kind='window', metric='force', axis='Jaw', minimum=-3.005,
                                    maximum=-2.995, start=.299, end=.4)
        result = self.replay()
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertTrue(result['motion'][0]['axes'][0]['contact_end'])

    def press_on_rail(self, lateral=False):
        raw = json.loads((ROOT / 'examples/coupled/impedance.json').read_bytes())
        m, p = raw['mechanism'], raw['physics']
        links = m['assembly']['links']
        links[0].update(parent='Rail', home=0 if lateral else -.002)
        links.insert(0, dict(id='Rail', parent='base', joint='prismatic', origin=[0]*6,
                             axis=[0, 1, 0] if lateral else [1, 0, 0], limits=[-.1, .1], speed=.15,
                             shapes=[dict(kind='box', pose=[0, 0, .06, 0, 0, 0], size=[.01]*3)]))
        p['links']['Rail'] = dict(mass=1)
        p['motors']['Rail'] = dict(limit=60)
        p['gravity'] = [0, 0, 0]
        if lateral:
            p['links']['Jaw']['friction'] = 0
        steps = [dict(op='joint', to={'Jaw': .012 if lateral else .007})]
        m.update(dt=.1, timeout=2, checks=[dict(kind='duration', maximum=2)], program=dict(Pick=steps))
        raw['checks'] = [dict(kind='force', axis='Jaw', value=-3 if lateral else -.69,
                              tolerance=.05 if lateral else .01, seconds=.05)]
        self.raw = raw
        return steps

    def test_supported_axis_preserves_lateral_tcp_tracking(self):
        hashes = set()
        for op, disabled in [('joint', False), ('line', False), ('move', False), ('line', True)]:
            with self.subTest(op=op, disabled=disabled):
                steps = self.press_on_rail(lateral=True)
                steps.append(dict(op='delay', seconds=.1))
                for y in (-.01, 0):
                    steps.append(dict(op=op, to={'Rail': y}) if op == 'joint' else
                                 dict(op=op, tool='Tip', target=[.032, y, 0], speed=.12))
                steps.append(dict(op='delay', seconds=.25))
                self.raw['checks'].append(dict(kind='window', metric='force', axis='Jaw',
                                               minimum=-3.01, maximum=-2.99, start=.2, end=.4))
                if disabled:
                    self.raw['servo']['axes']['Rail'] = dict(mode='pid', kp=0, kd=0)
                digest = hashlib.sha256()
                result = coupled.Experiment(self.raw, self.root).execute(digest.update)
                self.assertEqual([r['lost'] for r in result['process']], [0, 0])
                if disabled:
                    self.assertEqual(result['first_unmet']['code'], 'motion')
                else:
                    self.assertTrue(result['ok'], result['first_unmet'])
                    hashes.add(digest.digest())
        self.assertEqual(len(hashes), 1)

    def test_correction_during_delay_still_requires_pressure(self):
        steps = self.press_on_rail()
        steps.append(dict(op='delay', seconds=.7))
        self.raw['sensors']['Pulse'] = dict(kind='position', axis='Rail', faults=[
            dict(kind='offset', value=-1, start=200, steps=170)])
        self.raw['servo']['corrections'] = [dict(axis='Rail', sensor='Pulse', gain=.01,
                                                limit=.01, rate=.1, target=0)]
        result = self.replay()
        self.assertTrue(all(c['ok'] for c in result['checks']))
        self.assertEqual(result['first_unmet']['code'], 'pressure_loss')
        self.assertGreaterEqual(result['first_unmet']['lost'], 259)

    def test_opposite_pressure_windows_have_order_independent_verdict(self):
        steps = self.press_on_rail()
        self.raw['mechanism']['obstacles'].append(dict(kind='box', pose=[-.046, 0, 0, 0, 0, 0],
                                                       size=[.04, .08, .08]))
        self.raw['physics']['allow'].append(['Jaw', 'obstacle/1'])
        steps.extend([dict(op='joint', to={'Rail': y}) for y in (-.01, 0)])
        steps.extend([dict(op='delay', seconds=.25), dict(op='joint', to={'Jaw': -.007}),
                      dict(op='delay', seconds=.3)])
        window = dict(kind='window', metric='force', axis='Jaw')
        self.raw['checks'] = [dict(window, minimum=-.7, maximum=-.68, start=.549, end=.6),
                              dict(window, minimum=.68, maximum=.7, start=.949, end=1)]
        for _ in range(2):
            self.raw['checks'].reverse()
            result = coupled.Experiment(self.raw, self.root).execute(lambda _: None)
            self.assertTrue(all(c['ok'] for c in result['checks']))
            self.assertEqual(result['first_unmet']['code'], 'pressure_loss')
            self.assertEqual(result['first_unmet']['lost'], 100)

    def test_camera_at_home_cannot_cancel_a_stroke(self):
        self.raw = json.loads((ROOT / 'examples/online/follow.json').read_bytes())
        m = self.raw['mechanism']
        m['assembly']['base'] = [0]*6
        m['program']['Follow'] = [dict(op='line', tool='Tip', target=[.02, 0, 0], speed=.1),
                                  dict(op='line', tool='Tip', target=[0, 0, 0], speed=.1)]
        self.raw['physics']['gravity'] = [0, 0, 0]
        self.raw['physics']['loads']['Part']['pose'] = [0, 0, -.06, 0, 0, 0]
        for camera in self.raw['sensors'].values():
            camera.update(noise=0, delay=0, pose=[0, 0, -.65, 0, 0, 0])
        self.raw['servo']['axes'] = dict(Rail=dict(mode='pid', kp=0, ki=0, kd=0))
        self.raw['checks'][0]['target'] = [0, 0, 0]
        result = self.replay()
        self.assertEqual(result['first_unmet']['code'], 'motion')
        for event in result['motion'][:2]:
            rail = next(a for a in event['axes'] if a['axis'] == 'Rail')
            self.assertFalse(rail['ok'])
            self.assertGreater(rail['minimum_progress'], .009)
            self.assertEqual(rail['measured'], 0)

    def test_window_checks_every_step_and_rejects_incomplete_time(self):
        self.round_trip()
        window = dict(kind='window', metric='tracking', axis='Lift', start=.009, end=.018,
                      minimum=0, maximum=.002)
        self.raw['checks'] = [window, dict(window, maximum=.00001), dict(window, end=.5)]
        result = self.replay()
        ok, tight, long = result['checks'][-3:]
        self.assertTrue(ok['ok'])
        self.assertEqual(ok['actual']['samples'], 9)
        self.assertEqual(tight['actual']['failed'], 9)
        self.assertFalse(long['actual']['complete'])
        self.assertFalse(result['ok'])
