"""清单 v2 的通用接线、可选 MCU 和混合负载。只检查离线电气数据。"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose import snapshots
from proteus_compose.erc import check


def board(*modules):
    """手工列出 U5 最小系统及每组一个 IO，保留器件库的复用脚名。"""
    manifest = dict(schemaVersion=2, name="mixed", mcu=dict(
        ref="U5", device="AT89C51", clockHz=12000000, minimalSystem=True, firmware="test.hex"))
    parts, nets = {}, []

    def part(ref, device, origin, module, **props):
        parts[ref] = dict(device=device, kind="component", part="A", origin=origin,
                          module=module, properties=props, pins={})

    def net(name, *pins):
        nets.append(dict(id=name, supply=name if name in ("VCC", "GND") else None,
                         pins=[p for p, _ in pins]))
        for ep, kind in pins:
            ref, pin = ep.split(".", 1)
            parts[ref]["pins"][pin] = dict(net=name, type=kind, number="", hidden=kind == "POWER")

    part("U5", "AT89C51", "/mcu", "mcu", CLOCK="12000000")
    part("Y1", "CRYSTAL", "/mcu", "mcu", FREQ="12MHz")
    ground = [("U5.GND", "POWER"), ("U5.RST", "INPUT")]
    power = [("U5.VCC", "POWER"), ("U5.$EA$", "INPUT")]
    for i, kind in enumerate(("INPUT", "OUTPUT"), 1):
        part(f"C{i}", "CAP", "/mcu", "mcu", VALUE="22pF")
        net(f"xtal{i}", (f"U5.XTAL{i}", kind), (f"Y1.{i}", "PASSIVE"), (f"C{i}.1", "PASSIVE"))
        ground.append((f"C{i}.2", "PASSIVE"))
    for i, kind in enumerate(modules):
        path, ident = f"/modules/{i}", f"group{i}"
        mod = dict(type=kind, id=ident, target="U5", count=1, active="low")
        manifest.setdefault("modules", []).append(mod)
        if kind == "keys":
            mod.update(port="P0", start=3, pullOhm=10000)
            part("K1", "BUTTON", path, ident)
            part("R9", "RES", path, ident, VALUE="10k")
            net("key", ("U5.P0.3/AD3", "BIDIR"), ("K1.1", "PASSIVE"), ("R9.1", "PASSIVE"))
            ground.append(("K1.2", "PASSIVE"))
            power.append(("R9.2", "PASSIVE"))
        else:
            mod.update(port="P2", start=6, resistanceOhm=330)
            part("LED1", "LED-GREEN", path, ident)
            part("R1", "RES", path, ident, VALUE="330")
            net("light", ("U5.P2.6/A14", "BIDIR"), ("LED1.K", "PASSIVE"))
            net("series", ("R1.1", "PASSIVE"), ("LED1.A", "PASSIVE"))
            power.append(("R1.2", "PASSIVE"))
    net("VCC", *power)
    net("GND", *ground)
    return dict(manifest=manifest, components=parts, nets=nets)


class ErcV2Tests(unittest.TestCase):
    def test_v1_saved_reports_are_byte_identical(self):
        root = ROOT / "build/offline"
        if not root.exists():
            self.skipTest("需要已保存的 v1 快照和 ERC 报告")
        for case in ("220", "330", "repeat"):
            with self.subTest(case=case):
                doc = snapshots.read_json(root / case / "e1_key.electrical.json")
                result = snapshots.seal("erc", designId=doc["designId"], electricalDigest=doc["digest"],
                                        waiversDigest=snapshots.fingerprint([]), **check(doc))
                actual = json.dumps(result, ensure_ascii=False, sort_keys=True, indent=2) + "\n"
                expected = root / "review" / case / "e1_key.erc.json"
                self.assertEqual(actual.encode(), expected.read_bytes())

    def test_logic_only_checks_networks_and_retains_origins(self):
        parts = {}
        devices = [("U7", "74LS160", "CLK", "INPUT"), ("CLK1", "DCLOCK", "OUT", "OUTPUT")]
        for i, (ref, device, pin, kind) in enumerate(devices):
            parts[ref] = dict(device=device, kind="component", origin=f"/components/{i}", module=ref,
                              pins={pin: dict(type=kind, net="signal", number="1")})
        net = dict(id="signal", supply=None, pins=["U7.CLK", "CLK1.OUT"])
        manifest = dict(schemaVersion=2, name="counter", nets=[net["pins"]],
                        components=[dict(ref=r, device=d) for r, d, _, _ in devices])
        data = dict(manifest=manifest, components=parts, nets=[net])
        result = check(data)
        self.assertEqual(result["status"], "pass")
        self.assertTrue(all(r.startswith("NET.") for r in result["coverage"]["rules"]))
        self.assertEqual(result["loads"], dict(branches=[], ports={}, chip=None, scenarios={}, assumptions={}))
        parts["U7"]["pins"]["CLK"]["type"] = "OUTPUT"
        issue, = check(data)["issues"]
        self.assertEqual((issue["rule"], issue["origin"]), ("NET.OUTPUT_CONFLICT", "/components/0"))
        parts["U7"]["pins"]["CLK"]["type"] = "POWER"
        issue, = check(data)["issues"]
        self.assertEqual((issue["rule"], issue["severity"]), ("NET.PIN_TYPE", "untested"))

    def test_terminal_diagnostics_keep_wiring_origins(self):
        for path, device in [("/power_pins/0", "POWER"), ("/ground_pins/2", "GROUND"), ("/nets/1", "POWER")]:
            with self.subTest(origin=path):
                term = dict(device=device, kind="terminal", origin=path, module="T1",
                            pins={device: dict(type="POWER", net="unmarked")})
                net = dict(id="unmarked", supply=None, pins=[f"T1.{device}"])
                result = check(dict(manifest={"schemaVersion": 2}, components={"T1": term}, nets=[net]))
                issue, = result["issues"]
                self.assertEqual((issue["rule"], issue["severity"], issue["origin"]), ("NET.SUPPLY", "untested", path))
                self.assertEqual(result["coverage"]["components"], 0)

    def test_unrelated_chip_does_not_inherit_mcu_exemptions(self):
        data = board()
        data["manifest"]["components"] = [dict(ref="U1", device="AT89C51")]
        pins = {"XTAL1": dict(net="solo", type="INPUT"), "VCC": dict(net="VCC", type="POWER")}
        data["components"]["U1"] = dict(device="AT89C51", origin="/components/0", module="U1", pins=pins)
        data["nets"].append(dict(id="solo", supply=None, pins=["U1.XTAL1"]))
        next(n for n in data["nets"] if n["id"] == "VCC")["pins"].append("U1.VCC")
        result = check(data)
        self.assertEqual(result["coverage"]["rules"]["MCU.POWER"], {"pass": 2})
        self.assertEqual({i["rule"]: i["pins"] for i in result["issues"]},
                         {"NET.INPUT_DRIVE": ["U1.XTAL1"], "NET.PIN_TYPE": ["U1.VCC"]})

    def test_unknown_profile_does_not_enable_known_limits(self):
        data = board("led_bar")
        data["manifest"]["mcu"]["profile"] = "unknown"
        result = check(data)
        self.assertEqual(result["status"], "untested")
        self.assertEqual(result["coverage"]["rules"]["MCU.MODEL"], {"untested": 1})
        self.assertEqual(result["coverage"]["rules"]["MODULE.MODEL"], {"untested": 1})
        self.assertIsNone(result["loads"]["chip"])

    def test_minimal_system_and_modules_are_independent(self):
        for kinds in ((), ("keys",), ("led_bar",), ("led_bar", "keys")):
            with self.subTest(kinds=kinds):
                data = board(*kinds)
                if kinds:
                    data["manifest"]["mcu"]["profile"] = "at89c51"
                result = check(data)
                self.assertEqual(result["status"], "pass", result["issues"])
                rules = result["coverage"]["rules"]
                self.assertEqual(rules["MCU.CRYSTAL"], {"pass": 1})
                self.assertEqual("KEY.BIAS" in rules, "keys" in kinds)
                self.assertEqual("LED.SERIES" in rules, "led_bar" in kinds)
                loads = result["loads"]
                if "led_bar" in kinds:
                    self.assertEqual(loads["branches"][0]["pin"], "U5.P2.6/A14")
                    self.assertEqual(loads["ports"]["P2"]["status"], "pass")
                    self.assertNotIn("e1_key", loads["assumptions"]["supplySource"])
                else:
                    self.assertFalse(loads["assumptions"])

    def test_explicit_load_limits_only_the_affected_totals(self):
        data = board("keys", "led_bar")
        data["manifest"].update(components=[dict(ref="R30", device="RES", value="1k"),
                                            dict(ref="D2", device="LED-GREEN")],
                                nets=[["U5.P3.7", "D2.K"], ["D2.A", "R30.1"]], power_pins=["R30.2"])
        gpio = data["components"]["U5"]["pins"]["P3.7/$RD$"] = dict(type="BIDIR", net="extra")
        resistor = {"1": dict(type="PASSIVE", net="link"), "2": dict(type="PASSIVE", net="VCC")}
        led = {"A": dict(type="PASSIVE", net="link"), "K": dict(type="PASSIVE", net="extra")}
        data["components"]["R30"] = dict(device="RES", module="R30", origin="/components/0",
                                         properties={"VALUE": "1k"}, pins=resistor)
        data["components"]["D2"] = dict(device="LED-GREEN", module="D2", origin="/components/1", pins=led)
        data["nets"].append(dict(id="extra", supply=None, pins=["U5.P3.7/$RD$", "D2.K"]))
        data["nets"].append(dict(id="link", supply=None, pins=["D2.A", "R30.1"]))
        next(n for n in data["nets"] if n["id"] == "VCC")["pins"].append("R30.2")
        for kind in ("BIDIR", "OPEN_DRAIN", "PASSIVE"):
            with self.subTest(kind=kind):
                gpio["type"] = kind
                result = check(data)
                self.assertEqual(result["status"], "untested")
                issue, = result["issues"]
                self.assertEqual((issue["rule"], issue["origin"]), ("LOAD.CHIP", "/modules/1"))
                loads = result["loads"]
                self.assertEqual(loads["chip"]["otherOutputs"], ["U5.P3.7/$RD$"])
                self.assertIsNone(loads["chip"]["estimatedMa"])
                self.assertEqual(loads["ports"]["P2"]["status"], "pass")
                self.assertEqual([b["led"] for b in loads["branches"]], ["LED1"])


if __name__ == "__main__":
    unittest.main()
