import json
import unittest

from proteus_compose.run_steps import Engine

MS = 10**9


def uart(text, ms=0, name="TX"):
    return [{"ps": ms * MS, "source": name, "kind": "uart", "value": c} for c in text]


class RunStepsTest(unittest.TestCase):
    def test_joint_scenario(self):
        steps = [
            {"action": "start"},
            {"waitFor": "SEEK HOME"},
            {"press": "K1"},
            {"waitFor": "HOME ZERO SAVED"},
            {"serial": "450\r"},
            {"expectPosition": 450, "tolerance": 2},
            {"setPot": "RV1", "value": 40},
            {"waitFor": "LOW VOLT SAVED"},
            {"setPot": "RV1", "value": 80},
            {"action": "restart"},
            {"expect": "RESTORED"},
            {"expectPosition": 450, "tolerance": 2},
            {"screenshot": "recovery.png"},
        ]
        engine = Engine(
            {"steps": steps, "schemaVersion": 1, "tickMs": 5, "extra": True}
        )

        def tick(ms, text="", action=None):
            self.assertEqual(
                engine.advance(ms * MS, uart(text, ms), {}),
                [] if action is None else [steps[action]],
            )

        tick(0)
        tick(5, "SEEK ")
        tick(10, "HOME HOME ZERO SAVED", 2)
        self.assertEqual(engine.index, 2)
        tick(15, "HOME ZERO ")
        self.assertEqual(engine.index, 3)
        tick(20, "SAVED", 4)
        tick(25, "POS=450")
        tick(30, "0\rPOS: 448\n", 6)
        tick(35, "LOW VOLT SAVED", 8)
        tick(40, "RESTORED POS 450\n", 9)
        tick(0)
        self.assertEqual(engine.index, 10)
        tick(5, "RESTORED POS 452\r", 12)
        self.assertEqual(engine.status, "running")
        tick(5)
        self.assertEqual(engine.status, "pass")
        self.assertEqual(engine.index, len(steps))
        self.assertEqual([r["step"] for r in engine.results], steps)
        self.assertEqual(engine.results[10]["startPs"], 0)
        self.assertEqual(engine.results[11]["evidence"]["value"], 452)
        tick(10)
        self.assertEqual(len(json.loads(json.dumps(engine.results))), len(steps))

    def test_sources_and_wire_order(self):
        engine = Engine(
            {
                "steps": [
                    {"expect": "AB"},
                    {"uart": "OK", "source": "b"},
                    {"waitFor": "OK"},
                ]
            }
        )
        engine.advance(0, uart("A") + uart("B", name="b"), {})
        self.assertEqual(engine.index, 0)
        engine.advance(0, uart("BOK") + uart("OKAB", name="b"), {})
        self.assertEqual(engine.index, 2)
        engine.advance(0, uart("OK"), {})
        self.assertEqual(engine.status, "pass")
        self.assertEqual(
            [r["evidence"]["source"] for r in engine.results], ["TX", "b", "TX"]
        )

    def test_action_cutoff_and_early_reply(self):
        steps = [
            {"serial": "Q", "input": "RX2"},
            {"expect": "OK"},
            {"drive": "A", "value": 1},
            {"press": "K1", "durationMs": 12},
        ]
        engine = Engine({"steps": steps})
        self.assertEqual(engine.advance(10 * MS, uart("OK", 10), {}), [steps[0]])
        self.assertEqual(engine.advance(15 * MS, uart("OK", 9) + uart("O", 11), {}), [])
        self.assertEqual(engine.advance(20 * MS, uart("K", 16), {}), [steps[2]])
        self.assertEqual(engine.results[1]["endPs"], 16 * MS)
        self.assertEqual(engine.advance(20 * MS, [], {}), [steps[3]])
        self.assertEqual(engine.status, "running")
        engine.advance(21 * MS, [], {})
        self.assertEqual(engine.status, "pass")

    def test_deadline_and_missing_evidence(self):
        for events, status in [
            ([], "untested"),
            (uart("OK", 6), "untested"),
            (uart("OK", 1, "other"), "untested"),
            (uart("!", 4) + uart("OK", 6), "fail"),
            (uart("OK", 5), "pass"),
        ]:
            with self.subTest(status=status, events=events):
                engine = Engine(
                    {
                        "timeoutMs": 10,
                        "steps": [{"expect": "OK", "source": "TX", "timeoutMs": 5}],
                    }
                )
                engine.advance(9 * MS, events, {})
                self.assertEqual(engine.status, status)
                self.assertEqual(engine.results[0]["endPs"], 5 * MS)
                engine.advance(12 * MS, uart("OK", 12), {})
                self.assertEqual(engine.status, status)

    def test_delay_and_gpio_between_ticks(self):
        engine = Engine(
            {
                "steps": [
                    {"delayMs": 3},
                    {"gpio": {"A": 1, "B": "z"}},
                    {"gpio": "A", "value": 0},
                    {"expect": "Y"},
                ]
            }
        )
        trace = {
            "A": [[0, "1"], [2 * MS, "0"], [4 * MS, "1"], [5 * MS, "0"]],
            "B": [[0, "z"]],
        }
        engine.advance(8 * MS, uart("Y", 1) + uart("Y", 6), trace)
        self.assertEqual(engine.status, "pass")
        self.assertEqual([r["endPs"] // MS for r in engine.results], [3, 4, 5, 6])

    def test_gpio_atomic_edges_and_incomplete_traces(self):
        for b, status in [([], "untested"), ([[0, "1"], [MS, "0"]], "fail")]:
            engine = Engine(
                {"timeoutMs": 2, "steps": [{"waitFor": {"gpio": {"A": 1, "B": 1}}}]}
            )
            engine.advance(0, [], {"A": [[0, "0"]], "B": b})
            engine.advance(2 * MS, [], {"A": [[0, "0"], [MS, "1"]], "B": b})
            self.assertEqual(engine.status, status)

    def test_numeric_regex_and_position(self):
        steps = [
            {"regex": r"T=([-+\d.]+)", "value": -1, "tolerance": 0.25},
            {"expectPosition": 45, "source": "TX"},
        ]
        engine = Engine({"steps": steps})
        engine.advance(0, uart("T=4\nT=-1"), {})
        self.assertEqual(engine.index, 0)
        engine.advance(
            MS, uart(".25\rPOS=45\r", 1, "other") + uart(".25\rPOS=45", 1), {}
        )
        self.assertEqual(engine.index, 1)
        engine.advance(2 * MS, uart(".5\rREPOS 45\nPOS +45", 2), {})
        self.assertEqual(engine.index, 1)
        engine.advance(3 * MS, uart("\n", 3), {})
        self.assertEqual(engine.status, "pass")
        self.assertEqual(engine.results[0]["evidence"]["value"], -1.25)

    def test_structured_events(self):
        steps = [
            {"oled": "READY", "source": "LCD", "row": 1},
            {
                "pwm": "PWM",
                "frequencyHz": 50,
                "frequencyToleranceHz": 1,
                "dutyPercent": 40,
                "dutyTolerancePercent": 2,
            },
            {"expect": {"i2c": {"address": 80}, "source": "BUS"}},
        ]
        engine = Engine({"steps": steps})
        screen = {"ps": 0, "kind": "oled", "source": "LCD", "row": 0, "value": "READY"}
        pulse = {
            "ps": 0,
            "kind": "pwm",
            "source": "PWM",
            "value": {"frequencyHz": 50, "dutyPercent": 43},
        }
        bus = {
            "ps": 0,
            "kind": "i2c",
            "source": "BUS",
            "value": {
                "address": 80,
                "read": False,
                "index": -1,
                "byte": 160,
                "ack": True,
            },
        }
        engine.advance(0, [screen, pulse, bus], {})
        self.assertEqual(engine.index, 0)
        engine.advance(0, [{**screen, "row": 1}, pulse, bus], {})
        self.assertEqual(engine.index, 1)
        engine.advance(
            0, [{**pulse, "value": {"frequencyHz": 49, "dutyPercent": 42}}, bus], {}
        )
        self.assertEqual(engine.status, "pass")

    def test_i2c_address_data_nack_and_pixel(self):
        engine = Engine(
            {
                "steps": [
                    {"i2c": {"address": 60, "index": -1, "read": False, "ack": True}},
                    {"i2c": {"index": 0, "byte": 64, "ack": False}, "source": "BUS"},
                    {"pixel": {"x": 12, "page": 0, "byte": 255}, "source": "LCD"},
                    {"oled": "Z", "row": 0},
                ]
            }
        )

        def byte(index, value, ack):
            return {
                "ps": 0,
                "kind": "i2c",
                "source": "BUS",
                "value": {
                    "address": 60,
                    "index": index,
                    "read": False,
                    "byte": value,
                    "ack": ack,
                },
            }

        engine.advance(0, [byte(-1, 120, False), byte(0, 64, True)], {})
        self.assertEqual(engine.index, 0)
        engine.advance(0, [byte(-1, 120, True), byte(0, 64, True)], {})
        self.assertEqual(engine.index, 1)
        pixel = {
            "ps": 0,
            "kind": "pixel",
            "source": "LCD",
            "value": {"x": 12, "page": 0, "byte": 255},
        }
        engine.advance(0, [byte(0, 64, False), {**pixel, "source": "other"}], {})
        self.assertEqual(engine.index, 2)
        engine.advance(
            0,
            [pixel, {"ps": 0, "kind": "oled", "source": "LCD", "row": 0, "value": "Z"}],
            {},
        )
        self.assertEqual(engine.status, "pass")

    def test_invalid_plans(self):
        for plan in [
            {},
            {"steps": []},
            {"steps": "start"},
            {"timeoutMs": False, "steps": [{"expect": "a"}]},
        ]:
            with self.assertRaises(ValueError):
                Engine(plan)
        for step in [
            None,
            {},
            {"action": "stop"},
            {"action": "start"},
            {"press": "K", "durationMs": 0},
            {"serial": ""},
            {"drive": "A", "value": True},
            {"setPot": "R", "value": 101},
            {"screenshot": "../x.png"},
            {"delayMs": -1},
            {"expect": ""},
            {"uart": "x", "bad": 1},
            {"waitFor": "a", "press": "K"},
            {"gpio": {}},
            {"gpio": "B", "value": 2},
            {"regex": "["},
            {"regex": "a", "value": 1},
            {"expectPosition": 1, "tolerance": -1},
            {"oled": "a", "row": -1},
            {"pwm": "A"},
            {"pwm": "B", "dutyPercent": 101},
            {"i2c": {}},
            {"i2c": {"address": 128}},
            {"i2c": {"ack": 0}},
            {"i2c": {"index": -2}},
            {"pixel": {"x": -1}},
            {"pixel": {"byte": 256}},
            {"pixel": {"row": 1}},
            {"expect": {"press": "K1"}},
            {"expect": "a", "timeoutMs": float("nan")},
        ]:
            with (
                self.subTest(step=step),
                self.assertRaisesRegex(ValueError, r"steps\[1\]"),
            ):
                Engine({"steps": [{"action": "start"}, step]})
