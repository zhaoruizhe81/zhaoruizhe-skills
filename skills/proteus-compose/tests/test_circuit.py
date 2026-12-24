"""M1 独立接线基准。设置 PROTEUS_HOME 后运行同一文件可额外核对真实库。"""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "vendor/proteus-auto")]

import circuit_kit as kit
from core.lib_scanner import DEFAULT_LIB_DIR, DeviceFootprint, PinInfo
from proteus_compose.circuit import build_circuit


def example():
    return json.loads((ROOT / "examples/e1_key/manifest.json").read_text(encoding="utf-8"))


class PinTable:
    """离线测试仅代替库扫描，器件和网络仍走真实 Schematic。"""

    names = {
        "AT89C51": ["XTAL1", "XTAL2", "RST", "$EA$"]
        + [f"P{port}.{bit}/ALT" for port in range(4) for bit in range(8)],
        "CAP": ["1", "2"], "CRYSTAL": ["1", "2"], "RES": ["1", "2"],
        "BUTTON": ["1", "2"], "LED-GREEN": ["A", "K"],
        "POWER": ["POWER"], "GROUND": ["GROUND"],
    }

    def scan_device(self, device):
        pins = [PinInfo(name, str(i), 0, "PASSIVE", False, (0, 0), "R", "", 1, (1, 0))
                for i, name in enumerate(self.names[device], 1)]
        kind = "terminal" if device in ("POWER", "GROUND") else "component"
        return DeviceFootprint(device, "test", "", kind, (0, 0, 1, 1), pins)


def wiring(sch):
    def endpoint(pin):
        # 实际库可能带复用功能后缀，例如 P3.0/RXD。只在 MCU 上剥离后缀。
        if pin.ref == "U1":
            return "U1." + pin.pin.split("/", 1)[0]
        if sch.components[pin.ref].device in ("POWER", "GROUND"):
            return pin.ref
        return str(pin)

    return [sorted(endpoint(pin) for pin in net.pins) for net in sch.nets]


