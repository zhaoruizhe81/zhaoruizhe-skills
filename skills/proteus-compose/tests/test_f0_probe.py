"""F0 判读反例。全部使用独立输入，测试环境不需要 uCsim。"""

import unittest

from scripts.f0_probe import Incomplete, check_case, parse_vcd, startup_result


WAVE = '''$timescale 1ps $end
$var wire 32 ! port3_value $end
$enddefinitions $end
#0
$dumpvars
b00000000000000000000000011111111 !
$end
#4000000
b00000000000000000000000011111110 !
#9000000
b00000000000000000000000011111110 !
#13999999
b00000000000000000000000011111111 !
#12001000000
'''


def fixture():
    p3 = [[0, 'FF']]
    for start, values in [(400, 'FE FD FB F7 EF DF BF 7F FF'),
                          (3010000, '7F BF DF EF F7 FB FD FE 7F BF DF EF')]:
        p3.extend([[start + 250000 * i, v] for i, v in enumerate(values.split())])
    return {'stopUs': [3000000, 3100000, 6000000],
            'signals': {'port1_value': [[0, 'FF'], [3000000, 'FD'], [3100000, 'FF']],
                        'port3_value': p3}}


class ProbeTests(unittest.TestCase):
    def test_edges_and_repeated_write(self):
        wave = parse_vcd(WAVE, 12001, ['port3_value'])
        self.assertEqual(wave['port3_value'], [[0, 'FF'], [4, 'FE'], [14, 'FF']])

    def test_incomplete_waveforms(self):
        for bad in [WAVE.split('#12001')[0], WAVE.replace('11111110', '1111111x'),
                    WAVE.replace('1ps', '1ns'), WAVE.replace('#9000000', '#2000000'),
                    WAVE.replace('port3_value', 'P3')]:
            with self.subTest(bad=bad), self.assertRaises(Incomplete):
                parse_vcd(bad, 12001, ['port3_value'])

    def test_k2_wrap_and_idle(self):
        data = fixture()
        result = check_case('k2', data)
        self.assertEqual((result['firstResponseUs'], result['cycleUs']), (10000, 2000000))
        data['signals']['port1_value'] = [[0, 'FF']]
        with self.assertRaises(ValueError):
            check_case('idle', data)
        data['signals']['port3_value'] = data['signals']['port3_value'][:10]
        self.assertEqual(check_case('idle', data)['startup']['status'], 'pass')

    def test_missing_input_or_short_window_is_untested(self):
        for name in ('unconfirmed', 'early', 'late'):
            data = fixture()
            if name == 'unconfirmed':
                data['signals']['port1_value'] = [[0, 'FF']]
            elif name == 'early':
                data['stopUs'][-1] = 5800000
            else:
                data['signals']['port1_value'][1][0] = data['stopUs'][0] = 3001001
            with self.subTest(name=name), self.assertRaises(Incomplete):
                check_case('k2', data)

    def test_wrong_direction_timing_and_extra_edge_fail(self):
        for name in ('direction', 'period', 'insert'):
            data = fixture()
            p3 = data['signals']['port3_value']
            if name == 'direction':
                p3[10][1] = 'FE'
            elif name == 'period':
                p3[11][0] += 5001
            else:
                p3.insert(11, [3020000, '00'])
            with self.subTest(name=name), self.assertRaises(ValueError):
                check_case('k2', data)

    def test_stuck_needs_a_complete_observation_window(self):
        p3 = [[0, 'FF'], [390, 'FE']]
        with self.assertRaises(Incomplete):
            startup_result(p3, 100000)
        self.assertEqual(startup_result(p3, 6000000),
                         {'status': 'fail', 'index': 2, 'expected': 'FD', 'held': 'FE', 'deadlineUs': 255390})
