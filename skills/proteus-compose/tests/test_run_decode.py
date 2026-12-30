"""J14 · 逐批消费、因果边界与 PRQ1 原始信号交叉复判。"""

import unittest
from pathlib import Path

from proteus_compose.joint_display import review_display
from proteus_compose.motion import uart
from proteus_compose.run_decode import Decoder
from proteus_compose.serial_memory import decode_i2c
from proteus_compose.wave_raw import parse_group

BUILD = Path(__file__).resolve().parents[1] / "build"
BUS = {"type": "i2c", "scl": "C", "sda": "D"}
SCREEN = {"type": "oled", "scl": "C", "sda": "D", "font": {"甲": [1, 2], "乙": [3, 4]}}


def values(events, kind):
    return [e["value"] for e in events if e["kind"] == kind]


def serial(bits):
    rows = [[0, "1"]]
    for i, bit in enumerate(bits, 1):
        if bit != rows[-1][1]:
            rows.append([100 * i, bit])
    return {"T": rows}


def receiver(**options):
    return Decoder({"rx": dict(type="uart", pin="T", baud=10**10, **options)})


class Bus:
    def __init__(self):
        self.rows = {"C": [[0, "1"]], "D": [[0, "1"]]}
        self.t = 0

    def set(self, line, bit):
        self.t += 1
        if self.rows[line][-1][1] != bit:
            self.rows[line].append([self.t, bit])

    def send(self, *data, nack=-1, stop=True, tail=""):
        self.set("D", "1")
        self.set("C", "1")
        self.set("D", "0")
        self.set("C", "0")
        bits = "".join(f"{v:08b}{int(i == nack)}" for i, v in enumerate(data))
        for bit in bits + tail:
            self.set("D", bit)
            self.set("C", "1")
            self.set("C", "0")
        if stop:
            self.set("D", "0")
            self.set("C", "1")
            self.set("D", "1")


