"""独立的数字引脚轨迹。所有边沿和偏差时间均以微秒计。"""

import json
import unittest

from proteus_compose.pulse import evaluate, validate_device, validate_rule


PWM = dict(id='out', type='pwm', pin='net:out', active='high')
ACTIVE = PWM | dict(type='buzzer', mode='active', active='low')
PASSIVE = ACTIVE | dict(mode='passive')
WINDOW = dict(peripheral='out', fromMs=0, untilMs=3)
FREQUENCY = WINDOW | dict(frequencyHz=1000, hzTolerance=0)
PULSES = FREQUENCY | dict(dutyPercent=25, dutyTolerance=0)
OFF = WINDOW | dict(state='off')
ON = WINDOW | dict(state='on')


class PulseValidationTests(unittest.TestCase):
    def test_device_fields_and_modes(self):
        for d in (PWM, ACTIVE, PASSIVE):
            validate_device(d, '/peripherals/1')
            for key in d:
                with self.subTest(d=d, missing=key), self.assertRaisesRegex(ValueError, '/peripherals/1/'):
                    validate_device({k: v for k, v in d.items() if k != key}, '/peripherals/1')
        for d in (None, PWM | dict(type='other'), PWM | dict(id=False), PWM | dict(pin=' '),
                  PWM | dict(active=1), PWM | dict(mode='passive'), ACTIVE | dict(mode='low'),
                  PASSIVE | dict(extra=True)):
            with self.subTest(d=d), self.assertRaisesRegex(ValueError, '/peripherals/1'):
                validate_device(d, '/peripherals/1')

    def test_rule_shapes_are_disjoint(self):
        for d, rules in ((PWM, [PULSES]), (ACTIVE, [ON, OFF]), (PASSIVE, [FREQUENCY, PULSES, OFF])):
            for r in rules:
                validate_rule(d, r, '/expect/0')
                with self.assertRaisesRegex(ValueError, '/expect/0/other'):
                    validate_rule(d, r | dict(other=1), '/expect/0')
                for key in r:
                    with self.subTest(d=d, r=r, missing=key), self.assertRaisesRegex(ValueError, '/expect/0/'):
                        validate_rule(d, {k: v for k, v in r.items() if k != key}, '/expect/0')
        for d, r in ((PWM, FREQUENCY), (PWM, OFF), (ACTIVE, FREQUENCY), (ACTIVE, OFF | FREQUENCY),
                     (ACTIVE, WINDOW | dict(state=True)), (PASSIVE, ON), (PASSIVE, OFF | PULSES),
                     (PASSIVE, FREQUENCY | dict(dutyTolerance=10)), (PASSIVE, None)):
            with self.subTest(d=d, r=r), self.assertRaisesRegex(ValueError, '/expect/0'):
                validate_rule(d, r, '/expect/0')

    def test_numeric_fields_and_ranges(self):
        validate_rule(PWM, PULSES | dict(frequencyHz=2.5, hzTolerance=0.2, dutyPercent=0.5,
                                        dutyTolerance=0.1), '/expect/2')
        invalid = dict(frequencyHz=[-1, 0], hzTolerance=[-0.1, 1000, 1001],
                       dutyPercent=[-1, 0, 100, 101], dutyTolerance=[-1, 101])
        for key, values in invalid.items():
            for value in values + [True, False, None, '10', [], float('inf'), float('nan'), 10**500]:
                with self.subTest(key=key, value=value), self.assertRaisesRegex(ValueError, '/expect/2/' + key):
                    validate_rule(PWM, PULSES | {key: value}, '/expect/2')


