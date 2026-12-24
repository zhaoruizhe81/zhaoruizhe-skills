"""手写电气快照，独立于器件库、最小系统展开器和布线器。"""

from copy import deepcopy
import unittest

from proteus_compose.erc import check


def snapshot(*, board=False, hse=False):
    mcu = dict(ref="U7", profile="bluepill" if board else "stm32f103c8t6",
               device="BLUEPILL" if board else "STM32F103C8", clockHz=8000000,
               minimalSystem=True, firmware="blink.hex")
    if hse:
        mcu["clockSource"] = "HSE"
    parts, nets = {}, {}
    volts = {"GND": 0.0, "3V3": 3.3, "5V": 5.0}

    def part(ref, device, **props):
        terminal = device in ("POWER", "GROUND")
        parts[ref] = dict(device=device, properties=props, pins={}, origin="/mcu",
                          kind="terminal" if terminal else "component")

    def connect(ep, node=None, kind="PASSIVE", hidden=False):
        ref, pin = ep.split(".")
        node = node or "single-" + ep
        net = nets.setdefault(node, dict(id=node, pins=[], supply=node if node in volts else None))
        if node in volts:
            net["voltage"] = volts[node]
        net["pins"].append(ep)
        parts[ref]["pins"][pin] = dict(net=node, type=kind, hidden=hidden)

    def passive(ref, device, value, left, right):
        part(ref, device, VALUE=value)
        connect(ref + ".1", left)
        connect(ref + ".2", right)

    part("U7", mcu["device"], OSC="8MHz" if hse or board else "0", CLOCK_SCALE="Off")
    connect("U7.VDD", "3V3", "POWER", True)
    connect("U7.VSS", "GND", "POWER", True)
    connect("U7.VBAT", "3V3", "POWER" if board else "PASSIVE")
    part("P1", "POWER", LABEL="VDD")
    connect("P1.POWER", "3V3", "POWER")
    for name in ("PA0" if board else "PA0-WKUP", "PB5", "PB6", "PC13" if board else "PC13_RTC"):
        connect("U7." + name, kind="BIDIR")
    if board:
        connect("U7.RESET", kind="BIDIR")
    else:
        part("P2", "POWER", LABEL="+5V")
        connect("P2.POWER", "5V", "POWER")
        part("E1", "GROUND")
        connect("E1.GROUND", "GND", "POWER")
        connect("U7.VDDA", "3V3")
        connect("U7.VSSA", "GND")
        connect("U7.PA13", kind="BIDIR")
        connect("U7.PA14", kind="BIDIR")
        connect("U7.BOOT0", "boot", "INPUT")
        connect("U7.PB2", "boot1", "BIDIR")
        connect("U7.NRST", "reset", "INPUT")
        passive("SYSB", "RES", "10k", "boot", "GND")
        passive("SYSB1", "RES", "10000", "GND", "boot1")
        passive("SYSR", "RES", "10k", "reset", "3V3")
        passive("SYSC", "CAP", "0.1uF", "reset", "GND")
        for i in range(1, 5):
            passive(f"SYSC{i}", "CAP", "100nF", "GND", "3V3")
        passive("SYSC5", "CAP", "4.7uF", "3V3", "GND")
        connect("U7.OSCIN_PD0", "in" if hse else None, "INPUT")
        connect("U7.OSCOUT_PD1", "out" if hse else None, "OUTPUT")
        if hse:
            passive("SYSY", "CRYSTAL", "8MHz", "out", "in")
            parts["SYSY"]["properties"]["FREQ"] = "8000000"
            passive("SYSCX1", "CAP", "18pF", "in", "GND")
            passive("SYSCX2", "CAP", "18pF", "GND", "out")
    return dict(manifest=dict(schemaVersion=2, mcu=mcu), components=parts, nets=list(nets.values()))


def move(data, ep, node=None):
    ref, name = ep.split(".")
    pin = data["components"][ref]["pins"][name]
    nets = {net["id"]: net for net in data["nets"]}
    nets[pin["net"]]["pins"].remove(ep)
    node = node or "open-" + ep
    nets.setdefault(node, dict(id=node, pins=[], supply=None))["pins"].append(ep)
    pin["net"] = node
    data["nets"] = [n for n in nets.values() if n["pins"]]


