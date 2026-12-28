"""Inverse geometry and actuator selection, without invoking the rigid-body backend."""

import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'morphology'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

if find_spec('numpy'):
    from robotics import topology
    from robotics.morphology_search import Request
    from robotics.topology_search import proposals, stock


def example(key):
    return load(EX / (key + '.json'))


def expand(spec):
    req = Request(spec)
    return list(proposals(req, stock(req)))


def solutions(rows):
    return [r for r in rows if r.get('topology')]


@unittest.skipUnless(find_spec('numpy'), '关节图生成需要 NumPy')
class GraphSynthesis(unittest.TestCase):
    def test_both_circle_branches_mixed_pairings_and_choice_of_ground_points(self):
        raw = example('inferred')
        self.assertNotIn('sites', raw)
        req = Request(raw)
        self.assertEqual(len(req.constructions), 4)
        for item in req.constructions:
            for key, radius in zip(('anchor', 'tip'), item['radii']):
                self.assertAlmostEqual(math.dist(req.points[item['pin']], req.points[item[key]]), radius)
        rows = expand(raw)
        self.assertEqual([r['index'] for r in rows], list(range(len(rows))))
        self.assertEqual(sum(r['stage'] == 'graph' for r in rows), math.comb(8, 4))
        graphs = {rows[rows[r['parent']]['parent']]['bars'] for r in solutions(rows)}
        self.assertEqual(len(graphs), 6)
        self.assertEqual({tuple(i for i, _ in g if i < 2) for g in graphs}, {(0, 0), (0, 1), (1, 1)})

    def test_dual_loop_and_complementary_motor_sets_survive_rigid_transform(self):
        raw = example('hybrid')
        angle, scale = 0.81, 1.17

        def transform(p):
            x, y = p[:2]
            return [0.37 + scale * (x * math.cos(angle) - y * math.sin(angle)),
                    -0.27 + scale * (x * math.sin(angle) + y * math.cos(angle))]

        for key in ('anchors', 'sites'):
            raw[key] = [transform(p) for p in raw[key]]
        raw['name'] = 'Arbitrary'
        raw['catalog']['lengths'] = [l * scale for l in raw['catalog']['lengths']]
        raw['resources']['reach'] *= scale
        goal = raw['targets'][0]
        goal['tool'] = 'End'
        goal['poses'] = [transform(p) + [p[2], p[3] + angle] for p in goal['poses']]
        rows = expand(raw)
        self.assertEqual({tuple(r['motors']) for r in solutions(rows)},
                         {('J1', 'J7'), ('J2', 'J7'), ('J3', 'J7')})
        for r in solutions(rows):
            spec = r['topology']
            model = topology.Model(spec)
            self.assertEqual(len(model.cuts), 2)
            self.assertEqual(len(model.branches), 2)
            self.assertEqual(r['metrics']['serial_paths']['End'], ['J7'])
            self.assertNotIn('seed', spec)
            for key, law in model.drives.items():
                expected = [0, -.45, -.45, .38, .38, 0, 0] if key == 'J7' else [0, .3, .3, -.14, -.14, 0, 0]
                self.assertLess(math.dist([p[1] for p in law.points], expected), 1e-9)
        raw['resources']['serial'] = 2
        self.assertFalse(solutions(expand(raw)))

    def test_mobility_does_not_imply_motor_independence(self):
        raw = example('dependent')
        rows = expand(raw)
        self.assertFalse(solutions(rows))
        grounded = next(r for r in rows if r.get('motors') == ['J1', 'J2'])
        self.assertEqual(grounded['first_unmet']['code'], 'dependent_drives')
        self.assertLess(grounded['metrics']['actuation_margin'], 1e-12)
        raw['resources']['moving_drives'] = 1
        self.assertEqual({tuple(r['motors']) for r in solutions(expand(raw))}, {('J1', 'J5'), ('J2', 'J5')})

    def test_geometry_can_choose_between_one_and_two_inputs(self):
        raw = example('parallel')
        self.assertEqual({len(r['motors']) for r in solutions(expand(raw))}, {2})
        raw['catalog']['lengths'] = [.1, .2]
        raw['targets'][0]['poses'] = [[.2 - .06 * math.cos(a) - .08 * math.sin(a),
                                      -.06 * math.sin(a) + .08 * math.cos(a), .024, a]
                                     for a in [0, .18, .18, -.13, -.13]]
        raw['sites'] = [[-.06, .08]]
        raw['anchors'][1][0] = .2
        self.assertEqual({len(r['motors']) for r in solutions(expand(raw))}, {1})

    def test_global_bounds_singular_and_inconsistent_tool_conditions(self):
        raw = example('hybrid')
        raw['resources']['joints'] = 7
        self.assertEqual(expand(raw)[0]['first_unmet'], dict(code='resource', key='joints', minimum=8, maximum=7))
        raw = example('dependent')
        raw['catalog']['lengths'] = [.2]
        self.assertEqual(expand(raw)[0]['first_unmet']['code'], 'stock')
        raw = example('obstructed')
        raw['anchors'] = [[0, 0], [.45, 0]]
        raw['sites'] = [[.1, 0], [.35, 0]]
        raw['targets'][0]['poses'][0][:2] = [.225, 0]
        self.assertEqual(expand(raw)[0]['first_unmet']['code'], 'singular')
        raw = example('obstructed')
        raw['targets'][0]['poses'][1][2] += .003
        self.assertIn('plane', {r['first_unmet']['code'] for r in expand(raw) if r['first_unmet']})

    def test_dimensions_timing_and_catalog_are_strict(self):
        raw = example('hybrid')
        for patch in ({'version': True}, {'times': [0, .213, .3]}, {'times': [0, 0]},
                      {'sites': [[0, 0]]}, {'obstacles': [1]}, {'margin': {'linear': 1}},
                      {'catalog': {'lengths': [.2, .2]}}, {'catalog': {'lengths': [.2], 'intersections': [[.2, .1]]}},
                      {'catalog': {'lengths': []}}, {'drives': {'J1': {}}}, {'connections': []},
                      {'budget': True}, {'budget': 2049}, {'targets': [{'tool': 'J12', 'poses': []}]}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                Request(dict(raw, **patch))
        for key, bound in (('joints', 13), ('moving_drives', False), ('serial', -1), ('drives', [0, 3]),
                           ('cycles', [0, 4]), ('drives', [2, 1]), ('cycles', [False, 1]), ('angular', 0)):
            with self.subTest(key=key, bound=bound), self.assertRaises(ValueError):
                Request(dict(raw, resources={**raw['resources'], key: bound}))
