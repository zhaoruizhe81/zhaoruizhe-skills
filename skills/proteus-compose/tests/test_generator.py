"""离线生成计数器原生 DSN/CDB，逐字段破坏副本检验严格回读。"""

import json
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from test_readback import ROOT, Scanner, route
from core import dsn_builder as builder
from core.lib_scanner import DeviceFootprint, PinInfo
from core.project_inspector import ProteusProjectInspector
from proteus_compose.circuit import build_circuit
from proteus_compose.readback import IncompleteReadback, check_project


class CounterLibrary(Scanner):
    names = {
        "74LS160": "MR CLK D0 D1 D2 D3 ENP GND LOAD ENT Q3 Q2 Q1 Q0 RCO VCC",
        "74LS10": "A B C Y",
        "7SEG-BCD": "D0 D1 D2 D3",
        "CLOCK": "*",
        "DCLOCK": "OUT",
    }

    def scan_device(self, device):
        if device not in self.names:
            return super().scan_device(device)
        kind = "generator" if device == "DCLOCK" else "component"
        pins = [PinInfo(name, str(i), 0, "PASSIVE", name in ("VCC", "GND"),
                        (i, 0), "U", "$PINDEFAULT", 1, (i, 1))
                for i, name in enumerate(self.names[device].split(), 1)]
        fp = DeviceFootprint(device, "test", "", kind, (0, 0, 1, 1), pins)
        if device == "74LS10":
            fp.elements = 3
            fp.subpart_pins = {unit: dict(zip("ABCY", numbers.split())) for unit, numbers in
                               zip("ABC", ("1 2 13 12", "3 4 5 6", "9 10 11 8"))}
        if device == "CLOCK":
            fp.library = "ACTIVE.LIB"
            fp.pins = [PinInfo("*", "", 2, "OUTPUT", False, (2, 0), "R", "$PINDEFAULT", 2, (4, 0))]
        if device == "DCLOCK":
            # 特意使用非默认脚号，防止回读器硬编码 1。
            fp.pins = [PinInfo("OUT", "17", 2, "OUTPUT", False, (0, 0), "R", "$DCLOCK0", 0, (0, 0))]
        return fp


def dclock_counter():
    # 固定旧版激励源和网络，避免示例改用其他时钟时丢失 0xBB 记录的反例覆盖。
    data = {
        "schemaVersion": 2, "name": "dclock_counter",
        "components": [
            {"ref": "U1", "device": "74LS160"},
            {"ref": "U2", "device": "74LS10", "part": "A"},
            {"ref": "DISP1", "device": "7SEG-BCD"},
            {"ref": "CLK1", "device": "DCLOCK", "properties": {"FREQ": "2Hz"}},
        ],
        "power_pins": ["U1.ENP", "U1.ENT", "U1.LOAD"],
        "ground_pins": ["U1.D0", "U1.D1", "U1.D2", "U1.D3"],
        "nets": [
            {"name": "clock", "pins": ["CLK1.OUT", "U1.CLK"]},
            ["U1.Q0", "U2.A", "DISP1.D0"], ["U1.Q1", "U2.B", "DISP1.D1"],
            ["U1.Q2", "U2.C", "DISP1.D2"], ["U1.Q3", "DISP1.D3"], ["U2.Y", "U1.MR"],
        ],
    }
    with patch("core.schematic.ProteusLibScanner", CounterLibrary):
        return build_circuit(data)[0]


def library_record(scanner, device):
    defaults = {"74LS160": "{PACKAGE=DIL16}\n", "74LS10": "{PACKAGE=DIL14}\n", "CLOCK": "{CLOCK=1Hz}\n"}
    return device, 1, struct.pack("<I", 4), None, defaults.get(device, ""), int(device in ("7SEG-BCD", "CLOCK"))


class _ProjectTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "counter.pdsprj"
        prefix = b"\xfe\xff\0\xfe\xff\0"
        sheet = b"ISIS CIRCUIT FILE" + bytes(18) + b"OBJECT DATA\0\xff"
        dtf = self.root / "DATA/TEMPLATES/DEFAULT.DTF"
        dtf.parent.mkdir(parents=True)
        dtf.write_bytes(prefix + struct.pack("<I", len(prefix) + 4 + len(sheet)) + sheet + bytes(24))

    def build(self):
        route(self.sch)
        with (patch.object(builder, "discover_proteus_home", return_value=self.root),
              patch.object(builder, "_extract_raw_device_from_lib", library_record)):
            builder.DsnBuilder(None, self.root).build_pdsprj(self.sch, self.path)
        with zipfile.ZipFile(self.path) as archive:
            self.dsn, self.cdb = archive.read("ROOT.DSN"), archive.read("ROOT.CDB")

    def corrupt(self, offset, replacement, *, cdb=False):
        data = self.cdb if cdb else self.dsn
        changed = data[:offset] + replacement + data[offset + len(replacement):]
        self.assertNotEqual(data, changed)
        with zipfile.ZipFile(self.path, "w") as archive:
            archive.writestr("ROOT.DSN", self.dsn if cdb else changed)
            archive.writestr("ROOT.CDB", changed if cdb else self.cdb)


