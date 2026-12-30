"""J2：原生启动记录与独立构造的完整关节运动、串口和联锁波形。"""

import json
from pathlib import Path
import unittest

from proteus_compose.digital_wave import read_vcd
from proteus_compose.motion import quadrature, review_motion, review_steps, uart


MS = 1_000_000_000
BASE = Path(__file__).resolve().parents[1] / 'build/stm32f401/joint-servo'


def serial(messages, bit=104_187_500):
    rows = [[0, 'z'], [1, '1']]
    for ms, data in messages:
        t = ms * MS
        for byte in data:
            for level in '0' + f'{byte:08b}'[::-1] + '1':
                if level != rows[-1][1]:
                    rows.append([t, level])
                t += bit
    return rows


class DecoderTests(unittest.TestCase):
    def test_native_startup(self):
        channels, _, _ = read_vcd((BASE / 'capture/wave.vcd').read_text(encoding='ascii'))
        frames = uart(channels['TX'])
        self.assertEqual(frames[0], (5_189_700_000, ord('J')))
        self.assertEqual(bytes(b for _, b in frames),
                         b'JOINT 9600  Q C R / ANGLE\r\nNO VALID FRAME  SEEK HOME K1\r\n')
        steps = quadrature(channels['A'], channels['B'])
        self.assertEqual((len(steps), steps[-1]), (29, (259_757_967_985, -26)))
        with self.assertRaisesRegex(ValueError, '缺少'):
            review_motion(channels)

    def test_uart_adjacent_frames_noise_and_bad_stop(self):
        rows = serial([(1, bytes(range(256)))], bit=10_000_000)
        rows[2:2] = [[30, '0'], [35, '1']]
        self.assertEqual(uart(rows, 100_000), [(MS + i*100_000_000, i) for i in range(256)])
        with self.assertRaisesRegex(ValueError, '停止位'):
            uart(serial([(1, b'\x00')])[:-1])
        with self.assertRaisesRegex(ValueError, '未知'):
            uart([[0, '1'], [10, 'z']])
        with self.assertRaisesRegex(ValueError, '波特率'):
            uart(rows, 0)

    def test_gray_cycle_with_unknown_prefix_and_reversal(self):
        a = [[0, 'x'], [3, '0'], [4, '1'], [6, '0'], [9, '1'], [11, '0']]
        b = [[0, 'z'], [2, '0'], [5, '1'], [7, '0'], [8, '1'], [10, '0']]
        self.assertEqual(quadrature(a, b), list(zip(range(3, 12), [0, 1, 2, 3, 4, 3, 2, 1, 0])))
        self.assertEqual(quadrature(b, a)[4], (7, -4))
        with self.assertRaisesRegex(ValueError, '非法转换'):
            quadrature(a, a)
        with self.assertRaisesRegex(ValueError, '时间戳'):
            quadrature(a, b + [[9, '0']])
        with self.assertRaisesRegex(ValueError, '未知'):
            quadrature(a, b + [[15, 'x']])


RX = [(350, '450\r'), (2400, 'Q'), (2600, '-365\r'), (5300, 'q\r\n'), (5500, '900\r'),
      (6100, '1000\r'), (6250, 'Q'), (6500, '-900\r'), (7100, '-1000\r'), (7250, 'Q')]
TX = [(130, 'HOME ZERO SAVED'),
      (356, 'RUN POS -10 TURN -1 DEG 350 SET 450 PWM 213 ADC 3276'),
      (2402, 'RUN POS 449 TURN 1 DEG 89 SET 450 PWM 0 ADC 3276'),
      (2607, 'RUN POS 449 TURN 1 DEG 89 SET -365 PWM 0 ADC 3276'),
      (5302, 'RUN POS -364 TURN -2 DEG 356 SET -365 PWM 0 ADC 3276'),
      (5506, 'RUN POS -364 TURN -2 DEG 356 SET 900 PWM 0 ADC 3276'),
      (5902, 'MAX STOP'), (6107, 'LIMIT BLOCK'),
      (6252, 'MAX POS -119 TURN -1 DEG 241 SET -120 PWM 0 ADC 3276'),
      (6507, 'RUN POS -119 TURN -1 DEG 241 SET -900 PWM 0 ADC 3276'),
      (6902, 'MIN STOP'), (7108, 'LIMIT BLOCK'),
      (7252, 'MIN POS -320 TURN -1 DEG 40 SET -320 PWM 0 ADC 3276')]


