"""替换 HEX、程序范围、原始证据及退出状态的离线回归。"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from proteus_compose.firmware import execute
from proteus_compose.ihex import encode_hex, parse_hex
from proteus_compose.mcs51 import check_code
from proteus_compose.ucsim import Incomplete, sha


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'examples/e1_key/manifest.json'
SPARSE = ROOT / 'tests/fixtures/sparse.hex'


def code(text):
    return dict(enumerate(bytes.fromhex(text)))


class CodeTests(unittest.TestCase):
    def test_branch_over_data_and_call(self):
        self.assertEqual(check_code(parse_hex(SPARSE.read_bytes())), {0, 0x100, 0x103})
        self.assertEqual(check_code(code('11 05 80 FE A5 22')), {0, 2, 5})
        self.assertEqual(check_code(code('12 00 05 80 FE 22')), {0, 3, 5})
        self.assertEqual(check_code(code('75 B0 A5 80 FB')), {0, 3})

    def test_ajmp_uses_page_after_operand(self):
        image = code('02 07 FE') | {0x7FE: 1, 0x7FF: 0, 0x800: 0x80, 0x801: 0xFE}
        self.assertEqual(check_code(image), {0, 0x7FE, 0x800})

    def test_missing_target_truncated_and_reserved(self):
        for text, message in [('02 10 00', '4 KiB'), ('02 00 04', '未装载'), ('80 FD', '4 KiB'),
                              ('75 B0', '截断'), ('A5', '保留'), ('60 02 80 FE', '0x0004')]:
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, message):
                check_code(code(text))

    def test_unmodeled_code(self):
        for text, message in [('75 89 02', 'Timer 0'), ('85 20 99', 'UART'), ('85 99 20', 'UART'),
                              ('D2 AF', '中断'), ('D2 8E', 'TCON'), ('E0', 'MOVX'), ('A2 C0', '未知'),
                              ('73', '动态跳转'), ('22', 'RET'), ('93', 'MOVC')]:
            with self.subTest(text=text), self.assertRaisesRegex(Incomplete, message):
                check_code(code(text))
        self.assertEqual(check_code(code('75 89 01 D2 8C 30 8D FD 80 FE')), {0, 3, 5, 8})


def trace_fixture():
    # 独立手写的稀疏程序，复位后跳到 0100h，写 P3=AA，原地循环。
    rom = bytearray([255] * 4096)
    rom[0:3] = b'\x02\x01\x00'
    rom[256:261] = b'\x75\xB0\xAA\x80\xFE'
    dump = ''.join(f'0x{i:04x} {rom[i:i+16].hex(" ")} ................\n' for i in range(0, 4096, 16))
    log = ('Type of microcontroller: 51 CMOS\nCPU state= OK PC= 0x000000 frequency= 12000000 HZ\n'
           'Inst= 0 Fetch= 0\nTotal time since last reset= 0 (0 clks)\n' + dump +
           'Stop at 0x000103: (104) Breakpoint\nCPU state= OK PC= 0x000103 frequency= 12000000 HZ\n'
           'Inst= 5000 Fetch= 10003\nTotal time since last reset= 0.01 (120000 clks)\n')
    for value in ('ff', 'aa'):
        log += ('0x01 000000ff . Outside value of port pins (int, RW)\n'
                f'0x02 000000{value} . Value of the port (int, RO)\n'
                f'0x03 000000{value} . Value of output register (int, RW)\n')
    wave = ('$timescale 1ps $end\n$var wire 32 ! port1_value $end\n$var wire 32 ? port3_value $end\n'
            '$enddefinitions $end\n#0\n$dumpvars\n' + f'b{255:032b} !\nb{255:032b} ?\n$end\n'
            + f'#3000000\nb{170:032b} ?\n#10000000000\n')
    return log, wave


class FirmwareTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.log, self.wave = trace_fixture()
        self.identify = self.enter_patch('proteus_compose.firmware.identify', return_value={})
        self.calibrate = self.enter_patch('proteus_compose.firmware.calibrate', return_value={})
        self.launch = self.enter_patch('proteus_compose.ucsim._execute', side_effect=self.respond)

    def enter_patch(self, target, **kwargs):
        mock = patch(target, **kwargs)
        self.addCleanup(mock.stop)
        return mock.start()

    def respond(self, sim, directory, timeout):
        (directory / 'console.log').write_text(self.log, encoding='ascii')
        (directory / 'pins.vcd').write_text(self.wave, encoding='ascii')
        return 0

    def trial(self, name='result', source=SOURCE, override=SPARSE, **kwargs):
        out = self.base / name
        result = execute(source, self.base / 'sim', out, override=override, duration_ms=10, **kwargs)
        self.assertEqual(result, json.loads((out / 'firmware.report.json').read_text('utf-8')))
        return result

    def test_sparse_reordered_hex_no_function_claim(self):
        result = self.trial()
        self.assertEqual(result['exitCode'], 0)
        self.assertEqual(result['checks']['offlineExecution'], 'pass')
        for field in ('execution', 'function', 'offlineFunction', 'offlineInput'):
            self.assertEqual(result['checks'][field], 'untested')
        self.assertEqual(result['input']['sha256'], sha(SPARSE.read_bytes()))
        self.assertNotEqual(result['input']['sha256'], result['input']['normalizedSha256'])
        self.assertEqual((self.base / 'result/run/input.hex').read_bytes().splitlines()[0], b':03000000020100FA')
        with self.assertRaises(FileExistsError):
            self.trial()

    def test_invalid_input_never_starts_process(self):
        bad = self.base / 'trial.hex'
        for i, (payload, status) in enumerate([(None, 1), (b':00000001FA', 1), (encode_hex(code('A5')), 1),
                                               (encode_hex(code('02 00 44')), 1), (encode_hex(code('E0')), 3)]):
            if payload:
                bad.write_bytes(payload)
            result = self.trial(str(i), override=bad)
            self.assertEqual(result['exitCode'], status)
            self.assertEqual(result['checks']['offlineExecution'], 'untested')
        self.identify.assert_not_called()

    def test_unsupported_clock_and_wiring(self):
        for key, value, message in [('clockHz', 11059200, 'clockHz'), ('port', 'P2', '/modules')]:
            data = json.loads(SOURCE.read_text('utf-8'))
            target = data['mcu'] if key == 'clockHz' else data['modules'][0]
            target[key] = value
            manifest = self.base / 'case.json'
            manifest.write_text(json.dumps(data), encoding='utf-8')
            result = self.trial(key, source=manifest)
            self.assertEqual(result['exitCode'], 3)
            self.assertIn(message, result['reason'])
        self.identify.assert_not_called()

    def test_short_run_proves_execution_only(self):
        result = self.trial(check_startup=True)
        self.assertEqual(result['exitCode'], 3)
        self.assertEqual(result['checks']['offlineExecution'], 'pass')
        self.assertEqual(result['checks']['offlineFunction'], 'untested')

    def test_rom_reset_stop_and_wave_corruption(self):
        for i, (old, new) in enumerate([('0x0100 75', '0x0100 76'), ('0x0120 ff', '0x0120 00'),
                                        ('0x000000 frequency', '0x000001 frequency'), ('Breakpoint', 'Error'),
                                        ('Inst= 5000', 'Inst= 0'), ('000103', '000fff'),
                                        ('#10000000000', ''), ('#3000000', '#3300000'),
                                        ('000000aa . Value of the port', '000000ff . Value of the port')]):
            self.log, self.wave = [s.replace(old, new) for s in trace_fixture()]
            with self.subTest(removed=old):
                result = self.trial(str(i), check_startup=True)
                self.assertEqual(result['exitCode'], 3)
                self.assertEqual(result['checks']['offlineExecution'], 'untested')
                self.assertEqual(result['checks']['offlineFunction'], 'untested')

    def test_early_stop_with_consistent_cpu_and_wave(self):
        self.log = self.log.replace('120000 clks', '60000 clks')
        self.wave = self.wave.replace('#10000000000', '#5000000000')
        result = self.trial()
        self.assertIn('5000 µs', result['reason'])
        self.assertEqual(result['exitCode'], 3)

    def test_empty_event_is_missing_evidence_even_with_correct_final_value(self):
        self.wave = self.wave.replace('#3000000', '#1000000\n#3000000')
        result = self.trial()
        self.assertEqual(result['exitCode'], 3)
        self.assertIn('缺少电平', result['reason'])

    def test_bad_calibration_and_timeout_do_not_fail_firmware(self):
        self.calibrate.side_effect = ValueError('timer')
        self.assertEqual(self.trial('timer')['exitCode'], 3)
        self.launch.assert_not_called()
        self.calibrate.side_effect = None
        self.launch.side_effect = subprocess.TimeoutExpired('sim', 30)
        self.assertEqual(self.trial('timeout')['exitCode'], 3)
        self.launch.side_effect = lambda *args: self.respond(*args) or 139
        result = self.trial('abort')
        self.assertEqual(result['exitCode'], 3)
        self.assertEqual(result['run']['processExitCode'], 139)
