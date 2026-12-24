"""用独立构造的 GPIO 轨迹核对三类命令及首次偏差时间。"""

import json
import unittest
from pathlib import Path

from proteus_compose.arm_motors import evaluate, validate_rule


LAB = Path(__file__).resolve().parents[1] / 'examples/stm32/lab'
SERVO = dict(type='servo', pin='PA1', fromMs=1, untilMs=46, frequencyHz=50,
             hzTolerance=1, pulseUs=1500, toleranceUs=20)
STEP = dict(type='stepper', stepPin='PA2', dirPin='PA3', fromMs=1, untilMs=4,
            steps=3, direction=1)
DC = dict(type='dc_motor', pwmPin='PA4', dirPin='PA5', fromMs=1, untilMs=4,
          direction=0, frequencyHz=1000, hzTolerance=0, dutyPercent=25, dutyTolerance=0)


def events(end, **waves):
    rows = [dict(kind='gpio', pin=pin, atUs=t, level=level)
            for pin, wave in waves.items() for t, level in wave]
    return sorted(rows, key=lambda row: row['atUs']) + [dict(kind='end', atUs=end)]


def pulses(start, period, widths):
    rows = [(0, 0)]
    for i, width in enumerate(widths):
        t = start + i * period
        rows.extend([(t, 1), (t + width, 0)])
    return rows


