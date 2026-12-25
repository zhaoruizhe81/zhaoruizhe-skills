"""Regression for explicit model supplies, properties, and configurable routing."""

import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_circuit import PinTable, example
from core import dsn_builder
from core.autorouter import GridAutorouter
from core.lib_scanner import DEFAULT_LIB_DIR, GRID_UNIT, ProteusLibScanner
from core.schematic import Schematic
from proteus_compose.circuit import build_circuit
from proteus_compose.erc import check
from proteus_compose.manifest import load_manifest
from proteus_compose.readback import check_project
from proteus_compose.snapshots import electrical, scene


OLED = "OLED12864I2C"
SERVO = "MOTOR-PWMSERVO"


def device_record(pins, props="", *, pinout="", numbered=True):
    blob = bytearray(28)
    struct.pack_into("<HHIII", blob, 8, len(pins), 1, 0, 12, 0)
    for number, (name, kind, flags, x, y, angle) in enumerate(pins, 1):
        blob += struct.pack("<BBHiihH", kind, flags, 0, int(x * GRID_UNIT), int(y * GRID_UNIT), angle, 0)
        blob += f"$PINDEFAULT\0{name}\0{number if numbered else ''}\0".encode()
    props_pos = len(blob)
    pinout_line = f"PINOUT={pinout}\n" if pinout else ""
    text = f"{{*DEVICE}}\n{pinout_line}{{*COMPONENT}}\n{props}\0".encode()
    blob += struct.pack("<I", len(text)) + text
    struct.pack_into("<II", blob, 0, len(blob), props_pos)
    return blob


def write_library(root):
    supplies = [("GND", 7, 14, 0, -1, 900), ("VCC", 7, 14, 0, 1, 2700)]
    signals = [("SCL", 0, 14, -1, 0.5, 0), ("SDA", 0, 14, -1, -0.5, 0)]
    legacy = [("VCC", 7, 14, 0, 1, 2700), ("GND", 7, 12, 0, -1, 900), *signals]
    hidden = [supplies[0], ("VCC", 7, 12, 0, 1, 2700), *signals]
    servo = [("CTRL", 0, 10, -1, 0, 0), ("VCC", 7, 10, 0, 1, 2700), ("GND", 7, 10, 0, -1, 900)]
    pinout = b"*PINOUT DISPLAY\nPP (GND) = 1\nPP (VCC) = 2\n\0"
    records = {
        OLED: device_record([*supplies, *signals], "{MODEL=OLEDTEST}", pinout="DISPLAY"),
        SERVO: device_record(servo, "{MODEL=SERVOTEST}\n{PW_MIN=1m}\n{PW_MAX=2m}", numbered=False),
        "LEGACY": device_record(legacy),
        "[DISPLAY]": struct.pack("<I", len(pinout) + 4) + pinout,
        "UNLIT": device_record(hidden),
    }
    data = bytearray(32 + len(records) * 80)
    data[:14] = b"DEVICE LIBRARY"
    struct.pack_into("<IIII", data, 16, 1, len(records), len(records), 0)
    for i, (name, record) in enumerate(records.items()):
        offset = 32 + i * 80
        data[offset:offset + len(name)] = name.encode()
        struct.pack_into("<II", data, offset + 64, len(data), 1)
        data += record
    (root / "MODELS.LIB").write_bytes(data)
    (root / "SYSTEM.LIB").touch()


def board():
    return dict(schemaVersion=2, name="models", layout={"stubLengthGrids": 2}, components=[
        dict(ref="DS1", device=OLED, at=[0, 0]),
        dict(ref="M1", device=SERVO, at=[20, 0], properties={"pw_min": "0.5m", "PW_MAX": "2.5m"}),
    ], nets=[["VCC", "DS1.2"], ["GND", "DS1.GND"], ["VCC", "M1.VCC"], ["GND", "M1.GND"]])


class PowerModelTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        write_library(self.root)
        self.scanner = ProteusLibScanner(str(self.root))

    def expand(self, manifest):
        path = self.root / "manifest.json"
        path.write_text(json.dumps(manifest))
        with patch("core.schematic.ProteusLibScanner", return_value=self.scanner):
            return build_circuit(load_manifest(path))

    def test_scanner_keeps_visible_supply_pin_type_and_hides_unverified_pins(self):
        for device in (OLED, SERVO):
            with self.subTest(device=device):
                fp = self.scanner.scan_device(device)
                self.assertEqual({p.name for p in fp.visible_pins() if p.pin_type_name == "POWER"}, {"VCC", "GND"})
                self.assertTrue({"VCC", "GND"}.isdisjoint(fp.hidden_power_pins))
                self.assertIs(fp, self.scanner.scan_device(device.lower()))
        self.assertIs(self.scanner.scan_device(OLED).get_pin("2"), self.scanner.scan_device(OLED).get_pin("vcc"))
        self.assertEqual(self.scanner.scan_device(SERVO).get_pin("VCC").number, "")
        self.assertEqual(self.scanner.scan_device("LEGACY").hidden_power_pins, {"VCC": "1", "GND": "2"})
        sch = Schematic("hidden", scanner=self.scanner)
        sch.add("U1", "LEGACY")
        for pin in ("VCC", "GND", "2"):
            with self.subTest(pin=pin), self.assertRaisesRegex(ValueError, "隐藏引脚 U1"):
                sch.connect(f"U1.{pin}", "U1.SCL")
        self.assertEqual(sch.nets, [])
        with patch.object(self.scanner, "_name_to_lib", {OLED: "MODELS.LIB"}), patch.dict(
            self.scanner._dev_lib_indexes["MODELS.LIB"], {OLED: self.scanner._dev_lib_indexes["MODELS.LIB"]["UNLIT"]}
        ), patch.dict(self.scanner._footprint_cache, clear=True):
            self.assertTrue(self.scanner.scan_device(OLED).get_pin("VCC").hidden)

    def test_supply_erc_accepts_wiring_and_reports_missing_wrong_and_hidden_pins(self):
        data = board()
        sch, origins = self.expand(data)
        snapshot = electrical(data, sch, origins)
        result = check(snapshot)
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["coverage"]["rules"]["MODEL.SUPPLY"], {"pass": 4})
        self.assertEqual(snapshot["components"]["DS1"]["pins"]["VCC"]["net"], "VCC")
        data["nets"] = [["GND", "DS1.2"], ["VCC", "M1.GND"], ["M1.VCC", "DS1.SCL"]]
        bad = check(electrical(data, *self.expand(data)))
        self.assertEqual(bad["status"], "fail")
        self.assertEqual({issue["pins"][0]: issue["evidence"]["actual"] for issue in bad["issues"]
                          if issue["rule"] == "MODEL.SUPPLY"},
                         {"DS1.VCC": "GND", "DS1.GND": None, "M1.VCC": None, "M1.GND": "VCC"})
        snapshot["components"]["DS1"]["pins"]["VCC"]["hidden"] = True
        [issue] = [i for i in check(snapshot)["issues"] if i["rule"] == "MODEL.SUPPLY"]
        self.assertEqual((issue["pins"], issue["origin"], issue["evidence"]["visible"]),
                         (["DS1.VCC"], "/components/0", False))

    def test_routing_uses_configured_stub_and_keeps_default(self):
        data = board()
        sch, origins = self.expand(data)
        with patch("core.schematic.GridAutorouter", wraps=GridAutorouter) as router:
            routing = sch.layout_and_route()
            self.assertEqual(router.call_args.kwargs["stub_len_grids"], 2)
        self.assertEqual(len(routing.routed_nets), 4)
        self.assertEqual(len(scene(electrical(data, sch, origins), sch)["routes"]), 4)

        del data["layout"]
        sch, _ = self.expand(data)
        sch.layout_and_route()
        default = GridAutorouter(sch.components, sch.nets)
        longer = GridAutorouter(sch.components, sch.nets, stub_len_grids=2)
        self.assertEqual(sch.stub_len_grids, 1)
        ep = ("DS1", "VCC")
        self.assertEqual(len(default.all_pin_stubs[ep]), 3)
        self.assertEqual(len(longer.all_pin_stubs[ep]), 5)
        self.assertTrue(longer.body_blocked <= default.body_blocked)

    def test_longer_stub_clears_its_own_component_edge(self):
        sch = Schematic("tap", scanner=self.scanner)
        source = sch.add("DS1", OLED, at=(0, 0))
        source.footprint.bbox = (-1, -1, 0, 3.6)
        sch.add("U1", "LEGACY", at=(15, 12))
        sch.connect("DS1.VCC", "U1.SCL", net_name="tap")
        ep = ("DS1", "VCC")
        default = GridAutorouter(sch.components, sch.nets)
        longer = GridAutorouter(sch.components, sch.nets, stub_len_grids=2)
        self.assertIn((0, 9), default.body_blocked)
        self.assertNotIn((0, 9), longer.body_blocked)
        self.assertEqual(longer._effective_stub(ep, set(), {}, "tap"), longer.all_pin_stubs[ep])
        self.assertIn("tap", longer.route_all().routed_nets)

    def test_longer_stub_stops_at_adjacent_component(self):
        sch = Schematic("clearance", scanner=self.scanner)
        sch.add("DS1", OLED, at=(0, 0))
        sch.add("U1", "LEGACY", at=(0, 5.5))
        router = GridAutorouter(sch.components, [], stub_len_grids=2)
        ep = ("DS1", "VCC")
        self.assertEqual(router.all_pin_stubs[ep], [(0, y) for y in range(6, 11)])
        self.assertIn((0, 8), router.body_blocked)
        self.assertEqual(router._effective_stub(ep, set(), {}, "power"), [(0, 6), (0, 7)])

    def test_layout_validation_both_versions(self):
        path = self.root / "manifest.json"
        for data in (example(), board()):
            for value in (False, "2", 0.5, 1.25, 16.5, float("nan"), float("inf")):
                with self.subTest(version=data["schemaVersion"], value=value), self.assertRaisesRegex(
                    ValueError, "/layout/stubLengthGrids"
                ):
                    path.write_text(json.dumps(dict(data, layout={"stubLengthGrids": value})))
                    load_manifest(path)
            for value in (1, 1.5, 2):
                current = dict(data, layout={"stubLengthGrids": value})
                path.write_text(json.dumps(current))
                self.assertEqual(load_manifest(path), current)
        data = example()
        with patch("core.schematic.ProteusLibScanner", PinTable):
            self.assertEqual(build_circuit(data)[0].stub_len_grids, 1)
            self.assertEqual(build_circuit(dict(data, layout={"stubLengthGrids": 2}))[0].stub_len_grids, 2)

    def test_active_model_properties_survive_strict_dsn_and_cdb_readback(self):
        sch, _ = self.expand(board())
        sch.layout_and_route()
        prefix = b"\xfe\xff\0\xfe\xff\0"
        sheet = b"ISIS CIRCUIT FILE" + bytes(18) + b"OBJECT DATA\0\xff"
        template = self.root / "DATA/TEMPLATES/DEFAULT.DTF"
        template.parent.mkdir(parents=True)
        template.write_bytes(prefix + struct.pack("<I", len(prefix) + 4 + len(sheet)) + sheet + bytes(24))
        path = self.root / "models.pdsprj"
        with patch.object(dsn_builder, "discover_proteus_home", return_value=self.root):
            dsn_builder.DsnBuilder(template_pdsprj=None, lib_dir=self.root).build_pdsprj(sch, path)
        report = check_project(path, sch)
        self.assertEqual((report["power_pin_count"], report["ground_pin_count"], report["property_count"]), (2, 2, 2))
        with ZipFile(path) as archive:
            dsn, cdb = archive.read("ROOT.DSN"), archive.read("ROOT.CDB")
        self.assertIn(b"{PW_MIN=0.5m}\n{PW_MAX=2.5m}", dsn)
        self.assertIn(b"{MODEL=OLEDTEST}", cdb)
        self.assertNotIn(b"{PACKAGE=", cdb)
        sch.components["M1"].properties["PW_MAX"] = "2m"
        with self.assertRaisesRegex(ValueError, r"M1\.PW_MAX"):
            check_project(path, sch)

    @unittest.skipUnless(Path(DEFAULT_LIB_DIR, "SYSTEM.LIB").is_file(), "Proteus library unavailable")
    def test_real_library_supplies_when_installed(self):
        scanner = ProteusLibScanner()
        for device in (OLED, SERVO):
            with self.subTest(device=device):
                fp = scanner.scan_device(device)
                self.assertTrue({"VCC", "GND"} <= {p.name for p in fp.visible_pins()})
                self.assertTrue({"VCC", "GND"}.isdisjoint(fp.hidden_power_pins))
                self.assertEqual(tuple(fp.get_pin(p).number for p in ("VCC", "GND")),
                                 ("2", "1") if device == OLED else ("", ""))