def remove(data, ref):
    data["components"].pop(ref)
    for net in data["nets"]:
        net["pins"] = [p for p in net["pins"] if not p.startswith(ref + ".")]
    data["nets"] = [n for n in data["nets"] if n["pins"]]


class Stm32ErcTests(unittest.TestCase):
    def error(self, data, rule, pin=None):
        result = check(data)
        self.assertEqual(result["status"], "fail", result["issues"])
        errors = [i for i in result["issues"] if i["severity"] == "error" and i["rule"] == rule]
        self.assertTrue(errors, result["issues"])
        if pin:
            self.assertTrue(any(pin in i["pins"] for i in errors), errors)
        return errors[0]

    def test_success_without_8051_rules(self):
        for options in ({}, {"hse": True}, {"board": True}):
            with self.subTest(options=options):
                data = snapshot(**options)
                original = deepcopy(data)
                result = check(data)
                self.assertEqual(data, original)
                self.assertEqual(result["status"], "pass", result["issues"])
                self.assertEqual(result["issues"], [])
                self.assertFalse(result["loads"]["assumptions"])
                rules = result["coverage"]["rules"]
                self.assertEqual(rules["MCU.POWER"], {"pass": 3 if options.get("board") else 5})
                self.assertFalse({"MCU.EA", "MCU.RST", "MCU.CLOCK", "MCU.CRYSTAL"}.intersection(rules))
                self.assertEqual("STM32.BOOT" in rules, not options.get("board"))
                self.assertEqual(result["coverage"]["supplies"]["3V3"], {"supply": "3V3", "voltage": 3.3})

    def test_supply_pins_and_missing_pin(self):
        for board in (True, False):
            names = ["VDD", "VSS", "VBAT"] if board else ["VDD", "VSS", "VBAT", "VDDA", "VSSA"]
            for name in names:
                with self.subTest(board=board, name=name):
                    data = snapshot(board=board)
                    ep = "U7." + name
                    move(data, ep)
                    self.error(data, "MCU.POWER", ep)
                    del data["components"]["U7"]["pins"][name]
                    data["nets"] = [n for n in data["nets"] if ep not in n["pins"]]
                    self.assertEqual(self.error(data, "MCU.POWER")["evidence"]["pin"], name)

    def test_crossed_power_terminals_and_voltage(self):
        for ep, rail in (("P2.POWER", "3V3"), ("P1.POWER", "5V"), ("E1.GROUND", "3V3")):
            with self.subTest(ep=ep):
                data = snapshot()
                move(data, ep, rail)
                self.error(data, "NET.SUPPLY_SHORT", ep)
        data = snapshot()
        power = next(n for n in data["nets"] if n["supply"] == "3V3")
        power["voltage"] = 5.0
        self.assertEqual(self.error(data, "NET.VOLTAGE")["evidence"]["actualV"], 5.0)
        del power["voltage"]
        self.assertEqual(check(data)["status"], "untested")
        data = snapshot()
        data["components"]["P1"]["properties"]["LABEL"] = "+12V"
        self.error(data, "NET.SUPPLY_LABEL", "P1.POWER")

    def test_vdd_and_legacy_labels(self):
        for options in ({}, {"hse": True}, {"board": True}):
            with self.subTest(options=options):
                data = snapshot(**options)
                self.assertFalse(data["components"]["U7"]["pins"]["VBAT"]["hidden"])
                vdd = check(data)
                data["components"]["P1"]["properties"]["LABEL"] = "+3.3V"
                self.assertEqual(check(data), vdd)

    def test_board_system_is_internal_and_external_parts_still_checked(self):
        data = snapshot(board=True)
        data["components"]["SYSC1"] = snapshot()["components"]["SYSC1"]
        for leg, node in (("1", "GND"), ("2", "3V3")):
            next(n for n in data["nets"] if n["id"] == node)["pins"].append("SYSC1." + leg)
        self.error(data, "STM32.ONBOARD", "SYSC1.1")
        remove(data, "SYSC1")
        move(data, "U7.RESET", "GND")
        self.error(data, "STM32.RESET", "U7.RESET")
        move(data, "U7.RESET")
        data["components"]["U8"] = dict(device="BLUEPILL", origin="/components/0",
                                        pins={"RESET": dict(type="INPUT", net="solo")})
        data["nets"].append(dict(id="solo", supply=None, pins=["U8.RESET"]))
        self.error(data, "NET.INPUT_DRIVE", "U8.RESET")

    def test_five_volt_tolerance_including_aliases_and_pullup(self):
        for name in ("PA0-WKUP", "PC13_RTC", "PB5", "OSCIN_PD0"):
            with self.subTest(name=name):
                data = snapshot()
                move(data, "U7." + name, "5V")
                self.error(data, "STM32.IO_5V", "U7." + name)
        data = snapshot()
        move(data, "P2.POWER", "single-U7.PA0-WKUP")
        self.error(data, "STM32.IO_5V", "U7.PA0-WKUP")
        data = snapshot()
        move(data, "U7.PB6", "5V")
        self.assertEqual([i["rule"] for i in check(data)["issues"]], ["NET.CONDITIONAL"])
        data = snapshot()
        data["components"]["R1"] = dict(device="RES", properties={"VALUE": "4.7k"}, pins={})
        for leg, node in (("1", "single-U7.PA0-WKUP"), ("2", "5V")):
            data["components"]["R1"]["pins"][leg] = dict(type="PASSIVE", net=node)
            next(n for n in data["nets"] if n["id"] == node)["pins"].append("R1." + leg)
        self.error(data, "STM32.IO_5V", "R1.2")

    def test_bias_reset_decoupling_and_swd(self):
        for ep, node, rule in (("U7.BOOT0", None, "BOOT"), ("SYSB1.1", "3V3", "BOOT"),
                               ("SYSR.2", "5V", "RESET"), ("SYSC.2", "reset", "RESET"),
                               ("SYSC2.1", "3V3", "DECOUPLING"), ("U7.PA13", "boot", "SWD"),
                               ("U7.PA14", "GND", "SWD")):
            with self.subTest(ep=ep):
                data = snapshot()
                move(data, ep, node)
                self.error(data, "STM32." + rule, ep)
        for ref, rule in (("SYSB", "BOOT"), ("SYSC", "RESET"), ("SYSC5", "DECOUPLING")):
            with self.subTest(ref=ref):
                data = snapshot()
                data["components"][ref]["properties"]["VALUE"] = "1k" if ref == "SYSB" else "1nF"
                self.error(data, "STM32." + rule, ref + ".1")

    def test_hse_requires_separate_nodes_and_grounded_capacitors(self):
        for ref, rule in (("SYSY", "CRYSTAL"), ("SYSCX1", "CAP_PATH"), ("SYSCX2", "CAP_PATH")):
            with self.subTest(ref=ref):
                data = snapshot(hse=True)
                remove(data, ref)
                self.error(data, "STM32." + rule)
        for ep, node, rule in (("SYSY.1", "in", "CRYSTAL"), ("U7.PB6", "out", "CRYSTAL"),
                               ("SYSCX2.2", "in", "CAP_PATH"),
                               ("SYSCX1.2", "3V3", "CAP_PATH")):
            with self.subTest(ep=ep):
                data = snapshot(hse=True)
                move(data, ep, node)
                self.error(data, "STM32." + rule, ep)
        data = snapshot(hse=True)
        data["manifest"]["mcu"]["clockSource"] = "HSI"
        data["components"]["U7"]["properties"]["OSC"] = "0"
        self.error(data, "STM32.CRYSTAL", "SYSY.1")

    def test_clock_properties_and_frequency(self):
        for ref, key, value in (("U7", "OSC", "0"), ("U7", "CLOCK_SCALE", "On"),
                                ("SYSY", "FREQ", "12MHz"), ("SYSY", "VALUE", "72MHz")):
            with self.subTest(key=key):
                data = snapshot(hse=True)
                data["components"][ref]["properties"][key] = value
                self.error(data, "STM32.CLOCK")
        data = snapshot()
        data["manifest"]["mcu"]["clockHz"] = 72000000
        self.error(data, "STM32.CLOCK")


if __name__ == "__main__":
    unittest.main()
