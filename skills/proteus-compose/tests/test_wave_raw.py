"""只在临时目录复判原生 PRQ1 记录，不启动 Proteus。"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proteus_compose.digital_wave import read_vcd, summarize, to_vcd
from proteus_compose.pipeline import EvidenceMissing
from proteus_compose.wave_raw import parse_group


# 原生 Windows counter 的逐行记录，含同刻 BOOT 和启动稳定帧。
COUNTER = b'''PRQ1 0 1600000000000
0 1 21 2 2 2
0 2 21 13 13 13
250000000000 4 23 13 13 13
250000013000 4 23 15 13 13
500000000000 4 21 15 13 13
750000000000 4 23 15 13 13
750000013000 4 23 15 15 13
750000018000 4 23 13 15 13
1000000000000 4 21 13 15 13
1250000000000 4 23 13 15 13
1250000013000 4 23 15 15 13
1500000000000 4 21 15 15 13
END 1600000000001 12
'''
SHORT = b'PRQ1 0 10\n0 1 13 2 2 2\n1 4 15 2 2 2\nEND 11 2\n'


class RawGroupTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'group-00.raw'

    def parse(self, raw, names, start=0, end=10, group=0):
        self.path.write_bytes(raw)
        try:
            channels, info = parse_group(self.path, group, names, start, end)
            self.assertEqual(names, list(channels))
            self.assertEqual((channels, start, end), read_vcd(to_vcd(channels, start, end)))
            return channels, info
        finally:
            self.assertEqual(raw, self.path.read_bytes())

    def test_counter_native_capture(self):
        end = 1_600_000_000_000
        channels, info = self.parse(COUNTER, ['CLK', 'Q0', 'Q1', 'Q2'], end=end)
        self.assertEqual((12, 1), (info['rawCount'], info['sameTimeCount']))
        self.assertEqual([[0, '0'], [250000013000, '1'], [750000018000, '0'], [1250000013000, '1']], channels['Q0'])
        self.assertEqual([[0, '0'], [750000013000, '1']], channels['Q1'])
        self.assertEqual([[0, '0']], channels['Q2'])
        clk = summarize(channels, 0, end)['channels']['CLK']
        self.assertEqual((6, 2, 500000000000, 2, 50, 250000000000),
                         tuple(clk[k] for k in ('edgeCount', 'cycleCount', 'periodPs', 'frequencyHz',
                                               'dutyPercent', 'highWidthPs')))

    def test_crop_uses_last_known_state_at_or_before_start(self):
        end = 1_600_000_000_000
        for start in (750000013000, 750000013001, 750000017999):
            channels, info = self.parse(COUNTER, ['clock', 'out'], start, end)
            self.assertEqual([[start, '1'], [750000018000, '0'], [1250000013000, '1']], channels['out'])
            self.assertEqual((12, 1), (info['rawCount'], info['sameTimeCount']))
        channels, _ = self.parse(COUNTER, ['clock', 'out', 'q'], end - 1, end)
        self.assertEqual({'clock': [[end - 1, '0']], 'out': [[end - 1, '1']], 'q': [[end - 1, '1']]}, channels)

    def test_boot_directly_to_normal_and_one_ps_pulses(self):
        raw = b'''PRQ1 63 10
0 1 0 2 2 2
0 4 13 2 2 2
1 4 15 2 2 2
1 4 13 2 2 2
2 4 5 2 2 2
3 4 5 2 2 2
3 4 23 2 2 2
3 4 7 2 2 2
4 4 29 2 2 2
9 4 31 2 2 2
10 4 15 2 2 2
10 4 21 2 2 2
END 11 12
'''
        for start in (0, 1, 2):
            channels, info = self.parse(raw, ['PWM'], start=start, group=63)
            self.assertEqual([[start, '0'], [3, '1'], [4, '0'], [9, '1'], [10, '0']], channels['PWM'])
            self.assertEqual((12, 5), (info['rawCount'], info['sameTimeCount']))
            pwm = summarize(channels, start, 10)['channels']['PWM']
            self.assertEqual((2, 1, 2), (pwm['highPulseCount'], pwm['highWidthPs'], pwm['highPs']))
        clipped, _ = self.parse(raw, ['PWM'], start=3, group=63)
        self.assertEqual([[3, '1'], [4, '0'], [9, '1'], [10, '0']], clipped['PWM'])

    def test_constants_unknown_and_floating_strengths(self):
        raw = b'PRQ1 0 10\n0 1 0 2 4 12\n3 4 4 0 12 2\n5 4 12 4 2 0\nEND 11 3\n'
        channels, _ = self.parse(raw.replace(b'\n', b'\r\n'), ['A', 'B', 'C', 'D'])
        self.assertEqual({'A': [[0, 'x']], 'B': [[0, 'z'], [3, 'x']], 'C': [[0, 'x'], [5, 'z']],
                          'D': [[0, 'x'], [3, 'z'], [5, 'x']]}, channels)
        end = 3_600_000_000_000_000
        quiet = f'PRQ1 0 {end}\n0 1 21 2 2 2\nEND {end + 1} 1\n'.encode('ascii')
        self.assertEqual({'常低': [[1, '0']]}, self.parse(quiet, ['常低'], 1, end)[0])

    def test_missing_evidence(self):
        with self.assertRaises(EvidenceMissing):
            parse_group(self.path, 0, ['a'], 0, 10)
        for raw in (b'', b'PRQ1 0 10\n', SHORT.split(b'END')[0], SHORT[:-1], SHORT[:-6],
                    SHORT.replace(b'0 1 ', b'0 2 '), SHORT.replace(b'0 1 ', b'0 4 '),
                    b'PRQ1 0 10\nEND 11 0\n', SHORT.split(b'END')[0] + b'OVERFLOW\n'):
            with self.subTest(raw=raw), self.assertRaises(EvidenceMissing):
                self.parse(raw, ['a'])

    def test_invalid_frame_in_any_column_even_before_window(self):
        for bad in (b'0', b'0 1 13 2 2', b'0 1 13 2 2 2 2', b'0 1  13 2 2 2', b'0 1 13 2 2 \x00',
                    b'-1 1 13 2 2 2', b'0.0 1 13 2 2 2', b'0 1 +13 2 2 2', b'0 1 1_3 2 2 2',
                    b'0 1 13 02 2 2', b'0 1 13 2 2 2.0', b'0 1 13 2 2 255', b'0 1 13 2 2 3',
                    b'0 1 13 2 2 -1', b'0 1 13 2 2 1', b'0 1 13 2 2 45', b'0 1 13 2 2 \xff', b'9' * 100):
            raw = SHORT.replace(b'0 1 13 2 2 2', bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.parse(raw, ['a'], start=5)

    def test_invalid_header_mode_time_and_trailer(self):
        for old, new in ((b'PRQ1', b'PRQ2'), (b'PRQ1 0', b'PRQ1 1'), (b'PRQ1 0 10', b'PRQ1 0 11'),
                         (b'0 1 13', b'1 1 13'), (b'0 1 13', b'0 0 13'), (b'1 4 15', b'0 1 15'),
                         (b'1 4 15', b'1 3 15'), (b'1 4 15', b'1 8 15'), (b'1 4 15', b'11 4 15'),
                         (b'1 4 15', b'1 4.0 15'), (b'END 11 2', b'END 11 1'), (b'END 11 2', b'END 10 2'),
                         (b'END 11 2', b'END 12 2'), (b'END 11 2', b'END 11'), (b'END 11 2', b'END 11 2.0'),
                         (b'END 11 2', b'END 11 2\nEND 11 2'), (b'END 11 2', b'END 11 2\n'),
                         (b'END 11 2', b'0 4 13 2 2 2\nEND 11 3'), (b'END 11 2', b'1 2 13 2 2 2\nEND 11 3')):
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                self.parse(SHORT.replace(old, new), ['a'])
        with patch('proteus_compose.wave_raw._MAX_COUNT', 1), self.assertRaises(ValueError):
            self.parse(SHORT, ['a'])

    def test_reject_invalid_parameters_before_opening(self):
        for group in (-1, 64, False, 0.0, '0'):
            with self.subTest(group=group), self.assertRaises(ValueError):
                parse_group(self.path, group, ['a'], 0, 10)
        for names in (None, [], 'a', ['a'] * 2, list('abcde'), [1], [[]], [' '], ['a\nb'], ['']):
            with self.subTest(names=names), self.assertRaises(ValueError):
                parse_group(self.path, 0, names, 0, 10)
        for start, end in ((-1, 10), (0, 0), (10, 10), (11, 10), (False, 10), (0, True), (0.0, 10),
                           (0, 10.0), (0, '10'), (0, 3_600_000_000_000_001)):
            with self.subTest(start=start, end=end), self.assertRaises(ValueError):
                parse_group(self.path, 0, ['a'], start, end)
