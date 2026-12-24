"""从 F0 的 HEX 复核指令和标称周期，不依赖模拟器或器件库。"""

import unittest

from scripts.f0_calibration import make_hex


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        text = make_hex()
        self.assertIsInstance(text, str)
        self.assertTrue(text.isascii())
        lines = text.splitlines()
        self.assertEqual(lines.pop(), ":00000001FF")
        self.code = bytearray()
        for line in lines:
            self.assertRegex(line, r"^:(?:[0-9A-F]{2})+$")
            row = bytes.fromhex(line[1:])
            self.assertEqual(len(row), row[0] + 5)
            self.assertEqual(sum(row) % 256, 0)
            self.assertEqual(int.from_bytes(row[1:3], "big"), len(self.code))
            self.assertEqual(row[3], 0)
            self.code.extend(row[4:-1])
        self.assertEqual(len(self.code), 0x32)

    def test_pin_reads_latch_and_completion(self):
        # MOV direct,direct 先编码源地址。两次读引脚之间仅 CPL 改写 P1。
        self.assertEqual(self.code[:5], bytes.fromhex("85 90 30 B2 91"))
        self.assertEqual(self.code[0x2A:0x30], bytes.fromhex("85 90 31 75 32 A5"))
        self.assertEqual(self.code[0x30:], bytes.fromhex("80 FE"))

    def test_p3_repeated_write_and_pulse(self):
        pc, cycles = 5, 2 + 1  # MOV 30h,P1 和 CPL P1.1
        writes = []
        while pc < 0x14:
            if self.code[pc] == 0:  # NOP
                pc += 1
                cycles += 1
            else:
                self.assertEqual(self.code[pc:pc + 2], b"\x75\xB0")
                cycles += 2
                writes.append((pc, cycles, self.code[pc + 2]))
                pc += 3
        self.assertEqual(writes, [(5, 5, 0xFE), (0x0B, 10, 0xFE), (0x11, 15, 0xFF)])

    def test_timer_and_polling(self):
        code = self.code
        self.assertEqual(code[0x14:0x17], bytes.fromhex("75 89 01"))
        self.assertEqual(code[0x17:0x19], b"\x75\x8C")
        self.assertEqual(code[0x1A:0x1C], b"\x75\x8A")
        ticks = 0x10000 - (code[0x19] * 256 + code[0x1C])
        self.assertEqual(ticks, 10000)
        self.assertEqual(code[0x1D:0x22], bytes.fromhex("75 A0 FE D2 8C"))
        self.assertEqual(code[0x22:0x24], b"\x30\x8D")
        self.assertEqual(0x25 + int.from_bytes(code[0x24:0x25], "big", signed=True), 0x22)
        self.assertEqual(code[0x25:0x2A], bytes.fromhex("C2 8C 75 A0 FF"))

        start = 15 + 4 * 2 + 1  # P3 上升沿后四次 MOV 和一次 SETB
        self.assertEqual((5000 - start) % 2, 0)
        polls = ticks // 2 + 1  # 在 JNB 开始时检查 TF0
        stop_marker = start + 2 * polls + 1 + 2
        self.assertEqual((start - 1, stop_marker, stop_marker + 4), (23, 10029, 10033))
