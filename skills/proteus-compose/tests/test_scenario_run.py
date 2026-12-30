"""Replay native run archives from the raw model callbacks without Proteus."""

import json
import shutil
import unittest
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from proteus_compose.cli import main
from proteus_compose.instruments import read_json
from proteus_compose.pipeline import ROOT, digest
from proteus_compose.run_io import MODEL, MS, SHA, Stream, serial
from proteus_compose.scenario_run import Controller, validate
from scripts.joint_variants import variant

ARCHIVE = ROOT / "build/run"
JOINT = ROOT / "examples/stm32f401/joint/reliable"
SCENARIOS = ROOT / "examples/run"
PROJECTS = {
    "e1": ROOT / "build/220/e1_key.pdsprj",
    "f401": ROOT / "build/native/base/f401-native.pdsprj",
    "encoder": JOINT / "disconnected/Servo.pdsprj",
    **dict.fromkeys(
        ("recovery", "moving", "abrupt", "fault", "calibration"), JOINT / "Servo.pdsprj"
    ),
}


class RunTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def replay(self, name="e1", src=None, code=0):
        out = self.root / name
        args = [
            "run",
            PROJECTS[name],
            "--scenario",
            SCENARIOS / (name + ".json"),
            "--replay",
            src or ARCHIVE / name,
            "-o",
            out,
        ]
        with redirect_stdout(StringIO()) as stdout:
            actual = main(list(map(str, args)))
        report = json.loads(stdout.getvalue())
        self.assertEqual(actual, code, report.get("error"))
        self.assertEqual(report, read_json(out / "report.json"))
        if code:
            self.assertNotEqual(report["checks"].get("function"), "pass")
            self.assertFalse((out / "replay.json").exists())
        return report

    def test_native_runs(self):
        self.assertEqual(digest(MODEL), SHA)
        for name in PROJECTS:
            with self.subTest(name=name):
                report = self.replay(name)
                self.assertEqual(report["source"], "replay")
                checks = report["checks"]
                for key in ("nativeSdf", "execution"):
                    self.assertEqual(checks[key], "untested")
                for key in ("readback", "sdfComparison", "firmwareCopy", "function"):
                    self.assertEqual(checks[key], "pass")
                plan = read_json(SCENARIOS / (name + ".json"))
                result = report["result"]
                self.assertEqual([s["step"] for s in result["steps"]], plan["steps"])
                self.assertEqual(
                    len(result["sessions"]),
                    1 + plan["steps"].count({"action": "restart"}),
                )
                self.assertEqual(
                    read_json(self.root / name / "replay.json"),
                    read_json(ARCHIVE / name / "replay.json"),
                )

    def test_firmware_and_encoder_fixture(self):
        build = read_json(ARCHIVE / "compile/compile.json")
        self.assertEqual(
            (build["name"], build["optim"], build["exit"]), ("reliable", 4, 0)
        )
        self.assertEqual(
            build["files"],
            {k: sha256(data).hexdigest() for k, data in variant("reliable").items()},
        )
        self.assertEqual(build["hex"], digest(JOINT / "Joint.hex"))
        self.assertEqual(build["hex"], digest(JOINT / "disconnected/Joint.hex"))
        board = read_json(JOINT.parent / "board.json")
        board["nets"] = [
            net
            for net in board["nets"]
            if not isinstance(net, dict) or net.get("name") not in ("ENC_A", "ENC_B")
        ]
        self.assertEqual(board, read_json(JOINT / "disconnected/board.json"))

    def altered(self, old, new):
        src = shutil.copytree(ARCHIVE / "e1", self.root / "copy")
        raw = src / "raw/0.raw"
        self.assertIn(old, raw.read_bytes())
        raw.write_bytes(raw.read_bytes().replace(old, new))
        receipt = read_json(src / "replay.json")
        receipt["files"]["raw/0.raw"] = digest(raw)
        (src / "replay.json").write_text(json.dumps(receipt))
        return src

    def test_missing_end_even_with_updated_digest(self):
        self.replay(src=self.altered(b"END 50000000000\n", b""), code=3)

    def test_model_acknowledgement_must_match_input(self):
        report = self.replay(
            src=self.altered(b"I 5000000002 0 0", b"I 5000000002 0 1"), code=1
        )
        self.assertIn("实际输入", report["error"])

    def test_pin_must_have_been_driven(self):
        report = self.replay(
            src=self.altered(
                b"T 25000000000", b"D 24999999999 0 4 7 5 2 2\nT 25000000000"
            ),
            code=1,
        )
        self.assertIn("输入回读", report["error"])

    def test_reject_extra_raw(self):
        src = shutil.copytree(ARCHIVE / "e1", self.root / "copy")
        (src / "raw/9.raw").touch()
        self.replay(src=src, code=1)

    def test_reject_false_native_report(self):
        src = shutil.copytree(ARCHIVE / "e1", self.root / "copy")
        report = read_json(src / "report.json")
        report["checks"]["execution"] = "untested"
        (src / "report.json").write_text(json.dumps(report))
        self.replay(src=src, code=1)

    def test_reject_changed_trace(self):
        src = shutil.copytree(ARCHIVE / "e1", self.root / "copy")
        (src / "wave.vcd").write_bytes(b"wrong")
        self.replay(src=src, code=1)

    def test_no_wrong_decoder_or_reused_clock(self):
        for step in [
            {"pwm": "port", "frequencyHz": 1},
            {"expect": "x", "source": "motor"},
            {"waitFor": {"oled": "abc"}},
            {"screenshot": "clock-sample.png"},
            {"gpio": "invalid", "value": 0},
            {"setPot": "RV1", "value": 101},
        ]:
            plan = read_json(SCENARIOS / "f401.json")
            plan["steps"].append(step)
            with self.subTest(step=step), self.assertRaises(ValueError):
                validate(plan)

    def test_sub_ms_and_uart_parity(self):
        _, wiring = validate(read_json(SCENARIOS / "e1.json"))
        edges, end = wiring.action({"press": "K1", "durationMs": 0.25}, 0)
        self.assertEqual(end, 250000002)
        self.assertIs(type(edges[-1][0]), int)
        with self.assertRaises(ValueError):
            Stream(wiring).sent([(2, 0, 1)] * 65537)
        bits, end = serial(
            "A", {"baud": 1000, "dataBits": 7, "parity": "even", "stopBits": 2}
        )
        self.assertEqual(
            ([v for _, v in bits], end), ([0, 1, 0, 0, 0, 0, 0, 1, 0, 1, 1], 11 * MS)
        )

    def test_timeout_is_based_on_simulation_time(self):
        plan = read_json(SCENARIOS / "e1.json")
        plan["steps"] = [{"gpio": "K1", "value": 0, "timeoutMs": 3}]
        ctrl = Controller(plan, self.root)
        ctrl.begin()
        ctrl.advance(0, ["D 0 0 1 7 7 2 2"])
        self.assertEqual(ctrl.advance(5 * MS, ["I 2 0 1"]), (None, None))
        self.assertEqual(ctrl.engine.status, "fail")
        self.assertEqual(ctrl.engine.results[-1]["endPs"], 3 * MS)

    def test_immediate_restart_retains_both_sessions(self):
        plan = read_json(SCENARIOS / "e1.json")
        plan["steps"] = [{"action": "start"}, {"action": "restart"}]
        ctrl = Controller(plan, self.root)
        for _ in range(2):
            ctrl.begin()
            self.assertEqual(ctrl.advance(0, ["D 0 0 1 7 7 2 2"]), ([(2, 0, 1)], None))
            self.assertEqual(ctrl.advance(5 * MS, ["I 2 0 1"]), (None, None))
        self.assertEqual(ctrl.engine.status, "pass")
        self.assertEqual(len(ctrl.sessions), 2)
        self.assertEqual(ctrl.engine.results[-1]["session"], 0)
