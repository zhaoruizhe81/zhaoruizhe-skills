"""E2–E5。直接使用 8.17 的电气快照及原生网表，无需安装 Proteus。"""

from hashlib import sha256
import json
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from proteus_compose.erc import check


BUILD = ROOT / "build"


def sample(label=220):
    if not (BUILD / "offline").exists():
        raise unittest.SkipTest("需要四键八灯样例快照")
    path = BUILD / "offline" / str(label) / "e1_key.electrical.json"
    return json.loads(path.read_text(encoding="utf-8"))


def wire(*types, rail=None):
    parts = {}
    for i, kind in enumerate(types):
        ref = f"X{i}"
        pin = dict(type=kind, number="1", net="n", hidden=False)
        parts[ref] = dict(device="GENERIC", kind="component", part="A", module=None,
                          origin=f"/components/{i}", properties={}, pins={"P": pin})
    return dict(components=parts, manifest={}, designId="test",
                nets=[dict(id="n", pins=[f"{ref}.P" for ref in parts], supply=rail)])


def pin(data, ep):
    ref, name = ep.split(".", 1)
    return data["components"][ref]["pins"][name]


def move(data, ep, target=None):
    """一次改一根线，同时维护两处连接索引。target 为空时保留单端网。"""
    old = pin(data, ep)["net"]
    nets = {n["id"]: n for n in data["nets"]}
    if target is None:
        new = f"solo-{ep}"
        nets[new] = dict(id=new, supply=None, pins=[])
    else:
        new = pin(data, target)["net"]
    nets[old]["pins"].remove(ep)
    nets[new]["pins"].append(ep)
    pin(data, ep)["net"] = new
    data["nets"] = [n for n in nets.values() if n["pins"]]


def swap(data, a, b):
    pa, pb = pin(data, a), pin(data, b)
    pa["net"], pb["net"] = pb["net"], pa["net"]
    for net in data["nets"]:
        net["pins"] = [{a: b, b: a}.get(p, p) for p in net["pins"]]


def issues(report, rule):
    return [i for i in report["issues"] if i["rule"] == rule]


class NetTests(unittest.TestCase):
    def test_output_conflict_once_per_net(self):
        self.assertEqual(check(wire("OUTPUT", "INPUT", "INPUT"))["status"], "pass")
        bad = check(wire("OUTPUT", "INPUT", "OUTPUT", "OUTPUT"))
        self.assertEqual(bad["status"], "fail")
        self.assertEqual(len(bad["issues"]), 1)
        self.assertEqual(issues(bad, "NET.OUTPUT_CONFLICT")[0]["pins"], ["X0.P", "X2.P", "X3.P"])
        self.assertEqual(check(wire("OUTPUT", rail="GND"))["status"], "fail")

    def test_input_requires_driver(self):
        for types in [("INPUT",), ("INPUT", "INPUT")]:
            with self.subTest(types=types):
                self.assertEqual(check(wire(*types, rail="VCC"))["status"], "pass")
                bad = check(wire(*types))
                self.assertEqual(issues(bad, "NET.INPUT_DRIVE")[0]["severity"], "error")
        self.assertEqual(check(wire("INPUT", "PASSIVE"))["status"], "untested")

    def test_unknown_and_conditional_are_not_push_pull(self):
        for kind in ("BIDIR", "TRISTATE", "OPEN_COLLECTOR", "OPEN_DRAIN", "OPEN_EMITTER", "POWER", "TYPE_9"):
            with self.subTest(kind=kind):
                for other in ("OUTPUT", "INPUT"):
                    report = check(wire(other, kind))
                    self.assertEqual(report["status"], "untested", report)
                    self.assertFalse(issues(report, "NET.OUTPUT_CONFLICT"))
        self.assertEqual(check(wire("BIDIR"))["status"], "pass")
        self.assertEqual(check(wire("POWER", rail="VCC"))["status"], "untested")
        self.assertEqual(check(wire("BIDIR", "BIDIR"))["status"], "untested")

    def test_supply_short_and_duplicate_pin(self):
        data = sample()
        move(data, "PWR1.POWER", "GND2.GROUND")
        bad = check(data)
        self.assertEqual(bad["status"], "fail")
        self.assertIn("PWR1.POWER", issues(bad, "NET.SUPPLY_SHORT")[0]["pins"])
        data["nets"][0]["pins"].append("PWR1.POWER")
        with self.assertRaisesRegex(ValueError, "重复端点"):
            check(data)

    def test_incomplete_snapshot(self):
        self.assertEqual(check(dict(manifest={}, components={}, nets=[]))["status"], "untested")
        data = wire("BIDIR")
        pin(data, "X0.P")["net"] = "stale"
        self.assertEqual(check(data)["status"], "untested")
        data["nets"].clear()
        with self.assertRaisesRegex(ValueError, "端点不一致"):
            check(data)


