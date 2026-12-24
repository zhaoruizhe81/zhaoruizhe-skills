"""A1 独立手写轨迹。时间戳为微秒，断言窗口为毫秒。"""

import json
import unittest

from proteus_compose.assertions import evaluate


P1, P3 = 'U1.P1', 'U1.P3'
IDLE = dict(signal=P3, fromMs=0, untilMs=20, holds='FF')
FIRST = dict(signal=P3, fromMs=0, firstWithinMs=3, sequence=['FE'])
PAIR = FIRST | dict(sequence=['FE', 'FD'], stepMs=10, toleranceMs=1)
PRESS = dict(atMs=2, key='K2', state='pressed')
RELEASE = dict(atMs=4, key='K2', state='released')


def scenario(*expect, actions=(), duration=20):
    return dict(durationMs=duration, actions=list(actions), expect=list(expect))


def trace(p3, end=20000, **kwargs):
    return dict(endUs=end, signals={P3: p3}, **kwargs)


class EvaluationTestCase(unittest.TestCase):
    def check(self, status, rule, data, **kwargs):
        result = evaluate(scenario(rule, **kwargs), data)
        self.assertEqual(result['status'], status, result)
        item, = result['assertions']
        self.assertEqual((item['index'], item['signal'], item['status']), (0, rule['signal'], status))
        self.assertIn('actual', item)
        if status == 'fail':
            self.assertEqual(item['firstDifference'], result['firstDifference'])
        else:
            self.assertIsNone(result['firstDifference'])
        return item


