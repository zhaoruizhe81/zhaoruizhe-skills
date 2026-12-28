"""P33 graph generation, analytical reference mechanisms, interval failures and replay."""

import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / 'examples' / 'topology'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

if find_spec('numpy'):
    from robotics import assembly_audit, controller, topology
    from robotics.assembly import matrix
    from robotics.project import encode, sha


def example(key):
    return load(EXAMPLES / f'{key}.json')


def port(body, x=0, y=0, z=0):
    return dict(body=body, pose=[x, y, z, 0, 0, 0])


def joint(key, body, axis, kind='prismatic'):
    return dict(id=key, kind=kind, a=port('base'), b=port(body), axis=axis, limits=[-20, 20], speed=100)


def compact(edges, drives):
    shape = dict(kind='box', size=[0.01] * 3, pose=[0] * 6)
    ids = sorted({e[k]['body'] for e in edges for k in ('a', 'b')} - {'base'})
    return dict(version=1, name='Trial', dt=0.25, refinements=0, bodies={k: [shape] for k in ids},
                connections=edges, tools={'Probe': dict(link=ids[-1], pose=[0] * 6)},
                drives={k: dict(law='linear', points=[[0, 0], [0.25, v]]) for k, v in drives.items()})


@unittest.skipUnless(find_spec('numpy'), 'P33 需要 NumPy')
class Topology(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.n = 0

    def run_spec(self, spec, failure=None):
        self.n += 1
        self.out = self.root / f'case{self.n}'
        self.request = self.root / f'request{self.n}.json'
        self.request.write_bytes(encode(spec))
        result = topology.run(self.request, self.out)
        self.assertEqual(result, load(self.out / 'result.json'))
        self.assertEqual(result['ok'], failure is None, result)
        self.assertFalse(result['delivered'])
        if failure:
            self.assertEqual(result['first_unmet']['code'], failure, result)
            self.assertFalse((self.out / 'plan.json').exists())
            return result
        self.assertTrue(result['v3_replayed'])
        self.trace = load(self.out / 'trace.json')
        self.graph = load(self.out / 'topology.json')
        self.plan = load(self.out / 'plan.json')
        self.assertEqual(result['frames'], len(self.trace['frames']))
        self.assertEqual(len(self.trace['intervals']), result['frames'] - 1)
        for key in ('max_closure_m', 'max_closure_rad', 'max_drive_error'):
            self.assertLessEqual(result[key], result['tolerance'])
        return result

    def replay(self):
        result = topology.audit(self.request, self.out)
        self.assertTrue(result.pop('reproduced'))
        self.assertIs(result.pop('archived_replay'), result['ok'])
        self.assertEqual(result, load(self.out / 'result.json'))

    def test_tilted_four_bar_and_dense_independent_world_measurement(self):
        spec = example('fourbar')
        result = self.run_spec(spec)
        self.assertEqual(result['cycle_rank'], 1)
        self.assertEqual(self.graph['cycles'][0]['cut'], 'Pin')
        self.assertEqual(len(self.graph['cycles'][0]['path']), 4)
        self.assertGreater(result['min_rank_margin'], 0.1)
        self.assertGreater(result['refinements'], 0)
        self.assertEqual(self.trace['axes'], ['Crank', 'Elbow', 'Rocker', 'Pin'])
        self.assertEqual(self.trace['v3_axes'], ['Crank', 'Rocker', 'Elbow'])
        rows = self.trace['frames']
        for i, (left, right) in enumerate(zip(rows, rows[1:])):
            bound = self.trace['intervals'][i]
            for j in range(17):
                f = j / 16
                a, b, c, d = [x + f * (y - x) for x, y in zip(left['q'], right['q'])]
                elbow = 0.14 * complex(math.cos(a), math.sin(a))
                lever = 0.36 + 0.25 * complex(math.cos(c), math.sin(c))
                bridge = elbow + 0.32 * complex(math.cos(a + b), math.sin(a + b))
                self.assertLessEqual(abs(lever - bridge), bound['meters'] + 1e-12)
                self.assertLessEqual(abs(c - (a + b + d)), bound['radians'] + 1e-12)
                t = left['t'] + f * result['dt']
                self.assertLessEqual(abs(a - (0.55 + 0.6 * t * t * (3 - 2 * t))), bound['drive'] + 1e-12)
                if j == 0:
                    tip = elbow + complex(0.16, 0.04) * complex(math.cos(a + b), math.sin(a + b))
                    world = matrix(spec['base']) @ [tip.real, tip.imag, 0.035, 1]
                    self.assertLess(math.dist(world[:3], left['tools']['Tip'][:3]), 1e-10)
                    self.assertGreater(left['branch_areas'][0], 0)
        self.replay()

    def test_crossed_assembly_branch_and_wrong_side(self):
        spec = example('fourbar')
        spec['branches'][0]['side'] = -1
        self.run_spec(spec, 'branch')
        spec['seed'] = {'Elbow': -1.7, 'Rocker': -2.1, 'Pin': -0.88}
        self.run_spec(spec)
        for row in self.trace['frames']:
            self.assertLess(row['q'][2], -1)
            self.assertGreater(row['branch_areas'][0], 0)

    def test_two_cycles_share_slide_and_move_out_of_plane(self):
        spec = example('coupled')
        result = self.run_spec(spec)
        self.assertEqual(result['cycle_rank'], 2)
        self.assertEqual([c['cut'] for c in self.graph['cycles']], ['EndPin', 'Tie'])
        self.assertEqual(next(r['sign'] for r in self.graph['tree'] if r['edge'] == 'Slide'), -1)
        for cycle in self.graph['cycles']:
            self.assertIn('Slide', [step['edge'] for step in cycle['path']])
        for row in self.trace['frames']:
            motor, crank, rod, slide, lift = row['q']
            self.assertAlmostEqual(motor, 0.5 + 0.9 * (1 - math.cos(math.pi * row['t'] / 1.2)), places=10)
            self.assertAlmostEqual(crank, motor / 2)
            h = 0.05 - 0.1 * math.sin(crank)
            x = 0.1 * math.cos(crank) + math.sqrt(0.33 ** 2 - h ** 2)
            y = math.sqrt(0.26 ** 2 - 0.08 ** 2 - (0.56 - x) ** 2)
            self.assertAlmostEqual(rod, math.asin(h / 0.33) - crank, places=9)
            self.assertAlmostEqual(slide, x, places=9)
            self.assertAlmostEqual(lift, y, places=9)
            self.assertLess(math.dist(row['tools']['Gauge'][:3], [0.56, y + 0.05, 0.12]), 1e-9)
        self.assertLess(math.dist(self.trace['frames'][0]['q'], self.trace['frames'][-1]['q']), 1e-9)

    def test_gear_crossed_belt_and_lead_screw_limits_and_legacy_execution(self):
        result = self.run_spec(example('transmission'))
        self.assertEqual(result['cycle_rank'], 0)
        self.assertLess(result['max_transmission_error'], 1e-12)
        a, prepared = controller.prepare(self.plan, {})
        replay = controller.execute(a, prepared)
        self.assertTrue(assembly_audit.inspect(a, prepared, replay)['ok'])
        self.assertEqual(len(replay['frames']), result['frames'])
        for frame, saved in zip(replay['frames'], self.trace['frames']):
            x, gear, belt, feed = frame['q']
            self.assertEqual(frame['q'], saved['q'])
            self.assertAlmostEqual(gear, -x / 2)
            self.assertAlmostEqual(belt, x)
            self.assertAlmostEqual(feed, 0.01 + 0.012 * x / math.tau)
            self.assertAlmostEqual(frame['tools']['Tip'][2], 0.11 + feed)
        self.assertAlmostEqual(max(row['q'][3] for row in replay['frames']), 0.022)
        self.assertAlmostEqual(replay['frames'][-1]['q'][3], 0.016)

    def test_internal_mesh_left_hand_and_multiple_independent_drives(self):
        spec = compact([joint('A', 'M', [0, 1, 0], 'revolute'), joint('B', 'G', [0, 1, 0], 'revolute'),
                        joint('C', 'N', [0, 1, 0]), joint('D', 'Rail', [0.6, 0, 0.8])], {'A': 1., 'D': 0.2})
        spec['transmissions'] = [dict(kind='gear', input='A', output='B', teeth=[45, 15], internal=True),
                                 dict(kind='screw', input='B', output='C', lead=0.1, left_hand=True, offset=1)]
        self.run_spec(spec)
        q = self.trace['frames'][-1]['q']
        self.assertEqual(q[:2], [1, 3])
        self.assertAlmostEqual(q[2], 1 - 0.3 / math.tau)
        self.assertEqual(q[3], 0.2)
        self.assertAlmostEqual(self.trace['frames'][-1]['bodies']['Rail'][2], 0.16)

    def test_reversed_rotated_ports_and_prismatic_cut(self):
        x, y = joint('X', 'Left', [1, 0, 0]), joint('Y', 'Right', [0, 1, 0])
        cut = dict(joint('Cut', 'Right', [1, 0, 0]), a=port('Left'))
        spec = compact([x, y, cut], {'X': 0.2})
        self.run_spec(spec)
        self.assertEqual(self.trace['v3_axes'], ['X', 'Y'])
        self.assertAlmostEqual(self.trace['frames'][-1]['q'][2], -0.2)
        # Swap the grounded side, offset the child port, then rotate into the world.
        r = joint('Swivel', 'Arm', [0, 0, -1], 'revolute')
        r['a'] = port('Arm', 0.3)
        r['b'] = port('base', 0.1, 0.2, 0.3)
        r['b']['pose'][3] = math.pi / 2
        spec = compact([r, dict(id='Socket', kind='fixed', a=port('Arm'), b=port('Wrist', 0.1))],
                       {'Swivel': math.pi / 2})
        self.run_spec(spec)
        actual = self.trace['frames'][-1]['bodies']['Wrist'][:3]
        self.assertLess(math.dist(actual, [0.1, 0.2, -0.1]), 1e-10)

    def test_unreachable_motion_replayed_without_export(self):
        result = self.run_spec(example('unreachable'), 'closure')
        self.assertAlmostEqual(result['first_unmet']['t'], 0.2)
        self.replay()
        (self.out / 'plan.json').write_text('{}')
        with self.assertRaises(ValueError):
            topology.audit(self.request, self.out)

    def test_endpoint_closure_does_not_certify_the_chord(self):
        spec = example('unreachable')
        spec.update(dt=0.25, tolerance=0.001, seed={'Y': 0.25})
        spec['drives']['X']['points'] = [[0, 0], [0.25, 0.2]]
        result = self.run_spec(spec, 'interpolation')
        self.assertEqual(result['first_unmet']['t'], 0.125)
        self.assertIn('0.026393', result['first_unmet']['reason'])
        spec['refinements'] = 5
        result = self.run_spec(spec)
        self.assertGreater(result['refinements'], 0)
        self.assertAlmostEqual(self.trace['frames'][-1]['q'][1], 0.15)
        for left, right, bounds in zip(self.trace['frames'], self.trace['frames'][1:], self.trace['intervals']):
            for u in (0.17, 0.49, 0.71):
                q = [a + (b - a) * u for a, b in zip(left['q'], right['q'])]
                self.assertLessEqual(abs(math.hypot(*q) - 0.25), bounds['meters'] + 1e-12)

    def test_two_revolutions_hide_the_error_at_both_ends_and_midpoint(self):
        result = self.run_spec(example('between'), 'interpolation')
        self.assertEqual(result['first_unmet']['t'], 0.0625)
        self.assertIn('0.1 m', result['first_unmet']['reason'])

    def test_dead_point_free_axis_and_conflicting_closure(self):
        spec = example('unreachable')
        spec.update(seed={'Y': 0.})
        spec['drives']['X']['points'] = [[0, 0.25], [0.5, 0.2]]
        self.run_spec(spec, 'singular')
        spec['connections'].pop()
        self.run_spec(spec, 'singular')
        spec = example('unreachable')
        spec['connections'].append(dict(spec['connections'][-1], id='Duplicate'))
        self.run_spec(spec, 'redundant')
        spec = example('unreachable')
        spec['connections'][-1] = dict(id='Lock', kind='fixed', a=port('AlongX'), b=port('AlongY'))
        spec['drives']['X']['points'][0][1] = 0
        self.run_spec(spec, 'conflict')

    def test_drive_peak_and_follower_limits(self):
        spec = example('transmission')
        spec['connections'][-1]['limits'][1] = 0.021
        self.run_spec(spec, 'limit')
        spec = example('transmission')
        spec['connections'][-1]['speed'] = 0.011
        self.run_spec(spec, 'speed')
        spec = example('fourbar')
        spec.update(refinements=0)
        spec['connections'][-1]['speed'] = 0.03
        self.run_spec(spec, 'speed')

    def test_graph_and_coordinate_contract(self):
        spec = example('transmission')
        base = spec['transmissions']
        for rows in (base + [base[0]], [dict(base[0], output='Gear')], [dict(base[1], crossed=1)],
                     [dict(base[0], lead=0)], [dict(base[2], teeth=[True, 20])],
                     [dict(base[1], radii=[-1, 2])], [dict(base[1], output='Input')],
                     [base[1], dict(base[2], input='Belt')], [dict(base[0], output='Foreign')]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                self.run_spec(dict(spec, transmissions=rows))
        for change in (dict(extra=0), dict(seed={'Gear': 0}), dict(tolerance=False), dict(refinements=-1),
                       dict(bodies={**spec['bodies'], 'Other': spec['bodies']['Wheel']}),
                       dict(drives={'Input': dict(law='linear', points=[[0, 1], [0.011, 2]])}),
                       dict(connections=spec['connections'] + [spec['connections'][0]]),
                       dict(tools={'Bad': dict(link='Absent', pose=[0] * 6)})):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.run_spec(dict(spec, **change))

    def test_reject_rehashed_changes_and_wrong_original_bytes(self):
        spec = compact([joint('A', 'M', [1, 0, 0])], {'A': 0.3})
        self.run_spec(spec)
        with self.assertRaises(ValueError):
            topology.run(self.request, self.out)
        manifest = load(self.out / 'manifest.json')
        for key in ('trace.json', 'plan.json', 'result.json', 'topology.json'):
            file = self.out / key
            original = file.read_bytes()
            data = load(file)
            if key == 'trace.json':
                data['frames'][-1]['tools']['Probe'][0] = 9
            elif key == 'plan.json':
                data['program']['Linkage'][0]['to']['A'] = 0.2
            else:
                data['cycle_rank'] = 1
            file.write_bytes(encode(data))
            forged = deepcopy(manifest)
            forged['files'][key] = sha(file.read_bytes())
            (self.out / 'manifest.json').write_bytes(encode(forged))
            with self.assertRaisesRegex(ValueError, key):
                topology.audit(self.request, self.out)
            file.write_bytes(original)
        (self.out / 'manifest.json').write_bytes(encode(manifest))
        self.replay()
        self.request.write_bytes(self.request.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'source.json'):
            topology.audit(self.request, self.out)


if __name__ == '__main__':
    unittest.main()
