"""STM32 v2 的离线清单、封装与板级符号检查。"""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from proteus_compose.manifest import load_manifest
from proteus_compose.profiles import canonical_pin, profile_for
from proteus_compose.signals import CircuitMap


ROOT = Path(__file__).resolve().parents[1]
CHIP = dict(ref="U1", device="STM32F103C8", profile="stm32f103c8t6", clockHz=8000000,
            minimalSystem=True, firmware="firmware/button.hex")
BOARD = dict(CHIP, device="BLUEPILL", profile="bluepill")
LEGACY = dict(CHIP, device="AT89C51", profile="at89c51", clockHz=12000000)

# ST STM32F103C(8-B)Tx.xml 的 Position 顺序，每行一侧。
LQFP48 = """
VBAT PC13-TAMPER-RTC PC14-OSC32_IN PC15-OSC32_OUT PD0-OSC_IN PD1-OSC_OUT NRST VSSA VDDA PA0-WKUP PA1 PA2
PA3 PA4 PA5 PA6 PA7 PB0 PB1 PB2 PB10 PB11 VSS VDD
PB12 PB13 PB14 PB15 PA8 PA9 PA10 PA11 PA12 PA13 VSS VDD
PA14 PA15 PB3 PB4 PB5 PB6 PB7 BOOT0 PB8 PB9 VSS VDD
""".split()


def manifest(mcu=CHIP, **fields):
    data = dict(schemaVersion=2, name="button", **fields)
    if mcu is not None:
        data["mcu"] = mcu
    return data


