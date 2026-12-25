"""F401 的实脚、符号槽位、原生 DSN/CDB 与所选 *PINOUT 须一致。"""

import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "vendor/proteus-auto"))

from core import dsn_builder as builder
from core.lib_scanner import DEFAULT_LIB_DIR, ProteusLibScanner, static_device_records
from core.models import RoutedNet, RoutingResult
from core.project_inspector import IncompleteInspection, ProteusProjectInspector
from core.schematic import Schematic
from core.sdf_verifier import _arm_expected


# STMicroelectronics/STM32_open_pin_data/mcu/STM32F401{C,R,V}(B-C)/(D-E) 的 Ux、Tx。
# 按 Position 排序，名称采用 Proteus 写法。C/R 的 VDDA/VREF+ 只有一个 VREF+ 符号。
PINS = {
    "C": """VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT PH0/OSC_IN PH1/OSC_OUT NRST VSSA/VREF- VREF+ PA0 PA1 PA2
            PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
            PA14 PA15 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD""".split(),
    "R": """VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT PH0/OSC_IN PH1/OSC_OUT NRST PC0 PC1 PC2 PC3 VSSA/VREF- VREF+ PA0 PA1 PA2
            PA3 VSS VDD PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
            PA14 PA15 PC10 PC11 PC12 PD2 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD""".split(),
    "V": """PE2 PE3 PE4 PE5 PE6 VBAT PC13 PC14-OSC32_IN PC15-OSC32_OUT VSS VDD PH0/OSC_IN PH1/OSC_OUT NRST
            PC0 PC1 PC2 PC3 VDD VSSA/VREF- VREF+ VDDA PA0 PA1 PA2
            PA3 VSS VDD PA4 PA5 PA6 PA7 PC4 PC5 PB0 PB1 PB2 PE7 PE8 PE9 PE10 PE11 PE12 PE13 PE14 PE15 PB10 VCAP_1 VSS VDD
            PB12 PB13 PB14 PB15 PD8 PD9 PD10 PD11 PD12 PD13 PD14 PD15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11 PA12 PA13 VCAP_2 VSS VDD
            PA14 PA15 PC10 PC11 PC12 PD0 PD1 PD2 PD3 PD4 PD5 PD6 PD7 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 PE0 PE1 VSS VDD""".split(),
}
PACKAGES = {"C": "QFN50P700X700X60-49", "R": "SQFP64-10X10", "V": "SQFP100-14X14"}
DEVICES = [f"STM32F401{series}{density}" for series in PACKAGES for density in "BCDE"]
SLOTS = sorted(set(PINS["V"]) | {"PB11"})


def synthetic_scanner(device):
    """合成单条库索引与静态符号，旧编号故意相同，库的首选封装也故意不同。"""
    series = device[-2]
    pins = bytearray()
    for i, name in enumerate(SLOTS):
        kind = 7 if name in ("VDD", "VSS", "VBAT", "VDDA") else 3
        if name in ("BOOT0", "VREF+", "VCAP_1", "VCAP_2"):
            kind = 1
        elif name == "VSSA/VREF-":
            kind = 0
        flag = 12 if name in ("VDD", "VSS") else 14
        pins += struct.pack("<BBHii hH", kind, flag, 0, 0, i * 254000, 0, 0)
        pins += f"$PINDEFAULT\0{name}\0".encode() + b"60\0"
    lines = ["{*DEVICE}", "{*COMPONENT}", "{PACKAGE=TEST-ALT}", f"{{MODFILE={device}.MDF}}", "{ITFMOD=CM4}"]
    for pkg, prefix in (("TEST-ALT", "A"), (PACKAGES[series], "")):
        lines += [f"*PINOUT {pkg}", "{ELEMENTS=1}"]
        for name in SLOTS:
            numbers = [prefix + str(i) for i, pin in enumerate(PINS[series], 1) if pin == name]
            lines.append(f'{{PIN "{name}" = {"/".join(numbers) or "*"}}}')
        if series == "C":
            lines.append(f"{{NC={prefix}49}}")
    text = ("\n".join(lines) + "\n\0").encode()
    offset = 28 + len(pins)
    head = struct.pack("<II4HIII", offset + 4 + len(text), offset, len(SLOTS), 0, 1, 1, 12, 0, 1)
    blob = head + pins + struct.pack("<I", len(text)) + text
    lib = "SYNTHETIC.LIB"
    directory = struct.pack("<16s4I64s4I", b"DEVICE LIBRARY\x1a", 1, 1, 1, 0, device.encode(), 112, 17, 0, 0)
    scanner = ProteusLibScanner(str(ROOT / "tests"))
    scanner._name_to_lib[device] = lib
    scanner._dev_lib_indexes[lib] = {device: len(directory)}
    scanner._dev_lib_bytes[lib] = directory + blob
    return scanner


