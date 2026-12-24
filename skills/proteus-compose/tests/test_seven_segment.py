"""独立给出亮段和引脚电平，时间均为微秒。"""

import json
import unittest

from proteus_compose.seven_segment import evaluate, validate_device, validate_rule


PINS = [f'U1.P0.{i}' for i in range(8)]
STATIC = dict(id='DS1', type='seven_segment', segments=PINS[:7], segmentActive='high')
SCAN = dict(STATIC, segments=PINS, digits=['net:left', 'U1.22'], digitActive='high')
RULE = dict(peripheral='DS1', fromMs=0, untilMs=5, display='12')


def wave(d, states):
    """每行是时刻、段线原始电平、位选原始电平。第 0 位对应数组首脚。"""
    result = {}
    for column, name in enumerate(('segments', 'digits'), 1):
        for bit, pin in enumerate(d.get(name, [])):
            rows = result[pin] = []
            for state in states:
                value = (state[column] >> bit) & 1
                if not rows or rows[-1][1] != value:
                    rows.append([state[0], value])
    return result


class ValidationTests(unittest.TestCase):
    def test_device_shape_and_polarity(self):
        for d in (STATIC, SCAN, dict(SCAN, digits=['net:enable'], digitActive='low')):
            validate_device(d, '/devices/0')
        for changes in (dict(type='pwm'), dict(segmentActive=True), dict(segmentActive='LOW'),
                        dict(segments='abcdefg'), dict(segments=PINS[:6]), dict(segments=PINS + ['x']),
                        dict(segments=PINS[:6] + [None]), dict(digits=[]), dict(digits='P1.1'),
                        dict(digits=['  ']), dict(digits=list('123456789')), dict(digitActive=1), dict(aliased=True)):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, '/devices/0/'):
                validate_device(SCAN | changes, '/devices/0')
        for key in SCAN:
            with self.subTest(missing=key), self.assertRaisesRegex(ValueError, '/devices/0/'):
                validate_device({k: v for k, v in SCAN.items() if k != key}, '/devices/0')

    def test_display_grammar_width_and_decimal_pin(self):
        for text in ('1.2', '1.2.', ' A', ' .F.', 'BD', '  '):
            validate_rule(SCAN, dict(RULE, display=text), '/expect/0')
        for text in (None, 12, [], '', '0', '123', '1b', 'cD', '12\n', '  . ', '１2', '.12', '1..2', 'G0'):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, '/expect/0/display'):
                validate_rule(SCAN, dict(RULE, display=text), '/expect/0')
        for text in ('1.', '10'):
            with self.assertRaisesRegex(ValueError, '/expect/0/display'):
                validate_rule(STATIC, dict(RULE, display=text), '/expect/0')

    def test_rule_fields_and_refresh_rate(self):
        validate_rule(SCAN, dict(RULE, minRefreshHz=12.5), '/expect/0')
        for value in (True, '5', [], None, 0, -1, 10**400, float('inf'), float('nan')):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, '/expect/0/minRefreshHz'):
                validate_rule(SCAN, dict(RULE, minRefreshHz=value), '/expect/0')
        with self.assertRaisesRegex(ValueError, '/expect/0/minRefreshHz'):
            validate_rule(STATIC, dict(RULE, display='1', minRefreshHz=60), '/expect/0')
        with self.assertRaisesRegex(ValueError, '/expect/0/holds'):
            validate_rule(SCAN, dict(RULE, holds='FF'), '/expect/0')
        for key in RULE:
            with self.assertRaisesRegex(ValueError, '/expect/0/' + key):
                validate_rule(SCAN, {k: v for k, v in RULE.items() if k != key}, '/expect/0')


