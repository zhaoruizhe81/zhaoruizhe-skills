"""标准库复判四态原生波形和仓库中 uCsim 的引脚记录。"""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from proteus_compose.digital_wave import read_vcd, summarize, to_vcd


ROOT = Path(__file__).resolve().parents[1]
US = 1_000_000


class DigitalWaveTests(unittest.TestCase):
    def replay(self, channels, start, end):
        original = json.dumps(channels)
        summary = summarize(channels, start, end)
        self.assertEqual(('ps', start, end, end - start),
                         tuple(summary[k] for k in ('timeUnit', 'startPs', 'endPs', 'durationPs')))
        for values in summary['channels'].values():
            self.assertEqual(end - start, sum(values[k] for k in ('lowPs', 'highPs', 'unknownPs', 'highImpedancePs')))
        self.assertEqual(summary, json.loads(json.dumps(summary, allow_nan=False)))
        text = to_vcd(channels, start, end)
        reread = read_vcd(text.replace('\n', '\r\n'))
        self.assertEqual((channels, start, end), reread)
        self.assertEqual(summary, summarize(*reread))
        self.assertEqual(text, to_vcd(*reread))
        self.assertEqual(original, json.dumps(channels))
        return summary['channels']

    def test_native_f401_scope_reference(self):
        # 按原生示波器的两组估读值分别构造独立标量 VCD，时刻为测试值。
        plan = json.loads((ROOT / 'examples/stm32f401/native/scope.json').read_text(encoding='utf-8'))
        pin = plan['instruments'][0]['pins']['A']
        for width, duty in ((1500, 7.5), (1600, 8.0)):
            text = f'''$timescale 1 us $end
$scope module scope $end
$var wire 1 ! \\U1.PA6 $end
$var reg 1 ? TRIG $end
$upscope $end
$enddefinitions $end
#673
$dumpvars 0! X? $end
#700 1! Z?
#{700 + width} 0!
#20700 1!
#{20700 + width} 0!
#40700 1!
#41100'''
            channels, start, end = read_vcd(text)
            self.assertEqual((673 * US, 41100 * US), (start, end))
            self.assertEqual([[start, 'x'], [700 * US, 'z']], channels['TRIG'])
            out = self.replay(channels, start, end)[pin]
            self.assertEqual((2, 20_000 * US, 50, duty),
                             (out['cycleCount'], out['periodPs'], out['frequencyHz'], out['dutyPercent']))
            self.assertEqual((2, width * US), (out['highPulseCount'], out['highWidthPs']))
            self.assertEqual((2 * width + 400) * US, out['highPs'])

    def test_uncertain_levels_break_pulses_and_periods(self):
        rows = [[100, '1'], [102, '0'], [103, '1'], [105, 'x'], [107, '1'], [108, '0'],
                [110, '1'], [113, '0'], [114, 'z'], [119, '0'], [120, '1'], [122, '0'],
                [125, '1'], [126, '1']]
        out = self.replay({'SDA': rows}, 100, 128)['SDA']
        self.assertEqual((8, 13, 2, 5), (out['lowPs'], out['highPs'], out['unknownPs'], out['highImpedancePs']))
        self.assertEqual((14, 12, 8, 4, 4), (out['sampleCount'], out['changeCount'], out['edgeCount'],
                                            out['risingEdges'], out['fallingEdges']))
        self.assertEqual((2, 5, 2.5, 2, 3), (out['highPulseCount'], out['highPulseTimePs'], out['highWidthPs'],
                                            out['highWidthMinPs'], out['highWidthMaxPs']))
        self.assertEqual((1, 5, 2, 40), (out['cycleCount'], out['cycleTimePs'], out['cycleHighPs'], out['dutyPercent']))

    def test_weighting_is_by_complete_cycle_time_only(self):
        rows = [[0, '0'], [2, '1'], [4, '1'], [5, '0'], [12, '1'], [25, '0'], [32, '1'], [33, '0']]
        out = self.replay({'PWM': rows}, 0, 62)['PWM']
        self.assertEqual((2, 10, 15, 20), (out['cycleCount'], out['periodMinPs'], out['periodPs'], out['periodMaxPs']))
        self.assertEqual((17, 16, 30), (out['highPs'], out['cycleHighPs'], out['cycleTimePs']))
        self.assertEqual((3, 17 / 3), (out['highPulseCount'], out['highWidthPs']))
        self.assertEqual(2 * 10**12 / 30, out['frequencyHz'])
        self.assertEqual(100 * 16 / 30, out['dutyPercent'])

    def test_constants_and_partial_cycles_never_imply_pwm(self):
        channels = {level: [[3, level]] for level in '01xz'}
        channels.update(left=[[3, '1'], [5, '0']], right=[[3, '0'], [5, '1']],
                        one=[[3, '0'], [5, '1'], [9, '0']], gap=[[3, '1'], [6, 'z'], [7, '1'], [8, '0']])
        result = self.replay(channels, 3, 9)
        for key, out in result.items():
            self.assertEqual((0, None, None, None),
                             (out['cycleCount'], out['periodPs'], out['frequencyHz'], out['dutyPercent']))
            self.assertEqual(4 if key == 'one' else None, out['highWidthPs'])
            if key in '01xz':
                self.assertEqual((key, key, 0), (out['initial'], out['final'], out['edgeCount']))

    def test_sub_nanosecond_offsets_and_simultaneous_channels(self):
        start = 2**55 + 3
        end = start + 4
        names = ['U1.PA6', 'MCU:GPIO[1]', '总线 甲', '__pc_utf8_41', '$end', '\\A', 'N$0023']
        channels = {name: [[start, '0'], [start + 1, '1'], [start + 2, '0'], [end, '1']]
                    for name in names + [f'A{i}' for i in range(24)]}
        out = self.replay(channels, start, end)['总线 甲']
        self.assertEqual((1, 3, 1), (out['cycleCount'], out['periodPs'], out['highPs']))
        text = to_vcd(channels, start, end)
        self.assertTrue(text.isascii())
        self.assertEqual(1, text.count(f'#{end}\n'))
        self.assertEqual(text, to_vcd(dict(reversed(list(channels.items()))), start, end))

    def test_invalid_inputs_rejected_by_both_entry_points(self):
        valid = {'a': [[2, 'x']]}
        invalid = [(valid, start, end) for start, end in ((2, 2), (2, 1), (-1, 4), (True, 4), (2, False),
                                                           (2.0, 4), (2, 4.0), ('2', 4))]
        invalid.extend((data, 2, 4) for data in (None, [], {}, {'': []}, {' ': [[2, '0']]},
                                                 {'A\nB': [[2, '0']]}, {1: [[2, '0']]}))
        invalid.extend((valid | {'b': rows}, 2, 4) for rows in (
            [], None, '0', [[2]], [[2, '1', '0']], [[3, '0']], [[1, '0']], [[2, '1'], [5, 'x']],
            [[2, '1'], [2, '1']], [[2, 'x'], [2, '0']], [[2, '1'], [4, '1'], [3, '0']],
            [[2, '0'], [3.0, '1']], [[2.0, '1']], [[2, '1'], [True, '0']]))
        invalid.extend(({'a': [[2, level]]}, 2, 4) for level in (False, 0, 1, None, [], '', '01', 'X', 'Z', '?'))
        for case in invalid:
            for func in (to_vcd, summarize):
                with self.subTest(case=case, func=func.__name__), self.assertRaises(ValueError):
                    func(*case)

    def test_writer_checks_decoded_levels_before_return(self):
        with patch('proteus_compose.digital_wave.read_vcd', return_value=({'a': [[0, '1']]}, 0, 5)):
            with self.assertRaisesRegex(ValueError, '复读'):
                to_vcd({'a': [[0, '0']]}, 0, 5)

    def test_rejects_shifted_or_truncated_records(self):
        text = to_vcd({'a': [[30, 'x'], [40, '0'], [50, '1']], 'b': [[30, 'z'], [50, '0']]}, 30, 60)
        for original, replacement in (
            ('#30', '#31'), ('#60', '#61'), ('#50', '#40'), ('#50', '#39'), ('#40', '#40 #41'),
            ('#50', '#5.0'), ('#40', ''), ('#60', ''), ('0v0', ''), ('xv0', ''), ('xv0', 'xv0 xv0'),
            ('1v0', '1v0 0v0'), ('0v1', '0v2'), ('0v1', '2v1'), ('0v0', '0 v0'), ('zv1', '$dumpoff'),
            ('v1 b', 'v0 b'), ('v1 b', 'v1 a'), ('1ps', '1ns'), ('$dumpvars', ''), ('$upscope $end', ''),
            ('$enddefinitions $end', ''), ('\n$end\n#40', '\n#40'), ('wire 1 v1', 'wire 2 v1')):
            with self.subTest(original=original, replacement=replacement), self.assertRaises(ValueError):
                read_vcd(text.replace(original, replacement, 1))
        final = to_vcd({'a': [[0, '0'], [15, '1']]}, 0, 15)
        for cut in (None, '', text[:-2], text + 'junk', text.split('$enddefinitions')[0], final.split('1v0')[0]):
            with self.subTest(cut=cut), self.assertRaises(ValueError):
                read_vcd(cut)

    def test_foreign_scalar_requires_exact_time_and_all_initials(self):
        header = '$timescale 100fs $end $var wire 1 ! GPIO $end $enddefinitions $end '
        self.assertEqual(({'GPIO': [[0, 'x'], [1, '1']]}, 0, 5),
                         read_vcd(header + '$dumpvars x! $end #10 1! #50'))
        for data in ('#0 0! #11 1! #50', '#0 #10 0! #50', '#0 0! #10 1! 0! #50', '#0 0!',
                     '0! #50', '#0 0! #10 #50', '#0 $dumpvars 0! #10 $end #50'):
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_vcd(header + data)

    def test_ucsim_outputs_capture(self):
        text = (ROOT / 'build/digital/mac/outputs/run/pins.vcd').read_text('ascii')
        channels, start, end = read_vcd(text)
        self.assertEqual((32, 0, 50_001 * US), (len(channels), start, end))
        out = self.replay(channels, start, end)['port3_value[0]']
        self.assertEqual((29, 1002 * US, 30, 250 * US),
                         (out['cycleCount'], out['periodPs'], out['highPulseCount'], out['highWidthPs']))
        self.assertEqual(1_000_000 / 1002, out['frequencyHz'])
        self.assertEqual(100 * 250 / 1002, out['dutyPercent'])

    def test_ucsim_calibration_initial_drive_and_corruption(self):
        text = (ROOT / 'build/f0/mac/calibration/pins.vcd').read_text('ascii')
        channels, start, end = read_vcd(text)
        self.assertEqual([[0, '0'], [5000 * US, '1']], channels['port1_value[0]'])
        self.assertEqual([[0, '1'], [4 * US, '0'], [14 * US, '1']], channels['port3_value[0]'])
        out = self.replay(channels, start, end)
        self.assertEqual((1, 10 * US), (out['port1_value[0]']['edgeCount'], out['port3_value[0]']['lowPs']))
        word = 'b00000000000000000000000011111110 !'
        for data in (text.replace(word, word + '\n' + word), text.replace(word, word[:-1]),
                     text.replace(word, word[0] + word[2:]), text.replace(word, 'b1' + word[2:]),
                     text.replace('#0', '#1'), text.rsplit('#', 1)[0]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                read_vcd(data)

    def test_ucsim_keeps_picosecond_clock_and_counter_bits(self):
        text = (ROOT / 'build/m4a/mac/1/bounce/run/pins.vcd').read_text('ascii')
        channels, start, end = read_vcd(text)
        self.assertEqual((0, 3_950_004_000_198), (start, end))
        self.assertEqual([[0, '0'], [400 * US, '1'], [10467 * US, '0']], channels['sample[8]'][:3])
        self.assertEqual([502_318_999_994, '0'], channels['port3_value[2]'][1])
