"""D12. Replay the native trio and inject individual faults into synthetic 8N1/AB traces."""

from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from proteus_compose.digital_wave import to_vcd
from scripts import demo_rtos as d


MS = 10**9
END = 500 * MS


def serial(baud, bursts):
    rows = [[0, '1']]
    for at, data in bursts:
        t = at * MS
        for byte in data:
            for value in '0' + f'{byte:08b}'[::-1] + '1':
                if value != rows[-1][1]:
                    rows.append([t, value])
                t += round(10**12 / baud)
    return rows


def packet(i, n, at):
    moving = 86 <= at < 238
    pos = int(at >= 100) + (2 if i == 2 and at >= 104 else 0)
    data = struct.pack('<BBBBhhhh6B', 165, 90, i, n, pos, 0, 0, 0,
                       5 if moving else (4 if at < 86 else 6),
                       3 if at >= 238 else 0, 1, 0, 3, min(n - 1, 41) & 255)
    return data + bytes([sum(data) & 255, 10])


def trace(mode='normal'):
    signals = {'RX1': serial(9600, [(60, b'M90,240;-60,220\r'), (185, b'M4')]),
               'MUTE1': [[0, '0'], [210 * MS, '1']]}
    for i, label in enumerate(('MASTER', 'SLAVE'), 1):
        off = (240 - i) * MS
        bursts = [(2, f'{label} READY UART\r\n'.encode())]
        if mode != 'bare':
            for t in (125, 375):
                stress = mode == 'stress'
                values = f'L12T{t}Q4D{t // 2}J16M0W11' if stress else f'L0T{t}Q1D0J16M0W0'
                bursts.append((t, f'@R{i}P2/1{values}S409/387\r\n'.encode()))
        signals[f'CONSOLE{i}'] = serial(9600, bursts)
        signals[f'TX{i}'] = serial(115200, [(ms, packet(i, n, ms))
            for n, ms in enumerate(range(1, 210 if i == 1 else 500, 5))])
        signals[f'DRAG{i}'] = [[0, '0']]
        signals[f'STOP{i}'] = [[0, '0'], [off, '1']]
        signals[f'FWD{i}'] = [[0, '0'], [86 * MS, '1'], [off + 10**6, '0']]
        signals[f'REV{i}'] = [[0, '0']]
        signals[f'CTRL{i}'] = [[t * MS + (10**6 if t == 57 else 0), str(t % 2)] for t in range(501)]
        signals[f'A{i}'] = [[0, '0'], [100 * MS, '1']]
        signals[f'B{i}'] = [[0, '0']]
    signals['B2'].append([102 * MS, '1'])
    signals['A2'].append([104 * MS, '0'])
    return signals


