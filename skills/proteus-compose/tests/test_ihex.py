"""离线核对 Intel HEX 的字节地址、诊断和重放格式。"""

import unittest
from pathlib import Path
from unittest.mock import patch

from proteus_compose.ihex import encode_hex, parse_hex
from proteus_compose.pipeline import firmware


EXAMPLE = Path(__file__).resolve().parents[1] / "examples/e1_key"
RESET = b":0100000000FF\n"
EOF = b":00000001FF\n"


def record(kind, address, data=b""):
    row = bytes([len(data), address >> 8, address & 255, kind]) + data
    return b":" + (row + bytes([-sum(row) % 256])).hex().encode("ascii") + b"\n"


class ParseTests(unittest.TestCase):
    def test_unordered_keil_examples(self):
        for name, size, reset in (("e1_key", 227, b"\x02\x00\xd7"), ("constant", 20, b"\x02\x00\x03")):
            with self.subTest(name=name):
                raw = (EXAMPLE / f"firmware/{name}.hex").read_bytes()
                image = parse_hex(raw)
                self.assertEqual(set(image), set(range(size)))
                self.assertEqual(bytes(image[i] for i in range(3)), reset)
                self.assertEqual(parse_hex(encode_hex(image)), image)

    def test_base_replacement_and_zero_entry(self):
        for kind in (3, 5):
            with self.subTest(kind=kind):
                raw = (b":020000020001FB\r\n:01000F00aa46\r\n"  # 段基址 0x10 + 0x0F
                       + record(kind, 0, bytes(4)) + record(0, 0, b"\x01")
                       + b":020000040000FA\n" + RESET + EOF.rstrip())
                self.assertEqual(parse_hex(raw), {0: 0, 0x10: 1, 0x1F: 0xAA})

    def test_max_record_ends_at_last_byte(self):
        data = bytes(range(255))
        image = parse_hex(record(0, 0xF01, data) + RESET + EOF)
        self.assertEqual(image, {0: 0, **dict(enumerate(data, 0xF01))})

    def test_bad_record_syntax(self):
        for line, reason in ((b"0100000000FF", "冒号"), (b":0100\xff00000FF", "字符"),
                             (b":0100000000FZ", "字符"), (b":01 00000000FF", "字符"),
                             (b":0100000000FF\t", "字符"), (b"", "冒号"), (b":00", "长度"),
                             (b":0100000000F", "长度"), (b":0200000000FE", "长度"),
                             (b":0100000000FF00", "长度"), (b":0100000000FE", "校验和")):
            with self.subTest(line=line), self.assertRaisesRegex(ValueError, f"第 2 行.*{reason}"):
                parse_hex(RESET + line + b"\n" + EOF)

    def test_control_record_fields_and_unknown_type(self):
        for kind, length in ((1, 0), (2, 2), (3, 4), (4, 2), (5, 4)):
            for offset, size in ((1, length), (0, length + 1)):
                with self.subTest(kind=kind, offset=offset, size=size):
                    reason = "地址" if offset else "长度"
                    with self.assertRaisesRegex(ValueError, f"第 2 行.*{reason}"):
                        parse_hex(RESET + record(kind, offset, bytes(size)) + EOF)
        with self.assertRaisesRegex(ValueError, "第 2 行.*不支持.*0x06"):
            parse_hex(RESET + record(6, 0) + EOF)

    def test_eof_and_reset_data(self):
        for raw, line, reason in ((b"", 1, "EOF"), (RESET, 2, "EOF"), (EOF, 1, "数据"),
                                  (record(0, 1, b"\x00") + EOF, 2, "0x0000"),
                                  (record(5, 0, bytes(4)) + EOF, 2, "数据"),
                                  (RESET + EOF + EOF, 3, "EOF"), (RESET + EOF + RESET, 3, "EOF"),
                                  (RESET + EOF + b"\n", 3, "EOF"), (RESET + EOF + b"junk", 3, "EOF")):
            with self.subTest(raw=raw), self.assertRaisesRegex(ValueError, f"第 {line} 行.*{reason}"):
                parse_hex(raw)

    def test_nonzero_or_repeated_entry(self):
        for kind, data in ((3, b"\0\1\0\0"), (3, b"\0\0\0\1"), (5, b"\0\0\0\1")):
            with self.subTest(kind=kind, data=data), self.assertRaisesRegex(ValueError, "第 2 行.*入口"):
                parse_hex(RESET + record(kind, 0, data) + EOF)
        with self.assertRaisesRegex(ValueError, "第 3 行.*重复.*入口"):
            parse_hex(RESET + record(3, 0, bytes(4)) + record(5, 0, bytes(4)) + EOF)

    def test_overlap_even_if_identical_or_rebased(self):
        with self.assertRaisesRegex(ValueError, "第 2 行.*0x0000.*重叠"):
            parse_hex(RESET + RESET + EOF)
        with self.assertRaisesRegex(ValueError, "第 4 行.*0x0011.*重叠"):
            parse_hex(RESET + record(0, 0x11, b"a") + record(2, 0, b"\0\1") + record(0, 0, b"bc") + EOF)

    def test_first_invalid_absolute_address(self):
        for offset in (0xFFF, 0x1000):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, "第 2 行.*0x1000.*越界"):
                parse_hex(RESET + record(0, offset, b"ab") + EOF)
        for kind, base, address in ((2, b"\1\0", "0x1000"), (4, b"\0\1", "0x10000")):
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, f"第 3 行.*{address}.*越界"):
                parse_hex(RESET + record(kind, 0, base) + RESET + EOF)

    def test_pipeline_preserves_path_and_reports_parser_error(self):
        source = EXAMPLE / "manifest.json"
        manifest = {"mcu": {"firmware": "firmware/e1_key.hex"}}
        self.assertEqual(firmware(source, manifest), EXAMPLE / "firmware/e1_key.hex")
        with patch.object(Path, "read_bytes", return_value=RESET + RESET + EOF):
            with self.assertRaisesRegex(ValueError, "/mcu/firmware Intel HEX 第 2 行.*重叠"):
                firmware(source, manifest)


class EncodeTests(unittest.TestCase):
    def test_sorted_data_only_preserves_holes(self):
        image = {4095: 255, 1: 0xFE, 0: 0x80, 15: 0xAA}
        raw = encode_hex(image)
        self.assertEqual(raw, b":0200000080FE80\n:01000F00AA46\n:010FFF00FFF2\n" + EOF)
        self.assertEqual(parse_hex(raw), image)

    def test_matches_f0_replay_format(self):
        # build/f0/mac/calibration/input.hex 的固定记录，独立于校准固件生成器。
        raw = (b":10000000859030B29175B0FE00000075B0FE000022\n"
               b":100010000075B0FF758901758CD8758AF075A0FEE2\n"
               b":10002000D28C308DFDC28C75A0FF8590317532A5C4\n"
               b":0200300080FE50\n:00000001FF\n")
        self.assertEqual(encode_hex(parse_hex(raw)), raw)

    def test_full_rom(self):
        image = {i: i % 256 for i in range(4096)}
        raw = encode_hex(image)
        self.assertEqual(len(raw.splitlines()), 257)
        self.assertEqual(parse_hex(raw), image)

    def test_invalid_image(self):
        for image in ({}, {1: 0}, {0: 0, -1: 0}, {0: 0, 4096: 0}, {0: 0, "1": 0},
                      {False: 0}, {0: -1}, {0: 256}, {0: 1.0}, {0: True}):
            with self.subTest(image=image), self.assertRaises(ValueError):
                encode_hex(image)