class WiringTests(unittest.TestCase):
    def test_minimal_system(self):
        for ep, target, rule in [
            ("C2.2", "C2.1", "MCU.CAP_PATH"), ("C2.1", "C1.1", "MCU.CAP_PATH"),
            ("Y1.2", "Y1.1", "MCU.CRYSTAL"), ("U1.RST", "U1.VCC", "MCU.RST"),
            ("U1.$EA$", "U1.GND", "MCU.EA"), ("U1.VCC", "U1.GND", "MCU.POWER"),
        ]:
            with self.subTest(ep=ep, target=target):
                data = sample()
                self.assertFalse(issues(check(data), rule))
                move(data, ep, target)
                bad = check(data)
                self.assertEqual(bad["status"], "fail")
                self.assertIn(ep, issues(bad, rule)[0]["pins"])

    def test_values_and_symmetric_passives(self):
        data = sample()
        for part in ("C2", "Y1", "R1", "K1", "R9"):
            swap(data, f"{part}.1", f"{part}.2")
        self.assertEqual(check(data)["status"], "pass")
        data["components"]["Y1"]["properties"]["FREQ"] = "11MHz"
        self.assertTrue(issues(check(data), "MCU.CLOCK"))
        data["components"]["C1"]["properties"]["VALUE"] = "22nF"
        self.assertTrue(issues(check(data), "MCU.CAP_VALUE"))

    def test_key_must_reach_designated_gpio(self):
        data = sample()
        move(data, "U1.P1.0")
        report = check(data)
        issue = issues(report, "KEY.CONNECTION")[0]
        self.assertEqual(issue["origin"], "/modules/0")
        self.assertIn("U1.P1.0", issue["pins"])
        self.assertEqual(report["coverage"]["singlePins"]["U1.P1.0"], "keys")
        move(data, "U1.P1.0", "U1.P1.1")
        self.assertTrue(issues(check(data), "MODULE.IO_SHORT"))

    def test_key_bias_depends_on_port(self):
        data = sample()
        move(data, "R9.2", "U1.GND")
        self.assertTrue(issues(check(data), "KEY.BIAS"))
        move(data, "R9.1")
        report = check(data)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(issues(report, "KEY.INTERNAL_PULLUP")[0]["severity"], "info")
        for i in range(4):
            swap(data, f"U1.P1.{i}", f"U1.P0.{i}/AD{i}")
        data["manifest"]["modules"][0]["port"] = "P0"
        self.assertEqual(issues(check(data), "KEY.BIAS")[0]["severity"], "error")
        move(data, "R9.1", "K1.1")
        move(data, "R9.2", "U1.VCC")
        self.assertEqual(check(data)["status"], "pass")

    def test_active_high_key_needs_pull_down(self):
        data = sample()
        data["manifest"]["modules"][0]["active"] = "high"
        for i in range(4):
            swap(data, f"K{i+1}.2", f"R{i+9}.2")
        self.assertEqual(check(data)["status"], "pass")
        move(data, "R9.2")
        self.assertEqual(issues(check(data), "KEY.BIAS")[0]["severity"], "error")

    def test_p0_sink_and_source(self):
        data = sample()
        mod = data["manifest"]["modules"][1]
        mod["port"] = "P0"
        for i in range(8):
            old = next(p for p in data["components"]["U1"]["pins"] if p.startswith(f"P3.{i}/"))
            swap(data, f"U1.{old}", f"U1.P0.{i}/AD{i}")
        sink = check(data)
        self.assertEqual(sink["status"], "pass")
        self.assertEqual(sink["loads"]["ports"]["P0"]["limitMa"], 26)
        mod["active"] = "high"
        for i in range(8):
            move(data, f"R{i+1}.2", f"U1.P0.{i}/AD{i}")
            move(data, f"LED{i+1}.K", "U1.GND")
        high = check(data)
        self.assertEqual(len(issues(high, "MCU.P0_PULLUP")), 8)
        self.assertFalse(issues(high, "LED.SERIES"))
        self.assertTrue(issues(high, "LOAD.SOURCE"))
        for i in range(8):
            ref = f"RP{i}"
            data["components"][ref] = json.loads(json.dumps(data["components"]["R9"]))
            for leg, target in [(1, f"U1.P0.{i}/AD{i}"), (2, "U1.VCC")]:
                net = pin(data, target)["net"]
                pin(data, f"{ref}.{leg}")["net"] = net
                next(n for n in data["nets"] if n["id"] == net)["pins"].append(f"{ref}.{leg}")
        restored = check(data)
        self.assertFalse(issues(restored, "MCU.P0_PULLUP"))
        self.assertEqual(restored["status"], "untested")

    def test_led_reversal_bypass_and_missing_resistance(self):
        data = sample()
        swap(data, "LED1.A", "LED1.K")
        report = check(data)
        self.assertEqual(report["status"], "fail")
        self.assertIn("U1.P3.0/RXD", issues(report, "LED.POLARITY")[0]["pins"])
        self.assertFalse(issues(report, "LED.SERIES"))
        data = sample()
        move(data, "LED1.A", "U1.VCC")
        move(data, "R1.1", "U1.VCC")
        report = check(data)
        self.assertEqual(report["status"], "fail")
        self.assertIn("R1.2", issues(report, "LED.SERIES")[0]["pins"])
        self.assertIsNone(report["loads"]["branches"][0]["estimatedMa"])
        data = sample()
        data["components"]["R1"]["properties"]["VALUE"] = "0"
        self.assertTrue(issues(check(data), "LED.SERIES"))