class CircuitTests(unittest.TestCase):
    def check_e1(self, manifest, ohms="220"):
        sch, origins = build_circuit(manifest)
        self.assertIsNone(sch.routing)
        self.assertEqual(sch.name, "e1_key")
        paths = {m["type"]: f"/modules/{i}" for i, m in enumerate(manifest["modules"])}

        # 手工按 TODO 1.1 列出器件、属性和逐网端点，不从 kit 或生成网表取预期。
        parts = {
            "U1": ("AT89C51", {"CLOCK": "12000000", "PROGRAM": "e1_key.hex"}),
            "Y1": ("CRYSTAL", {"VALUE": "12MHz", "FREQ": "12MHz"}),
            "C1": ("CAP", {"VALUE": "22pF"}), "C2": ("CAP", {"VALUE": "22pF"}),
            "GND1": ("GROUND", {}), "GND2": ("GROUND", {}), "PWR1": ("POWER", {}),
        }
        sources = dict.fromkeys(parts, "/mcu")
        nets = ["U1.XTAL1 Y1.1 C1.1", "U1.XTAL2 Y1.2 C2.1", "C1.2 C2.2 GND1",
                "U1.RST GND2", "U1.$EA$ PWR1"]
        for i in range(4):
            key, res, power, ground = f"K{i+1}", f"R{i+9}", f"PWR{i+2}", f"GND{i+3}"
            parts.update({key: ("BUTTON", {}), res: ("RES", {"VALUE": "10k"}),
                          power: ("POWER", {}), ground: ("GROUND", {})})
            sources.update(dict.fromkeys((key, res, power, ground), paths["keys"]))
            nets.extend([f"U1.P1.{i} {key}.1 {res}.1", f"{key}.2 {ground}", f"{res}.2 {power}"])
        for i in range(8):
            led, res, power = f"LED{i+1}", f"R{i+1}", f"PWR{i+6}"
            parts.update({led: ("LED-GREEN", {}), res: ("RES", {"VALUE": ohms}),
                          power: ("POWER", {})})
            sources.update(dict.fromkeys((led, res, power), paths["led_bar"]))
            nets.extend([f"U1.P3.{i} {led}.K", f"{led}.A {res}.1", f"{res}.2 {power}"])

        self.assertEqual(origins, sources)
        self.assertEqual({r: (c.device, c.properties) for r, c in sch.components.items()}, parts)
        self.assertCountEqual(wiring(sch), [sorted(row.split()) for row in nets])
        return sch

    def check_versions(self):
        manifest = example()
        original = self.check_e1(manifest)
        self.assertEqual(manifest, example())
        repeated = self.check_e1(manifest)
        self.assertEqual(repeated.nets, original.nets)
        manifest["modules"].reverse()
        reversed_sch = self.check_e1(manifest)
        self.assertEqual(reversed_sch.nets, original.nets)
        self.assertEqual(reversed_sch.components, original.components)
        manifest["modules"][0]["resistanceOhm"] = 330
        revised = self.check_e1(manifest, "330")
        self.assertEqual(revised.nets, original.nets)
        changed = {r for r, c in revised.components.items() if c != original.components[r]}
        self.assertEqual(changed, {f"R{i}" for i in range(1, 9)})

    @unittest.skipUnless((Path(DEFAULT_LIB_DIR) / "SYSTEM.LIB").is_file(), "缺少 Proteus 真机库")
    def test_e1_real_library(self):
        self.check_versions()

    def test_e1_offline(self):
        with patch("core.schematic.ProteusLibScanner", PinTable):
            self.check_versions()

    def test_active_high_single_groups(self):
        for index, rows in enumerate((
            ["K1.1 U1.P2.7 R9.1", "K1.2 PWR2", "R9.2 GND3"],
            ["R1.1 U1.P2.7", "R1.2 LED1.A", "LED1.K GND3"],
        )):
            with self.subTest(index=index), patch("core.schematic.ProteusLibScanner", PinTable):
                manifest = example()
                manifest["mcu"].update(clockHz=11059200, firmware="dir/my program.hex")
                module = manifest["modules"][index]
                module.update(port="P2", start=7, count=1, active="high")
                manifest["modules"] = [module]
                sch, origins = build_circuit(manifest)
                self.assertEqual(sch.components["U1"].properties,
                                 {"CLOCK": "11059200", "PROGRAM": "my program.hex"})
                self.assertEqual(sch.components["Y1"].properties["VALUE"], "11059200Hz")
                self.assertEqual(origins["GND3"], "/modules/0")
                self.assertEqual(len(sch.nets), 8)
                for row in rows:
                    self.assertIn(sorted(row.split()), wiring(sch))

    def test_short_rejected_before_merge(self):
        with patch("core.schematic.ProteusLibScanner", PinTable):
            sch, _ = build_circuit(example())
        before = wiring(sch)
        for a, b in [("K1.1", "K2.1"), ("PWR1", "GND1"), ("GND1", "R1.2")]:
            with self.assertRaises(ValueError):
                sch.connect(a, b)
        self.assertEqual(wiring(sch), before)

    def test_unique_pin_resolution(self):
        with patch("core.schematic.ProteusLibScanner", PinTable):
            sch, _ = build_circuit(example())
        u1 = sch.components["U1"]
        self.assertEqual(kit.pin_name(u1, "EA"), "$EA$")
        self.assertEqual(kit.pin_name(u1, "P1.0"), "P1.0/ALT")
        with self.assertRaisesRegex(ValueError, r"P1\.0/ALT.*P1\.7/ALT"):
            kit.pin_name(u1, "P1.")
        u1.footprint.pins[-1].name = "P1.0"
        self.assertEqual(kit.pin_name(u1, "p1.0"), "P1.0")

    def test_ambiguous_pin_reports_original_module(self):
        class AmbiguousTable(PinTable):
            names = dict(PinTable.names, AT89C51=PinTable.names["AT89C51"] + ["P1.0/OTHER"])

        manifest = example()
        manifest["modules"].reverse()
        with patch("core.schematic.ProteusLibScanner", AmbiguousTable):
            with self.assertRaisesRegex(ValueError, r"/modules/1.*keys.*P1\.0/ALT.*P1\.0/OTHER"):
                build_circuit(manifest)

    def test_invalid_module_groups(self):
        keys, lights = example()["modules"]
        for modules in ([], [keys, keys], [lights, lights], [dict(keys, active="lo")]):
            with self.subTest(modules=modules), self.assertRaisesRegex(ValueError, r"/modules"):
                build_circuit(dict(example(), modules=modules))


if __name__ == "__main__":
    unittest.main()
