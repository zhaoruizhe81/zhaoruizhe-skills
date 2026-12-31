import unittest
from unittest.mock import patch

from proteus_compose.digital_wave import read_vcd
from scripts import review_demo as demo


def signals(name):
    s, _, end = read_vcd((demo.DATA / name / "wave.vcd").read_text(encoding="utf-8"))
    return s, end


class DemoIntegration(unittest.TestCase):
    def test_archive(self):
        result = demo.review()
        self.assertEqual(len(demo.RUNS), 16)
        self.assertEqual(len(result["desktop"]["standalone"]), 19)
        self.assertEqual(result["runs"]["sequence"]["singleMs"], 180)
        self.assertEqual(result["runs"]["typing"]["accepted"], 3)
        self.assertTrue(result["layout"]["equivalent"])

    def test_single_clamp_and_limit(self):
        for at in (800, 2500):
            with self.subTest(at=at):
                s, end = signals("sequence")
                start = at * demo.MS
                s["FWD1"].extend([[start, "1"], [start + demo.MS, "0"]])
                s["FWD1"].sort()
                with self.assertRaisesRegex(ValueError, "FWD1"):
                    demo.sequence(s, end)

    def test_reject_held_switch_start(self):
        s, end = signals("held")
        s["REV2"].append([end - 1, "1"])
        with self.assertRaisesRegex(ValueError, "REV2"):
            demo.startup("held", s, end)

    def test_disconnect_during_unfinished_command(self):
        s, end = signals("typing")
        s["STOP2"] = [[0, "0"]]
        with self.assertRaisesRegex(ValueError, "STOP2"):
            demo.typing(s, end)

    def test_no_window_reuse(self):
        rec = demo.read_json(demo.DATA / "standalone/desktop.json")
        windows = next(r for r in rec["events"] if r["name"] == "windows")
        next(r for r in rec["events"] if r["name"] == "reopen-window")["windows"] = (
            windows["windows"]
        )
        with (
            patch.object(demo, "read_json", return_value=rec),
            self.assertRaisesRegex(ValueError, "独立窗口"),
        ):
            demo.desktop("standalone")

    def test_missing_keypress(self):
        rec = demo.read_json(demo.DATA / "alternate/desktop.json")
        rec["events"] = [r for r in rec["events"] if r.get("control") != "K6"]
        with (
            patch.object(demo, "read_json", return_value=rec),
            self.assertRaisesRegex(ValueError, "顺序"),
        ):
            demo.desktop("alternate")