class CounterManifestTests(_ProjectTest):
    def test_counter_clock_roundtrip(self):
        data = json.loads((ROOT / "examples/counter/manifest.json").read_text(encoding="utf-8"))
        with patch("core.schematic.ProteusLibScanner", CounterLibrary):
            self.sch, _ = build_circuit(data)
        self.build()
        self.assertIn(b"{CLOCK=2Hz}\n", self.dsn)
        self.assertIn(b"CLK1", self.cdb)
        self.assertEqual(check_project(self.path, self.sch)["signal_net_count"], 6)
        report = ProteusProjectInspector(self.sch.scanner).inspect_pdsprj(self.path, self.sch, strict=True)
        clock = next(c for c in report.components if c.ref == "CLK1")
        self.assertEqual((clock.device, clock.kind, clock.properties["CLOCK"]), ("CLOCK", "component", "2Hz"))
        self.assertEqual([(p.pin_name, p.pin_number, p.pin_type) for p in clock.pins], [("*", "", "OUTPUT")])
        self.assertIn(["CLK1.*", "U1.CLK"], [n["pins"] for n in report.reconstructed_nets])
        self.corrupt(self.dsn.index(b"{CLOCK=2Hz}"), b"{CLOCK=4Hz}")
        with self.assertRaisesRegex(ValueError, r"CLK1\.CLOCK"):
            check_project(self.path, self.sch)


