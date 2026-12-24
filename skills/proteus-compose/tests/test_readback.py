"""离线走实际 DsnBuilder 和回读器，只有库、模板和走线路径由测试构造。"""

import json
import struct
import sys
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "vendor/proteus-auto")]

import circuit_kit as kit
from core import dsn_builder as builder
from core.lib_scanner import DeviceFootprint, PinInfo
from core.models import PinRef, RoutedNet, RoutingResult
from core.project_inspector import ProteusProjectInspector
from core.schematic import Schematic
from proteus_compose.readback import IncompleteReadback, check_project


class Scanner:
    def scan_device(self, device):
        names = {
            "AT89C51": ["XTAL1", "VCC", "XTAL2", "RST", "$EA$", "GND", "P2.0", "P2.1"]
            + [f"P{p}.{i}/ALT" for p in (1, 3) for i in range(8)],
            "LED-GREEN": ["A", "K"], "LED-RED": ["A", "K"],
            "POWER": ["POWER"], "GROUND": ["GROUND"],
        }.get(device, ["1", "2"])
        kind = "terminal" if device in ("POWER", "GROUND") else "component"
        pins = [PinInfo(name, str(i), 0, "PASSIVE", name in ("VCC", "GND"),
                        (i, 0), "U", "$PINDEFAULT", 1, (i, 1))
                for i, name in enumerate(names, 1)]
        return DeviceFootprint(device, "test", "", kind, (0, 0, 1, 1), pins)


def library_record(scanner, device):
    defaults = {"AT89C51": "{PACKAGE=DIL40}\n{CLOCK=0}\n{PROGRAM=}\n",
                "RES": "{PACKAGE=RES40}\n{VALUE=1k}\n"}
    return device, 1, struct.pack("<I", 4), None, defaults.get(device, ""), int(device.startswith("LED"))


def circuit(ohms="220"):
    sch = Schematic("e1_key", scanner=Scanner())
    mcu = kit.add_minimal_system(sch, program="e1_key.hex")
    kit.add_keys(sch, mcu)
    kit.add_led_bar(sch, mcu, res_value=ohms)
    return sch


def route(sch):
    # 每脚独占一列，每网独占一排。三端网包含一个独立的 T 形结点。
    for i, inst in enumerate(sch.components.values()):
        inst.pos = (i * 25, 0)
    sch.routing = RoutingResult()
    for y, net in enumerate(sch.nets, 3):
        tips = sorted(sch.components[p.ref].pin_world_info(p.pin)[2] for p in net.pins)
        lines = [[tip, (tip[0], y)] for tip in tips]
        lines.append([(tips[0][0], y), (tips[-1][0], y)])
        sch.routing.routed_nets[net.name] = RoutedNet(net.name, lines, pin_tips=tips)


class ReadbackTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "test project.pdsprj"
        self.expected = circuit()
        # 空 DTF 只提供两张表和空根图。第二张图及目录由真实合成器产生。
        prefix = b"\xfe\xff\0\xfe\xff\0"
        sheet = b"ISIS CIRCUIT FILE" + bytes(18) + b"OBJECT DATA\0\xff"
        dtf = self.root / "DATA/TEMPLATES/DEFAULT.DTF"
        dtf.parent.mkdir(parents=True)
        dtf.write_bytes(prefix + struct.pack("<I", len(prefix) + 4 + len(sheet)) + sheet + bytes(24))

    def build(self, sch=None, suffix=b"", pin_branch=False):
        sch = sch or circuit()
        route(sch)
        if pin_branch:
            first = next(iter(sch.routing.routed_nets.values()))
            first.polylines = [first.pin_tips]
        writer = builder.DsnBuilder(template_pdsprj=None, lib_dir=self.root)
        serialize = writer._serialize_sheet_objects_two_pass
        with (patch.object(builder, "discover_proteus_home", return_value=self.root),
              patch.object(builder, "_extract_raw_device_from_lib", library_record),
              patch.object(writer, "_serialize_sheet_objects_two_pass",
                           side_effect=lambda **kwargs: serialize(**kwargs) + suffix)):
            writer.build_pdsprj(sch, self.path)

    def test_roundtrip_and_revision(self):
        for value in ("220", "330"):
            self.build(circuit(value))
            result = check_project(self.path, circuit(value))
            json.dumps(result)
            self.assertEqual(result["component_count"], 28)
            self.assertEqual(result["terminal_count"], 19)
            self.assertEqual(result["property_count"], 18)
            self.assertEqual(result["signal_net_count"], 22)
            self.assertEqual(result["power_pin_count"], 13)
            self.assertEqual(result["ground_pin_count"], 7)
            self.assertEqual(result["junction_count"], 7)
        with self.assertRaises(ValueError) as error:
            check_project(self.path, self.expected)
        for i in range(1, 9):
            self.assertIn(f"R{i}.VALUE", str(error.exception))
        self.assertNotIn("R9.VALUE", str(error.exception))

    def test_native_passive_value_has_no_shadow_property(self):
        self.build()
        with zipfile.ZipFile(self.path) as archive:
            for name in ('ROOT.DSN', 'ROOT.CDB'):
                data = archive.read(name)
                self.assertNotIn(b'{VALUE=220}', data)
                self.assertNotIn(b'{VALUE=1k}', data)
                self.assertEqual(data.count(b'\x03220'), 8)

    def test_label_threshold_and_pin_branch(self):
        base = len("{PACKAGE=DIL40}\n{CLOCK=12000000}\n{PROGRAM=}\n")
        for length in (50, 51):
            with self.subTest(length=length):
                sch = circuit()
                sch.components["U1"].properties["PROGRAM"] = "a" * (length - base - 4) + ".hex"
                self.build(sch, pin_branch=True)
                self.assertEqual(check_project(self.path, sch)["junction_count"], 7)
                with self.assertRaisesRegex(ValueError, "U1.PROGRAM"):
                    check_project(self.path, self.expected)

    def test_rebuilt_counterexamples(self):
        swapped = circuit()
        for net in swapped.nets:
            for i, p in enumerate(net.pins):
                if p.ref == "U1" and p.pin in ("P1.0/ALT", "P1.1/ALT"):
                    net.pins[i] = PinRef("U1", "P1.1/ALT" if p.pin == "P1.0/ALT" else "P1.0/ALT")
        missing = circuit()
        del missing.components["C2"]
        for net in missing.nets:
            net.pins = [p for p in net.pins if p.ref != "C2"]
        power, ground, extra, model, program = (circuit() for _ in range(5))
        power.tie_power("U1.P2.0", ref="EXTRA_PWR")
        ground.tie_ground("U1.P2.0", ref="EXTRA_GND")
        extra.connect("U1.P2.0", "U1.P2.1")
        model.components["LED1"].device = "LED-RED"
        program.components["U1"].properties["PROGRAM"] = "other.hex"
        for bad, message in (
            (swapped, r"U1.P1.0/ALT.*U1.P1.1/ALT"), (missing, "缺少器件 C2"),
            (power, "额外接入 POWER: U1.P2.0"), (ground, "额外接入 GROUND: U1.P2.0"),
            (extra, "额外信号连接.*P2.1"), (model, "LED1.*LED-RED"), (program, "U1.PROGRAM"),
        ):
            with self.subTest(case=message):
                self.build(bad)
                with self.assertRaisesRegex(ValueError, message):
                    check_project(self.path, self.expected)

    def test_unknown_and_early_stop_even_after_last_wire(self):
        for suffix in (b"\xee", b"\xff", b"\x01"):
            with self.subTest(suffix=suffix):
                self.build(suffix=suffix)
                with self.assertRaisesRegex(IncompleteReadback, r"@ \d+|offset \d+"):
                    check_project(self.path, self.expected)
        self.build(suffix=b"\xee")
        legacy = ProteusProjectInspector(self.expected.scanner).inspect_pdsprj(self.path, self.expected)
        self.assertEqual(legacy.issues, [])

    def test_unreferenced_wire_and_invalid_junction_pointer(self):
        wire = b"\x00" + builder.WIRE_STYLE_HEADER + struct.pack("<Hiiii", 2, 0, 0, 254000, 0)
        node = b"\x01" + struct.pack("<iiIIII", 0, 0, 1, 2, 0, 0)
        for suffix in (wire, node):
            with self.subTest(suffix=suffix):
                self.build(suffix=suffix)
                with self.assertRaisesRegex(ValueError, "导线.*@"):
                    check_project(self.path, self.expected)

    def test_scan_failure_and_missing_pins(self):
        self.build()
        for name in ("CAP", "GROUND", "POWER", "AT89C51"):
            def scan(device):
                fp = Scanner().scan_device(device)
                if device == name:
                    if device == "AT89C51":
                        fp.pins.pop()
                    else:
                        raise KeyError(device)
                return fp

            with self.subTest(name=name), patch.object(self.expected.scanner, "scan_device", scan):
                with self.assertRaisesRegex(IncompleteReadback, rf"{name}.*@ \d+"):
                    check_project(self.path, self.expected)

    def test_never_writes_diagnostics(self):
        bad = circuit()
        bad.connect("U1.P2.0", "U1.P2.1")
        self.build(bad)
        self.path.with_suffix(".png").write_bytes(b"original")
        before = {p: p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        with self.assertRaisesRegex(ValueError, "额外信号"):
            check_project(self.path, self.expected)
        self.assertEqual({p: p.read_bytes() for p in self.root.iterdir() if p.is_file()}, before)

    def test_zip_and_cdb(self):
        self.path.write_bytes(b"broken")
        with self.assertRaisesRegex(ValueError, "ZIP"):
            check_project(self.path, self.expected)
        self.build()
        with zipfile.ZipFile(self.path) as zf:
            dsn, cdb = zf.read("ROOT.DSN"), zf.read("ROOT.CDB")
        for content in (None, b"", cdb[:-1]):
            with zipfile.ZipFile(self.path, "w") as zf:
                zf.writestr("ROOT.DSN", dsn)
                if content is not None:
                    zf.writestr("ROOT.CDB", content)
            with self.assertRaisesRegex(ValueError, "ROOT.CDB"):
                check_project(self.path, self.expected)

    def test_duplicate_and_bad_crc_in_other_member(self):
        self.build()
        with zipfile.ZipFile(self.path, "a") as zf:
            zf.writestr("unrelated.txt", b"crc-check-sentinel")
        with self.path.open("r+b") as stream:
            stream.seek(stream.read().index(b"crc-check-sentinel"))
            stream.write(b"X")
        with self.assertRaisesRegex(ValueError, "unrelated.txt"):
            check_project(self.path, self.expected)
        self.build()
        with warnings.catch_warnings(), zipfile.ZipFile(self.path, "a") as zf:
            warnings.simplefilter("ignore", UserWarning)
            zf.writestr("ROOT.CDB", b"duplicate")
        with self.assertRaisesRegex(ValueError, "重复"):
            check_project(self.path, self.expected)


if __name__ == "__main__":
    unittest.main()
