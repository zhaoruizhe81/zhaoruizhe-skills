"""Static v1 contract tests. Use in-memory mutations so the example stays intact."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from proteus_compose.manifest import load_manifest


ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/e1_key/manifest.json"
SCHEMA = ROOT / "schemas/manifest.v1.schema.json"


def read_text(text):
    with patch.object(Path, "read_text", return_value=text) as read:
        data = load_manifest(EXAMPLE)
        read.assert_called_once()
        return data


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.mcu = self.data["mcu"]
        self.keys, self.leds = self.data["modules"]

    def invalid(self, pointer, *details):
        with self.assertRaises(ValueError) as error:
            read_text(json.dumps(self.data))
        message = str(error.exception)
        self.assertTrue(message.startswith(pointer + ":"), message)
        for detail in details:
            self.assertIn(detail, message)

    def test_example_and_schema(self):
        self.assertEqual(load_manifest(EXAMPLE), self.data)
        self.assertEqual(self.mcu["firmware"], "firmware/e1_key.hex")
        self.assertEqual((self.keys["count"], self.leds["count"]), (4, 8))
        self.assertEqual(self.leds["resistanceOhm"], 220)
        schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
        self.assertEqual(schema["properties"]["schemaVersion"]["const"], self.data["schemaVersion"])
        self.assertEqual(set(schema["required"]), set(self.data))
        self.assertEqual(set(schema["properties"]["mcu"]["required"]), set(self.mcu))
        self.assertEqual(set(schema["$defs"]["module"]["properties"]), self.keys.keys() | self.leds.keys())

    def test_absent_hex_single_groups_and_order(self):
        self.mcu["firmware"] = "未生成的固件/test image.HEX"
        self.keys.update(active="high", port="P0", count=8)
        self.leds.update(active="high", port="P2", start=7, count=1, resistanceOhm=330)
        for groups in ([self.keys], [self.leds], [self.leds, self.keys]):
            with self.subTest(groups=groups):
                self.data["modules"] = groups
                self.assertEqual(read_text(json.dumps(self.data)), self.data)

    def test_malformed_and_duplicate_keys(self):
        for text, pointer in [
            ("{", "/"), ("null", "/"), ("[]", "/"),
            ('{"name":"a","name":"b"}', "/name"),
            ('{"mcu":{"ref":"U1","ref":"U1"}}', "/mcu/ref"),
            (r'{"modules":[{},{"id":1,"\u0069d":2}]}', "/modules/1/id"),
            ('{"a/b~":1,"a/b~":2}', "/a~1b~0"),
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError) as error:
                read_text(text)
            self.assertTrue(str(error.exception).startswith(pointer + ":"))

    def test_all_fields_required_and_unknown_fields_rejected(self):
        for path, obj in [("", self.data), ("/mcu", self.mcu),
                          ("/modules/0", self.keys), ("/modules/1", self.leds)]:
            for field in list(obj):
                with self.subTest(path=path, field=field):
                    original = obj.pop(field)
                    self.invalid(f"{path}/{field}")
                    obj[field] = original
            obj["clokHz"] = 1
            self.invalid(f"{path}/clokHz")
            del obj["clokHz"]
        self.keys["resistanceOhm"] = 220
        self.invalid("/modules/0/resistanceOhm")
        del self.keys["resistanceOhm"]
        self.leds["pullOhm"] = 10000
        self.invalid("/modules/1/pullOhm")

    def test_types_values_and_cardinality(self):
        for obj, path, fields in [
            (self.data, "", {"schemaVersion": [3, True, "1", 1.0], "mcu": [None, []],
                             "modules": [None, {}, [], [self.keys] * 3]}),
            (self.mcu, "/mcu", {"ref": ["U2"], "device": ["AT89C52"],
                                "minimalSystem": [False, 1, "true"], "clockHz": [True, 0, -1, 12.0]}),
            (self.keys, "/modules/0", {"type": ["matrix", []], "id": [0, "", "  ", "a\nb"],
                                       "target": ["U2", 1], "port": ["P4", "p0", "P0.1", 0],
                                       "active": ["LOW", False], "start": [-1, 8, False, 0.0],
                                       "count": [0, True, "4", 4.0], "pullOhm": [-1, 0, True, "10k"]}),
            (self.leds, "/modules/1", {"resistanceOhm": [False, -1, 0, 220.0, "220"]}),
        ]:
            for field, values in fields.items():
                original = obj[field]
                for value in values:
                    with self.subTest(path=path, field=field, value=value):
                        obj[field] = value
                        self.invalid(f"{path}/{field}")
                obj[field] = original
        self.data["modules"] = [[]]
        self.invalid("/modules/0")

    def test_bad_names_and_relative_paths(self):
        for name in (None, "", ".", "..", "a/b", "a\\b", "a.", "a ", "NUL.txt", "Lpt1", "a\0b"):
            with self.subTest(name=name):
                self.data["name"] = name
                self.invalid("/name")
        self.data["name"] = "test board"
        for firmware in (None, "", "x.bin", ".hex", "x/.hex", "../x.hex", "a/../x.hex", "./x.hex",
                         "/x.hex", "C:/x.hex", "C:x.hex", r"..\x.hex", r"\\host\x.hex", "x//y.hex",
                         "x./a.hex", "nul/x.hex", "COM2.foo.hex", "a:b.hex", "a?.hex", "a}.hex",
                         "x.hex ", "a\nx.hex", "x\x00.hex"):
            with self.subTest(firmware=firmware):
                self.mcu["firmware"] = firmware
                self.invalid("/mcu/firmware")

    def test_resolved_path_outside_project(self):
        with patch.object(Path, "resolve", side_effect=[EXAMPLE.parent, ROOT / "outside.hex"]):
            self.invalid("/mcu/firmware", "超出")

    def test_duplicate_ids_and_groups(self):
        self.leds["id"] = self.keys["id"]
        self.invalid("/modules/1/id", "/modules/0/id")
        for module in (self.keys, self.leds):
            self.data["modules"] = [module, dict(module, id="other")]
            self.invalid("/modules/1/type", "/modules/0/type")

    def test_first_overflowing_pin(self):
        for start, count in [(0, 9), (7, 2), (4, 100)]:
            self.leds.update(start=start, count=count)
            self.invalid("/modules/1/count", "P3.8")

    def test_shared_port_disjoint_then_overlapping_bits(self):
        self.leds.update(port="P1", start=4, count=4)
        self.assertEqual(read_text(json.dumps(self.data)), self.data)
        self.leds["start"] = 3
        for _ in range(2):
            self.invalid("/modules/1/port", "/modules/0/port", "U1.P1.3", "keys", "lights")
            self.data["modules"].reverse()


if __name__ == "__main__":
    unittest.main()
