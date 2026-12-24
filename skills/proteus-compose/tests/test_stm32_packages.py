"""STM1.1 封装表、符号几何与接线。设置 PROTEUS_HOME 后额外逐脚核对真库。"""

import json
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor/proteus-auto"))

from core.lib_scanner import DEFAULT_LIB_DIR, ProteusLibScanner
from core.schematic import Schematic

DEVICE = "STM32F103C8"
QFP = "QFP50P900X900X160-48"
QFN = "QFN50P700X700X60-49"

# 缩小的合成符号。故意让两个封装的脚号、引出状态均不同，且符号旧脚号有冲突。
SYMBOL = [("VDD", 6), ("VSS", 33), ("PC0", 8), ("PA0-WKUP", 14),
          ("PD2", 54), ("PC13_RTC", 51), ("VDDA", 9), ("VSSA", 8)]
TABLES = f"""{{*COMPONENT}}
{{PACKAGE={QFN}}}
*PINOUT {QFN}
{{ELEMENTS=1}}
{{PIN PC0 = 2}}
{{PIN PD2 = 3}}
{{PIN PC13_RTC = *}}
{{PIN PA0-WKUP = 11}}
{{PIN VDD = 12/13}}
{{PIN VSS = 14}}
{{PIN VDDA = 8}}
{{PIN VSSA = 9}}

*PINOUT {QFP}
{{ELEMENTS=1}}
PIN "PC13_RTC" = 2}}
PIN "PC0" = *}}
PIN "PD2" = *}}
PIN "PA0-WKUP" = 10}}
PIN VDDA = 9}}
PIN VSSA = 8}}
PIN "VDD" = 24/36/48}}
PIN "VSS" = 23/35/47}}
{{COMMON=VDD,VSS}}
"""


def scanner_for(text=TABLES):
    # 仅替代磁盘索引，保留真实的字节记录解析、缓存和 Schematic 接线入口。
    scanner = ProteusLibScanner(str(ROOT / "tests"))
    blob = bytearray(28)
    for i, (name, old_number) in enumerate(SYMBOL):
        kind = 7 if name in ("VDD", "VSS") else 3
        blob += struct.pack("<BBHii hH", kind, 14, 0, i * 254000, 0, 0, 0)
        blob += f"$PINDEFAULT\0{name}\0{old_number}\0".encode()
    blob += ("{*DEVICE}\n" + text + "\0").encode()
    struct.pack_into("<I", blob, 0, len(blob))
    lib = "TEST.LIB"
    scanner._name_to_lib = {DEVICE: lib, "LEGACY": lib}
    scanner._dev_lib_indexes[lib] = {DEVICE: 0, "LEGACY": 0}
    scanner._dev_lib_bytes[lib] = bytes(blob)
    return scanner