class DemoRTOS(unittest.TestCase):
    def test_kernel_license_startup_copy_and_vectors(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = d.simulation_port(Path(folder)).read_bytes()
        stock = (d.PORT / 'port.c').read_bytes()
        self.assertEqual(copy.replace(b'    mov r0, #0\n    msr basepri, r0\n    svc 0',
                                      b'    svc 0'), stock)
        self.assertNotEqual(stock, copy)
        for path in d.KERNEL.rglob('*.[ch]'):
            self.assertIn(b'SPDX-License-Identifier: MIT', path.read_bytes())
        startup = (d.RTOS / 'start.s').read_text()
        vectors = [s.strip() for line in re.findall(r'\bDCD (.*)', startup) for s in line.split(',')]
        self.assertEqual([vectors[i] for i in (0, 11, 14, 15, 39, 53, 54)],
                         ['0x20010000', 'SVC_Handler', 'PendSV_Handler', 'SysTick_Handler',
                          'encoder', 'link_irq', 'host_irq'])
        self.assertIn('0xF000', (d.APP / 'link.sct').read_text())

    @unittest.skipUnless(shutil.which('clang'), '需要 clang 预处理器')
    def test_preprocess_both_arms_including_real_kernel_and_shared_app(self):
        for node, delay in [(1, 0), (2, 12)]:
            command = ['clang', '-E', '-P', '-DDEMO_RTOS=1', f'-DNODE={node}',
                       f'-DDEMO_IO_DELAY={delay}', f'-I{d.APP}', f'-I{d.RTOS}',
                       f'-I{d.KERNEL / "include"}', f'-I{d.PORT}', d.APP / 'node.c',
                       d.APP / 'oled.c', d.RTOS / 'scheduler.c', d.KERNEL / 'tasks.c',
                       d.KERNEL / 'queue.c', d.KERNEL / 'list.c', d.PORT / 'port.c']
            output = subprocess.check_output(command)
            self.assertEqual(output.count(b'int main(void) {'), 1)
            self.assertNotIn(b'0xe000e014)=15999', output)
            self.assertIn(b'vTaskStartScheduler();', output)
            self.assertEqual(b'vTaskDelay(12);' in output, bool(delay))

    def test_clean_build_argv(self):
        def compiler(argv, *, cwd, **kwargs):
            if argv[0].endswith('fromelf.exe'):
                (cwd / argv[2].split('=', 1)[1]).write_text(argv[3])

        with tempfile.TemporaryDirectory() as folder, patch.object(d.subprocess, 'run', compiler):
            out = Path(folder) / 'rtos pair'
            result = d.build(out, Path(folder), True)
            log = (out / 'compile.log').read_text()
            self.assertEqual(set(result['images']), {'Master.hex', 'Slave.hex'})
            self.assertIn('Amazon.com', (out / 'FreeRTOS-LICENSE.md').read_text())
            self.assertEqual(log.count('-O2'), 14)
            for node in (1, 2):
                self.assertEqual(log.count(f'-DNODE={node}'), 7)
            self.assertIn('-DDEMO_IO_DELAY=12', log)
            self.assertNotIn('host.c', log)
            with self.assertRaises(FileExistsError):
                d.build(out, Path(folder), False)

    def test_vcd_comparison(self):
        with tempfile.TemporaryDirectory() as folder:
            runs = []
            for mode in d.MODES:
                file = Path(folder) / f'{mode}.vcd'
                file.write_text(to_vcd(trace(mode), 0, END))
                runs.append(d.review(file, mode))
        result = d.compare(runs)
        self.assertEqual(result['deltaFromBare']['stress']['rmsDeg'], 0)
        row = runs[2]
        self.assertEqual(row['peakDeg'], 2)
        self.assertAlmostEqual(row['rmsDeg'], ((106 * 4 + 2) / row['samples']) ** 0.5)
        self.assertAlmostEqual(row['bothOffMs'], 29.001)
        self.assertEqual(row['axis'][0]['period']['maxJitterUs'], 1)
        self.assertEqual(row['axis'][1]['telemetry']['last']['drops'], 187)
        runs[1]['axis'][1]['load'] = [[0, 1]]
        with self.assertRaisesRegex(ValueError, '负载'):
            d.compare(runs)

    def test_native_startup_and_protection(self):
        root = d.ROOT / 'build/demo'
        runs = [d.review(root / case / 'wave.vcd', mode)
                for case, mode in zip(('load', 'normal', 'stress'), d.MODES)]
        d.compare(runs)
        for run in runs:
            with self.subTest(mode=run['mode']):
                self.assertEqual(run['peakDeg'], 13)
                self.assertGreater(run['rmsDeg'], 4)
                self.assertLess(run['rmsDeg'], 5)
                self.assertTrue(30 < run['bothOffMs'] < 31)
                self.assertTrue(31 < run['lastValidToOffMs'] < 32)
                for axis in run['axis']:
                    self.assertEqual(axis['stopStartup']['highZDurationPs'], 562500)
                    self.assertEqual(axis['period']['count'], 1919)
                    self.assertGreater(axis['period']['maxJitterUs'], 0)
        self.assertTrue(all(a['telemetry']['last']['drops'] > 1000 for a in runs[2]['axis']))

    def test_stop_exception_only_at_gpio_configuration(self):
        valid = trace()
        low = 52201000
        prefix = [[0, '1'], [51638500, 'z'], [low, '0']]
        trip = valid['STOP2'][-1]
        valid['STOP2'] = prefix + [trip]
        valid['CTRL2'] = [[0, 'z'], [low, '0']] + valid['CTRL2'][1:]
        self.assertEqual(d.analyze(valid, END, 'normal')['axis'][1]['stopStartup']['lowPs'], low)
        for key, replacement, message in [
                ('CTRL2', [[0, 'z'], [low + 1, '0']] + valid['CTRL2'][2:], '配置不符'),
                ('STOP2', [[0, '1'], [low - 2000000, 'z'], [low, '0'], trip], '配置不符'),
                ('STOP2', [[0, '1'], [51638500, 'x'], [low, '0'], trip], '电平未知'),
                ('STOP2', prefix + [[low + 1, '1'], [low + 2, '0'], trip], '提前触发'),
                ('STOP2', prefix + [[2 * MS, 'z'], [3 * MS, '0'], trip], '电平未知'),
                ('STOP2', prefix + [trip, [300 * MS, 'x']], '电平未知'),
                ('STOP2', prefix + [trip, [300 * MS, '0']], '持续联锁'),
                ('FWD2', [[0, '0'], [10000000, '1'], [20000000, '0']] + valid['FWD2'][1:], '首拍前'),
                ('REV2', [[0, '0'], [trip[0] + 10**7, '1'], [trip[0] + 2 * 10**7, '0']], '重启')]:
            with self.subTest(key=key, message=message), self.assertRaisesRegex(ValueError, message):
                d.analyze({**valid, key: replacement}, END, 'normal')

    def test_missing_wrong_or_stale_evidence(self):
        valid = trace()
        for name, replacement, message in [
                ('MUTE1', [[0, '0']], 'MUTE1'),
                ('CTRL1', valid['CTRL1'][:60] + valid['CTRL1'][61:], '控制周期'),
                ('TX1', valid['TX1'][:100], '静默'),
                ('A2', [[0, '0']], '编码器'),
                ('CONSOLE2', trace('bare')['CONSOLE2'], '缺少断链前后'),
                ('FWD1', valid['FWD1'] + [[380 * MS, '1'], [390 * MS, '0']], '重启'),
                ('STOP2', [[0, '0'], [249 * MS, '1']], '时序')]:
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, message):
                d.analyze({**valid, name: replacement}, END, 'normal')
        with self.assertRaisesRegex(ValueError, '优先级'):
            d.analyze(valid, END, 'stress')

    def test_pressure_requires_actual_increasing_drops(self):
        for last, message in [('1', '持续积压'), ('0', '计数不连续')]:
            text = ('MASTER READY UART\r\n@R1P2/1L12T125Q4D1J10M0W10S408/399\r\n'
                    f'@R1P2/1L12T375Q4D{last}J10M0W10S408/399\r\n')
            with self.assertRaisesRegex(ValueError, message):
                d.telemetry(text, 1, 'stress', list(range(0, END, MS)), 210 * MS)

    def test_oled_requires_ack_and_actual_overlap(self):
        signals = {'SCL': [], 'SDA': []}
        tx = dict(startPs=90, endPs=99, stop=True, errors=[], bytes=[120, 64, 8], acks=[True] * 3)
        with patch('proteus_compose.serial_memory.decode_i2c', return_value=[
                tx, dict(tx, startPs=99, endPs=101), dict(tx, startPs=102, endPs=111,
                                                          acks=[True, True, False])]):
            result = d.display_activity(signals, 20, 100, 110)
        self.assertEqual(result['motionWrites'], 2)
        self.assertEqual(result['stopWindowWrites'], 1)
        self.assertEqual(result['nackBytes'], 1)
        self.assertEqual(d.display_activity({}, 20, 100, 110), {'status': 'untested'})