class LoadAndEvidenceTests(unittest.TestCase):
    def test_native_sdf_and_erc(self):
        root = BUILD / 'offline/native'
        if not root.exists():
            self.skipTest('需要 Proteus 原生网表与 ERC 记录')
        for label in (220, 330):
            with self.subTest(ohms=label):
                record, = (root / str(label)).glob('*/verify.report.json')
                self.compare_native(label, record)
        self.assertEqual(check(sample()), check(sample('repeat')))

    def compare_native(self, label, record):
        data = sample(label)
        original = json.dumps(data)
        report = check(data)
        self.assertEqual(json.dumps(data), original)
        coverage = report["coverage"]
        native = json.loads(record.read_text(encoding="utf-8"))
        self.assertEqual(native['exitCode'], 0)
        self.assertTrue(native['originalsUnchanged'])
        for field, name in [('project', 'e1_key.pdsprj'), ('firmware', 'e1_key.hex')]:
            self.assertEqual(native['inputs'][field], sha256((record.parent / name).read_bytes()).hexdigest())
        self.assertEqual(native["erc"]["errors"], 0)
        self.assertEqual((coverage["components"], coverage["nets"]), (28, 46))
        singles = {f"{ref}.{name}" for ref, _, name in native["sdf"]["singlePins"].values()}
        self.assertEqual(set(coverage["singlePins"]), singles)
        self.assertEqual(Counter(coverage["singlePins"].values()), {"unusedOutput": 2, "unusedBidir": 20})
        sdf = (record.parent / 'e1_key.SDF').read_text(encoding='utf-8')
        for i in range(1, 9):
            self.assertIn(f'\nR{i},RES,{label},', sdf)
            self.assertEqual(data['components'][f'R{i}']['properties']['VALUE'], str(label))
        self.assertIn("IMAX=10mA", sdf)
        self.assertIn("RS=3,TLITMIN=10m,VF=2.2V", sdf)
        self.assertIn("+5V,14,CLASS=POWER", sdf)
        # 原生数据分列 VCC/VDD 和 +5V。合并后逐网比较，去掉纯图形终端。
        expected = {}
        for block in sdf.split("*NETLIST,")[1].strip().split("\n\n"):
            rows = block.splitlines()
            if rows[0].strip().isdigit():
                rows.pop(0)
            rail = rows[0].split(",")[0]
            group = expected.setdefault("VCC" if rail in ("+5V", "VCC/VDD") else rail, set())
            for row in rows[1:]:
                fields = row.split(",")
                if len(fields) == 3:
                    group.add(fields[0] + "." + fields[2])
        actual = [{p for p in n["pins"] if data["components"][p.split(".")[0]]["kind"] != "terminal"}
                  for n in data["nets"]]
        self.assertCountEqual(actual, expected.values())

    def test_scenarios(self):
        for ohms, single, total, risks in [
            (220, 12.7, 101.8, {"LOAD.LED": 8, "LOAD.PIN": 8, "LOAD.PORT": 1, "LOAD.CHIP": 1}),
            (330, 8.5, 67.9, {"LOAD.PORT": 1}),
        ]:
            with self.subTest(ohms=ohms):
                report = check(sample(ohms))
                self.assertEqual(report["status"], "pass")
                self.assertEqual(Counter(i["rule"] for i in report["issues"]), risks)
                self.assertTrue(all(i["severity"] == "warning" for i in report["issues"]))
                loads = report["loads"]
                self.assertAlmostEqual(loads["scenarios"]["singleOn"]["estimatedMa"], single, places=1)
                self.assertAlmostEqual(loads["scenarios"]["allOn"]["estimatedMa"], total, places=1)
                self.assertAlmostEqual(loads["chip"]["estimatedMa"], 8 * 2800 / ohms)
                self.assertEqual(loads["ports"]["P3"]["limitMa"], 15)
                self.assertEqual(loads["chip"]["limitMa"], 71)

    def test_missing_parameters_do_not_become_zero_or_default(self):
        for ref, props in [("R1", {}), ("LED1", {"IMAX": "10mA"}), ("LED1", {"VF": "?"})]:
            with self.subTest(ref=ref, props=props):
                data = sample(330)
                data["components"][ref]["properties"] = props
                report = check(data)
                self.assertEqual(report["status"], "untested")
                self.assertIsNone(report["loads"]["chip"]["estimatedMa"])
                self.assertIsNone(report["loads"]["ports"]["P3"]["estimatedMa"])
        data = sample(330)
        data["components"]["LED1"]["properties"] = {"VF": "2.1V"}
        result = check(data)
        self.assertEqual(issues(result, "LOAD.LED")[0]["severity"], "untested")
        self.assertAlmostEqual(result["loads"]["branches"][0]["estimatedMa"], 2900 / 330)
        data["components"]["LED1"].update(device="LED-OTHER", properties={})
        self.assertEqual(check(data)["status"], "untested")

    def test_other_load_on_another_port_prevents_chip_pass(self):
        data = sample(330)
        move(data, "U1.P2.0/A8", "R9.1")
        loads = check(data)["loads"]
        self.assertEqual(loads["chip"]["status"], "untested")
        self.assertEqual(loads["chip"]["otherOutputs"], ["U1.P2.0/A8"])
        self.assertEqual(loads["ports"]["P3"]["status"], "warning")

    def test_other_load_on_same_pin_prevents_pin_pass(self):
        data = sample(330)
        move(data, "R9.1", "U1.P3.0/RXD")
        loads = check(data)["loads"]
        self.assertEqual(loads["branches"][0]["ledStatus"], "pass")
        self.assertEqual(loads["branches"][0]["pinStatus"], "untested")
        self.assertEqual(loads["ports"]["P3"]["status"], "untested")
        self.assertEqual(loads["chip"]["status"], "untested")

    def test_missing_gpio_does_not_shrink_all_on_scenario(self):
        data = sample(330)
        target = "U1.P3.0/RXD"
        key = pin(data, target)["net"]
        del data["components"]["U1"]["pins"]["P3.0/RXD"]
        next(n for n in data["nets"] if n["id"] == key)["pins"].remove(target)
        report = check(data)
        self.assertEqual(report["status"], "fail")
        self.assertEqual(report["loads"]["chip"]["status"], "untested")
        self.assertEqual(report["loads"]["scenarios"]["allOn"], dict(count=8, estimatedMa=None))

    def test_waivers_track_evidence_not_generated_ids(self):
        data = sample()
        original = check(data)
        issue = issues(original, "LOAD.PORT")[0]
        waiver = dict(fingerprint=issue["fingerprint"], reason="已评估全亮工况")
        data["designId"] = "repeat"
        data["nets"].reverse()
        for i, net in enumerate(data["nets"]):
            net["pins"].reverse()
            net["id"] = str(i)
            for ep in net["pins"]:
                pin(data, ep)["net"] = str(i)
        reviewed = check(data, [waiver])
        self.assertEqual(reviewed["waivers"]["applied"], [waiver])
        self.assertTrue(issues(reviewed, "LOAD.PORT")[0]["waived"])
        self.assertEqual(check(sample(330), [waiver])["waivers"]["stale"], [waiver])
        with patch("proteus_compose.erc.RULE_VERSION", 2):
            self.assertEqual(check(data, [waiver])["waivers"]["stale"], [waiver])
        swap(data, "R1.1", "R1.2")
        self.assertEqual(check(data, [waiver])["waivers"]["stale"], [waiver])

    def test_review_reason_and_status(self):
        data = wire("INPUT")
        fp = check(data)["issues"][0]["fingerprint"]
        with self.assertRaisesRegex(ValueError, "reason"):
            check(data, [dict(fingerprint=fp, reason="  ")])
        review = check(data, [dict(fingerprint=fp, reason="保留测试输入")])
        self.assertEqual((review["rawStatus"], review["status"]), ("fail", "pass"))
        unknown = wire("POWER")
        fp = check(unknown)["issues"][0]["fingerprint"]
        review = check(unknown, [dict(fingerprint=fp, reason="尚无手册")])
        self.assertEqual(review["status"], "untested")
        self.assertEqual(len(review["waivers"]["ineligible"]), 1)


if __name__ == "__main__":
    unittest.main()