class PackageTests(unittest.TestCase):
    def test_default_numbers_and_power_aliases(self):
        fp = scanner_for().scan_device(DEVICE)
        self.assertEqual(fp.package, QFP)
        self.assertEqual(fp.hidden_power_pins, {"VDD": "24", "VSS": "23"})
        for name, numbers in {"VDD": ("24", "36", "48"), "VSS": ("23", "35", "47"),
                              "PC13_RTC": ("2",), "PA0-WKUP": ("10",),
                              "VDDA": ("9",), "VSSA": ("8",)}.items():
            self.assertEqual(fp.package_pins[name], numbers)
            pin = fp.get_pin(name.lower())
            self.assertEqual(pin.number, numbers[0])
            for number in numbers:
                self.assertIs(fp.get_pin(number), pin)
        for old in ("6", "14", "33", "51", "54", "*"):
            with self.assertRaises(KeyError):
                fp.get_pin(old)
        self.assertEqual(json.loads(json.dumps(fp.to_dict()))["package_pins"]["VDD"], ["24", "36", "48"])

    def test_unbonded_pins_keep_dsn_slots_but_cannot_connect(self):
        sch = Schematic("test", scanner=scanner_for())
        fp = sch.add("U1", DEVICE).footprint
        self.assertEqual([p.name for p in fp.pins], [name for name, _ in SYMBOL])
        self.assertEqual(fp.unavailable_pins, {"PC0", "PD2"})
        self.assertEqual([p.name for p in fp.visible_pins()], ["PA0-WKUP", "PC13_RTC", "VDDA", "VSSA"])
        for i in (2, 4):
            pin = fp.pins[i]
            self.assertEqual((pin.root_xy, pin.tip_xy), ((i, 0), (i - 2, 0)))
            self.assertTrue(pin.hidden)
            self.assertNotIn(pin.name, fp.package_pins)
            for query in (pin.name, pin.name.lower(), "~" + pin.name):
                with self.assertRaises(KeyError):
                    fp.get_pin(query)
                with self.assertRaises(KeyError):
                    sch.connect("U1.2", f"U1.{query}")
        self.assertFalse(sch.nets)
        self.assertEqual([p.pin for p in sch.connect("U1.2", "U1.10").pins], ["PC13_RTC", "PA0-WKUP"])

    def test_package_cache_isolation(self):
        scanner = scanner_for()
        qfn = scanner.scan_device(DEVICE, package=QFN)
        qfp = scanner.scan_device(DEVICE)
        self.assertIsNot(qfn, qfp)
        self.assertIs(scanner.scan_device(DEVICE.lower(), f" {QFP.lower()} "), qfp)
        self.assertIs(scanner.scan_device(DEVICE, QFN), qfn)
        self.assertEqual((qfn.package, qfn.get_pin("2").name, qfn.hidden_power_pins["VDD"]), (QFN, "PC0", "12"))
        self.assertEqual((qfp.package, qfp.get_pin("2").name, qfp.hidden_power_pins["VDD"]), (QFP, "PC13_RTC", "24"))
        with self.assertRaises(KeyError):
            qfn.get_pin("PC13_RTC")
        with self.assertRaisesRegex(ValueError, "UNKNOWN"):
            scanner.scan_device(DEVICE, "UNKNOWN")

    def test_bad_selected_table_never_falls_back_to_symbol_numbers(self):
        for row in ("", "PIN VDDA = 8}", "PIN VDDA = 9/}", "PIN VDDA = 9}\nPIN VDDA = 11}"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                scanner_for(TABLES.replace("PIN VDDA = 9}", row)).scan_device(DEVICE)

    def test_legacy_without_package_keeps_original_numbers(self):
        scanner = scanner_for()
        fp = scanner.scan_device("LEGACY")
        self.assertEqual(fp.get_pin("51").name, "PC13_RTC")
        self.assertEqual(fp.hidden_power_pins, {"VDD": "6", "VSS": "33"})
        self.assertFalse(fp.unavailable_pins)
        self.assertIs(scanner.scan_device("legacy"), fp)
        self.assertEqual(scanner.scan_device("POWER").kind, "terminal")

    def test_indexed_multi_unit_pinout_still_resolves_by_part(self):
        scanner = scanner_for("PINOUT=GATE\n")
        lib = "TEST.LIB"
        table = b"*PINOUT GATE\nELEMENTS=2\nIP PC0 = 2,12\nPP (VCC) = 14\n\0"
        scanner._dev_lib_indexes[lib]["[GATE]"] = len(scanner._dev_lib_bytes[lib])
        scanner._dev_lib_bytes[lib] += struct.pack("<I", len(table)) + table
        fp = scanner.scan_device("LEGACY")
        self.assertEqual(fp.elements, 2)
        self.assertEqual(fp.hidden_power_pins["VCC"], "14")
        self.assertIs(fp.get_pin("2", part="A"), fp.get_pin("12", part="B"))
        with self.assertRaises(KeyError):
            fp.get_pin("12", part="A")

    @unittest.skipUnless((Path(DEFAULT_LIB_DIR) / "CM3_STM32.LIB").is_file(), "缺少 Proteus STM32 真机库")
    def test_real_lqfp48_against_st_pin_positions(self):
        # ST STM32_open_pin_data/mcu/STM32F103C(8-B)Tx.xml，2、5、6 脚用 Proteus 的符号名。
        expected = """VBAT PC13_RTC PC14-OSC32_IN PC15-OSC32_OUT OSCIN_PD0 OSCOUT_PD1 NRST VSSA VDDA PA0-WKUP PA1 PA2
                      PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 PB11 VSS VDD
                      PB12 PB13 PB14 PB15 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
                      PA14 PA15 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD""".split()
        scanner = ProteusLibScanner()
        fp = scanner.scan_device(DEVICE)
        self.assertEqual(fp.package, QFP)
        self.assertEqual(len(fp.pins), 58)
        self.assertEqual(fp.unavailable_pins, {f"PC{i}" for i in range(13)} | {"PD2"})
        self.assertEqual([fp.get_pin(str(i)).name for i in range(1, 49)], expected)
        self.assertEqual(sum(map(len, fp.package_pins.values())), 48)
        self.assertEqual(scanner.scan_device(DEVICE, QFN).package, QFN)
        self.assertIs(scanner.scan_device(DEVICE, QFP), fp)


if __name__ == "__main__":
    unittest.main()
