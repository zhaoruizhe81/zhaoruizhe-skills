"""无器件库的清单检查，使用真实 MCU 配置和临时 JSON。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proteus_compose.manifest import load_manifest


ROOT = Path(__file__).resolve().parents[1]
MCU = dict(ref="U5", device="AT89C51", clockHz=12000000, minimalSystem=True,
           firmware="未编译/board demo.HEX")
KEYS = dict(id="keys", type="keys", target="U5", port="P1", start=3, count=2,
            active="low", pullOhm=10000)
LEDS = dict(id="leds", type="led_bar", target="U5", port="P3", start=2, count=2,
            active="high", resistanceOhm=330)
RES = dict(ref="R1", device="RES")


class ManifestV2Tests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "manifest.json"

    def load(self, **changes):
        data = dict(schemaVersion=2, name="新电路", components=[RES])
        data.update(changes)
        self.path.write_text(json.dumps(data), encoding="utf-8-sig")
        self.assertEqual(load_manifest(self.path), data)

    def invalid(self, path, *details, **changes):
        with self.assertRaises(ValueError) as caught:
            self.load(**changes)
        message = str(caught.exception)
        self.assertTrue(message.startswith(path + ":"), message)
        for detail in details:
            self.assertIn(detail, message)

    def test_schema(self):
        schema = json.loads((ROOT / "schemas/manifest.v2.schema.json").read_text(encoding="utf-8"))
        fields = schema["properties"]
        self.assertEqual(fields["schemaVersion"]["const"], 2)
        self.assertEqual(set(schema["required"]), {"schemaVersion", "name"})
        self.assertEqual(set(fields["mcu"]["required"]), set(MCU))
        self.assertEqual(set(fields["mcu"]["properties"]["profile"]["enum"]),
                         {"at89c51", "stm32f103c8t6", "bluepill"} |
                         {f"stm32f401{pkg}{mem}{case}6" for pkg,case in [('c','u'),('r','t'),('v','t')]
                          for mem in 'bcde'})
        component = schema["$defs"]["component"]
        self.assertEqual(set(component["required"]), {"ref", "device"})
        names = component["properties"]["properties"]["propertyNames"]
        self.assertIn("SUBPART", names["not"]["enum"])
        self.assertNotRegex("SubPart", names["pattern"])
        self.assertRegex("FREQ", names["pattern"])
        self.assertEqual(component["allOf"][1]["then"]["properties"],
                         {"rotation": {"const": 0}, "part": {"const": "A"}})

    def test_optional_sections_and_no_mcu(self):
        with patch("proteus_compose.manifest_v2.profile_for", side_effect=AssertionError):
            self.load()
            self.load(modules=[], components=[dict(ref="U1", device="74LS160"),
                                              dict(ref="U2", device="74LS10", part="B"),
                                              dict(ref="DISP1", device="7SEG-BCD")],
                      nets=[["U1.Q0", "U2.A", "DISP1.D0"], {"name": "rst", "pins": ["U2.Y", "U1.MR"]}],
                      power_pins=["U1.ENP", "U1.ENT", "U1./LOAD"], ground_pins=["U1.D0", "U1.D1"])
            self.load(nets=[["R1.UNKNOWN", "GND"]])
        self.invalid("/components", components=[])
        self.invalid("/modules", "/mcu", modules=[KEYS])
        for field in ("components", "modules", "nets", "power_pins", "ground_pins"):
            self.invalid("/" + field, **{field: None})
        self.invalid("/powerPins", powerPins=[])
        self.invalid("/name", name="../board")
        for version in (0, 2.0, "2", True, 3):
            self.invalid("/schemaVersion", schemaVersion=version)

    def test_v1_compatible_and_minimal_system(self):
        v1 = load_manifest(ROOT / "examples/e1_key/manifest.json")
        v1["schemaVersion"] = 2
        self.path.write_text(json.dumps(v1), encoding="utf-8")
        self.assertEqual(load_manifest(self.path), v1)
        self.load(mcu=MCU, components=[], modules=[], nets=[], power_pins=[], ground_pins=[])
        self.load(mcu=dict(MCU, ref="CPU10", profile="at89c51"), modules=[dict(KEYS, target="CPU10")])
        self.invalid("/mcu", mcu=None)
        for field in MCU:
            self.invalid("/mcu/" + field, mcu={k: v for k, v in MCU.items() if k != field})
        for key, values in {"ref": ["u5", "GND2", "PWR1"], "device": ["AT89C52"], "clockHz": [True, 0],
                            "minimalSystem": [False, 1], "profile": ["AT89C51", "../profile", 1, None],
                            "firmware": ["", "C:/a.hex", "a/../b.hex", "a.bin", "x}y.hex", "a/NUL.hex"]}.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.invalid("/mcu/" + key, mcu=dict(MCU, **{key: value}))

    def test_component_fields(self):
        self.load(components=[dict(RES, value="10k", rotation=90, at=[-5.5, 2], layerHint=-1),
                              dict(ref="U2", device="74LS10", part="B", rotation=270)])
        for obj, field in [({}, "ref"), ({"ref": "R1"}, "device"), (dict(RES, layers=0), "layers")]:
            self.invalid("/components/0/" + field, components=[obj])
        for field, values in {"ref": ["", "1R", "U1:A", "r1", "R1.1", "GND", "VCC", "PWR9", "GND2"],
                              "device": ["", "POWER", "ground", "VCC", "+5V", 2],
                              "value": ["", " 10k", 220, "220Ω", "x" * 251], "part": ["", "AB", "a", 1],
                              "rotation": [True, 45, 90.0, 360], "layerHint": [None, False, 0.0],
                              "at": [None, [], [0], [1, 2, 3]], "properties": [None, [], "x"]}.items():
            for value in values:
                with self.subTest(field=field, value=value):
                    self.invalid("/components/0/" + field, components=[dict(RES, **{field: value})])
        for coord in (False, "5", float("nan"), float("inf"), 10**350):
            self.invalid("/components/0/at/1", components=[dict(RES, at=[1, coord])])

    def test_clock_source(self):
        for device in ("DCLOCK", "dclock"):
            clock = dict(ref="CLK1", device=device, properties={"FREQ": "2Hz"})
            self.load(components=[clock])
            self.load(components=[dict(clock, rotation=0, part="A")])
            self.invalid("/components/0/part", "DCLOCK", components=[dict(clock, part="B")])
            for angle in (90, 180, 270):
                self.invalid("/components/0/rotation", "DCLOCK", components=[dict(clock, rotation=angle)])

    def test_properties_and_duplicate_keys(self):
        self.load(components=[dict(RES, properties={"VALUE": "10k", "TOL": "5%"})])
        for key in ("PROGRAM", "clock", "Package", "SUBPART", "subpart", "PART", "MODEL", "MODDLL", "PRIMTYPE",
                    "FREQ=2", "A\nB", "B}", " key"):
            self.invalid("/components/0/properties/" + key, components=[dict(RES, properties={key: "x"})])
        for value in (None, 0, True, "", "x\n", "a\x00b", "x}{PROGRAM=test.hex", "测试"):
            self.invalid("/components/0/properties/TOL", components=[dict(RES, properties={"TOL": value})])
        self.invalid("/components/0/properties/value", "/components/0/value",
                     components=[dict(RES, value="10k", properties={"value": "100"})])
        self.invalid("/components/0/properties/tol", "/components/0/properties/TOL",
                     components=[dict(RES, properties={"TOL": "1%", "tol": "2%"})])
        self.path.write_text('{"schemaVersion":2,"components":[{"properties":{"A/B":1,"A/B":2}}]}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "/components/0/properties/A~1B: 重复 JSON 键"):
            load_manifest(self.path)

    def test_ref_ownership(self):
        gate = dict(ref="U2", device="74LS10", part="A")
        self.invalid("/components/1/ref", "/components/0/ref", components=[gate, dict(gate, part="B")])
        for ref, origin in [("U5", "/mcu/ref"), ("Y1", "/mcu"), ("C1", "/mcu"), ("C2", "/mcu"),
                            ("R9", "/modules/0"), ("K2", "/modules/0"), ("R10", "/modules/0"),
                            ("LED1", "/modules/1"), ("R2", "/modules/1")]:
            self.invalid("/components/0/ref", origin, ref, mcu=MCU, modules=[KEYS, LEDS],
                         components=[dict(RES, ref=ref)])
        self.load(mcu=MCU, modules=[LEDS, KEYS], components=[dict(RES, ref="R3"), dict(RES, ref="R11")])

    def test_module_ranges_and_io_ownership(self):
        self.invalid("/modules/0/target", "U5", mcu=MCU, modules=[dict(KEYS, target="U1")])
        self.invalid("/modules/1/type", mcu=MCU, modules=[KEYS, dict(KEYS, id="other")])
        self.invalid("/modules/1/id", mcu=MCU, modules=[KEYS, dict(LEDS, id="keys")])
        self.invalid("/modules/0/count", "P1.8", mcu=MCU, modules=[dict(KEYS, start=7)])
        self.invalid("/modules/1/port", "/modules/0/port", "U5.P1.3", mcu=MCU,
                     modules=[KEYS, dict(LEDS, port="P1")], components=[])
        for pin in ("U5.P3.2", "U5.12", "U5.p3.2/$INT0$", "LED1.K", "R1.2"):
            self.invalid("/nets/0/0", "/modules/0", mcu=MCU, modules=[LEDS], components=[], nets=[[pin, "GND"]])
        for pin in ("U5.19", "U5./EA", "U5.$EA$", "U5.RST", "C1.1", "Y1.2", "U5.20"):
            self.invalid("/power_pins/0", "/mcu", mcu=MCU, power_pins=[pin])

    def test_networks_and_supply_conflicts(self):
        self.load(mcu=MCU, components=[RES, dict(ref="D1", device="LED-GREEN")],
                  nets=[["VCC", "R1.1"], ["R1.2", "D1.A"], {"name": "out", "pins": ["D1.K", "U5.P2.3"]}])
        self.invalid("/nets/0", "短接", nets=[["VCC", "R1.1", "GND"]])
        self.invalid("/nets/0", "重复", nets=[["VCC", "VCC"]])
        self.invalid("/nets/0/1", "/nets/0/0", nets=[["R1.1", "R1.1"]])
        self.invalid("/ground_pins/0", "/power_pins/0", "短接", power_pins=["R1.1"], ground_pins=["R1.1"])
        self.invalid("/power_pins/0", "/nets/0/pins/1", "短接", nets=[dict(name="low", pins=["GND", "R1.1"])],
                     power_pins=["R1.1"])
        self.invalid("/nets/1/1", "/nets/0/0", mcu=MCU, nets=[["U5.P2.3", "R1.2"], ["R1.1", "U5.24"]])
        self.invalid("/ground_pins/0", "/nets/0/1", nets=[["R1.OUT", "R1.in"]], ground_pins=["R1.IN"])
        self.invalid("/nets/1/name", "/nets/0/name", nets=[dict(name="rst", pins=["GND", "R1.1"]),
                                                          dict(name="RST", pins=["VCC", "R1.2"])])

    def test_bad_endpoint_and_net_structure(self):
        for net in (None, "R1.1", [], ["R1.1"]):
            self.invalid("/nets/0", nets=[net])
        for pin in ("", "R1", "R1.", "R1..1", ".1", "R1. 1", "R1.1\n", 0, [], None):
            self.invalid("/nets/0/1", nets=[["VCC", pin]])
        self.invalid("/nets/0/pins/1", "U8", nets=[dict(name="clock", pins=["R1.1", "U8.CLK"])])
        self.invalid("/nets/0/name", nets=[dict(pins=["R1.1", "R1.2"])])
        self.invalid("/nets/0/pins", nets=[dict(name="clock", pins=[])])
        self.invalid("/nets/0/pin", nets=[dict(name="clock", pin=[])])
        for name in ("N$001", "VCC_PWR1", "GND_GND1", "a\nb", "", 1):
            self.invalid("/nets/0/name", nets=[dict(name=name, pins=["R1.1", "R1.2"])])
        self.invalid("/power_pins/0", power_pins=["GND"])
        self.invalid("/ground_pins/0", "越界", mcu=MCU, ground_pins=["U5.P1.8"])


if __name__ == "__main__":
    unittest.main()
