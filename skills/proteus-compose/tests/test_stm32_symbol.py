"""用合成静态 DEVICE 走原生生成和严格回读，独立核对画布显示的 PIN 字段。"""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from test_stm32_packages import DEVICE, QFP, SYMBOL, TABLES, scanner_for
from core import dsn_builder as builder
from core.models import RoutedNet, RoutingResult
from core.project_inspector import IncompleteInspection, ProteusProjectInspector
from core.schematic import Schematic


def device_blob(numbers):
    pins = bytearray()
    for i, ((name, _), number) in enumerate(zip(SYMBOL, numbers, strict=True)):
        pins += struct.pack("<BBHii hH", 7 if i < 2 else 3, 14, i, i * 254000, 0, 0, 0)
        pins += f"$PINDEFAULT\0{name}\0{number}\0".encode()
    text = ("{*DEVICE}\n{MODFILE=CM3_STM32F103C8.MDF}\n" + TABLES + "\0").encode()
    offset = 28 + len(pins)
    head = struct.pack("<II4HIII", offset + 4 + len(text), offset, len(SYMBOL), 0, 1, 1, 12, 0, 1)
    return head + pins + struct.pack("<I", len(text)) + text


class SymbolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "test.pdsprj"
        self.original = device_blob([n for _, n in SYMBOL])
        self.expected = [24, 23, "", 10, "", 2, 9, 8]
        self.sch = Schematic("test", scanner=scanner_for())
        chip = self.sch.add("U1", DEVICE, (0, 0), properties={"PACKAGE": QFP})
        net = self.sch.connect("U1.10", "U1.2")
        ends = [chip.pin_world_info(p.pin)[2] for p in net.pins]
        self.sch.routing = RoutingResult({net.name: RoutedNet(net.name, [ends], pin_tips=ends)})
        self.inspector = ProteusProjectInspector(self.sch.scanner)

    def build(self, *, stale_template=False):
        prefix = b"\xfe\xff\0\xfe\xff"
        if stale_template:
            prefix += bytes([len(DEVICE)]) + DEVICE.encode() + struct.pack("<I", 17) + self.original
        prefix += b"\0"
        sheet = b"ISIS CIRCUIT FILE" + bytes(18) + b"OBJECT DATA\0\xff"
        dtf = self.root / "DATA/TEMPLATES/DEFAULT.DTF"
        dtf.parent.mkdir(parents=True, exist_ok=True)
        dtf.write_bytes(prefix + struct.pack("<I", len(prefix) + 4 + len(sheet)) + sheet + bytes(24))
        source = (DEVICE, 17, self.original, None, "{MODFILE=CM3_STM32F103C8.MDF}\n", 0)
        with (patch.object(builder, "discover_proteus_home", return_value=self.root),
              patch.object(builder, "_extract_raw_device_from_lib", return_value=source)):
            builder.DsnBuilder(None, self.root).build_pdsprj(self.sch, self.out)

    def test_slot_numbers_and_offsets(self):
        for stale in (False, True):
            with self.subTest(stale_template=stale):
                self.build(stale_template=stale)
                with ZipFile(self.out) as archive:
                    dsn = archive.read("ROOT.DSN")
                entry = bytes([len(DEVICE)]) + DEVICE.encode() + struct.pack("<I", 17)
                self.assertEqual(dsn.count(entry), 1)
                start = dsn.index(entry) + len(entry)
                self.assertEqual(dsn[start:dsn.index(b"ISIS CIRCUIT FILE") - 5], device_blob(self.expected))
                report = self.inspector.inspect_pdsprj(self.out, strict=True)
                pins = [p for p in report.components[0].pins if p.wire_ptr]
                self.assertEqual([p.pin_number for p in pins], ["10", "2"])
                self.assertEqual({p.wire_ptr for p in pins}, {report.wires[0].file_offset})

    def test_wrong_symbol_with_correct_cdb_is_detected(self):
        # 生成前只注入一个错误的显示字段，CDB 和 PACKAGE 仍按正确封装生成。
        for index, stale in ((3, 14), (5, 51), (2, 8), (0, 6)):
            numbers = self.expected.copy()
            numbers[index] = stale
            with self.subTest(slot=index), patch.object(builder, "_package_symbol", return_value=device_blob(numbers)):
                self.build()
                with self.assertRaisesRegex(IncompleteInspection, f"嵌入 DEVICE 槽位 {index} .*{SYMBOL[index][0]}"):
                    self.inspector.inspect_pdsprj(self.out, strict=True)

    def test_broken_device_boundaries_rejected_before_output(self):
        for pos in (0, 4, 8, 16):
            with self.subTest(position=pos), self.assertRaisesRegex(ValueError, "DEVICE"):
                bad = bytearray(self.original)
                bad[pos] += 1
                builder._package_symbol(bytes(bad), self.sch.components["U1"].footprint)
