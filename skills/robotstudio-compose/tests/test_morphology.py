"""P40 从离散部件生成机构，复核世界目标、接触、排名和失败证据。"""

import json
import math
import sys
import unittest
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'morphology'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

if find_spec('numpy'):
    from robotics import morphology, topology
    from robotics.assembly import Assembly
    from robotics.execution import execute
    from robotics.morphology_search import Request
    from robotics.project import encode, sha


def example(key):
    return load(EX / f'{key}.json')


@unittest.skipUnless(find_spec('numpy') and find_spec('mujoco'), '机构搜索需要 NumPy 和 MuJoCo')
class Morphology(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.serial = 0

    def search(self, spec, failure=None):
        self.serial += 1
        self.plan = self.root / f'input{self.serial}.json'
        self.plan.write_bytes(encode(spec))
        self.out = self.root / f'output{self.serial}'
        result = morphology.run(self.plan, self.out)
        self.assertEqual(result, load(self.out / 'result.json'))
        self.assertEqual(result['fingerprint'], sha(self.plan.read_bytes()))
        self.assertEqual(result['ok'], failure is None, result)
        self.assertFalse(result['delivered'])
        self.search_data = load(self.out / 'search.json')
        self.rows = self.search_data['candidates']
        self.assertEqual(len(self.rows), result['attempted'])
        if failure:
            self.assertEqual(result['first_unmet']['code'], failure)
            self.assertEqual(self.search_data['ranking'], [])
            self.assertIsNone(result['selected'])
            self.assertFalse(result['verified_contacts'])
            for key in ('plan.json', 'topology.json', 'measurements.json', 'mujoco.json'):
                self.assertFalse((self.out / key).exists())
        else:
            self.assertTrue(result['verified_contacts'])
            self.spec = load(self.out / 'topology.json')
            self.assertEqual(self.rows[result['selected']]['topology'], self.spec)
            self.assertEqual(self.search_data['ranking'][0], result['selected'])
            self.assertEqual(result['topology'], sha(encode(self.spec)))
            self.assertEqual(result['plan'], sha((self.out / 'plan.json').read_bytes()))
        return result

    def test_two_world_outputs_are_not_two_independent_drives(self):
        request = example('branch')
        result = self.search(request)
        self.assertTrue(result['complete'])
        self.assertEqual(set(self.spec['drives']), {'Motor'})
        self.assertEqual([r['a']['body'] for r in self.spec['connections']], ['base', 'base', 'J1'])
        self.assertEqual([r['input'] for r in self.spec['transmissions']], ['Motor', 'Motor'])
        self.assertEqual(self.spec['transmissions'][1]['lead'], 0.02)
        self.assertAlmostEqual(self.spec['connections'][1]['a']['pose'][0], 0.1)
        self.assertAlmostEqual(result['metrics']['stroke'], 0.01)
        graph = self.root / 'graph'
        self.assertTrue(topology.run(self.out / 'topology.json', graph)['v3_replayed'])
        self.assertTrue(topology.audit(self.out / 'topology.json', graph)['archived_replay'])
        self.assertEqual((graph / 'plan.json').read_bytes(), (self.out / 'plan.json').read_bytes())
        for f in load(graph / 'trace.json')['frames']:
            q, turn, lift = f['q']
            self.assertAlmostEqual(turn, -q / 2)
            self.assertAlmostEqual(lift, 0.02 * q / math.tau)
            xyz = [0.10 + 0.08 * math.cos(turn), 0.08 * math.sin(turn), 0.10 + lift]
            self.assertLess(math.dist(f['tools']['Lift'][:3], xyz), 1e-12)
        samples = load(self.out / 'measurements.json')['samples']
        self.assertEqual(len(samples), 6)
        self.assertTrue(all(s['position_bound'] < 1e-10 and s['yaw_bound'] < 1e-10 for s in samples))
        project = self.root / 'project'
        run = execute(graph / 'plan.json', action='run', backend='mujoco', out=project)
        self.assertTrue(run['summary']['verified_contacts'] and run['delivered'])
        self.assertEqual((project / 'mujoco.json').read_bytes(), (self.out / 'mujoco.json').read_bytes())
        self.assertTrue(execute(graph / 'plan.json', action='audit', project=project / 'project.zip')['ok'])
        self.assertTrue(morphology.audit(self.plan, self.out)['reproduced'])

    def test_same_request_generates_distinct_attachment_trees_and_parts(self):
        self.search(example('branch'))
        graphs = [r['topology'] for r in self.rows]
        self.assertEqual({len(g['connections']) for g in graphs}, {1, 2, 3})
        self.assertEqual({g['connections'][-1]['kind'] for g in graphs}, {'revolute', 'prismatic'})
        self.assertEqual(
            {g['connections'][2]['a']['body'] for g in graphs if len(g['connections']) == 3},
            {'base', 'Motor', 'J1'},
        )
        parts = [p for g in graphs for p in g['transmissions']]
        self.assertEqual({p['kind'] for p in parts}, {'gear', 'belt', 'screw'})
        self.assertEqual({tuple(p['teeth']) for p in parts if 'teeth' in p}, {(16, 16), (16, 32)})
        self.assertEqual({p['lead'] for p in parts if 'lead' in p}, {0.012, 0.02})
        self.assertEqual({p['input'] for p in parts}, {'Motor', 'J1'})
        eligible = [r for r in self.rows if r['ok']]
        self.assertEqual({r['topology']['transmissions'][0]['kind'] for r in eligible}, {'gear', 'belt'})
        self.assertEqual(
            self.search_data['ranking'], [r['index'] for r in sorted(eligible, key=lambda x: x['score'])]
        )
        self.assertTrue(all(r['motion']['v3_replayed'] and r['engine']['ok'] for r in eligible))

    def test_reduction_or_shorter_lead_and_shared_axis(self):
        req = example('cascade')
        self.assertEqual(self.search(req)['metrics']['joints'], 3)
        self.assertEqual([p['input'] for p in self.spec['transmissions']], ['Motor', 'J1'])
        req['resources']['joints'] = 2
        self.search(req, 'no_solution')
        req['catalog']['screws'].append(0.01)
        req['resources']['joints'] = 3
        self.assertEqual(self.search(req)['metrics']['joints'], 2)
        self.assertEqual(self.spec['transmissions'][0]['lead'], 0.01)
        self.assertEqual({r['metrics']['joints'] for r in self.rows if r['ok']}, {2, 3})
        req['targets'].append({'tool': 'Twin', 'poses': [[0.2, 0, 0.09, 0], [0.2, 0, 0.095, 0]]})
        req['resources']['joints'] = 2
        self.search(req)
        self.assertEqual({v['link'] for v in self.spec['tools'].values()}, {'J1'})

    def test_budget_is_not_an_impossibility_proof(self):
        req = example('cascade')
        result = self.search(dict(req, budget=1), 'budget_exhausted')
        self.assertFalse(result['complete'])
        self.assertEqual(result['attempted'], 1)
        self.assertTrue(morphology.audit(self.plan, self.out)['reproduced'])
        req['catalog']['screws'].insert(0, 0.01)
        result = self.search(dict(req, budget=6))
        self.assertFalse(result['complete'])
        self.assertEqual(result['attempted'], 6)

    def test_four_outputs_with_branch_order_different_from_axis_order(self):
        req = example('blocked')
        req.pop('obstacles')
        req.update(catalog={'screws': [0.02]}, resources={'joints': 3, 'angular': 12, 'linear': 0.1})
        req['targets'] = [
            {'tool': 'Cart', 'poses': [[0.1, 0, 0.02, 0], [0, 0.1, 0.025, math.pi / 2]]},
            {'tool': 'Gauge', 'poses': [[0.3, 0, 0.04, 0], [0.305, 0, 0.04, 0]]},
            {'tool': 'Twin', 'poses': [[0.3, 0.04, 0.04, 0], [0.305, 0.04, 0.04, 0]]},
            {'tool': 'Rotor', 'poses': [[0, 0, 0, 0], [0, 0, 0, math.pi / 2]]},
        ]
        self.search(req)
        self.assertEqual([e['id'] for e in self.spec['connections']], ['Motor', 'J1', 'J2'])
        a = Assembly(load(self.out / 'plan.json')['assembly'])
        self.assertEqual(a.names, ['Motor', 'J2', 'J1'])
        self.assertEqual(a.indices('Cart'), [0, 2])
        self.assertEqual(a.indices('Twin'), a.indices('Gauge'))
        self.assertEqual(len(load(self.out / 'measurements.json')['samples']), 8)

    def test_unproven_nonlinear_motion_retains_every_refinement(self):
        req = example('blocked')
        req.pop('obstacles')
        req['drive']['law'] = 'smooth'
        req['resources']['angular'] = 20
        self.search(req, 'no_solution')
        self.assertEqual(self.rows[0]['first_unmet']['code'], 'drive')
        attempts = self.rows[0]['motion']['attempts']
        self.assertEqual([a['dt'] for a in attempts], [0.2, 0.1, 0.05, 0.025])
        self.assertTrue(all(a['failure']['code'] == 'drive' for a in attempts))
        self.assertNotIn('engine', self.rows[0])
        self.assertTrue(morphology.audit(self.plan, self.out)['reproduced'])

    def test_motion_resource_caps_and_direction_are_binding(self):
        req = example('cascade')
        req['catalog'] = {'screws': [0.01, 0.02]}
        req['targets'][0]['poses'][1] = [0.177, -0.004, 0.09, 0]
        self.search(req)
        self.assertTrue(self.spec['transmissions'][0]['left_hand'])
        self.assertLess(math.dist(self.spec['connections'][1]['axis'], [0.6, 0.8, 0]), 1e-12)
        for k, cap in (
            ('stroke', 0.0049),
            ('linear', 0.0249),
            ('angular', 15),
            ('sweep', 3),
            ('children', 1),
            ('volume', 1e-10),
        ):
            with self.subTest(key=k):
                self.search(dict(req, resources={**req['resources'], k: cap}), 'no_solution')
                self.assertTrue(any(r['first_unmet'].get('key') == k for r in self.rows))
        req['drive']['law'] = 'quintic'
        # 平均角速度合格，理想时间律的峰值超限。
        self.assertEqual(self.search(req, 'no_solution')['evaluated'], 0)

    def test_both_ends_of_dynamic_margin_count_against_the_axis_budget(self):
        req = example('branch')
        req['catalog'] = {'gears': [[16, 32]], 'screws': [0.02]}
        original = self.search(req)
        self.assertEqual(self.spec['connections'][0]['limits'], [0, math.pi])
        self.assertEqual(original['topology'], self.search(dict(req, margin={'angular': 0}))['topology'])
        req['margin'] = {'angular': 0.05, 'linear': 0.001}
        result = self.search(req)
        self.assertAlmostEqual(result['metrics']['sweep'], math.pi + 0.1)
        self.assertAlmostEqual(result['metrics']['stroke'], 0.012)
        self.assertEqual(self.spec['connections'][1]['limits'], [-math.pi / 2 - 0.05, 0.05])
        self.assertEqual(self.spec['connections'][2]['limits'], [-0.001, 0.011])
        for key, cap in (('sweep', math.pi + 0.09), ('stroke', 0.0119)):
            self.search(dict(req, resources={**req['resources'], key: cap}), 'no_solution')
            self.assertTrue(any(r['first_unmet'] and r['first_unmet'].get('key') == key for r in self.rows))

    def test_generated_coupled_example_drives_only_motor(self):
        from robotics import coupled

        path = EX.parent / 'coupled' / 'generated.json'
        out = self.root / 'coupled'
        result = coupled.run(path, out)
        self.assertTrue(result['ok'], result['first_unmet'])
        self.assertEqual(result['source'], 'morphology')
        self.assertEqual(result['drives'], ['Motor'])
        self.assertTrue(all(r['ok'] for r in result['checks']))
        self.assertGreater(result['peaks']['effort']['Motor'], 0)
        self.assertEqual([result['peaks']['effort'][k] for k in ('J1', 'J2')], [0, 0])
        with (out / 'steps.jsonl').open(encoding='utf-8') as stream:
            positions = []
            for i, line in enumerate(stream):
                sample = json.loads(line)
                if i:
                    self.assertEqual(set(sample['command']['efforts']), {'Motor'})
                q = sample['state']['q']
                positions.append(q)
                self.assertAlmostEqual(q['J1'], -q['Motor'] / 2, delta=1e-5)
                self.assertAlmostEqual(q['J2'], q['Motor'] * 0.02 / math.tau, delta=1e-6)
        self.assertEqual(len(positions), 1201)
        self.assertGreater(max(q['J2'] for q in positions), 0.0099)
        self.assertLess(min(q['J1'] for q in positions), -1.56)
        for edge in load(out / 'topology.json')['connections']:
            lo, hi = edge['limits']
            self.assertTrue(all(lo <= q[edge['id']] <= hi for q in positions))

    def test_insufficient_motor_torque_fails_both_generated_outputs(self):
        from robotics import coupled

        req = load(EX.parent / 'coupled' / 'generated.json')
        req['physics']['motors']['Motor']['limit'] = 0.0001
        path, out = self.root / 'weak.json', self.root / 'weak'
        path.write_bytes(encode(req))
        result = coupled.run(path, out)
        self.assertTrue(load(out / 'search.json')['ok'])
        self.assertTrue(load(out / 'design.json')['v3_replayed'])
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['code'], 'check')
        self.assertGreater(result['peaks']['tracking']['J1'], 1.5)
        self.assertGreater(result['peaks']['tracking']['J2'], 0.009)
        missed = {
            r['check']['tool'] for r in result['checks'] if r['check']['kind'] == 'visits' and not r['ok']
        }
        self.assertEqual(missed, {'Index', 'Lift'})

    def test_mid_interval_obstacle_and_adjacent_initial_overlap(self):
        req = example('blocked')
        result = self.search(req, 'no_solution')
        self.assertTrue(self.rows[0]['motion']['ok'])
        first = result['first_unmet']['first']
        self.assertEqual(first['code'], 'contact')
        self.assertIn('shape/Fixtures/0', first['geoms'])
        self.assertTrue(0 < first['t'] < req['dt'])
        self.assertTrue(morphology.audit(self.plan, self.out)['reproduced'])
        req['obstacles'][0]['pose'][:2] = [0.09, 0]
        self.assertEqual(self.search(req, 'no_solution')['first_unmet']['first']['code'], 'initial_overlap')
        req['obstacles'][0]['pose'][2] = 0.05
        self.search(req)
        self.assertEqual(self.spec['bodies']['Fixtures'], req['obstacles'])

    def test_winding_and_independent_rejection_of_wrong_intermediate_target(self):
        req = example('blocked')
        req.pop('obstacles')
        req['drive']['points'] = [[0, 0], [0.2, math.tau], [0.4, 0]]
        req['targets'][0]['poses'] = [[0.1, 0, 0, yaw] for yaw in (0, math.tau, 0)]
        req['resources']['angular'] = 40
        self.search(req)
        self.assertAlmostEqual(load(self.out / 'measurements.json')['samples'][1]['actual'][3], math.tau)
        root = self.root / 'winding'
        topology.run(self.out / 'topology.json', root)
        # 引擎、规划自检及起终点全部合格，原题中间实际要求反转一整圈。
        req['targets'][0]['poses'][1][3] = -math.tau
        measured = morphology._measure(
            Request(req),
            Assembly(load(self.out / 'plan.json')['assembly']),
            load(self.out / 'trace.json'),
            load(root / 'trace.json'),
            load(self.out / 'mujoco.json'),
        )
        self.assertEqual(measured['first_unmet']['code'], 'target')
        self.assertEqual(measured['first_unmet']['t'], 0.2)
        self.assertGreaterEqual(measured['first_unmet']['yaw_bound'], 2 * math.tau)
        self.search(req, 'no_solution')

    def test_rehash_cannot_hide_rejections_ranking_or_plan_edits(self):
        self.search(example('cascade'))
        with self.assertRaises(ValueError):
            morphology.run(self.plan, self.out)
        manifest = load(self.out / 'manifest.json')
        for variant in ('ranking', 'rejection', 'source', 'plan', 'measurements'):
            key = 'search.json' if variant in ('ranking', 'rejection') else variant + '.json'
            path = self.out / key
            original = path.read_bytes()
            edited = load(path)
            if variant == 'ranking':
                edited['ranking'].reverse()
            elif variant == 'rejection':
                edited['candidates'][0]['first_unmet'] = None
            elif variant == 'plan':
                edited['program']['Linkage'][0]['to']['J2'] = 1
            elif variant == 'measurements':
                edited['samples'][1]['actual'][2] = 0.1
            path.write_bytes(original + b'\n' if variant == 'source' else encode(edited))
            forged = deepcopy(manifest)
            forged['files'][key] = sha(path.read_bytes())
            (self.out / 'manifest.json').write_bytes(encode(forged))
            with self.subTest(variant=variant), self.assertRaisesRegex(ValueError, key):
                morphology.audit(self.plan, self.out)
            path.write_bytes(original)
        (self.out / 'manifest.json').write_bytes(encode(manifest))
        self.plan.write_bytes(self.plan.read_bytes() + b'\n')
        with self.assertRaisesRegex(ValueError, 'source.json'):
            morphology.audit(self.plan, self.out)

    def test_strict_input_and_no_stale_or_extraneous_evidence(self):
        req = example('blocked')
        for change in (
            {'budget': True},
            {'budget': 513},
            {'catalog': {'gears': [[0, 1]]}},
            {'catalog': {'belts': [[0, 1]]}},
            {'catalog': {'screws': [True]}},
            {'margin': {'angular': -1}},
            {'margin': {'linear': True}},
            {'resources': {**req['resources'], 'joints': 1.0}},
            {'targets': []},
            {'targets': [dict(req['targets'][0], tool='MoTor')]},
            {'drive': {'law': 'linear', 'points': [[0, 0], [0.2, 0]]}},
            {'extra': True},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                Request(dict(req, **change))
        self.search(req, 'no_solution')
        (self.out / 'topology.json').write_bytes(b'{}')
        with self.assertRaises(ValueError):
            morphology.audit(self.plan, self.out)
        (self.out / 'topology.json').unlink()
        source = self.out / 'source.json'
        source.unlink()
        source.symlink_to(self.plan)
        with self.assertRaisesRegex(ValueError, '普通文件'):
            morphology.audit(self.plan, self.out)
        self.plan.write_bytes(b'{"version":1,"version":1}')
        with self.assertRaisesRegex(ValueError, '重复字段'):
            morphology.run(self.plan, self.root / 'duplicate')


if __name__ == '__main__':
    unittest.main()