class DecoderTests(unittest.TestCase):
    def check(self, status, states, *, d=SCAN, text='12', start=0, until=5000, **opts):
        r = dict(RULE, display=text, **opts)
        validate_device(d, '/devices/0')
        validate_rule(d, r, '/expect/0')
        data = wave(d, states)
        report = evaluate(d, r, start, until, data)
        self.assertEqual(report['status'], status, report)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        if status == 'fail':
            diff = report['firstDifference']
            self.assertEqual(set(diff), {'atUs', 'kind', 'expected', 'actual'})
            self.assertTrue(start <= diff['atUs'] < until)
            return diff
        self.assertNotIn('firstDifference', report)
        if status == 'pass':
            self.assertEqual(report['actual']['display'], text)
        else:
            self.assertTrue(report['reason'])
        return report['actual']

    def test_all_glyphs_with_both_segment_polarities(self):
        shapes = ('abcdef', 'bc', 'abdeg', 'abcdg', 'bcfg', 'acdfg', 'acdefg', 'abc', 'abcdefg',
                  'abcdfg', 'abcefg', 'cdefg', 'adef', 'bcdeg', 'adefg', 'aefg', '')
        for text, shape in zip('0123456789ABCDEF ', shapes):
            mask = sum(1 << i for i, seg in enumerate('abcdefg') if seg in shape)
            with self.subTest(text=text):
                self.check('pass', [(0, mask)], d=STATIC, text=text)
                self.check('pass', [(0, mask ^ 0x7F)], d=dict(STATIC, segmentActive='low'), text=text)

    def test_static_window_carries_level_and_includes_only_left_edge(self):
        states = [(0, 0), (100, 0x06), (200, 0x5B), (201, 0x06)]
        for start in (100, 150):
            self.check('pass', states, d=STATIC, text='1', start=start, until=200)
        diff = self.check('fail', states, d=STATIC, text='1', start=150)
        self.assertEqual(diff, dict(kind='unstableSegments', atUs=200, expected='1', actual='2'))
        diff = self.check('fail', [(0, 0x01)], d=STATIC, text='1', start=100)
        self.assertEqual((diff['atUs'], diff['actual']), (100, '0x01'))

    def test_static_dot_only_and_bad_polarity(self):
        d = dict(STATIC, segments=PINS)
        self.check('pass', [(0, 0x80)], d=d, text=' .')
        self.check('fail', [(0, 0x86)], d=d, text='1')
        self.check('fail', [(0, 0x06)], d=dict(d, segmentActive='low'), text='1')

    def test_blanking_and_order_are_independent_of_digit_position(self):
        # 两类信号均低有效。先扫描右位，消隐期间段码任意变化。
        d = dict(SCAN, segmentActive='low', digitActive='low')
        states = [(0, 0xFF, 3), (10, 0x0E, 1), (300, 0x00, 3), (400, 0x01, 3),
                  (500, 0xF9, 3), (510, 0xF9, 2), (1010, 0x0E, 1), (1510, 0xF9, 2)]
        actual = self.check('pass', states, d=d, text='1F.', until=2000, minRefreshHz=1000)
        self.assertEqual(actual['visits'], [2, 2])
        self.assertEqual(actual['refreshHz'], 1000)
        self.check('fail', states, d=dict(d, digitActive='high'), text='1F.')
        self.check('fail', states, d=dict(d, segmentActive='high'), text='1F.')

    def test_selected_blank_is_distinct_from_no_selection(self):
        states = [(0, 0, 0), (10, 0, 1), (1000, 0x5B, 2)]
        self.check('pass', states, text=' 2')
        for frames in ([(0, 0, 0)], [(0, 0x5B, 2)], [(0, 0x5B, 2), (5000, 0, 1)]):
            diff = self.check('fail', frames, text=' 2')
            self.assertEqual(diff['kind'], 'missingDigit')

    def test_eight_digit_scan_in_arbitrary_order_with_mixed_polarity(self):
        d = dict(SCAN, digits=[f'U1.P2.{i}' for i in range(8)], digitActive='low')
        codes = [0x3F, 0x06, 0xDB, 0x4F, 0x66, 0x6D, 0x7D, 0x07]
        states = [(0, 0, 0xFF)]
        for j, i in enumerate([3, 0, 6, 2, 5, 7, 4, 1] * 2):
            states.append((j * 100, codes[i], 0xFF ^ (1 << i)))
        actual = self.check('pass', states, d=d, text='012.34567', until=1600, minRefreshHz=1250)
        self.assertEqual(actual['visits'], [2] * 8)
        self.assertEqual(actual['refreshHz'], 1250)

    def test_single_enable_needs_repeated_selection_for_refresh(self):
        d = dict(SCAN, digits=['net:enable'])
        states = [(0, 0x06, 0), (10, 0x06, 1), (20, 0x06, 0), (50, 0x06, 1)]
        self.check('pass', states, d=d, text='1', until=90, minRefreshHz=25000)
        stuck = self.check('fail', [(0, 0x06, 1)], d=d, text='1', minRefreshHz=25000)
        self.assertEqual((stuck['atUs'], stuck['actual']), (40, None))

    def test_overlap_or_live_segment_glitch_lasts_one_microsecond(self):
        base = [(0, 0x06, 1), (101, 0x5B, 2)]
        for state, kind in (((100, 0x06, 3), 'overlap'), ((100, 0x07, 1), 'unstableSegments')):
            diff = self.check('fail', [base[0], state, base[1]])
            self.assertEqual((diff['kind'], diff['atUs']), (kind, 100))
        diff = self.check('fail', [(0, 0x06, 1), (100, 0x4F, 2), (101, 0x5B, 2)])
        self.assertEqual(diff, dict(atUs=100, kind='display', expected='2', actual='3'))

    def test_same_time_edges_settle_once_and_do_not_create_a_period(self):
        states = [(0, 0, 0), (10, 0x06, 1), (110, 0x06, 3), (110, 0x5B, 2),
                  (120, 0x5B, 0), (120, 0x5B, 2), (210, 0x06, 1)]
        actual = self.check('untested', states, until=300, minRefreshHz=1000)
        self.assertEqual(actual['visits'], [2, 1])
        self.assertIsNone(actual['refreshHz'])

    def test_window_fragments_and_initial_state_are_not_edges(self):
        states = [(0, 0x06, 1), (100, 0x5B, 2), (200, 0x06, 1), (300, 0x5B, 2), (400, 0x06, 1)]
        for start in (0, 50, 100):
            actual = self.check('untested', states, start=start, until=400, minRefreshHz=5000)
            self.assertEqual(actual['visits'], [1, 2])
        actual = self.check('pass', states, start=100, until=401, minRefreshHz=5000)
        self.assertEqual(actual['refreshHz'], 5000)

    def test_repeated_blanking_of_one_digit_does_not_close_a_scan(self):
        states = [(0, 0, 0), (10, 0x06, 1), (20, 0, 0), (30, 0x06, 1),
                  (40, 0x5B, 2), (50, 0x06, 1), (60, 0x5B, 2)]
        actual = self.check('pass', states, until=70, minRefreshHz=25000)
        self.assertEqual(actual['refreshHz'], 25000)
        self.assertEqual(actual['visits'], [2, 2])

    def test_refresh_checks_slowest_digit_interval_and_stopped_tail(self):
        states = [(0, 0, 0), (100, 0x06, 1), (200, 0x5B, 2), (300, 0x06, 1),
                  (450, 0x5B, 2), (500, 0x06, 1)]
        actual = self.check('pass', states, until=700, minRefreshHz=4000)
        self.assertEqual(actual['refreshHz'], 4000)
        late = self.check('fail', states, until=700, minRefreshHz=4000.1)
        self.assertEqual((late['atUs'], late['actual']), (449, 4000))
        tail = self.check('fail', states, until=701, minRefreshHz=4000)
        self.assertEqual((tail['atUs'], tail['kind']), (700, 'minRefreshHz'))

    def test_first_timeout_precedes_later_bad_character(self):
        states = [(0, 0, 0), (400, 0x06, 1), (500, 0x4F, 2)]
        diff = self.check('fail', states, minRefreshHz=4000)
        self.assertEqual((diff['atUs'], diff['kind']), (250, 'minRefreshHz'))

    def test_json_replay_does_not_mutate_the_inputs(self):
        states = [(0, 0, 0), (0, 0x06, 1), (100, 0x5B, 2), (200, 0x06, 1), (300, 0x5B, 2)]
        args = [SCAN, dict(RULE, minRefreshHz=5000), 0, 400, wave(SCAN, states)]
        raw = json.dumps(args)
        result = evaluate(*args)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(json.dumps(args), raw)
        self.assertEqual(evaluate(*json.loads(raw)), result)
