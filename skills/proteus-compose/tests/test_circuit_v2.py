"""v2 只替换器件扫描器，沿用实际 Schematic、布局器和布线器。"""

from copy import deepcopy
import unittest
from unittest.mock import patch

from test_circuit import PinTable, example
from proteus_compose.circuit import build_circuit


class Library(PinTable):
    names = {
        **PinTable.names,
        "74LS10": ["A", "B", "C", "Y"],
        "74LS160": ["CLK", "$MR$", "Q0", "Q1", "D0", "ENP", "ENT", "VCC"],
        "DCLOCK": ["OUT"],
    }

    def scan_device(self, device):
        fp = super().scan_device(device)
        if device == "74LS10":
            fp.elements = 3
            fp.subpart_pins["B"] = {"A": "3", "B": "4", "C": "5", "Y": "6"}
        elif device == "74LS160":
            fp.pins[-1].hidden = True
        elif device == "DCLOCK":
            fp.kind = "generator"
        elif device == "RES":
            fp.bbox = (-1, -0.5, 1, 0.5)
            for pin, side, direction in zip(fp.pins, (-1, 1), ("L", "R")):
                pin.root_xy, pin.tip_xy, pin.direction = (side, 0), (side * 2, 0), direction
        elif device in ("POWER", "GROUND"):
            fp.bbox = (-0.5, -1, 0.5, 1)
            power = device == "POWER"
            fp.pins[0].tip_xy = (0, -1 if power else 1)
            fp.pins[0].direction = "D" if power else "U"
        return fp


def board(**fields):
    return dict(schemaVersion=2, name="board", **fields)


def controller(**fields):
    mcu = dict(example()["mcu"], ref="CPU5", profile="at89c51")
    return board(mcu=mcu, **fields)


def nets(sch):
    return {n.name: set(map(str, n.pins)) for n in sch.nets}


