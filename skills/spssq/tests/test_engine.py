import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq import bridge, engine, engine_worker
from spssq.errors import AppError, NotDispatched


class EngineTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "作业 01"
        self.syntax = self.root.with_name("source.sps")
        self.syntax.write_text("FREQUENCIES VARIABLES=group.", encoding="utf-8-sig")
        self.sav = self.root.with_name("data.sav")
        self.sav.write_bytes(b"original")
        for name, value in [
            ("installation", "stats.exe"),
            ("inventory", {"procedures": ["Frequencies"]}),
        ]:
            mock = patch.object(engine, name, return_value=value)
            mock.start()
            self.addCleanup(mock.stop)

    def submit(self):
        return engine.submit(self.syntax, self.sav, self.root, "zh", None, 30)

    def dispatch(self, exe, action, *, timeout, **kw):
        self.assertEqual(action, "engine")
        self.assertEqual(kw["root"], str(self.root.resolve()))
        self.assertTrue(kw["has_data"])
        self.assertEqual(self.status(), "submitted_or_unknown")

        def execute(command):
            if command == "FREQUENCIES VARIABLES=group.":
                for file in ("output.spv", "output.xml"):
                    (self.root / file).write_bytes(b"demo")

        api = Mock()
        api.Submit.side_effect = execute
        api.GetLastErrorLevel.return_value = 0
        api.GetDefaultPlugInVersion.return_value = "spss270"
        request = self.root / "request.json"
        engine_worker.publish(request, dict(kw, action=action))
        with patch.dict(sys.modules, spss=api):
            engine_worker.main(request, self.root / "response.json")
        return bridge.engine_reply(self.root, kw, 0)

    def status(self):
        return json.loads((self.root / "engine.json").read_text(encoding="utf-8"))["state"]

    def test_capture_once_and_detect_tampering(self):
        with patch.object(engine, "call", side_effect=self.dispatch) as call:
            self.assertEqual(self.submit()["state"], "captured")
            with self.assertRaises(NotDispatched):
                self.submit()
            call.assert_called_once()
        self.assertFalse(engine.check(self.root)["validated"])
        (self.root / "output.xml").write_bytes(b"changed")
        with self.assertRaisesRegex(AppError, "output.xml"):
            engine.check(self.root)

    def test_timeout_never_replays(self):
        with patch.object(engine, "call", side_effect=AppError(4, "timeout")) as call:
            with self.assertRaisesRegex(AppError, "submitted_or_unknown"):
                self.submit()
            with self.assertRaises(AppError):
                engine.check(self.root)
            self.assertEqual(self.status(), "submitted_or_unknown")
            call.assert_called_once()

    def test_early_failure_is_not_dispatched(self):
        with (
            patch.object(engine, "call", side_effect=NotDispatched(3, "launcher")),
            self.assertRaisesRegex(AppError, "not_dispatched"),
        ):
            self.submit()
        self.assertEqual(self.status(), "not_dispatched")

    def test_modified_input_rejected_after_return(self):
        def mutate(*a, **kw):
            self.sav.write_bytes(b"new")
            return self.dispatch(*a, **kw)

        with (
            patch.object(engine, "call", side_effect=mutate),
            self.assertRaisesRegex(AppError, "input.sav"),
        ):
            self.submit()
        self.assertEqual(self.status(), "unverified")

    def test_worker_closes_both_destinations_on_error(self):
        self.root.mkdir()
        code = "BROKEN."
        (self.root / "analysis.sps").write_text(code, encoding="utf-8")
        api = Mock()
        api.GetLastErrorLevel.return_value = 0

        def submit(command):
            if command == code:
                raise RuntimeError("syntax error")

        api.Submit.side_effect = submit
        request = dict(root=str(self.root), language="en", has_data=True)
        with self.assertRaisesRegex(RuntimeError, "syntax error"):
            engine_worker.submit(api, request)
        commands = [c.args[0] for c in api.Submit.call_args_list]
        self.assertEqual(commands.count(code), 1)
        self.assertEqual(sum("VIEWER=NO" in c for c in commands), 2)
        self.assertEqual(commands[-1], "OMSEND TAG=['spssqSPV' 'spssqOXML'].")
        self.assertTrue(request["_dispatched"])
        api.StopSPSS.assert_called_once()