class GeneratorTests(_ProjectTest):
    def setUp(self):
        super().setUp()
        self.sch = dclock_counter()

    def test_counter_roundtrip(self):
        self.build()
        self.assertIn(b"CLK1 (2Hz)", self.dsn)
        self.assertIn(b"{WIDTH=0.250}\n", self.dsn)
        self.assertIn(b"U2:A", self.cdb)
        counts = check_project(self.path, dclock_counter())
        self.assertEqual(counts["component_count"], 4)
        self.assertEqual(counts["signal_net_count"], 6)
        self.assertEqual(counts["property_count"], 1)
        report = ProteusProjectInspector(self.sch.scanner).inspect_pdsprj(self.path, self.sch, strict=True)
        self.assertEqual(report.issues, [])
        parts = {c.ref: c for c in report.components}
        self.assertEqual([p.pin_number for p in parts["U2"].pins], ["1", "2", "13", "12"])
        clock = parts["CLK1"]
        self.assertEqual((clock.properties["FREQ"], clock.properties["WIDTH"]), ("2Hz", "0.250"))
        self.assertEqual(clock.pins[0].pin_number, "17")
        self.assertIn(["CLK1.OUT", "U1.CLK"], [n["pins"] for n in report.reconstructed_nets])
        self.sch.components["CLK1"].properties["FREQ"] = "4Hz"
        with self.assertRaisesRegex(ValueError, "CLK1.FREQ"):
            check_project(self.path, self.sch)

    def test_multiple_clocks_and_unit_b(self):
        self.sch.components["U2"].part = "B"
        self.sch.add("OSC2", "DCLOCK", properties={"freq": "0.5Hz"})
        self.sch.add("R1", "RES")
        self.sch.connect("OSC2.OUT", "R1.1")
        self.build()
        self.assertEqual(check_project(self.path, self.sch)["property_count"], 2)
        self.assertIn(b"{WIDTH=1.000}\n", self.dsn)
        self.assertIn(b"U2:B", self.cdb)
        self.corrupt(self.dsn.index(b"M37B34901"), b"M37B34900")
        with self.assertRaisesRegex(IncompleteReadback, "DCLOCK.*ID"):
            check_project(self.path, self.sch)
        self.corrupt(self.dsn.index(b"OSC2 ("), b"CLK1")
        with self.assertRaisesRegex(ValueError, "重复位号 CLK1"):
            check_project(self.path, self.sch)

    def test_reject_malformed_generator(self):
        self.build()
        start = self.dsn.index(b"M37B34900") - 16
        props = self.dsn.index(b"{INIT=LOW}")
        end = self.dsn.index(b"{HIDDENPROPS=TRUE}\n") + len(b"{HIDDENPROPS=TRUE}\n")
        for pos, new in (
            (start + 9, b"\x01"), (start + 11, b"\x01"), (start + 13, b"\0"),
            (start + 15, b"\xff"), (self.dsn.index(b"$DCLOCK0"), b"$DCLOCK1"),
            (self.dsn.index(b"GENERATOR LABEL"), b"X"), (self.dsn.index(b"CLK1 ("), b"CLK:"),
            (self.dsn.index(b"2Hz)"), b"4Hz"), (props - 4, b"\xff" * 4),
            (props, b"{INIT=BAD}"), (self.dsn.index(b"COUNT=-1"), b"START=-1"),
            (self.dsn.index(b"WIDTH=0.250"), b"WIDTH=0.500"),
            (end, b"\x01"), (end + 1, b"\0"), (end + 6, b"\x01"),
            (end + 11, b"\x05"), (end + 15, b"\xee"),
        ):
            with self.subTest(offset=pos):
                self.corrupt(pos, new)
                with self.assertRaisesRegex(IncompleteReadback, r"@ \d+|offset \d+"):
                    check_project(self.path, self.sch)

    def test_truncated_generator_does_not_consume_master_sheet(self):
        self.build()
        start = self.dsn.index(b"M37B34900") - 16
        tail = self.dsn.index(b"{HIDDENPROPS=TRUE}\n") + len(b"{HIDDENPROPS=TRUE}\n")
        root = self.dsn.index(b"ISIS CIRCUIT FILE")
        master = self.dsn.index(b"ISIS CIRCUIT FILE", root + 20)
        directory = struct.unpack_from("<I", self.dsn, root - 4)[0]
        for cut in (start + 1, start + 24, start + 32, tail - 5, tail + 4, tail + 13):
            with self.subTest(cut=cut):
                # 缩短根图并同步平移目录，保留有效 Master Sheet 和 ZIP 校验值。
                new_master = cut + 1
                offsets = builder.DsnBuilder._patch_tail_sheet_offsets(
                    self.dsn[directory:], root, master, root, new_master)
                new_directory = directory - master + new_master
                dsn = (self.dsn[:root - 4] + struct.pack("<I", new_directory)
                       + self.dsn[root:cut] + b"\xff" + self.dsn[master:directory] + offsets)
                with zipfile.ZipFile(self.path, "w") as archive:
                    archive.writestr("ROOT.DSN", dsn)
                    archive.writestr("ROOT.CDB", self.cdb)
                with self.assertRaisesRegex(IncompleteReadback, r"DCLOCK.*@ \d+"):
                    check_project(self.path, self.sch)

    def test_incomplete_library_is_not_accepted(self):
        self.build()
        for device in ("DCLOCK", "74LS10"):
            def scan(name):
                fp = CounterLibrary().scan_device(name)
                if name == device == "DCLOCK":
                    fp.pins[0].name = "OTHER"
                if name == device == "74LS10":
                    del fp.subpart_pins["A"]["Y"]
                return fp

            with self.subTest(device=device), patch.object(self.sch.scanner, "scan_device", scan):
                with self.assertRaisesRegex(IncompleteReadback, rf"{device}.*@ \d+"):
                    check_project(self.path, self.sch)

    def test_no_package_and_default_frequency(self):
        self.sch.components["U2"].properties["PACKAGE"] = "NULL"
        self.sch.components["CLK1"].properties.clear()
        self.build()
        self.assertIn(b"U2:A", self.dsn)
        self.assertNotIn(b"U2:A", self.cdb)
        self.assertIn(b"CLK1 (1Hz)", self.dsn)
        self.assertIn(b"{WIDTH=0.500}\n", self.dsn)
        check_project(self.path, self.sch)

    def test_generator_pointer_must_bind_its_own_endpoint(self):
        self.build()
        ptr = self.dsn.index(b"{HIDDENPROPS=TRUE}\n") + len(b"{HIDDENPROPS=TRUE}\n") + 2
        other = self.dsn.index(b"\x00" + builder.WIRE_STYLE_HEADER)
        for value in (0, 0xFFFFFFFF, other):
            with self.subTest(pointer=value):
                self.corrupt(ptr, struct.pack("<I", value))
                with self.assertRaisesRegex(ValueError, "CLK1.OUT.*导线指针"):
                    check_project(self.path, self.sch)

    def test_unit_suffix_pin_number_and_package_index(self):
        self.build()
        self.corrupt(self.dsn.index(b"U2:A"), b"U2:D")
        with self.assertRaisesRegex(IncompleteReadback, "U2:D"):
            check_project(self.path, self.sch)
        pin = self.cdb.index(b"\x01Y\x0212")
        for pos, new in ((self.cdb.index(b"U2:A"), b"U2:B"), (pin + 3, b"11"), (pin + 5 + 8, b"\1")):
            with self.subTest(offset=pos):
                self.corrupt(pos, new, cdb=True)
                with self.assertRaisesRegex(ValueError, "ROOT.CDB.*U2"):
                    check_project(self.path, self.sch)

    def test_invalid_requests_are_rejected_before_writing(self):
        for freq in ("0Hz", "-2Hz", "2kHz", "2Hz junk", "3Hz", "1000Hz"):
            with self.subTest(freq=freq):
                self.sch.components["CLK1"].properties["FREQ"] = freq
                with self.assertRaisesRegex(ValueError, "DCLOCK FREQ"):
                    self.build()
        for ref, field, value, message in (
            ("CLK1", "rotation", 90, "旋转"), ("CLK1", "part", "B", "子件"),
            ("CLK1", "properties", {"WIDTH": "0.250"}, "仅支持 FREQ"),
            ("U2", "properties", {"subpart": "B"}, "SUBPART"), ("U2", "part", "D", "子件"),
        ):
            with self.subTest(field=field, value=value):
                self.sch = dclock_counter()
                setattr(self.sch.components[ref], field, value)
                with self.assertRaisesRegex(ValueError, message):
                    self.build()
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