class CircuitV2Tests(unittest.TestCase):
    def setUp(self):
        scanner = patch("core.schematic.ProteusLibScanner", Library)
        scanner.start()
        self.addCleanup(scanner.stop)

    def test_unchanged_v1_board_expands_identically_as_v2(self):
        manifest = example()
        old, old_origins = build_circuit(manifest)
        new, new_origins = build_circuit(dict(manifest, schemaVersion=2))
        self.assertEqual(new_origins, old_origins)
        self.assertEqual(new.components, old.components)
        self.assertEqual(new.nets, old.nets)

    def test_no_mcu_properties_part_and_multi_pin_net(self):
        manifest = board(components=[
            {"ref": "U1", "device": "74LS160", "layerHint": 2},
            {"ref": "U2", "device": "74LS10", "part": "B", "at": [30, -1.5], "rotation": 270},
            {"ref": "CLK1", "device": "DCLOCK", "properties": {"freq": "2Hz"}},
            {"ref": "R1", "device": "RES", "value": "330", "properties": {"TOL": "5%"}},
        ], nets=[
            ["CLK1.OUT", "U1.CLK"], {"name": "Q0", "pins": ["U1.Q0", "U2.3", "R1.1"]},
            ["U2.6", "U1./MR"], {"name": "Enable", "pins": ["U1.ENP", "VCC", "U1.ENT"]},
        ], power_pins=["R1.2"], ground_pins=["U1.D0", "U2.C"])
        before = deepcopy(manifest)
        sch, origins = build_circuit(manifest)
        self.assertIsNone(sch.routing)
        self.assertEqual(before, manifest)
        self.assertEqual(origins, {"U1": "/components/0", "U2": "/components/1", "CLK1": "/components/2",
                                   "R1": "/components/3", "PWR1": "/nets/3", "PWR2": "/power_pins/0",
                                   "GND1": "/ground_pins/0", "GND2": "/ground_pins/1"})
        self.assertEqual(sch.components.keys(), origins.keys())
        self.assertEqual(sch.components["R1"].properties, {"VALUE": "330", "TOL": "5%"})
        self.assertEqual(sch.components["CLK1"].properties, {"FREQ": "2Hz"})
        self.assertEqual(sch.components["U1"].layer_hint, 2)
        self.assertIsNone(sch.components["U1"].pos)
        gate = sch.components["U2"]
        self.assertEqual((gate.part, gate.pos, gate.rotation), ("B", (30, -1.5), 270))
        self.assertEqual(nets(sch), {
            "N$001": {"CLK1.OUT", "U1.CLK"}, "Q0": {"U1.Q0", "U2.A", "R1.1"},
            "N$002": {"U2.Y", "U1.$MR$"}, "Enable": {"U1.ENP", "U1.ENT", "PWR1.POWER"},
            "VCC_PWR2": {"R1.2", "PWR2.POWER"}, "GND_GND1": {"U1.D0", "GND1.GROUND"},
            "GND_GND2": {"U2.C", "GND2.GROUND"},
        })
        self.assertEqual([n.name for n in sch.nets if n.is_power], ["Enable", "VCC_PWR2"])
        self.assertEqual([n.name for n in sch.nets if n.is_ground], ["GND_GND1", "GND_GND2"])

    def test_hybrid_preserves_kit_nets_and_resolves_gpio_aliases(self):
        modules = [dict(m, target="CPU5") for m in reversed(example()["modules"])]
        base, sources = build_circuit(controller(modules=modules))
        self.assertEqual(sources["K1"], "/modules/1")
        self.assertEqual(sources["LED1"], "/modules/0")
        self.assertEqual(base.components["CPU5"].properties, {"CLOCK": "12000000", "PROGRAM": "e1_key.hex"})
        self.assertIn({"CPU5.P1.0/ALT", "K1.1", "R9.1"}, nets(base).values())
        for alias in ("P2.3", "24", "P2.3/A11", "P2.3/ALT"):
            with self.subTest(alias=alias):
                manifest = controller(modules=modules, components=[
                    {"ref": "R20", "device": "RES", "at": [60, 0], "rotation": 90},
                    {"ref": "D1", "device": "LED-GREEN"},
                ], nets=[["VCC", "R20.1"], ["R20.2", "D1.A"], ["D1.K", f"CPU5.{alias}"]])
                sch, origins = build_circuit(manifest)
                self.assertEqual(sch.nets[:-3], base.nets)
                self.assertEqual(origins, {**sources, "D1": "/components/1", "R20": "/components/0",
                                           "PWR14": "/nets/0"})
                self.assertIn({"D1.K", "CPU5.P2.3/ALT"}, nets(sch).values())

    def test_terminal_numbering_skips_explicit_refs(self):
        manifest = controller(components=[{"ref": ref, "device": "RES"} for ref in ("PWR1", "GND2")],
                              nets=[["GND", "PWR1.2"], ["VCC", "GND2.2"]],
                              power_pins=["PWR1.1"], ground_pins=["GND2.1"])
        sch, origins = build_circuit(manifest)
        self.assertEqual(origins.keys(), sch.components.keys())
        self.assertEqual((origins["PWR2"], origins["GND3"]), ("/mcu", "/mcu"))
        self.assertEqual((origins["PWR3"], origins["GND4"]), ("/nets/1", "/nets/0"))
        self.assertEqual((origins["PWR4"], origins["GND5"]), ("/power_pins/0", "/ground_pins/0"))

    def test_conflicts_include_both_endpoint_sources(self):
        module = dict(example()["modules"][0], target="CPU5", port="P2")
        parts = [{"ref": "D1", "device": "LED-GREEN"}]
        for manifest, path, other in (
            (controller(modules=[module], components=parts, nets=[["D1.K", "CPU5.24"]]),
             "/nets/0/1", "/modules/0"),
            (controller(components=parts, nets=[["CPU5.EA", "D1.A"]]), "/nets/0/0", "/mcu"),
            (board(components=parts, nets=[{"name": "led", "pins": ["D1.A", "D1.1"]}]),
             "/nets/0/pins/1", "/nets/0/pins/0"),
            (board(components=parts, nets=[["VCC", "D1.1"]], ground_pins=["D1.a"]),
             "/ground_pins/0", "/nets/0/1"),
            (board(components=parts, power_pins=["D1.2"], ground_pins=["D1.K"]),
             "/ground_pins/0", "/power_pins/0"),
            (board(components=parts, nets=[{"name": "sig", "pins": ["D1.A", "VCC"]},
                                           {"name": "SIG", "pins": ["D1.K", "GND"]}]),
             "/nets/1/name", "/nets/0"),
        ):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, f"{path}.*{other}"):
                build_circuit(manifest)

    def test_rejected_connection_does_not_merge_existing_nets_or_claim_new_pins(self):
        sch, _ = build_circuit(controller(components=[{"ref": "D1", "device": "LED-GREEN"}],
                                          nets=[["CPU5.P2.3", "D1.K"]]))
        before = deepcopy(sch.nets)
        with self.assertRaisesRegex(ValueError, "/nets/0/0"):
            sch.connect("D1.A", "CPU5.24", "CPU5.RST")
        self.assertEqual(sch.nets, before)
        self.assertEqual(set(map(str, sch.connect("D1.A", "CPU5.25").pins)), {"D1.A", "CPU5.P2.4/ALT"})

    def test_invalid_components_and_wires(self):
        part = {"ref": "R1", "device": "RES"}
        for manifest, path in (
            (board(components=[part, part]), "/components/1/ref.*?/components/0"),
            (board(components=[dict(part, device="UNKNOWN")]), "/components/0/device"),
            (board(components=[dict(part, part="B")]), "/components/0/part"),
            (board(components=[dict(part, device="74LS10", part="B")], ground_pins=["R1.1"]),
             "/ground_pins/0.*R1:B.*脚号 3"),
            (board(components=[dict(part, rotation=45)]), "/components/0/rotation"),
            (board(components=[part], nets=[["R1.1"]]), "/nets/0"),
            (board(components=[part], nets=[["VCC", "GND"]]), "/nets/0/1.*短接"),
            (board(components=[part], nets=[["R1.1", "X1.2"]]), "/nets/0/1.*X1"),
            (board(components=[part], nets=[{"name": "x", "pins": ["R1.1", "R1.3"]}]),
             "/nets/0/pins/1.*R1.3"),
            (board(components=[dict(part, device="74LS160")], power_pins=["R1.VCC"]),
             "/power_pins/0.*隐藏"),
            (controller(components=[dict(part, ref="Y1")]), "/mcu.*?/components/0"),
            (controller(modules=example()["modules"]), "/modules/0/target.*CPU5"),
        ):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, path):
                build_circuit(manifest)

    def test_mixed_layout_moves_only_auto_part_and_routes(self):
        # 主逻辑列的首个默认位置恰好是 R1 已占用的坐标。
        first = {"ref": "R1", "device": "RES", "at": [13, -6]}
        second = {"ref": "R2", "device": "RES"}
        with self.assertRaisesRegex(ValueError, "/components/1/at.*?/components/0/at"):
            build_circuit(board(components=[first, dict(second, at=[13, -6])]))
        sch, _ = build_circuit(board(components=[first, second], nets=[["R1.2", "R2.1"]],
                                     power_pins=["R1.1"], ground_pins=["R2.2"]))
        self.assertIsNone(sch.components["R2"].pos)
        routed = sch.layout_and_route()
        self.assertEqual(sch.components["R1"].pos, (13, -6))
        self.assertNotEqual(sch.components["R2"].pos, (13, -6))
        self.assertEqual(routed.routed_nets.keys(), nets(sch).keys())
        self.assertTrue(all(c.pos is not None for c in sch.components.values()))


if __name__ == "__main__":
    unittest.main()
