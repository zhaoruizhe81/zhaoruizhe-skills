import json
import shutil
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import pandas as pd
import pyreadstat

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

    def portable(self):
        with patch.object(engine, "call", side_effect=self.dispatch):
            record = self.submit()
        for name in ("request.json", "response.json", "engine.lock"):
            (self.root / name).unlink()
        self.root = self.root.rename(self.root.with_name("迁移后的归档"))
        return record

    def test_portable_parameters_are_checked_without_request_or_originals(self):
        record = self.portable()
        self.syntax.unlink()
        self.sav.unlink()
        path = self.root / "engine.json"
        for delta in (
            {"language": "en"},
            {"background": True},
            {"timeout": 31},
            {"timeout": 30.0},
            {"exe": "other/stats.exe"},
            {"run_dir": str(self.root)},
            {"started": "2000-01-01T00:00:00+00:00"},
            *({"inputs": {**record["inputs"], key: "other/" + key}} for key in record["inputs"]),
        ):
            with self.subTest(delta=delta):
                engine_worker.publish(path, dict(record, **delta))
                with self.assertRaises(AppError) as error:
                    engine.check(self.root)
                self.assertEqual(error.exception.code, 5)
        engine_worker.publish(path, record)
        checked = engine.check(self.root)
        self.assertTrue(checked["parameters_verified"])
        self.assertEqual(checked["run_dir"], str(self.root.resolve()))
        self.assertEqual(checked["parameters_sha256"], record["parameters_sha256"])

    def test_replaced_files_fail_even_with_updated_engine_hashes(self):
        cases = pd.DataFrame({"id": [1, 2, 3], "group": [1, 2, 2]})
        pyreadstat.write_sav(cases, str(self.sav))
        record = self.portable()
        for name in ("analysis.sps", "input.sav", "output.xml", "output.spv"):
            with self.subTest(name=name):
                target = self.root / name
                original = target.read_bytes()
                if name == "input.sav":
                    pyreadstat.write_sav(cases[::-1], str(target))
                    swapped, _ = pyreadstat.read_sav(str(target))
                    self.assertEqual(list(swapped["id"]), [3, 2, 1])
                else:
                    target.write_bytes(b"replacement")
                changed = {**record["sha256"], name: engine.digest(target)}
                engine_worker.publish(self.root / "engine.json", dict(record, sha256=changed))
                with self.assertRaises(AppError):
                    engine.check(self.root)
                target.write_bytes(original)
        engine_worker.publish(self.root / "engine.json", record)
        self.assertTrue(engine.check(self.root)["parameters_verified"])

    def test_copied_evidence_with_relabelled_job_does_not_bind_a_different_run(self):
        first = self.portable()
        source = self.root
        self.root = source.with_name("第二次运行")
        with patch.object(engine, "call", side_effect=self.dispatch):
            second = self.submit()
        self.assertEqual(first["sha256"], second["sha256"])
        self.assertNotEqual(first["parameters_sha256"], second["parameters_sha256"])
        for name in ("request.json", "response.json", "engine.lock"):
            (self.root / name).unlink()
        for name in ("receipt.json", "dispatch.json"):
            copied = json.loads((source / name).read_bytes())
            engine_worker.publish(self.root / name, dict(copied, job_id=second["job_id"]))
        second["receipt_sha256"] = engine.digest(self.root / "receipt.json")
        engine_worker.publish(self.root / "engine.json", second)
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine.check(self.root)

    def test_changed_source_rows_before_capture_fail_with_unchanged_local_copy(self):
        cases = pd.DataFrame({"id": [1, 2, 3], "group": [1, 2, 2]})
        pyreadstat.write_sav(cases, str(self.sav))

        def replace_source(*args, **kwargs):
            reply = self.dispatch(*args, **kwargs)
            pyreadstat.write_sav(cases[::-1], str(self.sav))
            return reply

        with (
            patch.object(engine, "call", side_effect=replace_source),
            self.assertRaisesRegex(AppError, "input.sav"),
        ):
            self.submit()
        self.assertEqual(self.status(), "unverified")
        self.assertEqual(
            engine.digest(self.root / "input.sav"), engine.load(self.root)["sha256"]["input.sav"]
        )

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


class PortableArchiveTests(unittest.TestCase):
    def test_trial10_archive_does_not_attest_parameters(self):
        sample = Path(__file__).resolve().parents[1] / "runs/trial10/demo/output/Q1"
        if not (sample / "engine.json").is_file():
            self.skipTest("需要 0.10 的 IBM 便携归档")
        with TemporaryDirectory() as tmp:
            root = shutil.copytree(sample, Path(tmp) / "Q1")
            (root / "request.json").unlink(missing_ok=True)
            record = engine.load(root)
            for delta in (
                {},
                {"language": "en"},
                {"background": False},
                {"inputs": {name: "other/" + name for name in record["inputs"]}},
            ):
                with self.subTest(delta=delta):
                    engine_worker.publish(root / "engine.json", dict(record, **delta))
                    result = engine.check(root)
                    self.assertTrue(result["intact"] and result["receipt_verified"])
                    self.assertIs(result.get("parameters_verified"), False)
