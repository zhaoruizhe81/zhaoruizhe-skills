"""J1 · L293D 封装、显式供电与 8.17 旧工程的严格回读。"""

from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from test_power_models import device_record
from core.lib_scanner import DEFAULT_LIB_DIR, EXPLICIT_POWER_PINS, ProteusLibScanner
from core.project_inspector import EmbeddedScanner, EmbeddedSheet, IncompleteInspection, ProteusProjectInspector
from core.schematic import Schematic
from proteus_compose.cli import main
from proteus_compose.injection import _read
from proteus_compose.pipeline import ROOT


JOINT = ROOT / "build/stm32f401/joint-servo"
PROJECT = JOINT / "base/Servo.pdsprj"
# 按焊盘 1..N 独立列出，包含共用的全部地脚。
PADS = {
    "DIL16": "EN1 IN1 OUT1 GND GND OUT2 IN2 VS EN2 IN3 OUT3 GND GND OUT4 IN4 VSS",
    "SO20W": "EN1 IN1 OUT1 GND GND GND GND OUT2 IN2 VS EN2 IN3 OUT3 GND GND GND GND OUT4 IN4 VSS",
}


class JointPowerTests(unittest.TestCase):
    def check_packages(self, scanner):
        default = scanner.scan_device("L293D")
        self.assertEqual(default.package, "DIL16")
        self.assertIs(scanner.scan_device("l293d", "DIL16"), default)
        for package, pads in PADS.items():
            with self.subTest(package=package):
                fp = scanner.scan_device("L293D", package)
                self.assertEqual(fp.package, package)
                self.assertEqual(len(fp.visible_pins()), 13)
                self.assertEqual(fp.hidden_power_pins, {})
                self.assertEqual({p.name for p in fp.pins if p.pin_type == 7}, {"VS", "VSS", "GND"})
                for index, name in enumerate(pads.split(), 1):
                    self.assertIs(fp.get_pin(str(index)), fp.get_pin(name))
                ground = tuple(str(i) for i, name in enumerate(pads.split(), 1) if name == "GND")
                self.assertEqual(fp.package_pins["GND"], ground)
                self.assertEqual(fp.get_pin("GND").number, "4")
                with self.assertRaises(KeyError):
                    fp.get_pin("4,5,6,7,17,16,15,14")
        sch = Schematic("bridge", scanner=scanner)
        sch.add("U2", "L293D", properties={"package": "so20w"})
        self.assertEqual([p.pin for p in sch.connect("U2.10", "U2.20").pins], ["VS", "VSS"])

    @unittest.skipUnless(Path(DEFAULT_LIB_DIR, "SYSTEM.LIB").is_file(), "Proteus library unavailable")
    def test_real_library_packages(self):
        self.check_packages(ProteusLibScanner())

    def test_packages_from_original_device_record(self):
        with ZipFile(PROJECT) as archive:
            dsn = archive.read("ROOT.DSN")
        scanner = ProteusLibScanner(str(ROOT / "tests"))
        scanner._name_to_lib["L293D"] = "TEST.LIB"
        scanner._dev_lib_indexes["TEST.LIB"] = EmbeddedScanner(dsn)._offsets
        scanner._dev_lib_bytes["TEST.LIB"] = dsn
        self.check_packages(scanner)

    def test_flags_are_specific_to_each_model_and_pin(self):
        scanner = ProteusLibScanner(str(ROOT / "tests"))
        for model, name, flag in [("L293D", "VS", 6), ("L293D", "VSS", 6), ("L293D", "GND", 110),
                                  ("L293D", "VS", 0), ("L293D", "VCC", 110), ("L293", "VS", 110),
                                  ("L293", "GND", 6), ("OLED12864I2C", "GND", 6)]:
            with self.subTest(model=model, pin=name, flag=flag):
                blob = device_record([(name, 7, flag, 0, 1, 2700)])
                fp = scanner._parse_device_entry(model, "TEST.LIB", blob, 0, {})
                self.assertTrue(fp.get_pin(name).hidden)
                self.assertEqual(fp.hidden_power_pins, {name: "1"})

    def test_hidden_power_rejects_wiring_and_strict_readback(self):
        with ZipFile(PROJECT) as archive:
            dsn = archive.read("ROOT.DSN")
        sch = Schematic("hidden", scanner=EmbeddedScanner(dsn))
        fp = sch.add("U3", "24C02B").footprint
        self.assertEqual(fp.hidden_power_pins, {"GND": "4", "VCC": "8"})
        for name in ("GND", "VCC", "4", "8"):
            with self.subTest(pin=name), self.assertRaisesRegex(ValueError, "隐藏引脚 U3"):
                sch.connect(f"U3.{name}", "U3.WP")
        self.assertFalse(sch.nets)
        with patch.dict(EXPLICIT_POWER_PINS["L293D"], {"GND": 110}):
            with self.assertRaisesRegex(ValueError, "U2 隐藏引脚存在导线指针"):
                _read(PROJECT)

    def test_legacy_numbers_and_supply_rails(self):
        data, _ = _read(PROJECT)
        bridge = next(c for c in data["components"] if c["ref"] == "U2")
        pins = {p["name"]: p for p in bridge["pins"]}
        self.assertEqual((pins["OUT2"]["number"], pins["OUT2"]["cdbNumber"]), ("6", "8"))
        self.assertEqual(pins["GND"]["pads"], ["4", "5", "12", "13"])
        self.assertEqual(pins["GND"]["cdbNumber"], "4,5,6,7,17,16,15,14")
        rails = {n["id"]: n["rail"] for n in data["nets"]}
        for name, rail in (("VS", "+5V"), ("VSS", "+5V"), ("GND", "GND")):
            pin = pins[name]
            self.assertTrue(pin["wireOffset"])
            self.assertEqual((pin["role"], pin["type"], rails[pin["net"]]), ("visible", "POWER", rail))

    def test_legacy_dsn_and_cdb_must_match_all_original_slots(self):
        with ZipFile(PROJECT) as archive:
            dsn, cdb = archive.read("ROOT.DSN"), archive.read("ROOT.CDB")
        scanner = EmbeddedScanner(dsn)
        reader = ProteusProjectInspector(scanner)
        sheet = EmbeddedSheet()
        reader._parse_sheet(dsn, True, embedded=sheet)
        instances, records = reader.read_cdb(cdb)
        row = next(i for i in instances if i["ref"] == "U2")
        bridge = next(c for c in sheet.components if c.ref == "U2")
        original = row["pins"]
        for wrong in (original[:-1] + [("GND", "4")], [(p.pin_name, p.pin_number) for p in bridge.pins]):
            row["pins"] = wrong
            with self.assertRaisesRegex(ValueError, "ROOT.CDB 引脚不符: U2"):
                reader.check_cdb_records(instances, records, sheet.components, embedded=scanner)
        # 仅扰动内存中的一个原始槽位，不能将未知旧编号当作该版库记录。
        index = dsn.index(b"OUT2\x008\0", scanner._offsets["L293D"]) + len(b"OUT2\0")
        bad = dsn[:index] + b"7" + dsn[index + 1:]
        with self.assertRaisesRegex(IncompleteInspection, "U2 .*嵌入 DEVICE 槽位 .*OUT2"):
            ProteusProjectInspector(EmbeddedScanner(bad))._parse_sheet(bad, True, embedded=EmbeddedSheet())

    def test_replay_original_callbacks_byte_for_byte(self):
        capture = JOINT / "capture"
        with TemporaryDirectory() as tmp, redirect_stdout(StringIO()) as output:
            out = Path(tmp) / "replay"
            code = main(["wave", str(PROJECT), "--plan", str(JOINT / "wave.json"),
                         "--replay", str(capture), "-o", str(out)])
            report = json.loads(output.getvalue())
            self.assertEqual(code, 0, report.get("error"))
            self.assertEqual(set(report["binding"]["raw"]), {"group-00.raw", "group-01.raw"})
            for key in ("readback", "sdfComparison", "waveform"):
                self.assertEqual(report["checks"][key], "pass")
            self.assertEqual(report["checks"]["function"], "untested")
            self.assertEqual((out / "wave.vcd").read_bytes(), (capture / "wave.vcd").read_bytes())
