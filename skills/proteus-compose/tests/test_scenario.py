"""离线场景 v1 及四键八灯实物端点映射。"""

from copy import deepcopy
import json
from pathlib import Path
import re
import tempfile
import unittest

from proteus_compose import snapshots
from proteus_compose.manifest import load_manifest
from proteus_compose.scenario import groups, load_scenario


ROOT = Path(__file__).resolve().parents[1]
OFFLINE = ROOT / "build/offline"
ELECTRICAL = OFFLINE / "220/e1_key.electrical.json"
HOLD = dict(signal="U1.P3", fromMs=0, untilMs=10, holds="FF")
STEPS = dict(signal="U1.P3", fromMs=0, firstWithinMs=30, sequence=["AA", "55", "AA", "55", "AA"],
             stepMs=250, toleranceMs=5, cycleSteps=2)


def action(at, key, state="pressed"):
    return dict(atMs=at, key=key, state=state)


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "scenario.json"
        self.manifest = load_manifest(ROOT / "examples/e1_key/manifest.json")
        self.data = dict(schemaVersion=1, name="静置", durationMs=10, actions=[], expect=[HOLD.copy()])

    def load(self, electrical=None):
        self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8-sig")
        return load_scenario(self.path, self.manifest, electrical)

    def invalid(self, **changes):
        original = self.data
        self.data = {**original, **changes}
        with self.subTest(changes=changes), self.assertRaises(ValueError):
            self.load()
        self.data = original

    def test_documented_k2_unchanged_and_schema_fields(self):
        text = (ROOT / "references/offline-8051.md").read_text(encoding="utf-8")
        blocks = re.findall(r"```json\s*(.*?)```", text, re.S)
        self.data = json.loads(next(block for block in blocks if '"k2_reverse"' in block))
        result = self.load()
        self.assertEqual(groups(result, self.manifest), [
            dict(atMs=3000, indices=[0], value=0xFD), dict(atMs=3100, indices=[1], value=0xFF)])
        self.assertEqual(result, self.data)
        schema = snapshots.read_json(ROOT / "schemas/scenario.v1.schema.json")
        self.assertEqual(set(schema["required"]), set(result))
        self.assertFalse(schema["additionalProperties"])
        for kind, obj in zip(("action", "holds", "sequence"), [result["actions"][0], *result["expect"]]):
            spec = schema["$defs"][kind]
            self.assertFalse(spec["additionalProperties"])
            self.assertLessEqual(set(spec["required"]), set(obj))
            self.assertLessEqual(set(obj), set(spec["properties"]))

    def test_no_actions_and_short_window(self):
        self.data["expect"] = [dict(HOLD, signal="U1.P1", requireReads=False),
                               dict(STEPS, untilMs=1, requireReads=True),
                               dict(signal="U1.P3", fromMs=9, firstWithinMs=0, sequence=["00"])]
        result = self.load()
        self.assertEqual(result, self.data)
        self.assertEqual(groups(result, self.manifest), [])

    def test_simultaneous_actions_preserve_bits_indices_and_module_id(self):
        self.manifest["modules"][0]["id"] = "输入.左"
        self.manifest["modules"].reverse()
        self.data["actions"] = [action(0, "输入.左.K2"), action(0, "K1"), action(1, "K2", "released"),
                                action(3, "K4"), action(3, "输入.左.K3"), action(4, "K4", "released"),
                                action(9, "K3", "released"), action(9, "输入.左.K1", "released")]
        self.data["expect"] = [dict(signal="U1.P1", afterAction=7, firstWithinMs=1, sequence=["FF"])]
        result = self.load()
        self.assertEqual(groups(result, self.manifest), [
            dict(atMs=0, indices=[0, 1], value=0xFC), dict(atMs=1, indices=[2], value=0xFE),
            dict(atMs=3, indices=[3, 4], value=0xF2), dict(atMs=4, indices=[5], value=0xFA),
            dict(atMs=9, indices=[6, 7], value=0xFF)])
        self.assertEqual(result, self.data)
        self.invalid(actions=[action(0, "keys.K1")])

    def test_json_objects_and_duplicate_fields(self):
        for text in ("{", "null", "[]", '{"name":"a","name":"b"}',
                     r'{"actions":[{"key":"K1","\u006bey":"K2"}]}',
                     '{"expect":[{"holds":"FF","holds":"00"}]}'):
            self.path.write_text(text, encoding="utf-8")
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "重复" if ":" in text else "/"):
                load_scenario(self.path, self.manifest)

    def test_required_fields_types_and_unknown_fields(self):
        self.data["actions"] = [action(0, "K1")]
        self.data["expect"].append(deepcopy(STEPS))
        for obj in (self.data, self.data["actions"][0], *self.data["expect"]):
            for key in list(obj):
                if key == "cycleSteps":
                    continue
                value = obj.pop(key)
                self.invalid()
                obj[key] = value
            obj["other"] = False
            self.invalid()
            del obj["other"]
        for key, bad in {"name": [None, 1, "", "  "], "schemaVersion": [True, 1.0, "1", 2],
                         "durationMs": [0, -1, 10.0, "10", True], "actions": [None, {}, [None]],
                         "expect": [{}, [], [None], [[]], [{}]]}.items():
            for value in bad:
                self.invalid(**{key: value})

    def test_action_bounds_alias_conflicts_and_noops(self):
        for at in (True, 0.0, -1, 10, 11, "0"):
            self.invalid(actions=[action(at, "K1")])
        for key in ("k1", "K0", "K5", "K01", "K1 ", "lights.K1", "other.K2", "U1.P1.0", [], None):
            self.invalid(actions=[action(0, key)])
        for state in (True, "down", "released", {}):
            self.invalid(actions=[action(0, "K1", state)])
        for actions in ([action(2, "K1"), action(1, "K2")],
                        [action(2, "K1"), action(2, "keys.K1")],
                        [action(2, "keys.K1"), action(2, "K2"), action(2, "K1", "released")],
                        [action(0, "K1"), action(1, "K1")],
                        [action(0, "K1"), action(1, "K1", "released"), action(2, "keys.K1", "released")]):
            self.invalid(actions=actions)

    def test_assertion_modes_windows_and_values(self):
        for spec in (HOLD, STEPS):
            for field, bad in {"signal": ["U1.P0", "P1", "U1.P3.0", []], "requireReads": [1, "true", None],
                               "fromMs": [-1, True, 1.0, 10], "untilMs": [0, 11, True, 1.0, None]}.items():
                for value in bad:
                    self.invalid(expect=[dict(spec, **{field: value})])
            self.invalid(expect=[dict(spec, fromMs=4, untilMs=4)])
            self.invalid(expect=[dict(spec, fromMs=4, untilMs=3)])
        for value in ("ff", "0xFF", "F", "FFF", "FF\n", "ＡＡ", "FG", 255, None):
            self.invalid(expect=[dict(HOLD, holds=value)])
            self.invalid(expect=[dict(STEPS, sequence=["AA", value, "AA"])])
        self.invalid(expect=[dict(HOLD, **STEPS)])
        self.invalid(expect=[dict(HOLD, firstWithinMs=1)])
        self.invalid(expect=[dict(HOLD, afterAction=0)])
        self.invalid(expect=[dict(STEPS, afterAction=0)])
        anchored = dict(signal="U1.P1", firstWithinMs=1, sequence=["FE"], afterAction=0)
        self.invalid(expect=[anchored])
        self.data["actions"] = [action(3, "K1")]
        for index in (-1, False, 0.0, 1, "0"):
            self.invalid(expect=[dict(anchored, afterAction=index)])
        self.invalid(expect=[dict(anchored, untilMs=3)])
        self.invalid(expect=[dict(anchored, untilMs=2)])

    def test_sequence_timing_and_every_cycle_offset(self):
        for field, bad in {"sequence": ["AA", [], ["AA"], ["AA", "AA", "AA"], ["AA", "55", "AA", "00", "AA"]],
                           "firstWithinMs": [-1, True, 0.0], "stepMs": [0, -1, True, 250.0],
                           "toleranceMs": [-1, 250, 251, False, 0.0], "cycleSteps": [0, 1, 3, 5, 6, 2.0, True]}.items():
            for value in bad:
                self.invalid(expect=[dict(STEPS, **{field: value})])
        self.data["expect"] = [dict(STEPS, stepMs=1, toleranceMs=0), dict(STEPS, toleranceMs=249)]
        self.assertEqual(self.load(), self.data)

    def test_undefined_manifest_wiring_even_when_idle(self):
        mcu = self.manifest["mcu"]
        keys, leds = self.manifest["modules"]
        for obj, changes in ((mcu, dict(device="AT89C52", ref="U2", clockHz=11_059_200, minimalSystem=False)),
                             (keys, dict(id="lights", active="high", start=False, count=3, target="U2", port="P0")),
                             (leds, dict(active="high", count=7, port="P2", start=1, target="U2"))):
            for key, value in changes.items():
                original = obj[key]
                obj[key] = value
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    self.load()
                obj[key] = original
        for modules in ([], [keys], [leds], [keys, keys], [leds, leds]):
            self.manifest["modules"] = modules
            with self.subTest(modules=modules), self.assertRaises(ValueError):
                self.load()

    def test_matching_electrical_snapshot_is_required_when_supplied(self):
        self.assertEqual(self.load(ELECTRICAL), self.data)
        revised = OFFLINE / "330/e1_key.electrical.json"
        with self.assertRaisesRegex(ValueError, "不同版"):
            self.load(revised)
        self.manifest = load_manifest(OFFLINE / "330/input/manifest.json")
        self.assertEqual(self.load(revised), self.data)

    def reject_resealed(self, doc, detail):
        body = {k: doc[k] for k in ("name", "manifest", "inputs", "libraries", "nets", "components")}
        doc["designId"] = snapshots.fingerprint(body)
        del doc["digest"]
        doc["digest"] = snapshots.fingerprint(doc)
        path = self.path.with_name("swapped.electrical.json")
        path.write_text(json.dumps(doc), encoding="utf-8")
        snapshots.load(path, "electrical", self.manifest)
        with self.assertRaisesRegex(ValueError, detail):
            self.load(path)

    def test_resealed_swaps_checked_without_actions(self):
        for a, b, detail in (("K1.1", "K2.1", "K1"), ("K4.2", "R12.2", "R12"),
                             ("R9.1", "R10.1", "R9"), ("LED7.K", "LED8.K", "LED7"),
                             ("LED1.A", "LED1.K", "LED1"), ("R7.1", "R8.1", "R7"),
                             ("U1.P1.0", "U1.P1.1", "P1.0"), ("U1.P3.0/RXD", "U1.P3.1/TXD", "P3.0")):
            with self.subTest(a=a, b=b):
                doc = snapshots.read_json(ELECTRICAL)
                for net in doc["nets"]:
                    for i, ep in enumerate(net["pins"]):
                        if ep in (a, b):
                            new_ep = b if ep == a else a
                            net["pins"][i] = new_ep
                            ref, name = new_ep.split(".", 1)
                            doc["components"][ref]["pins"][name]["net"] = net["id"]
                self.reject_resealed(doc, detail)

    def test_resealed_wrong_origin_or_physical_pin(self):
        for ref, key, value in (("K3", "module", "lights"), ("LED8", "origin", "/modules/0"),
                                ("R9", "module", "mcu"), ("LED6", "device", "BUTTON")):
            with self.subTest(ref=ref):
                doc = snapshots.read_json(ELECTRICAL)
                doc["components"][ref][key] = value
                self.reject_resealed(doc, ref)
        for ep, key, value in (("U1.P1.0", "number", "2"), ("U1.P3.7/$RD$", "use", "keys"),
                               ("U1.P1.3", "hidden", True), ("U1.P3.1/TXD", "type", "INPUT"),
                               ("LED8.A", "hidden", True), ("K3.1", "number", "2"), ("R2.2", "type", "INPUT")):
            with self.subTest(ep=ep):
                doc = snapshots.read_json(ELECTRICAL)
                ref, name = ep.split(".", 1)
                doc["components"][ref]["pins"][name][key] = value
                self.reject_resealed(doc, re.escape(ep))

    def test_resealed_extra_driver_on_released_upper_bit(self):
        doc = snapshots.read_json(ELECTRICAL)
        doc["nets"] = [net for net in doc["nets"] if net["pins"] != ["U1.P1.7"]]
        ground = next(net for net in doc["nets"] if net["supply"] == "GND")
        ground["pins"].append("U1.P1.7")
        doc["components"]["U1"]["pins"]["P1.7"]["net"] = "GND"
        self.reject_resealed(doc, "U1.P1.7")


if __name__ == "__main__":
    unittest.main()