class Stm32ManifestTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "manifest.json"

    def load(self, mcu=CHIP, **fields):
        data = manifest(mcu, **fields)
        self.path.write_text(json.dumps(data), encoding="utf-8")
        loaded = load_manifest(self.path)
        self.assertEqual(loaded, data)
        return loaded

    def invalid(self, path, mcu=CHIP, **fields):
        with self.assertRaisesRegex(ValueError, f"^{path}:") as caught:
            self.load(mcu, **fields)
        return str(caught.exception)

    def test_lqfp48_and_library_names(self):
        data = manifest()
        profile = profile_for(data)
        self.assertEqual(profile["package"], "QFP50P900X900X160-48")
        self.assertEqual(len(LQFP48), 48)
        for number, label in enumerate(LQFP48, 1):
            base = label.partition("-")[0]
            if base.startswith("P"):
                base = f"{base[:2]}.{base[2:]}"
            for spelling in (str(number), label):
                self.assertEqual(canonical_pin(data, f"U1.{spelling}"), f"U1.{base}")
        for name, expected in [("PA0", "PA.0"), ("pa.0", "PA.0"), ("PC13_RTC", "PC.13"),
                               ("OSCIN_PD0", "PD.0"), ("OSCOUT_PD1", "PD.1"), ("PA9/USART1_TX", "PA.9")]:
            self.assertEqual(canonical_pin(data, f"U1.{name}"), f"U1.{expected}")
        self.assertEqual(canonical_pin(data, "U2.10"), "U2.10")
        profile["ports"]["PA"]["pins"][0] = 99
        self.assertEqual(profile_for(data)["ports"]["PA"]["pins"][0], 10)

    def test_bluepill_headers_and_onboard_devices(self):
        data = manifest(BOARD)
        board = profile_for(data)
        self.assertEqual(board["package"], "")
        self.assertEqual(board["systemPins"], {"VBAT": 1, "RESET": 7, "VDD": "", "VSS": ""})
        self.assertEqual(board["onboard"]["led"], {"pin": "PC13", "active": "low"})
        self.assertEqual(board["onboard"]["boot"]["BOOT0"], 0)
        self.assertEqual(board["onboard"]["supply"]["VDD"], "3V3")
        self.assertEqual(board["clockSources"], {"HSI": 8000000})
        self.assertEqual({name: len(pins) for name, pins in board["headers"].items()},
                         {"H1": 20, "H2": 20, "SWD": 4})
        for pin, gpio in [("10", "PA.0"), ("H1.5", "PA.0"), ("H1.10", "PA.5"),
                          ("H2.20", "PB.12"), ("H1.2", "PC.13"), ("NRST", "RESET")]:
            self.assertEqual(canonical_pin(data, f"U1.{pin}"), f"U1.{gpio}")
        for pin in ("5", "6", "20", "34", "37", "PA13", "PA14", "PB2", "PD0", "PD1", "SWD.2", "H1.21"):
            self.invalid("/nets/0/0", BOARD, nets=[[f"U1.{pin}", "GND"]])
        self.load(BOARD)
        for pin in ("VBAT", "1", "H1.1"):
            error = self.invalid("/nets/0/1", BOARD, nets=[["3V3", f"U1.{pin}"]])
            self.assertIn("U1.VBAT", error)
            self.assertIn("/mcu/minimalSystem", error)

    def test_all_gpio_slots(self):
        chip = profile_for(manifest())
        for mcu, count in ((CHIP, 37), (BOARD, 32)):
            data = manifest(mcu)
            profile = profile_for(data)
            self.assertEqual(profile["architecture"], "cortex-m3")
            self.assertEqual((profile["programBytes"], profile["sramBytes"]), (65536, 20480))
            numbers = []
            for port, values in profile["ports"].items():
                self.assertEqual((len(values["pins"]), len(values["functions"])), (16, 16))
                for bit, number in enumerate(values["pins"]):
                    name = f"U1.{port}{bit}"
                    if number is None:
                        self.invalid("/nets/0/0", mcu, nets=[[name, "GND"]])
                        continue
                    numbers.append(number)
                    self.assertEqual(number, chip["ports"][port]["pins"][bit])
                    self.assertEqual(values["functions"][bit], chip["ports"][port]["functions"][bit])
                    for ep in (name, f"U1.{number}"):
                        self.assertEqual(canonical_pin(data, ep), f"U1.{port}.{bit}")
            self.assertEqual(len(set(numbers)), count)

    def test_external_button_led_and_rails(self):
        components = [dict(ref=ref, device=device) for ref, device in
                      [("K1", "BUTTON"), ("LED1", "LED-RED"), ("R1", "RES"), ("R2", "RES")]]
        for mcu in (CHIP, BOARD):
            self.load(mcu, components=components, modules=[], peripherals=[], nets=[
                dict(name="button", pins=["U1.PA0-WKUP", "R1.1", "K1.1"]), ["R1.2", "3V3"],
                ["GND", "K1.2"], ["3V3", "R2.1"], ["R2.2", "LED1.A"], ["LED1.K", "U1.PC13"]])
            for field in ("modules", "peripherals"):
                self.invalid(f"/{field}", mcu, **{field: [{}]})
            self.invalid("/components/0/ref", mcu, components=[dict(ref="SYSR1", device="RES")])
            self.invalid("/mcu/ref", dict(mcu, ref="SYS1"))
        self.load(components=components, nets=[["VCC", "R1.1"], ["5V", "R2.1"]])
        self.assertIn("重复", self.invalid("/nets/0", nets=[["VCC", "5V"]]))
        for rails in (["3V3", "5V"], ["VCC", "3V3"], ["3V3", "GND"], ["5V", "5V"]):
            self.invalid("/nets/0", nets=[rails])

    def test_legacy_rails(self):
        parts = [dict(ref="R1", device="RES")]
        for mcu in (LEGACY, None):
            self.load(mcu, components=parts, nets=[["VCC", "R1.1"], dict(name="low", pins=["R1.2", "GND"])])
            for rail in ("3V3", "5V"):
                self.invalid("/nets/0/0", mcu, components=parts, nets=[[rail, "R1.1"]])
                self.invalid("/nets/0/pins/1", mcu, components=parts, nets=[dict(name="hi", pins=["R1.1", rail])])

    def test_alias_ownership_and_bad_pins(self):
        for mcu, first, second in [(CHIP, "PA0-WKUP", "10"), (CHIP, "PA.0", "PA0"),
                                   (CHIP, "PC13_RTC", "2"), (BOARD, "H1.5", "PA0")]:
            error = self.invalid("/nets/1/1", mcu, nets=[[f"U1.{first}", "GND"], ["GND", f"U1.{second}"]])
            self.assertIn("/nets/0/0", error)
        for pin in ("0", "49", "PA16", "PB.16", "PE0", "PC0", "PD2", "PA1-WKUP", "PA0/USART1_TX", "None"):
            self.invalid("/nets/0/pins/1", nets=[dict(name="invalid", pins=["3V3", f"U1.{pin}"])])

    def test_signal_map_and_legacy_vcc(self):
        for mcu, count in ((CHIP, 37), (BOARD, 32)):
            data = self.load(dict(mcu, ref="U5"),
                             components=[dict(ref="K1", device="BUTTON"), dict(ref="R1", device="RES")],
                             nets=[dict(name="key", pins=["U5.PA0-WKUP", "K1.1"]), ["GND", "K1.2"],
                                   ["R1.1", "3V3"], ["R1.2", "VCC"]])
            mapping = CircuitMap(data)
            self.assertEqual(len(mapping.pins), count)
            for name in ("U5.PA0", "U5.10", "K1.1", "net:key"):
                self.assertEqual(mapping.pin(name).name, "U5.PA.0")
            self.assertEqual([net.supply for net in mapping.nets], [None, "GND", "3V3", "5V"])

    def test_system_swd_boot_and_oscillator(self):
        for pin in ("NRST", "7", "VDD", "VSS", "1", "8", "9", "23", "24", "35", "36", "47", "48",
                    "BOOT0", "PB2", "20", "PA.13", "PA14", "37"):
            self.assertIn("/mcu/minimalSystem", self.invalid("/nets/0/0", nets=[[f"U1.{pin}", "GND"]]))
        self.load(nets=[["U1.PD0", "U1.PD1"]])
        for pin in ("OSCIN_PD0", "OSCOUT_PD1", "PD0", "PD.1", "5", "6"):
            self.assertIn("/mcu/minimalSystem", self.invalid("/nets/0/0", dict(CHIP, clockSource="HSE"),
                                                             nets=[[f"U1.{pin}", "GND"]]))

    def test_device_clock_and_firmware(self):
        for mcu in (CHIP, BOARD):
            for suffix in ("hex", "ELF", "AxF"):
                self.load(dict(mcu, firmware=f"firmware/button.{suffix}", clockSource="HSI"))
            for path in ("x.bin", ".elf", "../app.axf", "C:/app.elf", "NUL.AXF", "a//b.hex", None):
                self.invalid("/mcu/firmware", dict(mcu, firmware=path))
            for freq in (72000000, 8000000.0, True):
                self.invalid("/mcu/clockHz", dict(mcu, clockHz=freq))
            self.invalid("/mcu/profile", {key: value for key, value in mcu.items() if key != "profile"})
            self.invalid("/mcu/profile", dict(mcu, profile="../other"))
            self.invalid("/mcu/clockSource", dict(mcu, clockSource="PLL"))
            self.invalid("/mcu/minimalSystem", dict(mcu, minimalSystem=False))
        self.load(dict(CHIP, clockSource="HSE"))
        self.invalid("/mcu/clockSource", dict(BOARD, clockSource="HSE"))
        self.invalid("/mcu/profile", dict(CHIP, profile="bluepill"))
        self.invalid("/mcu/profile", dict(BOARD, profile="stm32f103c8t6"))
        with patch.object(Path, "resolve", side_effect=[self.path.parent, self.path.parent.parent / "outside.elf"]):
            self.assertIn("超出", self.invalid("/mcu/firmware", dict(CHIP, firmware="app.elf")))

    def test_schema(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("未安装可选 jsonschema")
        schema = json.loads((ROOT / "schemas/manifest.v2.schema.json").read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        oled = load_manifest(ROOT / "examples/stm32f401/oled/oled.json")
        self.assertEqual(oled["vccRail"], "3V3")
        self.assertTrue(validator.is_valid(oled), oled)
        self.assertEqual(schema["then"]["properties"]["vccRail"]["default"], "5V")
        for rail in ("3.3V", "VCC", 5, None):
            self.assertFalse(validator.is_valid(dict(oled, vccRail=rail)), rail)
        for mcu in (LEGACY, None, CHIP, BOARD):
            for rail in ("3V3", "5V"):
                data = manifest(mcu, components=[dict(ref="R1", device="RES")], vccRail=rail)
                self.assertEqual(validator.is_valid(data), mcu in (CHIP, BOARD), data)
            for rail in ("VCC", "GND", "3V3", "5V"):
                valid = mcu in (CHIP, BOARD) or rail in ("VCC", "GND")
                for net in ([rail, "R1.1"], dict(name="rail", pins=["R1.2", rail])):
                    data = manifest(mcu, components=[dict(ref="R1", device="RES")], nets=[net])
                    self.assertEqual(validator.is_valid(data), valid, data)
        for mcu in (CHIP, BOARD, dict(CHIP, clockSource="HSE", firmware="a.elf"), dict(BOARD, firmware="b.AXF")):
            data = manifest(mcu, components=[dict(ref="R1", device="RES")], modules=[],
                            nets=[["R1.1", "3V3"], ["R1.2", "5V"]])
            self.assertTrue(validator.is_valid(data))
        for data in (manifest(dict(BOARD, clockSource="HSE")), manifest(dict(CHIP, profile="bluepill")),
                     manifest(dict(CHIP, clockHz=72000000)), manifest(dict(BOARD, firmware="a.bin")),
                     manifest(dict(LEGACY, clockSource="HSI")), manifest(dict(LEGACY, firmware="a.axf")),
                     manifest(components=[dict(ref="SYS1", device="RES")]), manifest(nets=[["3V3", "5V"]]),
                     manifest(peripherals=[dict(type="led", pin="U1.PC13", id="led", active="low")])):
            self.assertFalse(validator.is_valid(data), data)


if __name__ == "__main__":
    unittest.main()
