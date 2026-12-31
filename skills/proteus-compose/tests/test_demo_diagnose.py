import json
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from proteus_compose.digital_wave import to_vcd
from proteus_compose.run_io import serial
from scripts.demo_diagnose import _flash_bytes, _raw_clock, compare, match_pc, review

if __package__:
    from .test_demo_oled import Trace
else:
    from test_demo_oled import Trace


MS = 10**9
SCREEN = ['M+00000 S+00000', 'E+00000', 'GRIP OO F00', 'PRESS K1 MASTER']
DIS = '''
    Reset_Handler
        0x080000e0:    f000b812    ....    B.W      __main ; 0x8000108
    i.tick
    tick
        0x08000100:    b510        ..      PUSH     {r4,lr}
        0x08000102:    f000f8f5    ....    BL       snapshot ; 0x80002f0
        0x08000106:    20000120    ...     DCD      536871200
    main
        0x08000120:    f000f81a    ....    BL       __aeabi_uldivmod
    snapshot
        0x080002f0:    f000f81a    ....    BL       __aeabi_memcpy4
'''


def frame(node, seq, pos=0, ack=None, corrupt=False):
    data = b'\xa5\x5a' + struct.pack('<BBhhhh6B', node, seq, pos, 0, 0, 0, 0, 0, 0, 0, 12,
                                    (seq - 1) % 256 if ack is None else ack)
    return data + bytes([(sum(data) + corrupt) % 256, 10])


def uart(signals, pin, ms, payload, baud=115200):
    rows = signals[pin]
    for dt, bit in serial(payload.decode('latin1'), {'baud': baud})[0]:
        if str(bit) != rows[-1][1]:
            rows.append([ms * MS + dt, str(bit)])


def idle():
    pins = 'CTRL1 CTRL2 A1 B1 A2 B2 TX1 TX2 CONSOLE1 CONSOLE2 SCL SDA'.split()
    return {pin: [[0, '1' if pin.startswith(('TX', 'CONSOLE', 'S')) else '0']] for pin in pins}


def active(screen=SCREEN):
    t = Trace()
    signals = idle()
    signals.update(t.signals)
    for i, role in enumerate(('MASTER', 'SLAVE'), 1):
        signals[f'CTRL{i}'] = [[0, 'z'], [300, '0']] + [[j * MS + i, str(j % 2)] for j in range(1, 120)]
        uart(signals, f'CONSOLE{i}', 1, f'{role} READY UART\r\n@PC 0800010{i}\r\n'.encode(), 9600)
        for j in range(24):
            uart(signals, f'TX{i}', 2 + 5*j, frame(i, j))
    t.uart(40, '|'.join(screen) + '\r\n')
    t.partial(screen)
    signals['A1'].append([75 * MS, '1'])
    signals['B2'].append([80 * MS, '1'])
    return signals, t.t