class PulseEvaluationTests(unittest.TestCase):
    def check(self, status, rows, d=PWM, r=PULSES, start=0, until=3000):
        waves = {d['pin']: rows}
        before = json.dumps([d, r, waves])
        item = evaluate(d, r, start, until, waves)
        self.assertEqual(before, json.dumps([d, r, waves]))
        self.assertEqual(json.loads(json.dumps(item, allow_nan=False)), item)
        self.assertEqual(item['status'], status, item)
        self.assertEqual((item['actual']['fromUs'], item['actual']['untilUs']), (start, until))
        if status == 'fail':
            diff = item['firstDifference']
            self.assertEqual(set(diff), {'atUs', 'kind', 'expected', 'actual'})
            self.assertIs(type(diff['atUs']), int)
            self.assertTrue(start <= diff['atUs'] < until)
        else:
            self.assertNotIn('firstDifference', item)
        if status == 'untested':
            self.assertTrue(item['reason'])
        return item

    def test_active_level_is_held_across_half_open_window(self):
        for d, level in ((ACTIVE, 0), (ACTIVE | dict(active='high'), 1)):
            for t in (0, 200, 1000):
                rows = [[0, 1 - level], [t, level], [1100, level], [3000, 1 - level]]
                measured = self.check('pass', rows, d, ON, start=1000)['actual']
                self.assertEqual(measured['state'], 'on')
                self.assertEqual(measured['edgeCount'], int(t == 1000))
            early = self.check('fail', [[0, 1 - level], [1001, level]], d, ON, start=1000)
            self.assertEqual(early['firstDifference'], dict(atUs=1000, kind='state', expected='on', actual='off'))
        self.check('pass', [[0, 1], [0, 0]], ACTIVE, ON)

    def test_off_requires_inactive_level_even_for_passive_device(self):
        for d in (ACTIVE, PASSIVE):
            self.check('pass', [[0, 1], [3000, 0]], d, OFF)
            self.check('fail', [[0, 0]], d, OFF)
            glitch = self.check('fail', [[0, 1], [2999, 0], [2999, 1]], d, OFF)
            self.assertEqual(glitch['firstDifference'], dict(atUs=2999, kind='state', expected='off', actual='on'))
            self.assertEqual(glitch['actual']['state'], 'mixed')

    def test_inversion_repeated_writes_and_raw_pin_name(self):
        for d in (PWM, PWM | dict(active='low', pin='U5.24'), PASSIVE):
            a = int(d['active'] == 'high')
            rows = [[0, 1-a], [100, a], [100, a], [230, a], [350, 1-a], [1100, a],
                    [1350, 1-a], [2100, a], [2350, 1-a], [3000, a]]
            measured = self.check('pass', rows, d)['actual']
            self.assertEqual(measured['edgeCount'], 6)
            self.assertEqual(measured['periodsUs'], [1000, 1000])
            self.assertEqual(measured['activeUs'], [250, 250])
            self.assertEqual((measured['frequencyHz'], measured['dutyPercent']), (1000, 25))
            self.assertEqual((measured['firstActiveEdgeUs'], measured['lastActiveEdgeUs']), (100, 2100))

    def test_passive_frequency_only_still_measures_duty(self):
        rows = [[0, 1], [50, 0], [850, 1], [1050, 0], [1650, 1], [2050, 0], [2250, 1]]
        actual = self.check('pass', rows, PASSIVE, FREQUENCY)['actual']
        self.assertEqual(actual['dutyPercent'], 70)
        error = self.check('fail', rows, PASSIVE, PULSES)['firstDifference']
        self.assertEqual(error, dict(atUs=1050, kind='dutyPercent', expected=25, actual=80))

    def test_initial_and_carried_level_are_not_edges_but_write_at_start_is(self):
        for start in (0, 1000):
            rows = [[0, 1], [start + 250, 0], [start + 1000, 1], [start + 1250, 0],
                    [start + 2000, 1], [start + 2250, 0], [start + 3000, 1]]
            args = dict(start=start, until=start + 3000)
            actual = self.check('untested', rows, **args)['actual']
            self.assertEqual(actual['cycleCount'], 1)
            self.assertEqual(actual['firstActiveEdgeUs'], start + 1000)
            with_edge = [[0, 0], [start, 1], *rows[1:]]
            self.assertEqual(self.check('pass', with_edge, **args)['actual']['cycleCount'], 2)
            restored = [[0, None], [start, 1], *rows[1:]]
            self.assertEqual(self.check('untested', restored, **args)['actual']['cycleCount'], 1)

    def test_short_fragments_and_a_bad_single_cycle(self):
        rows = [[0, 0], [100, 1], [350, 0], [1100, 1], [1350, 0], [2100, 1]]
        for end, count in ((200, 0), (500, 0), (1100, 0), (1101, 1), (2100, 1), (2101, 2)):
            item = self.check('pass' if count == 2 else 'untested', rows, until=end)
            self.assertEqual(item['actual']['cycleCount'], count)
        wrong = self.check('fail', rows, r=PULSES | dict(dutyPercent=50), until=1101)
        self.assertEqual(wrong['firstDifference']['atUs'], 1100)

    def test_frequency_jitter_is_not_hidden_by_a_correct_average(self):
        rows = [[0, 0], [100, 1], [300, 0], [900, 1], [1200, 0], [2100, 1], [2350, 0]]
        item = self.check('fail', rows)
        self.assertEqual(item['actual']['periodsUs'], [800, 1200])
        self.assertEqual((item['actual']['frequencyHz'], item['actual']['dutyPercent']), (1000, 25))
        self.assertEqual(item['firstDifference'], dict(atUs=900, kind='frequencyHz', expected=1000, actual=1250))

    def test_duty_jitter_is_not_hidden_by_a_correct_average(self):
        rows = [[0, 0], [100, 1], [301, 0], [1100, 1], [1399, 0], [2100, 1], [2350, 0]]
        self.check('pass', rows, r=PULSES | dict(dutyTolerance=4.9))
        item = self.check('fail', rows, r=PULSES | dict(dutyTolerance=4.899))
        self.assertEqual(item['actual']['dutyPercent'], 25)
        self.assertEqual(item['firstDifference'], dict(atUs=1100, kind='dutyPercent', expected=25, actual=20.1))

    def test_frequency_bounds_are_inclusive_and_averages_are_time_weighted(self):
        rows = [[0, 0], [100, 1], [300, 0], [900, 1], [1300, 0], [1900, 1], [2100, 0]]
        rule = PULSES | dict(frequencyHz=1125, hzTolerance=125, dutyPercent=32.5, dutyTolerance=7.5)
        actual = self.check('pass', rows, r=rule, until=2500)['actual']
        self.assertAlmostEqual(actual['frequencyHz'], 2_000_000 / 1800)
        self.assertAlmostEqual(actual['dutyPercent'], 100 * 600 / 1800)
        self.check('fail', rows, r=rule | dict(hzTolerance=124.999), until=2500)

    def test_same_time_reversals_do_not_create_cycles(self):
        for rows in ([[0, 0], [10, 1], [10, 0], [10, 1]],
                     [[0, 0], [10, 1], [260, 0], [260, 1]],
                     [[0, 0], [10, 1], [10, 0], [1010, 1]]):
            item = self.check('fail', rows)
            self.assertEqual(item['firstDifference']['kind'], 'pulseWidthUs')
            self.assertEqual(item['actual']['cycleCount'], 0)

    def test_absent_drive_and_missing_edges_at_either_end(self):
        for d in (PWM, PASSIVE):
            for level in (0, 1):
                item = self.check('fail', [[0, level], [2500, level]], d)
                self.assertEqual(item['firstDifference']['kind'], 'noDrive')
                self.assertIsNone(item['actual']['frequencyHz'])
        late = [[0, 0], [1100, 1], [1350, 0], [2100, 1], [2350, 0], [3100, 1]]
        self.assertEqual(self.check('fail', late, until=3200)['firstDifference']['atUs'], 1000)
        stopped = [[0, 0], [0, 1], [250, 0], [1000, 1], [1250, 0], [2000, 1], [2250, 0]]
        self.check('pass', stopped)
        self.assertEqual(self.check('fail', stopped, until=3001)['firstDifference']['atUs'], 3000)

    def test_partial_tail_only_fails_if_no_allowed_width_can_fit(self):
        rows = [[0, 0], [0, 1], [250, 0], [1000, 1], [1250, 0], [2000, 1]]
        self.check('pass', rows, until=2250)
        for t in (2249, 2251):
            item = self.check('fail', [*rows, [t, 0]])
            self.assertEqual(item['firstDifference'], dict(atUs=min(t, 2250), kind='activeUs',
                                                          expected=[250, 250], actual=t - 2000))
        stuck = self.check('fail', rows, until=2251)
        self.assertEqual(stuck['firstDifference']['atUs'], 2250)
        self.assertEqual(stuck['actual']['cycleCount'], 2)
        self.check('pass', rows, r=PULSES | dict(hzTolerance=100, dutyTolerance=2), until=2299)

    def test_last_measured_width_can_tighten_the_next_edge_deadline(self):
        rows = [[0, 0], [0, 1], [250, 0], [1000, 1], [1250, 0], [2000, 1], [2230, 0]]
        rule = PULSES | dict(hzTolerance=100)
        self.check('pass', rows, r=rule, until=2920)
        late = self.check('fail', rows, r=rule, until=2921)
        self.assertEqual(late['firstDifference']['atUs'], 2920)
        self.assertEqual(late['actual']['tailUs'], 921)
        self.check('pass', rows, r=rule | dict(dutyTolerance=25), until=2921)

    def test_long_window_checks_cycles_beyond_retained_samples(self):
        rows = [[0, 0]]
        for i in range(101):
            t = 1000 * i
            rows.extend([[t, 1], [t + (251 if i == 98 else 250), 0]])
        result = self.check('fail', rows, until=101000)
        self.assertEqual(result['firstDifference']['atUs'], 99000)
        actual = result['actual']
        self.assertEqual((actual['cycleCount'], actual['omittedCycles']), (100, 68))
        self.assertEqual(len(actual['periodsUs']), 32)
        self.assertEqual(len(actual['activeUs']), 32)
        self.assertAlmostEqual(actual['dutyPercent'], 25.001)