class AssertionTests(EvaluationTestCase):
    def test_holds_carries_previous_level_and_uses_half_open_window(self):
        rule = IDLE | dict(fromMs=2, untilMs=10, holds='FE')
        for t in (1, 2000):
            self.check('pass', rule, trace([[0, 'FF'], [t, 'FE'], [10000, '00']], end=10000))
        wrong = self.check('fail', rule, trace([[0, 'FF'], [2001, 'FE']]))
        self.assertEqual(wrong['firstDifference']['atUs'], 2000)
        glitch = self.check('fail', rule, trace([[0, 'FE'], [9999, 'FF'], [9999, 'FE']]))
        self.assertEqual(glitch['firstDifference']['atUs'], 9999)

    def test_holds_unknown_does_not_fill_or_hide_known_failure(self):
        for unknown in ('x', 'FZ', None, '??'):
            data = trace([[0, 'FF'], [1000, unknown], [4000, 'FF']])
            with self.subTest(unknown=unknown):
                self.check('untested', IDLE, data)
                self.check('pass', IDLE | dict(fromMs=4), data)
                self.check('pass', IDLE | dict(untilMs=1), data)
                data['signals'][P3].append([4010, '7C'])
                result = self.check('fail', IDLE, data)['firstDifference']
                self.assertEqual(result['atUs'], 4010)
                self.assertEqual(result['differentBits'], [0, 1, 7])

    def test_initial_value_is_not_a_transition_but_second_write_at_zero_is(self):
        self.check('fail', FIRST, trace([[0, 'FE'], [1000, 'FE']]))
        instant = FIRST | dict(firstWithinMs=0)
        result = self.check('pass', instant, trace([[0, 'FF'], [0, 'FE']]))
        self.assertEqual(result['actual']['firstResponseUs'], 0)
        self.check('untested', FIRST, trace([[300, 'FE']]))

    def test_first_edge_at_window_start_and_repeated_writes(self):
        rule = PAIR | dict(fromMs=1, untilMs=15)
        data = trace([[0, 'FF'], [999, 'FF'], [1000, 'FE'], [8000, 'FE'],
                      [11000, 'FD'], [11001, 'FD'], [15000, '00']])
        measured = self.check('pass', rule, data)['actual']
        self.assertEqual(measured['firstResponseUs'], 0)
        self.assertEqual(measured['intervalsUs'], [10000])
        self.assertEqual(measured['tailUs'], 4000)
        self.check('fail', rule | dict(fromMs=2), data)

    def test_tolerance_limits_are_inclusive_to_the_microsecond(self):
        for t, status in ((11999, 'fail'), (12000, 'pass'), (14000, 'pass'), (14001, 'fail')):
            with self.subTest(t=t):
                result = self.check(status, PAIR, trace([[0, 'FF'], [3000, 'FE'], [t, 'FD']]))
                if status == 'fail':
                    self.assertEqual(result['firstDifference']['atUs'], min(t, 14000))
        late = self.check('fail', FIRST, trace([[0, 'FF'], [3001, 'FE']]))
        self.assertEqual(late['firstDifference']['atUs'], 3000)

    def test_wrong_order_inserted_and_extra_edges(self):
        for t, value in ((100, 'FD'), (12000, 'FB'), (15000, 'FF')):
            data = [[0, 'FF'], [2000, 'FE'], [12000, 'FD']]
            data.insert({100: 1, 12000: 2, 15000: 3}[t], [t, value])
            diff = self.check('fail', PAIR, trace(data))['firstDifference']
            self.assertEqual((diff['atUs'], diff['actual']), (t, value))
            self.assertEqual(diff['expected'], 'FE' if t == 100 else 'FD')
        self.check('pass', PAIR, trace([[0, 'FF'], [2000, 'FE'], [12000, 'FD'], [20000, 'FB']]))

    def test_missing_edge_needs_full_deadline_even_in_a_short_declared_window(self):
        data = [[0, 'FF'], [1000, 'FE']]
        for end in (999, 11999):
            self.check('untested', PAIR, trace(data, end))
        diff = self.check('fail', PAIR, trace(data, 12000))['firstDifference']
        self.assertEqual((diff['atUs'], diff['expected'], diff['actual']), (12000, 'FD', 'FE'))
        self.assertEqual(diff['differentBits'], [0, 1])
        for until in (11, 12):
            self.check('untested', PAIR | dict(untilMs=until), trace(data + [[12000, 'FD']]))
        self.check('untested', FIRST, trace([[0, 'FF']]), duration=2)
        self.check('fail', PAIR | dict(untilMs=13), trace(data))

    def test_short_tail_cannot_rule_out_an_extra_edge(self):
        self.check('untested', FIRST, trace([[0, 'FF'], [100, 'FE']], 19999))
        self.check('untested', IDLE, trace([[0, 'FF']], 19999))
        self.check('fail', FIRST, trace([[0, 'FF'], [100, 'FE'], [500, 'FB']], 500))
        self.check('fail', IDLE, trace([[0, 'FF'], [100, 'FE']], 100))
        self.check('untested', IDLE, trace([[0, 'FF'], [100, 'FE']], 99))

    def test_unknown_sequence_evidence_cannot_create_an_edge_or_timeout(self):
        self.check('untested', FIRST, trace([[0, 'FF'], [1, 'XX'], [2, 'FE']]))
        self.check('untested', FIRST | dict(fromMs=1), trace([[0, 'XX'], [1000, 'FE']]))
        self.check('untested', FIRST, trace([[0, 'FF'], [3000, 'X']]))
        self.check('fail', FIRST, trace([[0, 'FF'], [3001, 'X']]))
        self.check('fail', FIRST, trace([[0, 'FF'], [50, 'FD'], [300, 'X']]))
        self.check('untested', FIRST, trace([[0, 'FF'], [50, 'FE'], [300, 'X']]))
        self.check('pass', FIRST | dict(fromMs=1), trace([[0, 'X'], [999, 'FF'], [1000, 'FE']]))

    def test_sequence_complete_before_a_gap_can_still_violate_final_level(self):
        data = trace([[0, 'FF'], [50, 'FE'], [300, 'X'], [800, 'FE']])
        self.check('untested', FIRST, data)
        data['signals'][P3][-1][1] = 'FD'
        diff = self.check('fail', FIRST, data)['firstDifference']
        self.assertEqual((diff['atUs'], diff['expected'], diff['actual']), (800, 'FE', 'FD'))

    def test_wrong_timing_preserves_the_actual_period(self):
        rule = PAIR | dict(sequence=['FE', 'FD', 'FE'], cycleSteps=2)
        data = trace([[0, 'FF'], [500, 'FE'], [5500, 'FD'], [10500, 'FE']])
        item = self.check('fail', rule, data)
        self.assertEqual(item['firstDifference']['earliestUs'], 9500)
        self.assertEqual(item['actual']['periodsUs'], [10000])
        self.assertEqual(item['actual']['frequencyHz'], 100)

    def test_periods_are_nonoverlapping_and_use_observed_edges(self):
        rule = dict(signal=P3, fromMs=0, firstWithinMs=30, stepMs=250, toleranceMs=5,
                    sequence=['AA', '55', 'AA', '55', 'AA'], cycleSteps=2)
        data = trace([[0, 'FF'], [11000, 'AA'], [256000, '55'], [505000, 'AA'],
                      [760000, '55'], [1015000, 'AA']], end=1100000)
        measured = self.check('pass', rule, data, duration=1100)['actual']
        self.assertEqual(measured['intervalsUs'], [245000, 249000, 255000, 255000])
        self.assertEqual(measured['periodsUs'], [494000, 510000])
        self.assertAlmostEqual(measured['frequencyHz'], 2_000_000 / 1_004_000)
        data['signals'][P3][-1][1] = 'FF'
        result = self.check('fail', rule, data, duration=1100)
        self.assertEqual(result['actual']['periodsUs'], [494000])
        self.assertEqual(result['firstDifference']['differentBits'], [0, 2, 4, 6])

    def test_action_uses_actual_time_including_edge_at_action(self):
        rule = dict(signal=P3, afterAction=0, firstWithinMs=3, sequence=['7F'])
        for t, status in ((2004, 'pass'), (5004, 'pass'), (5005, 'fail')):
            data = trace([[0, 'FE'], [2003, 'FF'], [t, '7F']], actions=[dict(atUs=2004, confirmed=True)])
            result = self.check(status, rule, data, actions=[PRESS])
            self.assertEqual(result['actual']['fromUs'], 2004)
            self.assertEqual(result['actual']['firstResponseUs'], t - 2004)

    def test_action_batch_and_late_anchor(self):
        combo = [PRESS, PRESS | dict(key='K1')]
        rule = dict(signal=P1, afterAction=1, firstWithinMs=0, sequence=['FC'], untilMs=4)
        data = trace([], actions=[dict(atUs=2002, confirmed=True), dict(atUs=2002, confirmed=True)])
        data['signals'][P1] = [[0, 'FF'], [2002, 'FC']]
        self.check('pass', rule, data, actions=combo)
        data['actions'][0]['confirmed'] = False
        self.check('untested', rule, data, actions=combo)
        data['actions'][1]['atUs'] = 4000
        self.check('untested', rule, data, actions=combo)

    def test_k2_full_turn_continues_after_release(self):
        reverse = dict(signal=P3, afterAction=0, firstWithinMs=30, stepMs=250, toleranceMs=5,
                       sequence=['7F', 'BF', 'DF', 'EF', 'F7', 'FB', 'FD', 'FE', '7F'], cycleSteps=8)
        case = scenario(dict(signal=P3, fromMs=2500, untilMs=3000, holds='FF'),
                        dict(signal=P1, afterAction=0, firstWithinMs=0, sequence=['FD', 'FF'],
                             stepMs=100, toleranceMs=1, untilMs=3110, requireReads=True), reverse,
                        actions=[PRESS | dict(atMs=3000), RELEASE | dict(atMs=3100)], duration=5100)
        data = trace([[0, 'FF'], [3011000, '7F'], [3262000, 'BF'], [3513000, 'DF'],
                      [3764000, 'EF'], [4015000, 'F7'], [4266000, 'FB'], [4517000, 'FD'],
                      [4768000, 'FE'], [5019000, '7F']], end=5100000,
                     actions=[dict(atUs=3000002, confirmed=True), dict(atUs=3100001, confirmed=True)],
                     reads=[[3000800, 'FD'], [3010800, 'FD'], [3100800, 'FF']],
                     readWindows=[[3000002, 3110000]])
        data['signals'][P1] = [[0, 'FF'], [3000002, 'FD'], [3100001, 'FF']]
        report = evaluate(case, data)
        self.assertEqual(report['status'], 'pass', report)
        self.assertEqual(report['assertions'][2]['actual']['periodsUs'], [2008000])
        data['signals'][P3][1][1] = 'FE'
        del data['readWindows']
        report = evaluate(case, data)
        self.assertEqual([a['status'] for a in report['assertions']], ['pass', 'untested', 'fail'])
        self.assertEqual(report['firstDifference']['atUs'], 3011000)
        self.assertEqual(report['firstDifference']['differentBits'], [0, 7])

    def test_unconfirmed_input_only_cuts_dependent_evidence(self):
        rule = dict(signal=P3, afterAction=0, firstWithinMs=3, sequence=['7F'])
        case = scenario(IDLE | dict(untilMs=2), IDLE, rule, FIRST | dict(firstWithinMs=1), actions=[PRESS])
        for actions in ([], [dict(atUs=2000, confirmed=False)], [dict(confirmed=True)]):
            report = evaluate(case, trace([[0, 'FF'], [2000, 'FD']], actions=actions))
            self.assertEqual([item['status'] for item in report['assertions']],
                             ['pass', 'untested', 'untested', 'fail'])
            self.assertEqual(report['firstDifference']['atUs'], 1000)
            self.assertEqual(report['status'], 'fail')
        data = trace([[0, 'FF'], [999, 'FD']])
        self.check('fail', IDLE, data, actions=[PRESS])

    def test_unconfirmed_release_does_not_erase_a_wrong_first_response(self):
        rule = dict(signal=P3, afterAction=0, firstWithinMs=3, sequence=['7F'])
        for t, status in ((3999, 'fail'), (4000, 'untested')):
            data = trace([[0, 'FF'], [t, 'FE']], actions=[dict(atUs=2000, confirmed=True)])
            self.check(status, rule, data, actions=[PRESS, RELEASE])

    def test_failure_precedes_gaps_and_earliest_time_wins(self):
        case = scenario(IDLE | dict(fromMs=10), IDLE | dict(signal=P1), FIRST, IDLE)
        data = trace([[0, 'FF'], [200, '7F'], [3000, 'XX'], [10000, 'FE']])
        report = evaluate(case, data)
        self.assertEqual([a['status'] for a in report['assertions']], ['fail', 'untested', 'fail', 'fail'])
        diff = report['firstDifference']
        self.assertEqual((diff['atUs'], diff['index'], diff['signal']), (200, 2, P3))
        self.assertEqual(diff['differentBits'], [0, 7])
        self.assertEqual(report['status'], 'fail')

    def test_empty_and_missing_evidence(self):
        self.assertEqual(evaluate(scenario(), {})['status'], 'untested')
        for data in ({}, {'endUs': 20000}, trace([]), {'signals': {P3: [[0, 'FF']]}}):
            self.check('untested', IDLE, data)
            self.check('untested', PAIR, data)
        report = evaluate(scenario(IDLE, IDLE | dict(signal=P1)), trace([[0, 'FF']]))
        self.assertEqual(report['status'], 'untested')
        self.assertEqual(report['assertions'][0]['status'], 'pass')

    def test_replay_uses_json_values_and_does_not_modify_inputs(self):
        case = scenario(IDLE | dict(signal=P1), PAIR)
        data = trace([[0, 'FF'], [1, 'FE'], [2, 'FE'], [10001, 'FD']])
        data['signals'][P1] = [[0, 'FF'], [2000, 'FD']]
        raw = json.dumps([case, data])
        report = evaluate(case, data)
        self.assertEqual(json.dumps([case, data]), raw)
        self.assertEqual(json.loads(json.dumps(report)), evaluate(*json.loads(raw)))


