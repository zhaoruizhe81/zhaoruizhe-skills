"""四组原始预警记录、信号反例及假设保持预算。所有破坏性反例均使用副本。"""

import json
import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from proteus_compose.digital_wave import read_vcd
from proteus_compose.power_loss import MS, budget, cutoff_sweep, review
from scripts import review_power_loss as script


class PowerLossTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = script.ROOT / "build/run/forward"
        cls.signals, _, cls.end = read_vcd(
            (cls.folder / "capture/wave.vcd").read_text(encoding="ascii")
        )
        cls.cases = script.run()["cases"]

    def test_quiet_and_moving(self):
        save, cycle = self.cases["save1"], self.cases["cycle1"]
        self.assertEqual(
            json.loads(json.dumps(self.cases, allow_nan=False)), self.cases
        )
        self.assertTrue(save["alreadyBraked"])
        self.assertEqual(save["saveSpeed"]["dps"], 0)
        self.assertEqual((save["savedPosition"], save["settledPosition"]), (-364, -364))
        self.assertEqual(
            save["delayPs"]["detectionUpperBound"], save["delayPs"]["writeStart"]
        )
        self.assertEqual(save["delayPs"]["readback"], 16_400_513_199)
        self.assertFalse(cycle["alreadyBraked"])
        self.assertAlmostEqual(cycle["saveSpeed"]["dps"], 42.706, places=3)
        self.assertEqual((cycle["savedPosition"], cycle["settledPosition"]), (-83, -79))
        self.assertEqual(
            (cycle["brakeEdges"], cycle["brakeDelta"], cycle["finalMinusSaved"]),
            (4, 4, 4),
        )
        self.assertEqual(cycle["quietPs"], 102_757_110_145)
        self.assertEqual(cycle["delayPs"]["bridgeLow"], 1_036_387_500)
        self.assertEqual(cycle["delayPs"]["brake"], 1_037_137_500)
        self.assertEqual(cycle["delayPs"]["readyAck"], 13_432_200_699)
        self.assertEqual(cycle["delayPs"]["confirm"], 35_420_887_500)
        self.assertEqual(cycle["settleDelayPs"], 292_242_889_855)
        path = script.joint.DATA / "cycle1/cycle/wave.vcd"
        r = review(read_vcd(path.read_text(encoding="ascii"))[0], 925 * MS)
        self.assertFalse(r["settled"])
        self.assertIsNone(r["settledPosition"])

    def test_raw_replay_both_directions(self):
        for name, speed, saved, last, shift, quiet in (
            ("forward", 795.664, 180, 322, 142, 425_643_547_403),
            ("reverse", -779.339, -176, -315, -139, 435_099_098_866),
        ):
            with self.subTest(name=name):
                r = self.cases[name]
                self.assertEqual(r["evidence"]["source"], "rawReplay")
                self.assertEqual(r["fast"]["target"], script.FAST[name])
                self.assertEqual(r["zeroPs"], 120_087_762_500)
                self.assertEqual(r["delayPs"]["brake"], 1_051_387_500)
                self.assertAlmostEqual(r["saveSpeed"]["dps"], speed, places=3)
                self.assertEqual(
                    (r["savedPosition"], r["finalPosition"]), (saved, last)
                )
                self.assertEqual(
                    (r["brakeEdges"], r["brakeDelta"]), (abs(shift), shift)
                )
                self.assertEqual((r["finalMinusSaved"], r["quietPs"]), (shift, quiet))
                self.assertTrue(r["settled"])
                self.assertEqual(r["settledPosition"], last)
                self.assertEqual(r["fast"]["replies"][-1]["pos"], last)
        self.assertEqual(self.cases["reverse"]["positions"]["warning"], -175)

    def test_ack_and_actual_tx_completion(self):
        for r in self.cases.values():
            self.assertIsNone(r["detectionPs"])
            self.assertEqual(r["physicalPowerLoss"], "untested")
            self.assertEqual(r["interruptedPage"], "untested")
            w = r["emergency"]
            self.assertEqual(w["raw"], w["readback"]["raw"])
            self.assertEqual(w["polls"], [False] * 38 + [True])
            self.assertLess(w["ackPs"], w["readyPs"])
            self.assertLess(w["readyPs"], w["readStartPs"])
            self.assertLess(w["endPs"], r["tx"]["startPs"])
            self.assertEqual(r["tx"]["text"], "LOW VOLT SAVED")
            self.assertEqual(r["tx"]["bitPs"], 104_187_500)
            self.assertEqual(r["tx"]["completePs"] - r["tx"]["startPs"], 19_795_625_000)

    def test_missing_home_early_brake_release_and_tx(self):
        s = self.signals
        for key, data, message in (
            ("HOME", [[0, "1"]], "HOME"),
            ("B", [[0, "1"]], "AB"),
            ("FWD", s["FWD"][:-1], "制动"),
            ("PWM", s["PWM"] + [[800 * MS, "0"]], "制动"),
            ("TX", [r for r in s["TX"] if r[0] < 700 * MS], "LOW VOLT"),
            ("SDA", s["SDA"][:-1], "STOP"),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, message):
                review({**s, key: data}, 685 * MS, end_ps=self.end)
        with self.assertRaisesRegex(ValueError, "预警"):
            review(s, 700 * MS)
        with self.assertRaisesRegex(ValueError, "终点"):
            review(s, 685 * MS, end_ps=900 * MS)

    def test_readback_mismatch_and_early_acknowledgement(self):
        s = self.signals
        # 仅改写回读 CRC 中的一位，保留地址、ACK 和末尾 STOP。
        clock = [t for t, v in s["SCL"] if v == "1"]
        fall = [t for t, v in s["SCL"] if v == "0"]
        bit = clock[-4]
        low = max(t for t in fall if t < bit)
        high = min(t for t in fall if t > bit)
        flipped = sorted(s["SDA"] + [[low + 1000, "0"], [high + 1000, "1"]])
        with self.assertRaisesRegex(ValueError, "回读不符"):
            review({**s, "SDA": flipped}, 685 * MS)
        earlier = [[t - MS if t > 700 * MS else t, v] for t, v in s["TX"]]
        with self.assertRaisesRegex(ValueError, "早于回读"):
            review({**s, "TX": earlier}, 685 * MS)

    def test_foreign_inputs_and_raw_binding(self):
        with self.assertRaisesRegex(ValueError, "输入"):
            script.replay_fast(self.folder, -900)
        with TemporaryDirectory() as temp:
            folder = Path(temp) / "copy"
            shutil.copytree(self.folder, folder)
            for filename, reason in [
                ("bench.json", "采集绑定"),
                ("capture/Joint.hex", "固件"),
                ("capture/group-01.raw", "回调复判"),
                ("capture/wave.vcd", "回调复判"),
            ]:
                path = folder / filename
                original = path.read_bytes()
                if filename == "bench.json":
                    path.write_bytes(original.replace(b'"save"', b'"cycle"'))
                else:
                    path.write_bytes(original[:-1])
                with (
                    self.subTest(filename=filename),
                    self.assertRaisesRegex(ValueError, reason),
                ):
                    script.replay_fast(folder, 900)
                path.write_bytes(original)

    def test_exact_cutoffs(self):
        r = self.cases["save1"]
        for stage in ("readback", "confirm"):
            cut = r["delayPs"][stage]
            rows = cutoff_sweep(r, [cut - 1, cut, cut + 1])
            self.assertEqual([x[stage] for x in rows], [False, False, True])
        self.assertEqual(cutoff_sweep(r, [8 * MS])[0]["lastStage"], "writeStop")
        self.assertEqual(cutoff_sweep(r, [15 * MS])[0]["lastStage"], "readStart")
        with self.assertRaises(ValueError):
            cutoff_sweep(r, [-1])

    def test_capacitance_energy_and_busy_phase(self):
        r = self.cases["forward"]
        b = r["budget"]
        self.assertEqual(b["holdPs"], 21_780_000_000)
        self.assertTrue(b["observedCut"]["readback"])
        self.assertFalse(b["observedCut"]["confirm"])
        self.assertTrue(b["phases"][0]["readbackFits"])
        self.assertFalse(b["phases"][4]["readbackFits"])
        self.assertFalse(b["worst"]["readbackFits"])
        self.assertEqual(b["worst"]["priorBusyPs"], b["pagePs"])
        self.assertEqual(b["worst"]["detectionPs"], 2 * MS)
        for key, goal in [
            ("minReadbackUf", "readbackFits"),
            ("minConfirmUf", "confirmFits"),
        ]:
            for diff in (-1, 0):
                model = dict(script.DEFAULT_MODEL, capacitance_uf=b[key] + diff)
                self.assertEqual(budget(r, **model)["worst"][goal], diff == 0)

    def test_no_headroom_and_busy_timeout(self):
        r = self.cases["cycle1"]
        b = budget(r, **dict(script.DEFAULT_MODEL, esr_mohm=10_000))
        self.assertEqual(b["holdPs"], 0)
        self.assertIsNone(b["minConfirmUf"])
        b = budget(
            r,
            **dict(script.DEFAULT_MODEL, capacitance_uf=20_000, write_cycle_ps=12 * MS),
        )
        self.assertFalse(b["pollWithinTimeout"])
        self.assertGreater(b["worst"]["confirmMarginPs"], 0)
        self.assertFalse(b["worst"]["readbackFits"])
        self.assertIsNone(b["minReadbackUf"])
        for change in ({"current_ma": 0}, {"phases_ps": [MS + 1]}, {"esr_mohm": -1}):
            with self.assertRaises(ValueError):
                budget(r, **dict(script.DEFAULT_MODEL, **change))


if __name__ == "__main__":
    unittest.main()
