"""Cross-check the native two-axis experiments, including plausible signal faults."""

import json
import unittest

from proteus_compose.digital_wave import read_vcd
from scripts.review_dual import ROOT, MS, cases, evaluate, review


DATA = ROOT / "build/dual"


def record(name):
    signals, _, end = read_vcd((DATA / name / "wave.vcd").read_text())
    return signals, end


class DualReviewTests(unittest.TestCase):
    def test_rebuild_native_experiments(self):
        actual = review()
        self.assertEqual(actual, json.loads((DATA / "result.json").read_bytes()))
        self.assertEqual(len(actual["cases"]), 24)
        self.assertEqual(actual["cases"]["corrupt"]["nodes"][1]["bad"], 14)
        self.assertEqual(actual["cases"]["offset"]["trajectory"]["final"], [-61, -49])
        self.assertEqual(
            actual["cases"]["recover"]["response"]["localErrorDeg"], [-39, -39]
        )

    def test_pwm_crosstalk(self):
        signals, end = record("jog")
        signals["PWM1"] = signals["PWM2"]
        with self.assertRaisesRegex(ValueError, "点动"):
            evaluate("jog", signals, end, cases()["jog"])

    def test_wrong_encoder_direction(self):
        signals, end = record("jog")
        signals["A2"], signals["B2"] = signals["B2"], signals["A2"]
        with self.assertRaisesRegex(ValueError, "编码器位置"):
            evaluate("jog", signals, end, cases()["jog"])

    def test_false_zero(self):
        signals, end = record("feed")
        signals["HOME2"] = signals["HOME1"]
        with self.assertRaisesRegex(ValueError, "回零顺序|编码器位置"):
            evaluate("feed", signals, end, cases()["feed"])

    def test_motor_restarts_while_locked(self):
        signals, end = record("master_limit")
        signals["FWD2"].extend([[610 * MS, "1"], [611 * MS, "0"]])
        with self.assertRaisesRegex(ValueError, "锁定时重新驱动"):
            evaluate("master_limit", signals, end, cases()["master_limit"])

    def test_truncated_telegram(self):
        signals, end = record("jog")
        signals["TX1"] = [r for r in signals["TX1"] if r[0] < 300 * MS]
        with self.assertRaisesRegex(ValueError, "链路|应答|帧"):
            evaluate("jog", signals, end, cases()["jog"])

    def test_load_held_too_long(self):
        signals, end = record("cross")
        signals["DRAG2"].pop()
        with self.assertRaisesRegex(ValueError, "负载窗口"):
            evaluate("cross", signals, end, cases()["cross"])

    def test_only_switch_selected_factor(self):
        plans = cases()
        for a, b, before, after in [
            ("base", "feed", "F0", "F1"),
            ("load", "cross", "K0", "K1"),
        ]:
            left, right = plans[a], plans[b]
            steps = [
                dict(row, serial=after + "\r")
                if row.get("serial") == before + "\r"
                else row
                for row in left["steps"]
            ]
            self.assertNotEqual(left, right)
            self.assertEqual(dict(left, steps=steps), right)