class ReadEvidenceTests(EvaluationTestCase):
    rule = IDLE | dict(fromMs=2, untilMs=4, requireReads=True)

    def setUp(self):
        self.data = trace([[0, 'FF']], reads=[], readWindows=[[3000, 4000], [0, 2500], [2300, 3000]])
        self.data['signals'][P1] = [[0, 'FF'], [2000, 'FD'], [4000, 'FF']]

    def test_observed_zero_reads_and_missing_read_log_are_distinct(self):
        counts = self.check('pass', self.rule, self.data)['actual']['reads']
        self.assertEqual(counts['validSamples'], 0)
        self.assertTrue(counts['covered'])
        del self.data['reads']
        self.check('untested', self.rule, self.data)

    def test_coverage_hole_or_disagreement_with_p1_is_incomplete_evidence(self):
        self.data['reads'] = [[2000, 'FD'], [3500, 'FD']]
        self.data['readWindows'] = [[0, 2999], [3000, 4000]]
        counts = self.check('untested', self.rule, self.data)['actual']['reads']
        self.assertFalse(counts['covered'])
        self.assertEqual(counts['maxConsecutiveActive'], 1)
        self.data['readWindows'] = [[0, 4000]]
        for value in ('FF', 'XX', None):
            self.data['reads'][1][1] = value
            counts = self.check('untested', self.rule, self.data)['actual']['reads']
            self.assertEqual(counts['validSamples'], 1)
        del self.data['signals'][P1]
        self.check('untested', self.rule, self.data)
        self.check('pass', IDLE, self.data)

    def test_read_gap_does_not_mask_an_earlier_violation_or_an_independent_check(self):
        self.data['readWindows'] = [[2000, 3000]]
        self.data['signals'][P3] = [[0, 'FF'], [2999, 'FE']]
        self.check('fail', self.rule, self.data)
        self.data['signals'][P3][1][0] = 3000
        report = evaluate(scenario(self.rule, IDLE), self.data)
        self.assertEqual([r['status'] for r in report['assertions']], ['untested', 'fail'])
        self.assertEqual(report['firstDifference']['atUs'], 3000)
        self.assertEqual(report['status'], 'fail')

    def test_bounce_requires_consecutive_equal_keys_not_just_active_reads(self):
        self.data['signals'][P1] = [[0, 'FF'], [2000, 'FD'], [2300, 'FF'], [2700, 'FD'], [3000, 'FE']]
        self.data['reads'] = [[2100, 'FD'], [2500, 'FF'], [2800, 'FD'], [3050, 'FE']]
        counts = self.check('pass', self.rule, self.data)['actual']['reads']
        self.assertEqual(counts['maxConsecutiveActive'], 1)
        self.assertEqual(counts['byValue'], {'FD': 2, 'FF': 1, 'FE': 1})

    def test_reads_include_repeated_samples_and_ignore_events_outside_window(self):
        self.data['reads'] = [[1999, 'XX'], [2000, 'FD'], [2100, 'FD'], [3999, 'FD'], [4000, 'FD']]
        counts = self.check('pass', self.rule, self.data)['actual']['reads']
        self.assertEqual(counts['validSamples'], 3)
        self.assertEqual(counts['activeSamples'], 3)
        self.assertEqual(counts['maxConsecutiveActive'], 3)

    def test_sequence_requires_reads_only_in_its_window(self):
        rule = dict(signal=P1, fromMs=2, untilMs=5, sequence=['FD', 'FF'], firstWithinMs=0,
                    stepMs=2, toleranceMs=0, requireReads=True)
        self.data['reads'] = [[2100, 'FD'], [4100, 'FF']]
        self.check('untested', rule, self.data)
        self.data['readWindows'].append([4000, 5000])
        counts = self.check('pass', rule, self.data)['actual']['reads']
        self.assertEqual((counts['validSamples'], counts['activeSamples']), (2, 1))
        self.data['signals'][P1].insert(2, [4000, 'XX'])
        self.check('untested', rule, self.data)
