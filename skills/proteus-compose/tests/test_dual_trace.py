"""双轴记录的独立字节、引脚激励与 VCD 往返复判。"""

import unittest

from proteus_compose.digital_wave import read_vcd, to_vcd
from proteus_compose.dual_trace import check_link, decode


MS = 10**9
BIT = round(10**12 / 115200)


def packet(node, seq, ack=0):
    # pos = -32768, vel = 32767, target = -257, offset 字节恰为帧头。
    raw = bytes([165, 90, node, seq, 0, 128, 255, 127, 255, 254, 165, 90,
                 10, 12, 1, 0, 128, ack])
    return raw + bytes([sum(raw) & 255, 10])


def serial(*bursts):
    rows = [[0, 'z'], [10, '1']]
    for ms, payload in bursts:
        t = ms * MS
        for byte in payload:
            for bit in '0' + f'{byte:08b}'[::-1] + '1':
                if bit != rows[-1][1]:
                    rows.append([t, bit])
                t += BIT
    return rows


def baseline():
    names = 'A B PWM FWD REV HOME LIMIT CLOSED OPEN CLAMP ALARM STOP TX'.split()
    return {f'{name}{node}': [[0, '1' if name == 'TX' else '0']]
            for name in names for node in (1, 2)}


class DualTraceTests(unittest.TestCase):
    def test_vcd_signed_fields_wrap_and_in_flight_peer(self):
        signals = baseline()
        signals['TX1'] = serial((1, packet(1, 255)), (6, packet(1, 0, 7)), (11, packet(1, 1, 8)))
        signals['TX2'] = serial((2, packet(2, 7)), (7, packet(2, 8, 255)), (12, packet(2, 9, 0)))
        decoded = decode(read_vcd(to_vcd(signals, 0, 15 * MS))[0])
        frame = decoded[1]['frames'][1].copy()
        self.assertEqual(frame.pop('endPs'), 6 * MS + 190 * BIT + 19 * 10**12 // 230400)
        self.assertEqual(frame, dict(ps=6 * MS, seq=0, pos=-32768, vel=32767, target=-257,
                                     offset=0x5AA5, mode=10, fault=12, clamp=1, alarm=0,
                                     flags=128, ack=7))
        for report in check_link(decoded).values():
            self.assertEqual((report['frames'], report['invalid'], report['truncated']), (3, 0, 0))
            self.assertEqual((report['ackChecked'], report['ackMatched']), (2, 2))
            self.assertEqual(report['ackMismatches'], [])
            self.assertEqual(report['seqGaps'], [])
            self.assertEqual(report['periodMeanPs'], 5 * MS)
            self.assertEqual(report['periodMaxDeviationPs'], 0)

    def test_invalid_frames_do_not_advance_ack_and_truncated_tail_is_separate(self):
        signals = baseline()
        bad = bytearray(packet(1, 2))
        bad[18] ^= 1
        signals['TX1'] = serial((1, packet(1, 1)), (6, bad), (11, packet(1, 3, 4)),
                                (16, packet(1, 4)[:15]))
        signals['TX2'] = serial((9, packet(2, 4, 1)), (14, packet(2, 5, 2)))
        decoded = decode(signals)
        self.assertEqual([f['seq'] for f in decoded[1]['frames']], [1, 3])
        self.assertEqual(decoded[1]['errors'], [dict(ps=6 * MS, reason='checksum')])
        one, two = check_link(decoded).values()
        self.assertEqual((one['invalid'], one['truncated']), (1, 1))
        self.assertEqual(one['seqGaps'], [dict(ps=11 * MS, previous=1, seq=3)])
        self.assertEqual(one['periodMaxPs'], 10 * MS)
        self.assertEqual(two['ackMatched'], 1)
        self.assertEqual(two['ackMismatches'], [dict(ps=14 * MS, seq=5, ack=2, expected=3,
                                                    peerPs=11 * MS)])

    def test_bad_header_sender_terminator_stop_bit_and_resync(self):
        signals = baseline()
        raw = packet(1, 9)
        signals['TX1'] = serial((1, b'\x00' + raw[1:]), (6, packet(2, 8)), (11, raw[:-1] + b'\r'),
                                (16, raw), (21, raw + packet(1, 10)))
        # 第四帧的帧尾停止位强制拉低，在下一帧前恢复空闲。
        for row in signals['TX1']:
            if row[0] == 16 * MS + 199 * BIT:
                row[1] = '0'
        signals['TX1'].append([19 * MS, '1'])
        signals['TX1'].sort()
        one = decode(signals)[1]
        self.assertEqual([e['reason'] for e in one['errors']], ['header', 'node', 'terminator', 'uart'])
        self.assertEqual([f['seq'] for f in one['frames']], [9, 10])

    def test_final_stop_center_and_partial_byte(self):
        signals = baseline()
        signals['TX1'] = serial((1, packet(1, 0)))
        stop = MS + 190 * BIT + 19 * 10**12 // 230400
        self.assertEqual(decode(signals, end_ps=stop - 1)[1]['truncated'], 1)
        self.assertEqual(len(decode(signals, end_ps=stop)[1]['frames']), 1)
        signals['TX1'].pop()
        one = decode(signals)[1]
        self.assertEqual((one['frames'], one['invalid'], one['truncated']), ([], 0, 1))

    def test_adjacent_bad_frame_payload_header_and_dropped_byte(self):
        signals = baseline()
        bad = bytearray(packet(1, 1))
        bad[18] ^= 1
        for prefix in (bad, bad[:-1], bad[:5]):
            with self.subTest(length=len(prefix)):
                signals['TX1'] = serial((1, prefix + packet(1, 2)))
                one = decode(signals)[1]
                self.assertEqual((one['invalid'], one['truncated']), (1, 0))
                self.assertEqual([f['seq'] for f in one['frames']], [2])

    def test_link_minimal_frames_and_silent_peer(self):
        decoded = {1: dict(frames=[dict(ps=0, seq=10, ack=0)], invalid=0),
                   2: dict(frames=[dict(ps=MS, seq=9, ack=0), dict(ps=30 * MS, seq=10, ack=10)],
                           invalid=0)}
        report = check_link(decoded)
        self.assertEqual(report[1]['ackChecked'], 0)
        self.assertEqual(report[2]['ackMatched'], 1)
        self.assertGreater(report[2]['peerMaxAgePs'], 28 * MS)
        self.assertEqual(report[2]['periodMaxDeviationPs'], 24 * MS)

    def test_ab_floating_prefix_reversal_and_idle_peer(self):
        signals = baseline()
        signals['A1'] = [[0, 'x'], [10, '0'], [20, '1'], [40, '0']]
        signals['B1'] = [[0, 'z'], [15, '0'], [30, '1'], [35, '0'], [50, '1']]
        signals['HOME1'] = [[0, '0'], [25, '1']]
        decoded = decode(signals)
        self.assertEqual(decoded[1]['edges'], [[15, 0], [20, 1], [30, 2], [35, 1], [40, 0], [50, -1]])
        self.assertEqual(decoded[1]['pins']['HOME'], signals['HOME1'])
        self.assertEqual(decoded[2]['edges'], [[0, 0]])
        self.assertEqual(decoded[2]['drive'], [[0, 0]])
        self.assertIsNone(check_link(decoded)[2]['periodMinPs'])
        signals['B1'] = signals['A1']
        with self.assertRaisesRegex(ValueError, '非法转换'):
            decode(signals)

    def test_signed_pwm_exact_stops_full_and_zero_duty(self):
        signals = baseline()
        us = MS // 1000
        signals['PWM1'] = [[t * us, level] for t, level in
                           [(0, 'z'), (20, '0'), (100, '1'), (352, '0'), (1108, '1'),
                            (1858, '0'), (2108, '1'), (5108, '0')]]
        signals['FWD1'] = [[0, '0'], [50 * us, '1'], [3800 * us, '0']]
        signals['REV1'] = [[0, '0'], [3900 * us, '1']]
        signals['PWM2'] = [[0, '1']]
        signals['REV2'] = [[0, '1'], [550 * us, '0']]
        signals['FWD2'] = [[0, '0'], [550 * us, '1'], [700 * us, '0']]
        decoded = decode(signals, end_ps=8 * MS)
        drive = dict(decoded[1]['drive'])
        self.assertEqual([drive[t * us] for t in (0, 100, 1108, 2108, 3800, 3900, 5108)],
                         [0, 250, 750, 1000, 0, -1000, 0])
        self.assertNotIn(352 * us, drive)
        self.assertEqual(decoded[2]['drive'], [[0, -1000], [550 * us, 1000], [700 * us, 0]])

    def test_terminal_pwm_fall_and_near_full_measured_period(self):
        signals = baseline()
        signals['FWD1'] = [[0, '1']]
        signals['PWM1'] = [[0, '1'], [MS, '0']]
        self.assertEqual(decode(signals)[1]['drive'], [[0, 1000], [MS, 0]])
        signals['PWM1'] = [[0, '1'], [1004_000_000, '0'], [1008_000_000, '1']]
        self.assertEqual(decode(signals)[1]['drive'], [[0, 996], [1008_000_000, 1000]])