def clock(folder, end, step_ns=10**7):
    ticks = [[ms * MS, 3_000_000_000 + ms // 5 * step_ns] for ms in range(0, end + 1, 5)]
    (folder / 'clock.json').write_text(json.dumps(dict(ticksPsNs=ticks, totalNs=ticks[-1][1]+10**9)))


def capture(folder, signals, end=120, step_ns=10**7):
    clock(folder, end, step_ns)
    (folder / 'wave.vcd').write_text(to_vcd(signals, 0, end * MS))
    return folder


def raw_capture(folder):
    # 原生每组四路，通道顺序与演示场景一致。
    signals = idle()
    for i in (1, 2):
        uart(signals, f'TX{i}', 1, frame(i, 0))
        uart(signals, f'TX{i}', 6, frame(i, 1, corrupt=True))
        uart(signals, f'TX{i}', 9, frame(i, 2)[:3])
    plan = Path(__file__).resolve().parents[1] / 'examples/demo/cases/boot.json'
    names = list(json.loads(plan.read_text())['channels'])
    levels = [7] * 44
    records = [f'D 0 {g} 1 7 7 7 7' for g in range(11)] + ['T 0', 'I 2 0 1']
    events = sorted((t, names.index(pin), val) for pin, rows in signals.items() for t, val in rows[1:])
    for end in (5, 10):
        for t, index, level in events:
            if (end - 5) * MS < t <= end * MS:
                levels[index] = 7 if level == '1' else 5
                g = index // 4
                records.append(f'D {t} {g} 4 ' + ' '.join(map(str, levels[g*4:g*4+4])))
        records.append(f'T {end * MS}')
    records += ['D 10000000123 0 4 5 7 7 7', 'D 10000000']
    (folder / 'raw').mkdir()
    (folder / 'raw/stream.raw').write_bytes('\r\n'.join(records).encode())
    clock(folder, 10)


class DiagnoseTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_phase_accounting_and_startup(self):
        signals, completed = active()
        r = review(capture(self.folder, signals))
        self.assertEqual(json.loads(json.dumps(r)), r)
        self.assertEqual(r['status'], 'advancing')
        self.assertEqual(r['clock']['speed'], 0.5)
        self.assertEqual(r['clock']['beforeFirstNs'], 3_000_000_000)
        self.assertEqual(r['clock']['afterLastNs'], 10**9)
        self.assertTrue(r['firstFrameConsistent'])
        self.assertTrue(r['linkConsistent'])
        for i, role in enumerate(('Master', 'Slave'), 1):
            node = r['nodes'][role]
            self.assertTrue(node['bannerMatches'])
            self.assertEqual(node['pc'], f'0800010{i}')
            self.assertEqual(node['firstControlPs'], MS+i)
            self.assertEqual(node['controls'], 119)
            self.assertEqual(node['firstFrame']['ps'], 2 * MS)
            self.assertEqual(node['lastFrame']['seq'], 23)
            self.assertEqual(node['link']['ackMatched'], 23)
        self.assertEqual(r['oled']['firstCompletePs'], completed)
        self.assertEqual(r['oled']['matched'], 1)
        self.assertTrue(r['snapshotCheck']['consistent'])
        phases = r['phases']
        self.assertEqual(phases['startup']['simPs'], 5 * MS)
        self.assertEqual(phases['firstScreen']['i2cBytes'], r['oled']['bytes'])
        self.assertGreater(phases['idle']['simPs'], 0)
        self.assertEqual(phases['motion']['encoderEdges'], 2)
        self.assertEqual(phases['motion']['simPs'], 40 * MS)
        for key, total in dict(simPs=120 * MS, wallNs=240_000_000, uartFrames=48,
                               consoleLines=5, snapshots=1, i2cBytes=r['oled']['bytes']).items():
            self.assertEqual(sum(p[key] for p in phases.values()), total, key)

    def test_shared_snapshot_error_is_not_cleared_by_oled_match(self):
        wrong = ['M+00000 S+00002', 'E+00002', *SCREEN[2:]]
        r = review(capture(self.folder, active(wrong)[0]))
        self.assertEqual(r['oled']['matched'], 1)
        self.assertTrue(r['linkConsistent'])
        self.assertFalse(r['snapshotCheck']['consistent'])
        row, = r['snapshotCheck']['comparisons']
        self.assertEqual(row['expected']['slave'], 0)
        self.assertEqual(row['actual']['slave'], 2)

    def test_slow_no_output_stalled_and_missing_evidence(self):
        folder = capture(self.folder, idle(), 50)
        quiet = review(folder)
        self.assertEqual(quiet['status'], 'no-output')
        self.assertIsNone(quiet['firstFrameConsistent'])
        self.assertIsNone(quiet['linkConsistent'])
        self.assertIsNone(quiet['nodes']['Master']['firstControlPs'])
        clock(folder, 50, 10**9)
        slow = review(folder)
        self.assertEqual(slow['status'], 'slow')
        self.assertFalse(slow['hasOutput'])
        self.assertEqual(review(folder, slow_below=0.001)['status'], 'no-output')
        (folder / 'wave.vcd').unlink()
        clock(folder, 50)
        self.assertEqual(review(folder)['status'], 'inconclusive')
        clock(folder, 0)
        self.assertEqual(review(folder)['status'], 'stalled')
        (folder / 'clock.json').write_text('{"ticksPsNs":[], "totalNs":123}')
        self.assertEqual(review(folder)['status'], 'unobserved')

    def test_timeout_preserves_last_valid_raw_packet(self):
        raw_capture(self.folder)
        (self.folder / 'timeout.png').touch()
        r = review(self.folder)
        self.assertEqual(r['status'], 'interrupted')
        self.assertTrue(r['timedOut'])
        self.assertEqual(r['screenshot'], 'timeout.png')
        self.assertEqual(r['signalEndPs'], 10 * MS)
        self.assertFalse(r['linkConsistent'])
        for node in r['nodes'].values():
            self.assertEqual(node['link']['frames'], 1)
            self.assertEqual(node['link']['invalid'], 1)
            self.assertEqual(node['link']['truncated'], 1)
            self.assertEqual(node['lastFrame']['seq'], 0)
        self.assertFalse((self.folder / 'wave.vcd').exists())

    def test_wrong_node_data_bad_ack_and_incomplete_pc(self):
        signals = idle()
        uart(signals, 'CONSOLE1', 1, b'SLAVE READY UART\r\n@PC 08001234', 9600)
        for i in (1, 2):
            uart(signals, f'TX{i}', 2, frame(i, 0, pos=i))
            uart(signals, f'TX{i}', 7, frame(i, 1, ack=1))
        r = review(capture(self.folder, signals))
        self.assertFalse(r['firstFrameConsistent'])
        self.assertEqual(r['firstFrameDifferences'], ['pos'])
        self.assertFalse(r['linkConsistent'])
        self.assertFalse(r['nodes']['Master']['bannerMatches'])
        self.assertIsNone(r['nodes']['Master']['pc'])

    def test_clock_mismatch_and_backwards(self):
        capture(self.folder, idle(), 10)
        clock(self.folder, 15)
        with self.assertRaisesRegex(ValueError, '时间窗'):
            review(self.folder)
        (self.folder / 'clock.json').write_text('{"ticksPsNs":[[0,2],[10000000000,1]],"totalNs":3}')
        with self.assertRaisesRegex(ValueError, '时标'):
            review(self.folder)

    def test_repeated_clock_after_start_and_ambiguous_stop(self):
        capture(self.folder, idle(), 10)
        ticks = [[0, 0], [5 * MS, 10**7], [10 * MS, 2 * 10**7], [10 * MS, 10**9]]
        (self.folder / 'clock.json').write_text(json.dumps(dict(ticksPsNs=ticks, totalNs=10**9)))
        (self.folder / 'report.json').write_text(json.dumps(dict(error='仿真窗口退出或墙钟超时')))
        result = review(self.folder)
        self.assertEqual(result['status'], 'stalled')
        self.assertIsNone(result['timedOut'])
        self.assertIsNone(result['screenshot'])

    def test_bad_encoder_does_not_prove_idle(self):
        signals, _ = active()
        signals['B1'].append([75 * MS, '1'])
        r = review(capture(self.folder, signals))
        self.assertIn('encoderError', r['nodes']['Master'])
        self.assertEqual(r['phases']['idle']['simPs'], 0)
        self.assertGreater(r['phases']['unknown']['simPs'], 0)
        self.assertIsNone(r['snapshotCheck']['consistent'])

    def test_pc_uses_only_instruction_boundaries_and_distinct_builds(self):
        self.assertEqual(match_pc('08000101', DIS)['location']['symbol'], 'tick')
        for pc in (None, 0x08000104, 0x08000106, 0x08000900):
            self.assertFalse(match_pc(pc, DIS)['matched'])
        self.assertEqual([c['callee'] for c in match_pc(None, DIS)['calls']],
                         ['__main', 'snapshot', '__aeabi_uldivmod', '__aeabi_memcpy4'])
        other = self.folder / 'other'
        other.mkdir()
        result = compare({'quiet': dict(folder=capture(other, idle()), options=['-DQUIET_START']),
                          'base': dict(folder=capture(self.folder, active()[0]), options=['-O2'],
                                       disassembly={'Master': DIS, 'Slave': DIS.replace('i.tick\n    tick', 'task')})},
                         baseline='base')['builds']
        self.assertEqual(result['base']['pc']['Slave']['location']['symbol'], 'task')
        self.assertEqual(result['base']['deltaPs']['MasterControl'], 0)
        self.assertIsNone(result['quiet']['deltaPs']['SlaveFrame'])
        self.assertEqual(result['quiet']['options'], ['-DQUIET_START'])


class AuditTest(unittest.TestCase):
    root = Path(__file__).resolve().parents[1]

    def cli(self, cwd, *args):
        return subprocess.run([sys.executable, '-BS', self.root / 'scripts/demo_diagnose.py', *args],
                              cwd=cwd, capture_output=True, text=True, check=False)

    def test_archived_batch_once(self):
        # 整个批次只解码一次，入口、各对照和 JSON 都检查同一份结果。
        proc = self.cli(self.root, 'build/demo', '--json')
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result['status'], 'pass')
        builds = result['builds']
        self.assertEqual(set(builds), {'base', 'full', 'copy', 'startup', 'div', 'quiet'})
        self.assertEqual(builds['base']['capture'], 'display')
        for name, case in builds.items():
            with self.subTest(name=name):
                run = case['review']
                self.assertEqual(case['evidence']['ticks'], 453 if name in ('base', 'full', 'copy') else 57)
                self.assertEqual(run['clock']['simPs'], case['evidence']['endPs'])
                self.assertIn('逐点时钟及回调计数', case['checks'])
                self.assertEqual(len(run['channels']), 41)
                for role, target in case['targets'].items():
                    self.assertTrue(target['compiler'].startswith('V5.05'))
                    self.assertEqual(case['files'][role + '.hex'], case['evidence']['binding']['firmware'][role + '.hex'])
                    if name in ('div', 'quiet'):
                        self.assertIsNone(target['pc']['location'])
                    else:
                        self.assertEqual(target['pc']['location']['symbol'], 'tick')
                        self.assertTrue(run['firstFrameConsistent'] and run['linkConsistent'])
        self.assertEqual(builds['base']['targets']['Master']['pc']['pc'], '0800186C')
        self.assertEqual(builds['base']['targets']['Slave']['pc']['pc'], '08001288')
        self.assertEqual(builds['startup']['targets']['Master']['resetOps'], ['B.W'])
        self.assertEqual(builds['div']['targets']['Slave']['mainCalls'][0], '__aeabi_uldivmod')
        self.assertEqual(builds['div']['review']['status'], 'no-output')
        self.assertEqual(builds['quiet']['review']['status'], 'partial-output')
        self.assertEqual(builds['copy']['targets']['Master']['snapshotCopies'], 2)
        copy = builds['copy']['review']
        self.assertEqual((copy['oled']['matched'], copy['snapshotCheck']['matched']), (11, 0))
        self.assertEqual(copy['snapshotCheck']['mismatches'], dict(master=0, slave=0, error=0, grip=11, fault=9, alarm=8))
        row = copy['snapshotCheck']['comparisons'][2]
        self.assertEqual((row['expected']['grip'], row['actual']['grip']), ('CC', '--'))
        self.assertEqual((row['expected']['fault'], row['actual']['fault']), ('00', '11'))
        self.assertEqual(builds['full']['review']['oled']['tail']['bytes'], 110)
        self.assertEqual(result['comparison']['fullMinusBasePs'], 41_734_375_000)
        self.assertEqual(result['comparison']['fullMinusBaseBytes'], 10_998)

    def test_invalid_root_and_arguments(self):
        with TemporaryDirectory() as temp:
            proc = self.cli(temp, 'missing evidence', '--json')
            self.assertEqual(proc.returncode, 1)
            self.assertFalse(proc.stdout)
            # FileNotFoundError 在消息中使用文件名的 repr，Windows 分隔符会被转义。
            missing = Path('missing evidence') / 'builds' / 'base' / 'build.json'
            self.assertIn(repr(str(missing)), proc.stderr)
            self.assertEqual(self.cli(temp, '--invalid').returncode, 2)
            self.assertEqual(list(Path(temp).iterdir()), [])

    def test_raw_tick_drift_and_truncation(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / '0.raw'
            ticks = [[0, 1], [5 * MS, 2], [10 * MS, 3]]
            path.write_bytes(b'T 0\nT 5000000001\nT 10000000000\nEND 10000000000\n')
            with self.assertRaisesRegex(ValueError, '原始 T'):
                _raw_clock(path, ticks, 10 * MS)
            path.write_bytes(b'T 0\nT 5000000000\nT 10000000000\n')
            with self.assertRaisesRegex(ValueError, 'END'):
                _raw_clock(path, ticks, 10 * MS)

    def test_thumb_halfwords_and_missing_address(self):
        text = ('0x08000000:    08000183    ....    DCD    134218115\n'
                '0x08000004:    f000f802    ....    BL     __scatterload\n'
                '0x08000008:    4678        xF      MOV    r0,pc\n')
        self.assertEqual(_flash_bytes(text), bytes.fromhex('83 01 00 08 00 f0 02 f8 78 46'))
        with self.assertRaisesRegex(ValueError, '不连续'):
            _flash_bytes(text.replace('08000004:', '08000006:'))
