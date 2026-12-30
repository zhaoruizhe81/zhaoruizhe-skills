"""七份 J3 实采交叉复判，反例只变更内存中的采样副本。"""

import json
from pathlib import Path
import unittest

from proteus_compose.digital_wave import read_vcd
from proteus_compose.joint_memory import review_cases
from proteus_compose.motion import uart


ROOT = Path(__file__).resolve().parents[1] / 'build/joint'
MS = 10**9


def _replace_tx(signals, old, new):
    frames = uart(signals['TX'])
    original = bytes(b for _, b in frames)
    assert original.count(old) == 1 and len(old) == len(new)
    rows = [[0, '1']]
    for (t, _), byte in zip(frames, original.replace(old, new)):
        for level in '0' + f'{byte:08b}'[::-1] + '1':
            if level != rows[-1][1]:
                rows.append([t, level])
            t += 104_187_500
    return rows


class JointMemoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {}
        for name in ('save', 'wp', 'bad', 'stop', 'cycle', 'restart', 'reopen'):
            folder = ROOT / 'cycle1' / name if name in ('cycle', 'restart', 'reopen') else ROOT / (name + '1') / 'capture'
            cls.cases[name] = read_vcd((folder / 'wave.vcd').read_text(encoding='ascii'))[0]
        cls.report = review_cases(cls.cases)

    def reject(self, name, reason, **changes):
        with self.assertRaisesRegex(ValueError, reason):
            review_cases({**self.cases, name: {**self.cases[name], **changes}})

    def test_seven_real_captures(self):
        report = self.report
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)), report)
        self.assertEqual(report['function'], 'pass')
        self.assertEqual(report['physicalPowerLoss'], 'untested')
        self.assertEqual(report['startupStop'], dict(originalPs=0, separatedPs=6_562_500, minimumPs=4_000_000))
        self.assertEqual(report['session'], dict(savedPosition=-83, restoredPosition=-83, afterMotion=80,
                                                 reopenHasRecord=False, reopenState='emptySeekHome'))
        cases = report['cases']
        self.assertEqual(cases['stop']['tx'][2]['query']['state'], 'HOME')
        self.assertEqual(cases['reopen']['tx'][3]['text'], 'INTERLOCK')
        self.assertEqual(cases['restart']['motion']['displacement'], 163)
        self.assertEqual(cases['restart']['motion']['settled'], 'untested')
        self.assertEqual(cases['cycle']['emergency']['lastAbPosition'], -79)
        self.assertEqual(cases['cycle']['emergency']['finalQueryPosition'], -80)

    def test_scheduled_and_emergency_writes(self):
        save = self.report['cases']['save']
        self.assertEqual([w['slot'] for w in save['writes']], [0, 1, 0, 1, 0, 1])
        self.assertEqual([w['position'] for w in save['writes']], [0, -39, -388, -357, -366, -364])
        self.assertEqual([c['written'] for c in save['periodic']], [True] * 4 + [False])
        self.assertTrue(all(w['verified'] and w['polls'] == [False] * 38 + [True] for w in save['writes']))
        emergency = save['emergency']
        self.assertEqual([emergency[k] for k in ('adcBefore', 'adcLow', 'adcRecovered')], [3276, 2, 3276])
        self.assertTrue(emergency['locked'] and emergency['blockedCommand'])

    def test_protection_and_bad_slot_observations(self):
        wp = self.report['cases']['wp']
        self.assertEqual(wp['errorPage']['text'], 'EE FAIL REC 0')
        self.assertEqual([w['raw'] for w in wp['writes']], ['a501000000005a6d', 'c101000000005afc'])
        self.assertTrue(all(w['unchanged'] and not w['verified'] for w in wp['writes']))
        bad = self.report['cases']['bad']
        self.assertEqual([s['seq'] for s in bad['seeds']], [7, 8])
        self.assertEqual(bad['seeds'][1]['crc'], 0x33)
        self.assertEqual(bad['boot']['slots'][1]['raw'], 'a508015900005a32')
        self.assertTrue(bad['boot']['fallback'])
        self.assertEqual(bad['tx'][-1]['query']['pos'], -364)

    def test_missing_case_or_channel(self):
        with self.assertRaisesRegex(ValueError, '缺少 cycle'):
            review_cases({k: v for k, v in self.cases.items() if k != 'cycle'})
        self.reject('save', '缺少 A', A=[])
        self.reject('wp', '缺少 OSDA', OSDA=[])

    def test_swapped_bus_or_missing_injection(self):
        for target, source, reason in [('stop', 'save', 'STOP'), ('bad', 'stop', '页写'),
                                       ('wp', 'save', 'WP'), ('restart', 'reopen', '启动状态')]:
            with self.subTest(target=target):
                rows = self.cases[source]
                if target == 'stop':
                    # 只替换首个 GPIO 释放时刻，其余仍为分步释放工程的实采。
                    sda = self.cases[target]['SDA'].copy()
                    sda[2] = rows['SDA'][2]
                    self.reject(target, reason, SDA=sda)
                else:
                    self.reject(target, reason, SCL=rows['SCL'], SDA=rows['SDA'])

    def test_late_periodic_write_and_lost_alarm(self):
        delay = {k: [[t + 20 * MS if 490 * MS < t < 530 * MS else t, v] for t, v in self.cases['save'][k]]
                 for k in ('SCL', 'SDA')}
        self.reject('save', '定时保存', **delay)
        self.reject('save', 'ALARM', ALARM=self.cases['save']['ALARM'] + [[3000 * MS, '0']])
        self.reject('cycle', '制动', REV=self.cases['cycle']['REV'][:-1])
        self.reject('save', 'HOME', HOME=[[0, '1']])

    def test_uart_cannot_replace_feedback(self):
        self.reject('restart', 'AB', A=[[0, '0']], B=[[0, '1']])
        self.reject('restart', 'PWM', PWM=[[0, '1']])
        self.reject('stop', 'PWM', PWM=[[0, '1']])
        self.reject('reopen', 'RX', RX=self.cases['stop']['RX'])
        self.reject('wp', 'OLED', OSCL=[[0, '1']], OSDA=[[0, '1']])

    def test_false_low_voltage_recovery_and_wrong_target(self):
        for key, old, new, error in [('save', b'ADC 2\r', b'ADC 9\r', None),
                                     ('cycle', b'PWM 0 ADC 3276', b'PWM 0 ADC 2276', 'ADC'),
                                     ('bad', b'SET -364', b'SET -363', 'SET'),
                                     ('save', b'INTERLOCK', b'INTERLOXX', 'INTERLOCK'),
                                     ('wp', b'HOME WRITE FAIL', b'HOME ZERO SAVED', 'HOME WRITE FAIL')]:
            with self.subTest(key=key, old=old):
                tx = _replace_tx(self.cases[key], old, new)
                if error:
                    self.reject(key, error, TX=tx)
                else:
                    # 仍在低压区间时使用实测值，避免将交接数字当作判据。
                    cases = {**self.cases, key: {**self.cases[key], 'TX': tx}}
                    self.assertEqual(review_cases(cases)['cases'][key]['emergency']['adcLow'], 9)
