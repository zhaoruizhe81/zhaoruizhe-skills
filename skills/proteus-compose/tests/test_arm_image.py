"""离线比对 STM32F103C8 的烧录字节，覆盖 ARMCC5 合并段和分开的 ROM/RAM 段。"""

import hashlib
import struct
import unittest
from pathlib import Path

from proteus_compose.arm_image import load_arm_image


FLASH, SRAM, TOP = 0x08000000, 0x20000000, 0x20005000
ENTRY = FLASH + 0x101
CODE = b'\x00\xbf\xfe\xe7'
RW = b'\x01\x20\x03\x40'
BASE = b':020000040800F2\r\n'
EOF = b':00000001FF\r\n'


def vectors(sp=TOP, reset=ENTRY):
    return struct.pack('<II', sp, reset)


def record(offset, data, kind=0):
    row = struct.pack('>BHB', len(data), offset, kind) + data
    return b':' + (row + bytes([-sum(row) & 255])).hex().encode('ascii') + b'\r\n'


def start(entry):
    return record(0, struct.pack('>I', entry), 5)


def segment(addr, data=b'', *, load=None, size=None, flags=5, kind=1):
    return (kind, addr, addr if load is None else load, data, len(data) if size is None else size, flags)


def elf(*segments, entry=ENTRY, sections=()):
    # 与 armlink 一样把程序头放在段数据之后。所有偏移都从 ELF 文件头开始。
    raw = bytearray(52)
    headers = bytearray()
    for kind, addr, load, data, size, flags in segments:
        headers.extend(struct.pack('<8I', kind, len(raw), addr, load, len(data), size, flags, 4))
        raw.extend(data)
    phoff = len(raw)
    raw.extend(headers)
    shoff = len(raw) if sections else 0
    if sections:
        raw.extend(bytes(40))
        for kind, flags, addr, pos, size in sections:
            raw.extend(struct.pack('<10I', 0, kind, flags, addr, pos, size, 0, 0, 4, 0))
    struct.pack_into('<16sHHIIIIIHHHHHH', raw, 0, b'\x7fELF\1\1\1', 2, 40, 1, entry, phoff, shoff,
                     0x05000002, 52, 32, len(segments), 40, len(sections) + bool(sections), 0)
    return bytes(raw)


def change(raw, pos, fmt, value):
    buf = bytearray(raw)
    struct.pack_into('<' + fmt, buf, pos, value)
    return bytes(buf)


def armcc5(text_size=0xE2C, zi_size=0x400):
    # 取 STM32F103C8 上 ARMCC 5.04 的地址和段布局，代码及初值在测试内构造。
    text = bytearray(text_size)
    text[:8] = vectors(SRAM + 8 + zi_size)
    text[0xEC:0xF0] = CODE
    text[0x100:0x104] = CODE
    payload = bytes(text) + RW * 2
    sections = [(1, 6, FLASH, 52, text_size), (1, 3, SRAM, 52 + text_size, 8),
                (8, 3, SRAM + 8, 52 + len(payload), zi_size)]
    raw = elf(segment(FLASH, payload, size=len(payload) + zi_size, flags=0x80000007),
              entry=FLASH + 0xED, sections=sections)
    return raw, payload


VECTORS = segment(FLASH, vectors(), flags=4)
TEXT = segment(FLASH + 0x100, CODE)
HEX = BASE + record(0, vectors()) + record(0x100, CODE)