class MotorCommands(unittest.TestCase):
    def check(self, rule, trace, status='pass', kind=None, at=None):
        before = json.dumps([rule, trace])
        result = evaluate(rule, trace)
        self.assertEqual(before, json.dumps([rule, trace]))
        self.assertEqual(json.loads(json.dumps(result, allow_nan=False)), result)
        self.assertEqual(result['status'], status, result)
        diff = result['firstDifference']
        if status == 'fail':
            self.assertEqual((diff['kind'], diff['atUs']), (kind, at), diff)
        else:
            self.assertIsNone(diff)
        if status == 'untested':
            self.assertTrue(result['reason'])
        return result['actual']

    def test_lab_two_bursts_change_direction_while_idle(self):
        lab = json.loads((LAB / 'motors.json').read_text(encoding='utf-8'))
        drive = pulses(5020, 1010, [255] * 8) + pulses(25120, 1010, [255] * 8)[1:]
        trace = events(46000, PA1=pulses(2010, 20100, [1504] * 3), PA2=drive,
                       PA3=[(0, 0), (3520, 1), (23620, 0)], PA4=drive, PA5=[(0, 0), (23620, 1)])
        actual = [self.check(rule, trace) for rule in lab['expect']]
        self.assertEqual(actual[0]['pulseUs'], [1504] * 3)
        self.assertEqual([a['steps'] for a in actual if 'steps' in a], [8, 8])
        self.assertEqual([a['direction'] for a in actual if 'direction' in a], [1, 0, 0, 1])

    def test_servo_inclusive_width_tolerance_and_last_pulse(self):
        def wave(widths):
            return events(46000, PA1=pulses(2000, 20000, widths))

        measured = self.check(SERVO, wave([1480, 1520, 1500]))
        self.assertEqual((measured['cycleCount'], measured['pulseCount']), (2, 3))
        self.check(SERVO, wave([1479, 1521, 1500]), 'fail', 'pulseUs', 3479)
        self.check(SERVO, wave([1500, 1500, 1521]), 'fail', 'pulseUs', 43520)
        self.check(SERVO, events(46000, PA1=pulses(2000, 20000, [1500] * 3)[:-1]),
                   'fail', 'pulseUs', 43520)

    def test_servo_bad_period_and_outlier_beyond_report_samples(self):
        self.check(SERVO, events(46000, PA1=pulses(2000, 19000, [1500] * 3)),
                   'fail', 'frequencyHz', 21000)
        trace = events(686000, PA1=pulses(2000, 20000, [1500] * 33 + [1420, 1500]))
        actual = self.check(dict(SERVO, untilMs=686), trace, 'fail', 'pulseUs', 663420)
        self.assertEqual((len(actual['pulseUs']), actual['pulseCount']), (32, 35))

    def test_stepper_counts_rises_and_ignores_repeated_writes_and_end(self):
        rows = [(0, 0), (1000, 1), (1000, 1), (1010, 0), (2000, 1), (2010, 0),
                (3000, 1), (3010, 0), (4000, 1)]
        trace = events(4000, PA2=rows, PA3=[(0, 0), (1000, 1), (4000, 0)])
        measured = self.check(STEP, trace)
        self.assertEqual((measured['steps'], measured['firstStepUs'], measured['lastStepUs']), (3, 1000, 3000))
        self.check(dict(STEP, steps=2), trace, 'fail', 'steps', 3000)
        missing = events(4000, PA2=rows[:4] + rows[6:], PA3=[(0, 1)])
        self.assertEqual(self.check(STEP, missing, 'fail', 'steps', 3999)['steps'], 2)

    def test_stepper_carried_high_and_same_microsecond_glitch(self):
        rows = [(0, 1), (1100, 0), (2000, 1), (2010, 0), (3000, 1), (3010, 0)]
        self.check(dict(STEP, steps=2), events(4000, PA2=rows, PA3=[(0, 1)]))
        rows.extend([(3500, 1), (3500, 0)])
        self.check(STEP, events(4000, PA2=rows, PA3=[(0, 1)]), 'fail', 'pulseWidthUs', 3500)

    def test_wrong_direction_and_first_of_multiple_errors(self):
        steps = pulses(1000, 1000, [10] * 3)
        self.check(STEP, events(4000, PA2=steps, PA3=[(0, 0)]), 'fail', 'direction', 1000)
        trace = events(4000, PA2=steps, PA3=[(0, 1), (1300, 0), (1301, 1)])
        self.assertEqual(self.check(STEP, trace, 'fail', 'direction', 1300)['direction'], 'mixed')
        pwm = pulses(1000, 1000, [260, 240, 250])
        for change, kind, at in [(1300, 'direction', 1300), (2600, 'dutyPercent', 2000)]:
            trace = events(4000, PA4=pwm, PA5=[(0, 0), (change, 1)])
            self.assertEqual(self.check(DC, trace, 'fail', kind, at)['dutyPercent'], 25)

    def test_missing_evidence_and_known_constant_output(self):
        pwm = pulses(1000, 1000, [250] * 3)
        trace = events(4000, PA4=pwm, PA5=[(0, 0)])
        self.check(DC, trace)
        self.check(DC, trace[:-1], 'untested')
        self.check(DC, events(3999, PA4=pwm, PA5=[(0, 0)]), 'untested')
        self.check(DC, events(4000, PA4=pwm), 'untested')
        self.check(DC, events(4000, PA4=pwm, PA5=[(1001, 0)]), 'untested')
        self.check(DC, events(4000, PA4=pwm, PA5=[(0, 0), (1300, None), (1301, 0)]), 'untested')
        self.check(DC, events(4000, PA4=pwm, PA5=[(0, None), (1000, 0), (4000, None)]))
        self.check(DC, events(4000, PA4=[(0, 0)], PA5=[(0, 0)]), 'fail', 'noDrive', 1000)
        self.check(dict(SERVO, untilMs=30), events(30000, PA1=pulses(2000, 20000, [1500] * 2)),
                   'untested')

    def test_rule_contract(self):
        for base, changes in [(SERVO, dict(pin=' ', pulseUs=0, toleranceUs=1500, frequencyHz=0)),
                              (STEP, dict(steps=True, direction=2, dirPin='PA2', fromMs=4)),
                              (DC, dict(hzTolerance=1000, dutyPercent=101, dutyTolerance=-1, extra=1))]:
            for field, value in changes.items():
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, '/expect/2'):
                    validate_rule(dict(base, **{field: value}), '/expect/2')