class F401Packages(unittest.TestCase):
    def check_symbol(self, device, original, symbol, fp):
        old_head, source, old_props = static_device_records(original)
        head, slots, props = static_device_records(symbol)
        self.assertEqual(head[8:], old_head[8:])
        self.assertEqual(props, old_props)
        self.assertEqual(len(slots), 92)
        self.assertEqual([(n, num) for _, n, num in slots], [(p.name, p.number) for p in fp.pins])
        # 独立按 ST 焊盘表判定，避免读、写共用的占位规则掩盖错误。
        series = device[-2]
        for (before, name, _), (after, actual, number), pin in zip(source, slots, fp.pins, strict=True):
            self.assertEqual(actual, name)
            self.assertEqual(pin.pin_type, before[0], name)
            if fp.package == PACKAGES[series] and name not in PINS[series]:
                self.assertEqual((after[0], number), (0, ""), name)
                self.assertEqual(after[1:], before[1:], name)
            else:
                self.assertEqual(after, before, name)

    def check_pinout(self, scanner, device):
        series = device[-2]
        fp = scanner.scan_device(device)
        self.assertEqual(fp.package, PACKAGES[series])
        self.assertIs(scanner.scan_device(device.lower(), fp.package.lower()), fp)
        self.assertEqual(sorted(p.name for p in fp.pins), SLOTS)
        self.assertEqual(len(fp.pins), 92)
        self.assertEqual(fp.unavailable_pins, set(SLOTS) - set(PINS[series]))
        self.assertEqual(fp.nc_pads, ("49",) if series == "C" else ())
        self.assertEqual({p.name for p in fp.visible_pins()}, set(PINS[series]) - {"VDD", "VSS"})
        self.assertEqual(fp.hidden_power_pins, {p: str(PINS[series].index(p) + 1) for p in ("VDD", "VSS")})
        self.assertEqual(sum(map(len, fp.package_pins.values())), len(PINS[series]))
        for i, name in enumerate(PINS[series], 1):
            self.assertIs(fp.get_pin(str(i)), fp.get_pin(name))
            self.assertEqual(fp.get_pin(name).number, str(PINS[series].index(name) + 1))
        for name in fp.unavailable_pins | set(fp.nc_pads):
            with self.assertRaises(KeyError):
                fp.get_pin(name)
        return fp

    def build(self, device, properties=None):
        scanner = synthetic_scanner(device)
        self.check_pinout(scanner, device)
        sch = Schematic("F401", scanner)
        chip = sch.add("U1", device, (0, 0), properties=properties)
        # PB11 的空槽位于两端之间，按可见脚重新编号会使后一个指针错位。
        net = sch.connect("U1.PA0", "U1.PC13")
        ends = [chip.pin_world_info(p.pin)[2] for p in net.pins]
        wire = [ends[0], (-4, ends[0][1]), (-4, ends[1][1]), ends[1]]
        sch.routing = RoutingResult({net.name: RoutedNet(net.name, [wire], pin_tips=ends)})
        inspector = ProteusProjectInspector(scanner)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prefix = b"\xfe\xff\0\xfe\xff\0"
            sheet = b"ISIS CIRCUIT FILE" + bytes(18) + b"OBJECT DATA\0\xff"
            dtf = root / "DATA/TEMPLATES/DEFAULT.DTF"
            dtf.parent.mkdir(parents=True)
            dtf.write_bytes(prefix + struct.pack("<I", len(prefix) + 4 + len(sheet)) + sheet + bytes(24))
            with patch.object(builder, "discover_proteus_home", return_value=root):
                out = builder.DsnBuilder(None, root).build_pdsprj(sch, root / "test.pdsprj")
            report = inspector.inspect_pdsprj(out, expected_schematic=sch, strict=True)
            with ZipFile(out) as archive:
                dsn, cdb = archive.read("ROOT.DSN"), archive.read("ROOT.CDB")
        comp = report.components[0]
        self.assertFalse(report.has_errors)
        self.assertEqual(comp.properties["PACKAGE"], chip.footprint.package)
        self.assertEqual(comp.properties["MODFILE"], device + ".MDF")
        self.assertEqual({p.pin_name for p in comp.pins if p.wire_ptr}, {"PA0", "PC13"})
        self.assertEqual({p.pin_name: p.pin_number for p in comp.pins},
                         {p.name: p.number for p in chip.footprint.visible_pins()})
        original = builder._extract_raw_device_from_lib(scanner, device)[2]
        _, end = builder._read_dsn_table(dsn, dsn.index(b"\xfe\xff") + 2)
        devices, _ = builder._read_dsn_table(dsn, end + 3)
        self.check_symbol(device, original, devices[device][1], chip.footprint)
        return inspector, dsn, cdb, report.components

    def test_all_twelve_native_roundtrips(self):
        for device in DEVICES:
            with self.subTest(device=device):
                self.build(device)

    def test_explicit_package_is_selected_and_checked(self):
        inspector, dsn, _, components = self.build("STM32F401CE", {" package ": " test-alt "})
        self.assertEqual(components[0].properties["PACKAGE"], "TEST-ALT")
        self.assertEqual(next(p.pin_number for p in components[0].pins if p.pin_name == "PA0"), "A10")
        with self.assertRaisesRegex(IncompleteInspection, "槽位.*PA0"):
            inspector._parse_sheet(dsn.replace(b"PA0\x00A10\0", b"PA0\x00A11\0"), True)

    def test_wrong_package_and_unbonded_connections_fail_early(self):
        device = "STM32F401CC"
        sch = Schematic("F401", synthetic_scanner(device))
        for value in ("", None, "NULL", PACKAGES["V"]):
            with self.subTest(package=value), self.assertRaises(ValueError):
                sch.add("U1", device, properties={"PACKAGE": value})
        with self.assertRaisesRegex(ValueError, "重复"):
            sch.add("U1", device, properties={"PACKAGE": PACKAGES["C"], "package": "TEST-ALT"})
        sch.add("U1", device)
        for name in ("VDDA", "VCAP_2", "49", "PB11", "PC0", "PD2", "PE0"):
            with self.subTest(name=name), self.assertRaises(KeyError):
                sch.connect("U1.PA0", "U1." + name)
        for name in ("VSS", "24", "35", "48"):
            with self.assertRaisesRegex(ValueError, "隐藏引脚"):
                sch.connect("U1.PA0", "U1." + name)
        self.assertFalse(sch.nets)

    def test_conflicting_nc_pad_only_invalidates_selected_table(self):
        device = "STM32F401CD"
        scanner = synthetic_scanner(device)
        lib = scanner._name_to_lib[device]
        scanner._dev_lib_bytes[lib] = scanner._dev_lib_bytes[lib].replace(b"NC=49", b"NC=48")
        self.assertEqual(scanner.scan_device(device, "TEST-ALT").nc_pads, ("A49",))
        with self.assertRaisesRegex(ValueError, "NC.*48"):
            scanner.scan_device(device)

    def test_strict_readback_rejects_type_changes_on_placeholders_and_bonded_pins(self):
        cases = {
            "STM32F401CC": {"VDDA": 7, "VCAP_2": 1, "PC0": 3, "VCAP_1": 0, "VDD": 0},
            "STM32F401RE": {"VDDA": 7, "VCAP_2": 1, "PD0": 3, "VREF+": 0, "VBAT": 0},
            "STM32F401VE": {"VDDA": 0, "VCAP_2": 0, "PB11": 3, "VSS": 0, "PA0": 1},
        }
        for device, changes in cases.items():
            inspector, dsn, _, _ = self.build(device)
            for name, kind in changes.items():
                with self.subTest(device=device, pin=name):
                    broken = bytearray(dsn)
                    offset = dsn.index(f"$PINDEFAULT\0{name}\0".encode()) - 16
                    self.assertNotEqual(broken[offset], kind)
                    broken[offset] = kind
                    with self.assertRaisesRegex(IncompleteInspection, "槽位 .* 引脚类型") as error:
                        inspector._parse_sheet(bytes(broken), True)
                    self.assertIn(f" {name} 引脚类型", str(error.exception))

    def test_placeholders_still_require_single_pin_sdf_nets(self):
        for series in PACKAGES:
            device = f"STM32F401{series}E"
            sch = Schematic("F401", synthetic_scanner(device))
            sch.add("U1", device)
            _, nets = _arm_expected(sch)
            for name in set(SLOTS) - set(PINS[series]):
                self.assertIn(frozenset({("U1", name)}), nets)
                with self.assertRaises(KeyError):
                    sch.connect("U1.PA0", f"U1.{name}")
            self.assertFalse(sch.nets)

    def test_unbonded_slot_cannot_hold_a_wire_pointer(self):
        device = "STM32F401VE"
        inspector, dsn, _, components = self.build(device)
        header = struct.pack("<HB", len(SLOTS), len(device)) + device.encode()
        pointers = dsn.index(header, dsn.index(b"OBJECT DATA\0")) + len(header) + 25
        broken = bytearray(dsn)
        wire = next(p.wire_ptr for p in components[0].pins if p.pin_name == "PC13")
        struct.pack_into("<I", broken, pointers + 4 * SLOTS.index("PB11"), wire)
        with self.assertRaisesRegex(ValueError, "隐藏引脚存在导线指针"):
            inspector._parse_sheet(bytes(broken), True)

    def test_strict_readback_checks_secondary_pads_and_unavailable_slots(self):
        inspector, dsn, cdb, components = self.build("STM32F401CB")
        for old, new, message in ((b"24/36/48", b"24/36/50", "PINOUT"), (b"NC=49", b"NC=50", "PINOUT"),
                                  (b"{PACKAGE=", b"{UNKNOWN=", "缺少封装"),
                                  (b"PB11\0\0", b"PB12\0\0", "槽位.*PB11")):
            with self.subTest(old=old), self.assertRaisesRegex(IncompleteInspection, message):
                inspector._parse_sheet(dsn.replace(old, new), True)
        with self.assertRaisesRegex(ValueError, "ROOT.CDB.*VCAP_1"):
            inspector._check_cdb(cdb.replace(b"VCAP_1\x0222", b"VCAP_1\x0260"), components)

    @unittest.skipUnless((Path(DEFAULT_LIB_DIR) / "CM4_STM32.LIB").is_file(), "缺少 Proteus CM4 真机库")
    def test_real_library_and_embedded_symbol_against_st(self):
        scanner = ProteusLibScanner()
        for device in DEVICES:
            with self.subTest(device=device):
                fp = self.check_pinout(scanner, device)
                self.assertEqual(fp.library, "CM4_STM32.LIB")
                _, stamp, blob, _, defaults, frames = builder._extract_raw_device_from_lib(scanner, device)
                self.assertEqual(frames, 0)
                self.assertIn(f"{{MODFILE={device}.MDF}}", defaults)
                self.assertIn("{ITFMOD=CM4}", defaults)
                symbol = builder._package_symbol(blob, fp)
                self.check_symbol(device, blob, symbol, fp)
                ident = bytes([len(device)]) + device.encode() + struct.pack("<I", stamp)
                dsn = b"\xfe\xff\0\xfe\xff" + ident + symbol + bytes(5)
                ProteusProjectInspector(scanner)._check_package_symbol(dsn, len(dsn), fp)
