"""Planar graph search through contact replay and measured v4 motion."""

import json
import math
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples' / 'morphology'
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load

if find_spec('numpy') and find_spec('mujoco'):
    from robotics import coupled, morphology, topology
    from robotics.morphology_search import Request
    from robotics.project import encode, sha


def example(name):
    return load(EX / (name + '.json'))


@unittest.skipUnless(find_spec('numpy') and find_spec('mujoco'), '机构物理联调需要 NumPy 和 MuJoCo')
class Linkage(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_obstacle_changes_the_selected_graph_from_the_same_circle_stock(self):
        winners = []
        for name, count in [('inferred', 12), ('reroute', 6)]:
            files, result = morphology._search(Request(example(name)))
            self.assertTrue(result['ok'] and result['complete'])
            self.assertEqual((result['evaluated'], result['feasible']), (12, count))
            history = json.loads(files['search.json'])
            self.assertEqual(len(history['space']['constructions']), 4)
            rows = history['candidates']
            winner = rows[result['selected']]
            self.assertEqual(encode(winner['topology']), files['topology.json'])
            winners.append(rows[rows[winner['parent']]['parent']]['bars'])
            self.assertEqual(history['ranking'], [r['index'] for r in sorted(
                (r for r in rows if r['ok']), key=lambda x: x['score'])])
        self.assertNotEqual(*winners)
        self.assertEqual(result['failures']['initial_overlap'], 6)

    def test_workspace_certificate_and_budgeted_search_are_distinct(self):
        source = EX / 'workspace.json'
        out = self.root / 'evidence'
        result = morphology.run(source, out)
        self.assertEqual(result['first_unmet']['code'], 'no_solution')
        proof = result['first_unmet']['first']
        self.assertEqual(proof['code'], 'workspace')
        self.assertEqual(proof['path'], ['Bar1', 'Bar3'])
        self.assertGreater(proof['distance'], proof['maximum'] + proof['tolerance'])
        self.assertTrue(morphology.audit(source, out)['reproduced'])
        files, truncated = morphology._search(Request(dict(example('inferred'), budget=1)))
        self.assertFalse(truncated['complete'])
        self.assertEqual(truncated['first_unmet']['code'], 'budget_exhausted')
        self.assertEqual(set(files), {'search.json'})
        self.assertFalse((out / 'plan.json').exists())
        history = load(out / 'search.json')
        history['candidates'][0]['first_unmet']['maximum'] = 1
        data = encode(history)
        (out / 'search.json').write_bytes(data)
        manifest = load(out / 'manifest.json')
        manifest['files']['search.json'] = sha(data)
        (out / 'manifest.json').write_bytes(encode(manifest))
        with self.assertRaisesRegex(ValueError, 'search.json'):
            morphology.audit(source, out)

    def test_midcourse_contact_rejects_both_mounts(self):
        raw = example('obstructed')
        files, rejection = morphology._search(Request(raw))
        self.assertEqual(set(files), {'search.json'})
        self.assertEqual(rejection['failures']['contact'], 2)
        for row in json.loads(files['search.json'])['candidates']:
            if 'engine' in row:
                self.assertTrue(row['motion']['v3_replayed'])
                self.assertTrue(0 < row['first_unmet']['t'] < raw['times'][1])
                self.assertIn('shape/Fixtures/0', row['first_unmet']['geoms'])
        del raw['obstacles']
        self.assertEqual(morphology._search(Request(raw))[1]['feasible'], 2)

    def test_generated_dual_loop_replays_as_a_standard_topology_and_matches_analytic_wrist(self):
        files, result = morphology._search(Request(example('hybrid')))
        self.assertEqual(result['stages'], dict(graph=7, mount=4, actuation=28))
        self.assertEqual(result['feasible'], 3)
        source, out = self.root / 'selected.json', self.root / 'motion'
        source.write_bytes(files['topology.json'])
        design = topology.run(source, out)
        self.assertEqual(design['cycle_rank'], 2)
        self.assertGreater(design['min_rank_margin'], 1e-5)
        for emitted, standalone in [('graph.json', 'topology.json'), ('kinematics.json', 'trace.json'),
                                    ('plan.json', 'plan.json')]:
            self.assertEqual(files[emitted], (out / standalone).read_bytes())
        kinematics = json.loads(files['kinematics.json'])
        for f in kinematics['frames']:
            q = dict(zip(kinematics['axes'], f['q']))
            a, b = q['J2'], q['J7']
            expected = [.18 - .12 * math.sin(a) - .08 * math.sin(a + b),
                        .12 * math.cos(a) + .08 * math.cos(a + b), .088, 0, 0, a + b]
            self.assertLess(math.dist(f['tools']['Wrist'], expected), 1e-9)
            self.assertAlmostEqual(q['J5'], -a)
            self.assertAlmostEqual(q['J8'], -a)

    def test_real_drives_cut_joints_and_demand_timing_across_four_families(self):
        for name, cycles, drives, count in [('serial', 0, 2, 6), ('parallel', 1, 2, 5),
                                            ('hybrid', 2, 2, 7), ('triple', 3, 3, 14)]:
            with self.subTest(name=name):
                out = self.root / name
                result = coupled.run(EX / (name + '-v4.json'), out)
                self.assertTrue(result['ok'], result['first_unmet'])
                self.assertEqual(result['source'], 'morphology')
                graph = load(out / 'graph.json')
                motors = set(result['drives'])
                self.assertEqual(motors, set(load(out / 'topology.json')['drives']))
                self.assertEqual(result['drives'], load(out / 'search.json')['drives'])
                self.assertEqual(len(motors), drives)
                self.assertEqual(graph['cycle_rank'], cycles)
                cuts = {c['cut'] for c in graph['cycles']}
                self.assertEqual(cuts | set(result['axes']), set(graph['axes']))
                model = ET.parse(out / 'model.xml')
                self.assertEqual(len(model.findall('equality/connect')), 2 * cycles)
                self.assertEqual({e.get('joint') for e in model.findall('actuator/motor')}, motors)
                self.assertEqual({k for k, v in result['peaks']['effort'].items() if v}, motors)
                report = result['targets']
                self.assertEqual((report['expected'], report['checked']), (count, count))
                self.assertLess(report['peak_position'], report['tolerance'])
                self.assertLess(report['peak_yaw'], report['yaw_tolerance'])
                samples, margins = [], []
                with (out / 'steps.jsonl').open() as step_file:
                    for tick, line in enumerate(step_file):
                        step = json.loads(line)
                        state = step['state']
                        self.assertEqual(set(state['closures']), cuts)
                        if tick:
                            self.assertEqual(set(step['command']['efforts']), motors)
                        if cycles:
                            margins.append(state['closure_sigma_min'])
                            self.assertEqual(len(state['branch_areas']), cycles)
                            self.assertGreater(min(state['branch_areas']), 0)
                            self.assertTrue(all('q' in item for item in state['closures'].values()))
                        for sample in state.get('target_samples', []):
                            measured = state['tools'][sample['tool']]
                            self.assertEqual(sample['t'], state['t'])
                            self.assertEqual(sample['actual'][:3], measured[:3])
                            self.assertAlmostEqual(sample['position_error'], math.dist(measured[:3], sample['target'][:3]))
                            self.assertTrue(sample['ok'])
                            samples.append(sample)
                self.assertEqual(samples, report['samples'])
                self.assertEqual(tick, result['steps'])
                self.assertEqual(report['minimum_sigma'], min(margins) if cycles else None)
                if cycles:
                    self.assertGreater(min(margins), 1e-5)

    def test_stalled_motor_keeps_the_first_off_target_sample_even_with_lax_external_checks(self):
        raw = example('stalled-v4')
        raw['morphology'] = example('hybrid')
        raw['checks'] = [dict(kind='speed', axis='J7', maximum=10)]
        source, out = self.root / 'raw.json', self.root / 'out'
        source.write_bytes(encode(raw))
        result = coupled.run(source, out)
        self.assertFalse(result['ok'])
        self.assertTrue(result['checks'][0]['ok'])
        self.assertEqual(result['first_unmet']['code'], 'target')
        self.assertEqual(result['steps'], 400)
        self.assertEqual(result['targets']['checked'], 2)
        self.assertGreater(result['targets']['peak_position'], .05)
        self.assertTrue(load(out / 'design.json')['v3_replayed'])
        with (out / 'steps.jsonl').open() as stream:
            last = json.loads(list(stream)[-1])['state']
        self.assertFalse(last['target_samples'][0]['ok'])
        self.assertEqual(last['target_samples'][0], result['targets']['samples'][-1])

    def test_measured_winding_and_simultaneous_targets_without_cuts(self):
        raw = example('serial-v4')
        for p in raw['morphology']['targets'][0]['poses']:
            p[3] += math.tau
        raw['morphology']['tolerance'] = 1e-6
        source, out = self.root / 'serial.json', self.root / 'out'
        source.write_bytes(encode(raw))
        result = coupled.run(source, out)
        self.assertEqual(result['first_unmet']['code'], 'target')
        self.assertAlmostEqual(result['targets']['samples'][0]['actual'][3], math.tau)
        self.assertEqual(result['targets']['checked'], 4)
        self.assertEqual([s['tool'] for s in result['targets']['samples'][-2:]], ['Tip', 'Mark'])

    def test_fixed_axis_external_gear_interface(self):
        files, summary = morphology._search(Request(example('mesh')))
        self.assertTrue(summary['ok'])
        spec = json.loads(files['topology.json'])
        self.assertEqual(spec['transmissions'], [dict(input='Motor', output='J1', kind='gear', teeth=[20, 40])])
        a, b = spec['connections']
        self.assertEqual(a['axis'], b['axis'])
        self.assertEqual({x['a']['body'] for x in (a, b)}, {'base'})
        self.assertAlmostEqual(math.dist(a['a']['pose'][:3], b['a']['pose'][:3]), .09)