class ArmImageTests(unittest.TestCase):
    def test_keil_outputs_match_fromelf_binary(self):
        # 各程序的 .bin 长度和摘要来自同目录的 build.txt 与 build_hse.txt。
        root = Path(__file__).resolve().parents[1] / 'examples/stm32/firmware'
        cases = (
            ('blink', 152, 'e42ba62d80494c6f7267f01e8200942da61666bbf9907af443886d9447c640ec'),
            ('button', 200, 'bc755c446e445753b4424b523c40285295efce7687241fa4723ddcaee64240ee'),
            ('hse_blink', 196, '93b81a9c0a1473ce8a33a7d5038742cb36155e1409b3512a9fc3906f3f65e3b8'),
        )
        for stem, length, digest in cases:
            with self.subTest(stem=stem):
                image = load_arm_image((root / f'{stem}.axf').read_bytes(), '.axf')
                self.assertEqual(set(image), set(range(FLASH, FLASH + length)))
                data = bytes(image[i] for i in sorted(image))
                self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
                if stem != 'hse_blink':
                    for suffix in ('.hex', '.elf'):
                        self.assertEqual(load_arm_image((root / (stem + suffix)).read_bytes(), suffix), image)

    def test_armcc5_combined_segment_matches_hex(self):
        raw, payload = armcc5()
        rows = [record(i, payload[i:i + 16]) for i in range(0, len(payload), 16)]
        ihex = BASE + b''.join(rows) + b':04000005080000ED02\r\n' + EOF
        expected = dict(enumerate(payload, FLASH))
        for binary, suffix in ((ihex, '.HEX'), (raw, '.elf'), (raw, '.AxF')):
            with self.subTest(suffix=suffix):
                self.assertEqual(load_arm_image(binary, suffix), expected)

    def test_armcc5_zi_does_not_consume_flash(self):
        raw, payload = armcc5(0xFFF8)
        self.assertEqual(load_arm_image(raw, '.axf'), dict(enumerate(payload, FLASH)))

    def test_sparse_separate_rw_and_zi(self):
        raw = elf(TEXT, VECTORS, segment(0, b'note', kind=4),
                  segment(SRAM, RW, load=FLASH + 0xFFFC, size=32, flags=6),
                  segment(SRAM + 32, size=0x5000 - 32, flags=6), entry=ENTRY + 2)
        ihex = (BASE + record(0xFFFC, RW) + record(0x100, CODE) + record(0, vectors())
                + start(ENTRY + 2) + EOF.rstrip())
        expected = {**dict(enumerate(vectors(), FLASH)), **dict(enumerate(CODE, FLASH + 0x100)),
                    **dict(enumerate(RW, FLASH + 0xFFFC))}
        self.assertEqual(load_arm_image(raw, '.elf'), expected)
        self.assertEqual(load_arm_image(ihex, '.hex'), expected)

    def test_hex_replacement_of_base_and_idempotent_data(self):
        raw = record(0, b'\xff\xff', 2) + HEX + record(0x102, CODE[2:]) + EOF
        self.assertEqual(load_arm_image(raw, '.hex'), load_arm_image(HEX + EOF, '.hex'))
        self.assertEqual(load_arm_image(HEX + start(ENTRY - 1) + EOF, '.hex'), load_arm_image(raw, '.hex'))

    def test_format_and_architecture(self):
        raw = elf(VECTORS, TEXT)
        for binary, suffix in ((raw, '.bin'), (raw, '.hex'), (HEX + EOF, '.elf'), (b'', '.axf')):
            with self.subTest(suffix=suffix), self.assertRaises(ValueError):
                load_arm_image(binary, suffix)
        for pos, fmt, value in ((0, 'I', 0), (4, 'B', 2), (5, 'B', 2), (6, 'B', 0),
                                (16, 'H', 1), (18, 'H', 3), (20, 'I', 0), (40, 'H', 0)):
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, 'ELF'):
                load_arm_image(change(raw, pos, fmt, value), '.axf')

    def test_vector_sp_and_reset(self):
        for data in (vectors()[:7], vectors(SRAM - 4), vectors(SRAM), vectors(TOP + 4),
                     vectors(TOP - 2), vectors(reset=ENTRY - 1), vectors(reset=FLASH + 1),
                     vectors(reset=FLASH + 0x81), vectors(reset=FLASH + 0x10001)):
            for binary, suffix in ((BASE + record(0, data) + record(0x100, CODE) + EOF, '.hex'),
                                   (elf(segment(FLASH, data), TEXT), '.elf')):
                with self.subTest(data=data, suffix=suffix), self.assertRaisesRegex(ValueError, '复位|SP'):
                    load_arm_image(binary, suffix)
        with self.assertRaisesRegex(ValueError, '半字'):
            load_arm_image(BASE + record(0, vectors()) + record(0x100, CODE[:1]) + EOF, '.hex')

    def test_thumb2_requires_second_halfword(self):
        raw = BASE + record(0, vectors()) + record(0x100, b'\x00\xf0')
        for tail in (b'', record(0x102, b'\x00'), record(0x103, b'\xf8')):
            with self.subTest(tail=tail), self.assertRaisesRegex(ValueError, 'Thumb-2.*截断'):
                load_arm_image(raw + tail + EOF, '.hex')
        self.assertEqual(len(load_arm_image(raw + record(0x102, b'\x00\xf8') + EOF, '.hex')), 12)

    def test_invalid_start_and_entry(self):
        for entry in (0, FLASH + 5, FLASH + 0x91, ENTRY + 4, SRAM + 1):
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, '起始线性地址'):
                load_arm_image(HEX + start(entry) + EOF, '.hex')
            with self.subTest(entry=entry), self.assertRaisesRegex(ValueError, 'ELF 入口'):
                load_arm_image(elf(VECTORS, TEXT, entry=entry), '.elf')
        with self.assertRaisesRegex(ValueError, 'Thumb'):
            load_arm_image(elf(VECTORS, TEXT, entry=ENTRY - 1), '.axf')
        with self.assertRaisesRegex(ValueError, '可执行'):
            load_arm_image(elf(VECTORS, segment(FLASH + 0x100, CODE, flags=4)), '.elf')
        raw, _ = armcc5()
        with self.assertRaisesRegex(ValueError, '可执行'):
            load_arm_image(change(raw, 24, 'I', FLASH + 0xE2D), '.axf')

    def test_hex_syntax_control_and_truncation(self):
        for tail in (b'', b':00000001FE', EOF + EOF, EOF + b'junk', b':0100000', b'\xff',
                     record(0, b'', 6) + EOF, record(0, bytes(4), 3) + EOF,
                     start(ENTRY) * 2 + EOF, record(1, bytes(4), 5) + EOF):
            with self.subTest(tail=tail), self.assertRaisesRegex(ValueError, 'Intel HEX'):
                load_arm_image(HEX + tail, '.hex')

    def test_flash_range_and_conflicts(self):
        for row in (record(0xFFFF, b'xx'), record(0, b'\x08\x01', 4) + record(0, b'x'),
                    record(0, b'\x00\x01', 2) + record(0, b'x'), record(0x103, b'x')):
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, '越界|重叠'):
                load_arm_image(HEX + row + EOF, '.hex')
        for extra in (segment(FLASH - 1, CODE), segment(FLASH + 0xFFFE, CODE),
                      segment(FLASH + 0x102, b'xx'), segment(FLASH + 0x400, CODE, size=0x10000),
                      segment(SRAM, RW, load=FLASH + 0xFFFD), segment(SRAM, RW, load=FLASH + 0x100),
                      segment(TOP - 4, size=8), segment(TOP - 4, RW, load=FLASH + 16, size=8)):
            with self.subTest(extra=extra), self.assertRaisesRegex(ValueError, '越界|重叠'):
                load_arm_image(elf(VECTORS, TEXT, extra), '.elf')
        with self.assertRaisesRegex(ValueError, 'SRAM.*重叠'):
            load_arm_image(elf(VECTORS, TEXT, segment(SRAM, RW, load=FLASH + 32, flags=6),
                               segment(SRAM + 2, size=4, flags=6)), '.elf')

    def test_invalid_tables_and_segments(self):
        raw, _ = armcc5()
        phoff, shoff = struct.unpack_from('<II', raw, 28)
        for pos, fmt, value in ((28, 'I', 0), (32, 'I', 1), (42, 'H', 31), (44, 'H', 0),
                                (46, 'H', 39), (48, 'H', 0xFFFF), (50, 'H', 4),
                                (phoff, 'I', 4), (phoff + 4, 'I', len(raw) - 1),
                                (phoff + 20, 'I', 1), (phoff + 28, 'I', 3),
                                (shoff + 40 + 16, 'I', len(raw)), (shoff + 120 + 12, 'I', TOP - 8)):
            with self.subTest(pos=pos), self.assertRaisesRegex(ValueError, 'ELF'):
                load_arm_image(change(raw, pos, fmt, value), '.axf')
        for end in (0, 51, phoff, phoff + 31, len(raw) - 1):
            with self.subTest(end=end), self.assertRaisesRegex(ValueError, '截断'):
                load_arm_image(raw[:end], '.axf')
