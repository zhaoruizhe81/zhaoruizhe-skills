import json
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from actions import compile_actions
from bridge import bridge, compare, translate
from compile_plan import poses
from planning import load, validate

PLAN = ROOT / 'examples/platform/handoff.json'
BINDING = PLAN.with_name('handoff-abb.json')
NATIVE = os.getenv('RSQ_TEST_BRIDGE')


class Bridge(unittest.TestCase):
    def setUp(self):
        self.plan = load(PLAN)
        self.bind = load(BINDING)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_coordinates_and_motion(self):
        raw, mapping = translate(self.plan, self.bind)
        p = validate(raw, self.base)
        self.assertEqual(poses(p)['picker'], [3000, 3000, 80, 5])
        self.assertEqual(poses(p)['tray'], [2479.5, 1776, 430, 0])
        self.assertEqual(p['process']['pick'], [5044.5, 3016, 680])
        self.assertEqual(p['layout']['grip']['tcp'], 190)
        self.assertEqual(p['cases'][0]['timeout_ms'], 50000)
        self.assertEqual(p['cases'][0]['mm'], 5)
        moves = [row for row in mapping['steps'] if 'center_m' in row]
        self.assertEqual([row['source'] for row in moves].count('transfer/6'), 2)
        ir = compile_actions(p)
        actual = [op for op in ir['tasks']['pick'] if op[0] in ('linear', 'joint')]
        self.assertEqual([op[-1] for op in actual], [500, 150, 200, 500, 500, 150, 200])
        for op, row in zip(actual, moves, strict=True):
            self.assertEqual(ir['points']['pick'][op[1]], row['tcp_mm'])
            self.assertAlmostEqual(row['tcp_mm'][2] - 125, row['center_m'][2] * 1000)

    def test_reject_unrepresentable_inputs(self):
        for case in ['check', 'op', 'time', 'velocity', 'object', 'tilt', 'plan_in_binding', 'pose']:
            with self.subTest(case=case), self.assertRaises(ValueError):
                plan, bind = load(PLAN), load(BINDING)
                steps = plan['tasks']['transfer']['steps']
                if case == 'check':
                    plan['checks'].append(
                        dict(id='end', kind='position', robot='handler', at=[0, 0, 0], tolerance=0.01)
                    )
                elif case == 'op':
                    steps[0].update(op='arc', via=[2, 2, 0.8])
                elif case == 'time':
                    steps[1]['seconds'] = 0.0504
                elif case == 'velocity':
                    steps[0]['speed'] = 0.127
                elif case == 'object':
                    plan['scene']['objects']['supply']['solid'] = False
                elif case == 'tilt':
                    plan['scene']['objects']['casting']['pose'][3] = 1
                elif case == 'pose':
                    plan['checks'][0]['at'][0] += 0.05
                else:
                    bind['actions'] = steps
                translate(plan, bind)

    def test_via_station(self):
        self.plan['scene']['objects']['island'] = dict(
            kind='fixture', size=[0.8, 0.6, 0.43], pose=[4.6, 1.85, 0.215, 0]
        )
        steps = self.plan['tasks']['transfer']['steps']
        steps[5:6] = [
            dict(op='path', points=[[4.6, 1.85, 1.33], [4.6, 1.85, 0.555]]),
            dict(op='release', item='casting'),
            dict(op='move', to=[4.6, 1.85, 1.33]),
            dict(op='move', to=[4.6, 1.85, 0.555]),
            dict(op='grip', item='casting'),
            dict(op='path', points=[[4.6, 1.85, 1.33], [2.4795, 1.776, 1.33]]),
        ]
        for c in self.plan['checks']:
            if c['kind'] == 'count':
                c['exact'] = 2
        raw, mapping = translate(self.plan, self.bind)
        self.assertEqual(raw['cases'][0]['via'], [mapping['objects']['island']])
        self.assertEqual(mapping['release_sites'], [mapping['objects']['island'], 'tray'])

    def test_staged_is_not_delivered(self):
        out = self.base / 'stage'
        result = bridge(PLAN, BINDING, out)
        self.assertEqual((result['ok'], result['status'], result['delivered']), (True, 'staged', False))
        self.assertEqual(result, load(out / 'bridge.json'))
        self.assertTrue((out / 'native/first/preflight.json').is_file())
        self.assertEqual(result['native_plan'], load(out / 'native/first/stage.json')['plan'])
        self.assertFalse((out / 'native/delivery.zip').exists())

    def test_failed_general_check_never_starts_native(self):
        self.plan['checks'][1]['exact'] = 2
        source = self.base / 'wrong.json'
        source.write_text(json.dumps(self.plan))
        with patch('pipeline.run') as native:
            result = bridge(source, BINDING, self.base / 'run', install='test')
            self.assertFalse(result['ok'])
            self.assertEqual(result['platform']['status'], 'failed')
            native.assert_not_called()

    def test_physical_evidence_needed(self):
        result = bridge(PLAN, BINDING, self.base / 'out', evidence=self.base)
        self.assertFalse(result['delivered'])
        self.assertEqual(result['native']['status'], 'pending')

    def test_changed_binding_cannot_pass_staging(self):
        import pipeline

        original = pipeline.run
        binding = self.base / 'local.json'
        binding.write_bytes(BINDING.read_bytes())

        def replaced(*args):
            result = original(*args)
            binding.write_bytes(binding.read_bytes() + b' ')
            return result

        with patch('pipeline.run', side_effect=replaced), self.assertRaisesRegex(ValueError, '发生变化'):
            bridge(PLAN, binding, self.base / 'changed')

    @unittest.skipUnless(NATIVE, '需要双后端实测目录')
    def test_reopened_evidence(self):
        out = self.base / 'live'
        result = bridge(PLAN, BINDING, out, evidence=Path(NATIVE))
        self.assertTrue(result['delivered'], result)
        self.assertEqual(len(result['checks']), 12)
        evidence = load(out / 'native/run.json')
        evidence['stages']['reopened']['result']['checks'][0]['measured']['transfers'][0][
            'actual_world_mm'
        ][2] += 125
        rows = compare(load(out / 'mapping.json'), evidence)
        self.assertEqual(
            [(r['mode'], r['check']) for r in rows if not r['ok']], [('reopened', 'target')]
        )
