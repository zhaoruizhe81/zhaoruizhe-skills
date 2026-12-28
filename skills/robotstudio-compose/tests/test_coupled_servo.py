"""用完整闭环档案独立核对力窗口、压头位移、受力方向和失效停机。"""

import json
import sys
import tempfile
import unittest
from pathlib import Path

try:
    import mujoco
    import numpy
except ImportError:
    raise unittest.SkipTest('闭环实测需要 numpy 和 mujoco')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from planning import load
from robotics import coupled

EXAMPLES = ROOT / 'examples' / 'coupled'


class Press(unittest.TestCase):
    def execute(self, case, *, fault=None, bias=None):
        plan = EXAMPLES / f'{case}.json'
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'trial'
            if fault or bias is not None:
                row = load(plan)
                if fault:
                    row['sensors']['Contact']['faults'] = [fault]
                    row['servo']['recovery'] = dict(steps=2, attempts=1)
                if bias is not None:
                    row['sensors']['Contact']['bias'] = bias
                plan = Path(tmp) / 'input.json'
                plan.write_text(json.dumps(row, allow_nan=False), encoding='utf-8')
            result = coupled.run(plan, folder)
            self.assertEqual(coupled.audit(plan, folder), dict(result, reproduced=True))
            with (folder / 'steps.jsonl').open('rb') as fp:
                rows = [json.loads(line) for line in fp]
            stop = folder / 'stop.json'
            return result, rows, load(stop) if stop.exists() else None

    def test_actual_force_across_full_window_and_measured_travel(self):
        for case, steps, reference in [('press', 650, 0), ('impedance', 400, 0.012)]:
            with self.subTest(case=case):
                result, rows, stop = self.execute(case)
                self.assertIsNone(stop)
                self.assertTrue(result['ok'], result['first_unmet'])
                self.assertEqual(len(rows), steps + 1)
                self.assertTrue(result['sweep']['ok'])
                self.assertEqual(result['sweep']['steps'], steps)
                self.assertAlmostEqual(rows[-1]['command']['targets']['Jaw'], reference)
                self.assertAlmostEqual(rows[-1]['state']['q']['Jaw'], 0.006, delta=1e-5)
                self.assertAlmostEqual(rows[-1]['state']['tools']['Tip'][0], 0.026, delta=1e-5)
                self.assertEqual(rows[0]['state']['force']['Jaw'], 0)
                for before, current in zip(rows, rows[1:]):
                    force = before['state']['force']['Jaw']
                    sample = current['command']['samples']['Contact']
                    self.assertEqual((sample['value'], sample['t']), (force, before['state']['t']))
                    self.assertLessEqual(abs(current['state']['effort']['Jaw']), 6)
                window = [r['state'] for r in rows[-101:]]
                for frame in window:
                    self.assertTrue(frame['contacts'])
                    load_x = sum(c['force'][0] * (1 if c['b'] == 'Jaw' else -1)
                                 for c in frame['contacts'])
                    self.assertAlmostEqual(frame['force']['Jaw'], load_x, places=9)
                    self.assertAlmostEqual(load_x, -3, delta=0.005)
                worst = max(window, key=lambda frame: abs(frame['force']['Jaw'] + 3))
                metric = next(r for r in result['checks'] if r['check']['kind'] == 'force')
                self.assertEqual(metric['actual'], dict(worst=worst['force']['Jaw'],
                                                        t=worst['t'], samples=101))

    def test_even_one_inter_scan_force_loss_fails_after_recovery(self):
        result, rows, stop = self.execute('impedance', fault=dict(kind='drop', start=313, steps=1))
        self.assertIsNone(stop)
        self.assertFalse(result['ok'])
        self.assertTrue(rows[314]['command']['recovering'])
        self.assertFalse(rows[315]['command']['recovering'])
        self.assertAlmostEqual(rows[-1]['state']['force']['Jaw'], -3, delta=0.005)
        failure = result['first_unmet']
        self.assertEqual(failure['check']['kind'], 'force')
        self.assertEqual(failure['actual']['samples'], 101)
        self.assertAlmostEqual(failure['actual']['t'], 0.314)
        self.assertGreater(failure['actual']['worst'], -0.1)

    def test_sensor_bias_does_not_bias_external_force_criterion(self):
        result, rows, _ = self.execute('press', bias=0.5)
        self.assertFalse(result['ok'])
        self.assertEqual(result['first_unmet']['check']['kind'], 'force')
        self.assertAlmostEqual(rows[-1]['command']['samples']['Contact']['value'], -3, delta=0.005)
        self.assertAlmostEqual(rows[-1]['state']['force']['Jaw'], -3.5, delta=0.005)

    def test_stuck_sensor_stops_before_next_integration(self):
        result, rows, stop = self.execute('press', fault=dict(kind='stuck', start=55, steps=4))
        self.assertFalse(result['ok'])
        self.assertEqual(result['steps'], 57)
        self.assertEqual(result['first_unmet']['code'], 'recovery_timeout')
        self.assertEqual(stop['failure'], result['first_unmet'])
        self.assertEqual(stop['samples']['Contact']['seq'], 54)
        self.assertEqual(stop['efforts'], {'Jaw': 0})
        self.assertEqual(stop['t'], rows[-1]['state']['t'])