class DecodeTests(unittest.TestCase):
    def compare(self, cfg, channels, end, step):
        full = Decoder(cfg).update(channels, end, final=True)
        self.assertEqual([e["ps"] for e in full], sorted(e["ps"] for e in full))
        online, replay = Decoder(cfg), Decoder(cfg)
        prefix = {pin: [] for pin in channels}
        actual = []
        for now in [*range(0, end, step), end]:
            for pin, rows in channels.items():
                part = prefix[pin]
                while len(part) < len(rows) and rows[len(part)][0] <= now:
                    part.append(rows[len(part)])
            batch = online.update(prefix, now)
            self.assertEqual(batch, replay.update(channels, now))
            self.assertTrue(all(e["ps"] <= now for e in batch))
            self.assertEqual(online.update(prefix, now), [])
            actual.extend(batch)
        actual.extend(online.update(prefix, end, final=True))
        self.assertEqual(online.update(prefix, end, final=True), [])
        self.assertEqual(actual, full)
        return full

    def test_wave_raw(self):
        end = 320_000_000_000
        channels, _ = parse_group(
            BUILD / "wave/f401/group-00.raw", 0, ["P", "T", "C", "D"], 0, end
        )
        cfg = {
            "rx": {"type": "uart", "pin": "T", "baud": 9600},
            "bus": BUS,
            "motor": {"type": "pwm", "pin": "P"},
        }
        events = self.compare(cfg, channels, end, 789_123_457)
        self.assertEqual("".join(values(events, "uart")), "F401 NATIVE HSI16\r\n")
        self.assertEqual(
            [e for e in events if e["kind"] == "i2c"],
            [
                {
                    "ps": 120211888210,
                    "source": "bus",
                    "kind": "i2c",
                    "value": {
                        "address": 60,
                        "read": False,
                        "index": -1,
                        "byte": 120,
                        "ack": False,
                    },
                }
            ],
        )
        self.assertEqual(len(values(events, "pwm")), 16)
        for cycle in values(events, "pwm"):
            self.assertAlmostEqual(cycle["frequencyHz"], 1000 / 19.999)
            self.assertAlmostEqual(cycle["dutyPercent"], 150 / 19.999)
        self.assertEqual(values(events, "error"), [])
        self.assertEqual(
            [e["source"] for e in events if e["kind"] == "incomplete"], ["motor"]
        )

    def test_joint_raw(self):
        end = 10**12
        root = BUILD / "joint/original1/capture"
        channels, _ = parse_group(
            root / "group-00.raw", 0, ["RX", "HOME", "TX", "ALARM"], 0, end
        )
        channels.update(
            parse_group(root / "group-01.raw", 1, ["C", "D", "OSCL", "OSDA"], 0, end)[0]
        )
        cfg = {
            "tx": {"type": "uart", "pin": "TX", "baud": 9600},
            "ee": BUS,
            "lcd": {"type": "oled", "scl": "OSCL", "sda": "OSDA"},
            "wire": {"type": "i2c", "scl": "OSCL", "sda": "OSDA"},
        }
        events = self.compare(cfg, channels, end, 1_000_003_333)
        self.assertEqual(values(events, "error") + values(events, "incomplete"), [])
        expected = review_display(channels, BUILD / "stm32f401/joint-servo/src/font.h")[
            "rows"
        ]
        self.assertEqual(len(expected), 12)
        self.assertEqual(
            [(e["ps"], e["row"], e["value"]) for e in events if e["kind"] == "oled"],
            [(r["endPs"], r["page"], r["text"]) for r in expected],
        )
        self.assertEqual(len(values(events, "pixel")), 12 * 128)
        self.assertEqual(values(events, "pixel")[0], {"page": 0, "x": 0, "byte": 127})
        self.assertEqual(
            [(e["ps"], ord(e["value"])) for e in events if e["kind"] == "uart"],
            [(t + 19 * 10**12 // 19200, b) for t, b in uart(channels["TX"])],
        )
        for source, scl, sda, count in [
            ("ee", "C", "D", 142),
            ("wire", "OSCL", "OSDA", 1648),
        ]:
            obs = [e["value"] for e in events if e["source"] == source]
            self.assertEqual(len(obs), count)
            self.assertEqual(
                [(x["byte"], x["ack"]) for x in obs],
                [
                    (b, a)
                    for tx in decode_i2c(channels[scl], channels[sda])
                    for b, a in zip(tx["bytes"], tx["acks"])
                ],
            )

    def test_uart_formats_and_confirmation(self):
        for width, parity, check, stops, last in [
            (5, "odd", "1", 1.5, 125),
            (6, "mark", "1", 1, 50),
            (7, "even", "0", 2, 150),
            (8, "space", "0", 1, 50),
            (9, "none", "", 1, 50),
        ]:
            with self.subTest(width=width):
                data = "1" + "0" * (width - 2) + "1"
                channels = serial("0" + data + check + "11")
                confirm = 100 * (2 + width + len(check)) + last
                d = receiver(dataBits=width, parity=parity, stopBits=stops)
                self.assertEqual(d.update(channels, confirm - 1), [])
                self.assertEqual(
                    d.update(channels, confirm, True),
                    [
                        {
                            "ps": confirm,
                            "source": "rx",
                            "kind": "uart",
                            "value": chr(1 + 2 ** (width - 1)),
                        }
                    ],
                )

    def test_uart_faults_and_tail(self):
        for bad in ("0x000001", "0z000001", "01000001", "00000000"):
            with self.subTest(bad=bad):
                events = receiver(dataBits=5, parity="even").update(
                    serial(bad + "1" + "01000011"), 1800, True
                )
                self.assertEqual([e["kind"] for e in events], ["error", "uart"])
                self.assertEqual(events[-1]["value"], "\x01")
        d = receiver(stopBits=2)
        channels = serial("00000000010")
        self.assertEqual(d.update(channels, 1149), [])
        self.assertEqual(d.update(channels, 1150, True)[0]["kind"], "error")
        self.assertEqual(
            receiver().update(serial("0000000001"), 1049, True)[0]["kind"], "incomplete"
        )
        self.assertEqual(
            receiver().update({"T": [[0, "1"], [1, "0"], [51, "1"]]}, 51)[0]["kind"],
            "error",
        )

    def test_no_future_values_or_late_edges(self):
        class Future:
            def __getitem__(self, key):
                if key == 0:
                    return 100
                raise AssertionError("读取未来电平")

        d = receiver()
        self.assertEqual(d.update({"T": [[0, "1"], Future()]}, 99), [])
        with self.assertRaises(ValueError):
            d.update({"T": [[0, "1"], [50, "0"]]}, 101)
        with self.assertRaises(ValueError):
            d.update({"T": []}, 102)
        with self.assertRaises(ValueError):
            d.update({}, 90)

    def test_ack_and_stop_boundaries(self):
        bus = Bus()
        bus.send(0xA0, 8, stop=False)
        bus.send(0xA1, 17, nack=1)
        events = self.compare({"mem": BUS}, bus.rows, bus.t, 1)
        self.assertEqual(
            [
                (e["value"]["index"], e["value"]["read"], e["value"]["ack"])
                for e in events
            ],
            [(-1, False, True), (0, False, True), (-1, True, True), (0, True, False)],
        )
        ack = events[0]["ps"]
        d = Decoder({"mem": BUS})
        self.assertEqual(d.update(bus.rows, ack - 1), [])
        self.assertEqual(d.update(bus.rows, ack), events[:1])
        self.assertEqual(d.update(bus.rows, ack, True)[0]["kind"], "incomplete")
        broken = Bus()
        broken.send(0x78, tail="011")
        self.assertEqual(
            [
                e["kind"]
                for e in Decoder({"mem": BUS}).update(broken.rows, broken.t, True)
            ],
            ["i2c", "error"],
        )

    def test_i2c_invalid_samples(self):
        for data in ([[0, "1"], [1, "0"], [3, "1"]], [[0, "1"], [1, "0"], [3, "x"]]):
            rows = {"C": [[0, "1"], [2, "0"], [3, "1"]], "D": data}
            self.assertEqual(
                [e["kind"] for e in Decoder({"bus": BUS}).update(rows, 3, True)],
                ["error"],
            )

    def test_oled_nonzero_column_inline_font_and_partial_rewrite(self):
        bus = Bus()
        bus.send(0x78, 0, 0x81, 0xB7, 0xB2, 0x10, 2)
        bus.send(0x78, 0x40, 1, 2, 3, 4)
        end = bus.t
        bus.send(0x78, 0x80, 0x04, 0x40, 0, 0)
        cfg = {"lcd": dict(SCREEN, columnOffset=2)}
        events = self.compare(cfg, bus.rows, bus.t, 1)
        self.assertEqual(values(events, "oled"), ["甲乙", "甲"])
        self.assertEqual(
            events[4],
            {"ps": end, "kind": "oled", "source": "lcd", "row": 2, "value": "甲乙"},
        )
        self.assertEqual([p["x"] for p in values(events, "pixel")], [0, 1, 2, 3, 2, 3])
        cutoff = Decoder(cfg).update(bus.rows, end - 1, True)
        self.assertEqual([e["kind"] for e in cutoff], ["pixel"] * 4 + ["incomplete"])

    def test_oled_window_modes(self):
        for mode, text in [(0, ["甲", "乙"]), (1, ["甲", "乙"])]:
            bus = Bus()
            bus.send(0x78, 0, 0x20, mode, 0x21, 0, 1, 0x22, 1, 2)
            bus.send(0x78, 0x40, 1, 3 if mode else 2, 2 if mode else 3, 4)
            events = Decoder({"lcd": SCREEN}).update(bus.rows, bus.t, True)
            self.assertEqual(values(events, "oled"), text)
            self.assertEqual([e["row"] for e in events if e["kind"] == "oled"], [1, 2])

    def test_oled_reject_bad_writes(self):
        for payload, nack in [
            ([0x40, 1], 2),
            ([0x41, 1], -1),
            ([0x80, 0xB0], -1),
            ([0, 0x21, 5, 2], -1),
            ([0x40, 1], 0),
        ]:
            bus = Bus()
            bus.send(0x7A, 0x40, 1, 2)
            bus.send(0x78, *payload, nack=nack)
            events = Decoder({"lcd": SCREEN}).update(bus.rows, bus.t, True)
            self.assertEqual([e["kind"] for e in events], ["error"])
        bus = Bus()
        bus.send(0x78, 0, 0x21, 2)
        self.assertEqual(
            Decoder({"lcd": SCREEN}).update(bus.rows, bus.t, True)[0]["kind"],
            "incomplete",
        )

    def test_pwm_unknown_breaks_cycle(self):
        rows = {
            "P": [[0, "0"], [1, "1"], [2, "x"], [3, "0"], [5, "1"], [8, "0"], [9, "1"]]
        }
        events = self.compare({"p": {"type": "pwm", "pin": "P"}}, rows, 9, 1)
        self.assertEqual([e["kind"] for e in events], ["error", "pwm", "incomplete"])
        self.assertEqual(
            values(events, "pwm"), [{"frequencyHz": 250_000_000_000, "dutyPercent": 75}]
        )

    def test_config(self):
        for cfg in [
            {"type": "uart", "pin": "T", "baud": True},
            {"type": "uart", "pin": "T", "baud": 0},
            {"type": "uart", "pin": "T", "baud": 9600, "dataBits": 10},
            dict(BUS, scl="D"),
            dict(SCREEN, font={"A": [1], "B": [1]}),
            dict(SCREEN, font={"A": [256]}),
            dict(SCREEN, height=23),
            {"type": "pwm"},
            {"type": "other"},
        ]:
            with self.subTest(cfg=cfg), self.assertRaises(ValueError):
                Decoder({"bad": cfg})
