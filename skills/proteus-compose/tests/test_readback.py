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
from core.project_inspector import (ExtractedComponent, ExtractedJunction, ExtractedPinState,
                                    ExtractedWire, ProteusProjectInspector)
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
    active = device.startswith("LED") or device == "BUZZER"
    return device, 1, struct.pack("<I", 4), None, defaults.get(device, ""), int(active)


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


class WireLinkTests(unittest.TestCase):
    def setUp(self):
        self.tip = (0, 0)
        self.ground = ExtractedComponent('GND1', 'GROUND', 'terminal', '', self.tip, 0)
        self.ground.pins = [ExtractedPinState('GND1', 'GROUND', '', 'U', 'POWER',
                                             self.tip, self.tip, 1)]
        self.branch = ExtractedComponent('U1', 'MCU', 'component', '', (0, 1), 0)
        self.branch.pins = [ExtractedPinState('U1', 'VSSA', '1', 'D', 'POWER', (0, 2), (0, 1), 2)]
        self.wires = [ExtractedWire(1, [self.tip, self.tip]), ExtractedWire(2, [self.tip, (0, 1)])]
        self.nodes = [ExtractedJunction(self.tip, [1, 2])]

    def check(self, exact):
        ProteusProjectInspector._check_wire_links([self.ground, self.branch], self.wires,
                                                  self.nodes, exact=exact)

    def test_native_zero_length_terminal_to_junction(self):
        for exact in (True, False):
            self.check(exact)
        roots = ProteusProjectInspector.wire_roots(self.wires, self.nodes)
        self.assertEqual(roots[1], roots[2])

    def test_zero_length_requires_both_pin_and_junction(self):
        self.nodes.clear()
        for exact in (True, False):
            with self.assertRaisesRegex(ValueError, '未完整绑定 @ 1'):
                self.check(exact)
        self.nodes.append(ExtractedJunction(self.tip, [1, 2]))
        self.ground.pins.clear()
        with self.assertRaisesRegex(ValueError, '未完整绑定 @ 1'):
            self.check(True)

    def test_zero_length_rejects_duplicate_or_inexact_bindings(self):
        self.nodes.append(ExtractedJunction(self.tip, [1, 2]))
        with self.assertRaisesRegex(ValueError, '未完整绑定 @ 1'):
            self.check(True)
        self.nodes.pop()
        self.ground.pins[0].tip_xy = (0.1, 0)
        with self.assertRaises(ValueError):
            self.check(False)
        self.ground.pins[0].tip_xy = self.tip
        self.ground.pins[0].wire_ptr = 99
        with self.assertRaisesRegex(ValueError, '导线指针或端点无效'):
            self.check(True)

    def test_shared_start_does_not_validate_dangling_wire_or_loop(self):
        for points in ([self.tip, (1, 0)], [self.tip, (0.1, 0)], [self.tip, (1, 0), self.tip]):
            self.wires[0].points = points
            for exact in (True, False):
                with self.subTest(points=points, exact=exact), self.assertRaisesRegex(ValueError, '未完整绑定 @ 1'):
                    self.check(exact)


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

    def buzzer_sheet(self, explicit):
        sch = Schematic("alarm", scanner=Scanner())
        sch.add("BZ1", "BUZZER", at=(0, 0))
        # 模拟 8.17 另存的显式主值，不改变生成器的默认写法。
        with patch.object(builder, "_STORED_ACTIVE_VALUE", {"BUZZER"} if explicit else set()):
            self.build(sch)
        with zipfile.ZipFile(self.path) as archive:
            dsn = archive.read("ROOT.DSN")
            instances, records = ProteusProjectInspector.read_cdb(archive.read("ROOT.CDB"))
        # 无 PCB 封装的原生 BUZZER 即使有值记录，子件索引仍是 -1。
        instances[0]["partIndex"] = -1
        return ProteusProjectInspector(sch.scanner), dsn, instances, records

    def test_buzzer_hidden_and_explicit_active_values(self):
        for explicit in (False, True):
            with self.subTest(explicit=explicit):
                reader, dsn, instances, records = self.buzzer_sheet(explicit)
                parts, _, _ = reader._parse_sheet(dsn, True)
                self.assertEqual([r['value'] for r in records], ['BUZZER'] if explicit else [])
                reader.check_cdb_records(instances, records, parts, embedded=reader.scanner)

    def test_buzzer_rejects_inconsistent_labels_and_database(self):
        reader, dsn, instances, records = self.buzzer_sheet(True)
        parts, _, _ = reader._parse_sheet(dsn, True)
        value = dsn.index(b'\xff\x06BUZZER', parts[0].file_offset)
        subcircuit = dsn.index(b'\xff\x06BUZZER', value + 1)
        for offset in (value, subcircuit):
            with self.subTest(offset=offset), self.assertRaisesRegex(ValueError, '型号标签'):
                reader._parse_sheet(dsn[:offset+2] + b'BUZZEX' + dsn[offset+8:], True)
        for field, value in [('value', 'BUZZEX'), ('flags', 1), ('device', 'BUZZEX')]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'ROOT.CDB'):
                reader.check_cdb_records(instances, [dict(records[0], **{field: value})], parts,
                                         embedded=reader.scanner)
        with self.assertRaisesRegex(ValueError, '封装索引'):
            reader.check_cdb_records([dict(instances[0], packageId=0)], [], parts, embedded=reader.scanner)
        with self.assertRaisesRegex(ValueError, '封装索引'):
            reader.check_cdb_records([dict(instances[0], partIndex=0)], records, parts, embedded=reader.scanner)

    def test_native_unpacked_single_part_record(self):
        sch = Schematic("indicator", scanner=Scanner())
        sch.add("D1", "LED-RED", at=(0, 0), properties={"DRIVE": "1"})
        self.build(sch)
        with zipfile.ZipFile(self.path) as archive:
            dsn, cdb = (archive.read(name) for name in ("ROOT.DSN", "ROOT.CDB"))
        reader = ProteusProjectInspector(sch.scanner)
        parts, _, _ = reader._parse_sheet(dsn, True)
        instances, records = reader.read_cdb(cdb)
        self.assertEqual(records, [])
        reader.check_cdb_records(instances, records, parts)

        # 合成 8.17 原生另存的无封装附属记录，主值和封装名为空。
        ref_offset = instances[0]["offset"] + 16
        pins_size = sum(len(name) + len(number) + 2 for name, number in instances[0]["pins"])
        index_offset = ref_offset + 1 + cdb[ref_offset] + 4 + pins_size + 4
        self.assertEqual(struct.unpack_from("<Ii", cdb, index_offset), (0, -1))
        props = b"{DRIVE=1}\n\0"
        record = (struct.pack("<IIIII", 1, 1, 0, 0, 1) + b"\x02D1\0\x07LED-RED\0"
                  + struct.pack("<I", len(props) + 4) + props)
        self.assertEqual(cdb[-8:], bytes(8))
        for part_index in (0, -1):
            with self.subTest(part_index=part_index):
                native = (cdb[:index_offset] + struct.pack("<Ii", 1, part_index)
                          + cdb[index_offset + 8:-8] + struct.pack("<I", 1) + record + bytes(4))
                instances, records = reader.read_cdb(native)
                reader.check_cdb_records(instances, records, parts, embedded=reader.scanner)
                with self.assertRaisesRegex(ValueError, "封装索引"):
                    reader.check_cdb_records(instances, records, parts)

        instance = dict(instances[0], partIndex=0)
        for bad in (dict(instance, packageId=0), dict(instance, packageId=2), dict(instance, partIndex=1)):
            with self.subTest(instance=bad), self.assertRaisesRegex(ValueError, "封装索引"):
                reader.check_cdb_records([bad], records, parts, embedded=reader.scanner)
        for change in ({"flags": 0}, {"value": "LED-RED"}, {"package": "LED"}, {"ref": "D2"},
                       {"device": "LED-GREEN"}, {"properties": {"DRIVE": "2"}}):
            with self.subTest(record=change), self.assertRaisesRegex(ValueError, "ROOT.CDB"):
                reader.check_cdb_records([instance], [dict(records[0], **change)], parts,
                                         embedded=reader.scanner)

    def test_terminal_label_is_specific_to_symbol(self):
        for device, label, accepted in (("POWER", "VCC", True), ("POWER", "+5V", True),
                                        ("POWER", "VDD", True), ("POWER", "5V", False),
                                        ("POWER", "vcc", False), ("GROUND", "", True),
                                        ("GROUND", "VCC", False)):
            with self.subTest(device=device, label=label):
                sch = Schematic("rail", scanner=Scanner())
                sch.add("D1", "LED-RED", at=(0, 0))
                if device == "POWER":
                    sch.tie_power("D1.A", ref="PWR")
                else:
                    sch.tie_ground("D1.A", ref="GND")
                pack = builder._pack_label

                def terminal_label(value, *args, **kwargs):
                    return pack(label if args[2] == "TERMINAL LABEL" else value, *args, **kwargs)

                with patch.object(builder, "_pack_label", side_effect=terminal_label):
                    self.build(sch)
                with zipfile.ZipFile(self.path) as archive:
                    dsn = archive.read("ROOT.DSN")
                reader = ProteusProjectInspector(sch.scanner)
                if accepted:
                    parts, _, _ = reader._parse_sheet(dsn, True)
                    terminals = [(part.device, part.properties["LABEL"]) for part in parts if part.kind == "terminal"]
                    self.assertEqual(terminals, [(device, label)])
                else:
                    with self.assertRaisesRegex(ValueError, "终端 .* 标签异常"):
                        reader._parse_sheet(dsn, True)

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