def experiment(rx=RX, tx=TX):
    s = {'TX': serial([(t, (msg + '\r\n').encode()) for t, msg in tx]),
         'RX': serial([(t, msg.encode()) for t, msg in rx])}
    for name, start, end in [('HOME', 120, 160), ('MAX', 5900, 5950), ('MIN', 6900, 6950)]:
        s[name] = [[0, '1'], [start*MS, '0'], [end*MS, '1']]
    s.update(FWD=[[0, '0']], REV=[[0, '0']], PWM=[[0, '1']])
    for name, start, end in [('REV', 50, 121), ('FWD', 300, 1850), ('REV', 2610, 4750),
                             ('FWD', 5510, 5901), ('REV', 6510, 6901)]:
        s[name].extend([[start*MS, '1'], [end*MS, '0']])
        for t in range(start, end):
            s['PWM'].extend([[t*MS, '0'], [t*MS+MS//2, '1']])

    # 两个寻零沿，第二个在 HOME 按下与制动之间。第一次回显前又走了一步。
    s.update(A=[[0, '0']], B=[[0, '0']])
    raw = 0
    for start, end, displacement in [(100, 100, -1), (120.5, 120.5, -1), (125, 200, -10),
                                     (355, 355, 1), (370, 1840, 458), (2620, 4700, -813),
                                     (5520, 5899, 244), (5904, 5904, 1), (6520, 6899, -201)]:
        for i in range(abs(displacement)):
            t = int(start*MS) + i*int((end-start)*MS) // max(1, abs(displacement)-1)
            raw += 1 if displacement > 0 else -1
            for name, level in zip(('A', 'B'), ('00', '10', '11', '01')[raw % 4]):
                if s[name][-1][1] != level:
                    s[name].append([t, level])
    return s


class MotionTests(unittest.TestCase):
    def test_home_tracking_cross_zero_and_limits(self):
        s = experiment()
        before = json.dumps(s)
        r = review_motion(s)
        self.assertEqual(json.dumps(s), before)
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        self.assertEqual((r['function'], r['zeroPs'], r['zeroRaw']), ('pass', 121*MS, -2))
        self.assertEqual([q['delta'] for q in r['queries']], [-1, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual([m['displacement'] for m in r['moves']], [459, -813, 244, -201])
        self.assertEqual([m['error'] for m in r['moves'][:2]], [-1, 1])
        self.assertEqual(r['span'], 813)
        self.assertEqual(r['moves'][0]['brakePs'], 1850*MS)
        self.assertEqual(r['moves'][0]['settledPs'], 1850*MS)
        self.assertEqual(r['moves'][0]['untilPs'], 2402*MS)
        self.assertEqual(r['limits']['MAX']['ab'], -120)
        self.assertEqual(r['limits']['MIN']['retries'][0]['target'], -1000)

    def test_missing_phase_or_reversed_wires(self):
        for phase in ('A', 'B', 'swap'):
            s = experiment()
            if phase == 'swap':
                s['A'], s['B'] = s['B'], s['A']
            else:
                s[phase] = [[0, '0']]
            with self.subTest(phase=phase), self.assertRaisesRegex(ValueError, 'AB'):
                review_motion(s)

    def test_query_mismatch_and_false_arrival(self):
        for t, old, new, error in [(356, '-10 TURN -1 DEG 350', '-11 TURN -1 DEG 349', 'AB'),
                                   (2402, '449 TURN 1 DEG 89', '450 TURN 1 DEG 90', 'AB'),
                                   (5302, 'TURN -2', 'TURN -1', '圈数'),
                                   (5302, 'PWM 0', 'PWM 1', '稳态'),
                                   (2607, 'SET -365', 'SET 365', 'SET'),
                                   (6252, 'SET -120', 'SET 1000', '制动位置'),
                                   (7108, 'LIMIT BLOCK', 'RUN POS -320 TURN -1 DEG 40 SET -1000 PWM 0 ADC 3276', '同向')]:
            tx = [(at, text.replace(old, new) if at == t else text) for at, text in TX]
            with self.subTest(t=t, old=old), self.assertRaisesRegex(ValueError, error):
                review_motion(experiment(tx=tx))

    def test_limit_must_be_pressed_while_driving_and_latched(self):
        s = experiment()
        s['MAX'] = [[0, '1']]
        with self.assertRaisesRegex(ValueError, 'MAX'):
            review_motion(s)
        s = experiment()
        s['REV'].extend([[7110*MS, '1'], [7111*MS, '0']])
        with self.assertRaisesRegex(ValueError, 'MIN 限位后'):
            review_motion(s)
        with self.assertRaisesRegex(ValueError, '受限方向'):
            review_motion(experiment(rx=[(t, '-800\r' if t == 6100 else x) for t, x in RX]))
        with self.assertRaisesRegex(ValueError, '缺少同向'):
            review_motion(experiment(rx=[row for row in RX if row[0] != 7100],
                                     tx=[row for row in TX if row[0] != 7108]))

    def test_no_pwm_or_brake_feedback(self):
        s = experiment()
        s['PWM'] = [[0, '1']]
        with self.assertRaisesRegex(ValueError, 'PWM'):
            review_motion(s)
        s = experiment()
        s['FWD'][2][0] = 2450 * MS
        with self.assertRaisesRegex(ValueError, '稳态'):
            review_motion(s)

    def test_no_stale_query_or_truncated_response(self):
        with self.assertRaisesRegex(ValueError, 'AB'):
            review_motion(experiment(tx=[(360 if t == 356 else t, msg) for t, msg in TX]))
        with self.assertRaisesRegex(ValueError, '缺少 TX'):
            review_motion(experiment(tx=TX[:-1]))

    def test_short_move_across_zero_is_not_two_revolutions(self):
        # 一段运动即使有两个合法方向，也不能用寻零或撞限位的行程补足两圈。
        s = experiment()
        for pin in ('A', 'B'):
            # 正向 449 出发，少 100 个反向沿，后续位置全部加 100。
            s[pin] = [row for row in s[pin] if row[0] < 2620*MS or row[0] > 2875*MS]
        tx = []
        for t, msg in TX:
            for old, new in [('-364 TURN -2 DEG 356', '-264 TURN -1 DEG 96'),
                             ('-365 PWM', '-265 PWM'), ('-119 TURN -1 DEG 241', '-19 TURN -1 DEG 341'),
                             ('SET -120', 'SET -20'), ('-320 TURN -1 DEG 40', '-220 TURN -1 DEG 140'),
                             ('SET -320', 'SET -220')]:
                msg = msg.replace(old, new)
            tx.append((t, msg))
        s['TX'] = serial([(t, (msg + '\r\n').encode()) for t, msg in tx])
        s['RX'] = serial([(t, msg.replace('-365', '-265').encode()) for t, msg in RX])
        with self.assertRaisesRegex(ValueError, '多圈'):
            review_motion(s)


class NativeMotionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = []
        for name in ('motion1', 'noi1', 'constant1'):
            vcd = BASE.parents[1] / 'joint' / name / 'capture/wave.vcd'
            cls.runs.append(read_vcd(vcd.read_text(encoding='ascii'))[0])

    def test_measured_motion_and_post_query_correction(self):
        result = review_motion(self.runs[0])
        self.assertEqual((result['edges'], result['span']), (2181, 813))
        self.assertEqual([q['delta'] for q in result['queries']], [0] * 8)
        fwd, rev = result['moves'][:2]
        self.assertEqual((fwd['pos'], rev['pos']), (449, -364))
        self.assertEqual((fwd['overshoot'], rev['overshoot']), (33, 33))
        self.assertLess(fwd['queryPs'], fwd['correction']['driftPs'])
        self.assertEqual(fwd['correction']['pos'], 448)
        self.assertEqual(fwd['correction']['drive'], 'FWD')
        self.assertEqual(fwd['settledPs'], 2_439_947_137_500)
        self.assertEqual([result['limits'][name]['ab'] for name in ('MAX', 'MIN')], [-154, -399])
        self.assertTrue(all(q['moving'] for q in result['queries'] if q['state'] != 'RUN'))

    def test_drift_requires_feedback_and_actual_correction(self):
        source = self.runs[0]
        for pin in ('FWD', 'PWM'):
            s = dict(source)
            s[pin] = [row for row in s[pin] if not 2405*MS <= row[0] <= 2440*MS]
            with self.subTest(pin=pin), self.assertRaisesRegex(ValueError, '稳态|PWM'):
                review_motion(s)

    def test_step_comparison_uses_same_window_without_requiring_settling(self):
        r = review_steps(*self.runs)
        self.assertEqual(json.loads(json.dumps(r, allow_nan=False)), r)
        self.assertEqual((r['startPs'], r['endPs']), (354_114_583_333, 2300*MS))
        groups = [r['groups'][n] for n in ('baseline', 'no_i', 'constant')]
        self.assertEqual([g['start'] for g in groups], [-7, -7, 1])
        self.assertEqual([g['pos'] for g in groups], [449, 450, 448])
        self.assertEqual([g['overshoot'] for g in groups], [33, 31, 27])
        self.assertEqual([g['reversals'] for g in groups], [3, 3, 8])
        self.assertEqual([g['driveReversals'] for g in groups], [7, 9, 16])
        self.assertEqual([g['settlingTimePs'] for g in groups], [None, 1_815_524_830_254, None])
        self.assertEqual([g['settled'] for g in groups], [False, True, False])
        self.assertTrue(all(d['visible'] for d in r['differences'].values()))
        self.assertEqual(r['differences']['constant']['initialDelta'], 8)
        self.assertEqual(r['differences']['no_i']['maxSampleDelta'], 3)

    def test_step_identity_missing_evidence_and_different_input(self):
        s = self.runs[1]
        r = review_steps(s, s, s)
        self.assertFalse(any(d['visible'] for d in r['differences'].values()))
        for bad in (dict(s, B=[[0, '1']]), dict(s, RX=s['RX'][:2]),
                    dict(s, HOME=[[0, '1'], [120*MS, '0'], [160*MS, '1']]),
                    dict(s, MAX=[[0, '1'], [1800*MS, '0']]), dict(s, TX=[])):
            with self.assertRaises(ValueError):
                review_steps(s, bad, s)
