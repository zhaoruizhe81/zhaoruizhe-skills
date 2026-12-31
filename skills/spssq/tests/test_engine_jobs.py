import json
import os
import subprocess
import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq import bridge, engine, engine_jobs, engine_worker
from spssq.errors import AppError, NotDispatched


class EngineJobTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.root = base / "作业 1 & 2"
        self.syntax = base / "source.sps"
        self.syntax.write_text("SHOW ALL.", encoding="utf-8-sig")
        (base / "statisticspython3.bat").touch()
        self.exe = str(base / "stats.exe")
        self.args = (self.syntax, None, self.root, "zh", self.exe, 30)
        self.api = Mock()
        self.api.GetLastErrorLevel.return_value = 0
        self.api.GetDefaultPlugInVersion.return_value = "27"
        self.api.Submit.side_effect = self.execute
        self.job, self.process, self.event = Mock(), Mock(), Mock()
        self.make_job = Mock()
        self.job.IsProcessInJob.return_value = True
        self.job.QueryInformationJobObject.return_value = {"ActiveProcesses": 0}
        self.process.CreateProcess.return_value = (Mock(), Mock(), 678, 901)
        self.process.ResumeThread.return_value = 1
        self.process.GetExitCodeProcess.return_value = 0
        self.event.WAIT_TIMEOUT = 258
        self.event.WaitForSingleObject.return_value = 0
        for p in [
            patch.object(engine_jobs, "_private_job", self.make_job),
            patch.object(engine, "installation", return_value=self.exe),
            patch.object(engine, "inventory", return_value={"procedures": ["Show"]}),
            patch.object(subprocess, "CREATE_NO_WINDOW", 0, create=True),
            patch.object(subprocess, "CREATE_NEW_PROCESS_GROUP", 0, create=True),
            patch.dict(os.environ, SystemRoot="C:\\Windows"),
            patch.dict(
                sys.modules,
                spss=self.api,
                msvcrt=sys.modules.get("msvcrt") or Mock(get_osfhandle=lambda fd: fd),
                win32job=self.job,
                win32process=self.process,
                win32event=self.event,
                win32con=Mock(CREATE_SUSPENDED=4, CREATE_UNICODE_ENVIRONMENT=1024),
            ),
        ]:
            p.start()
            self.addCleanup(p.stop)

    def execute(self, command):
        if command == "SHOW ALL.":
            self.assertTrue((self.root / "dispatch.json").is_file())
            for name in ("output.spv", "output.xml"):
                (self.root / name).write_bytes(name.encode())

    def worker(self):
        engine_worker.main(self.root / "request.json", self.root / "response.json")

    def timeout(self):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.wait.side_effect = subprocess.TimeoutExpired("cmd", 30)
            with self.assertRaisesRegex(AppError, "submitted_or_unknown"):
                engine.submit(*self.args)
            popen.return_value.kill.assert_not_called()
            popen.assert_called_once()

    def background(self):
        return engine.prepare(*self.args, background=True)[1]

    def captured(self, **kwargs):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.wait.side_effect = lambda **kw: self.worker() or 0
            return engine.submit(*self.args, **kwargs)

    def test_check_rejects_relabelled_job_and_removed_receipt(self):
        record = self.captured(question="Q1")
        path = self.root / "engine.json"
        with self.subTest(change="job_id"):
            engine_worker.publish(path, dict(record, job_id="a" * 32))
            with self.assertRaises(AppError):
                engine.check(self.root)
        with self.subTest(change="receipt and digest"):
            record.pop("receipt_sha256")
            engine_worker.publish(path, record)
            (self.root / "receipt.json").unlink()
            with self.assertRaises(AppError):
                engine.check(self.root)

    def test_sync_uses_receipt_and_checks_later_tampering(self):
        record = self.captured()
        self.assertEqual(record["state"], "captured")
        self.assertEqual(record["plugin"], "27")
        checked = engine.check(self.root)
        self.assertTrue(checked["intact"] and checked["receipt_verified"])
        self.assertIs(checked["parameters_verified"], True)
        self.assertFalse(checked["assignment_verified"])
        (self.root / "receipt.json").write_bytes(b"{}")
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine.check(self.root)

    def test_assignment_bound_through_dispatch_and_portable_check(self):
        identity = dict(assignment_id="作业-8", question="Q1")
        record = self.captured(**identity)
        for name in ("engine", "request", "dispatch", "receipt", "response"):
            obj = json.loads((self.root / f"{name}.json").read_bytes())
            self.assertEqual({key: obj[key] for key in identity}, identity)
            self.assertEqual(obj["job_id"], record["job_id"])
            self.assertEqual(obj["version"], 3)
            self.assertEqual(obj["parameters_sha256"], record["parameters_sha256"])
        for name in ("request.json", "response.json", "engine.lock"):
            (self.root / name).unlink()
        self.syntax.unlink()
        checked = engine.check(self.root)
        self.assertTrue(checked["receipt_verified"] and checked["assignment_verified"])
        for key in ("job_id", "question", "assignment_id", "sha256"):
            self.assertEqual(checked[key], record[key])
        for field in ("assignment_id", "question", "receipt_sha256", "job_id", "parameters_sha256"):
            for change in (None, "other"):
                with self.subTest(field=field, change=change):
                    changed = dict(record)
                    if change is None:
                        del changed[field]
                    else:
                        changed[field] = change
                    engine_worker.publish(self.root / "engine.json", changed)
                    with self.assertRaises(AppError):
                        engine.check(self.root)
        engine_worker.publish(self.root / "engine.json", record)
        (self.root / "dispatch.json").unlink()
        with self.assertRaisesRegex(AppError, "dispatch.json"):
            engine.check(self.root)

    def test_rehashed_receipt_still_needs_matching_identity_inputs_outputs_and_dispatch(self):
        record = self.captured(assignment_id="homework", question="Q1")
        (self.root / "response.json").unlink()
        path = self.root / "receipt.json"
        receipt = json.loads(path.read_bytes())
        for delta in (
            {"job_id": "b" * 32},
            {"question": "Q2"},
            {"assignment_id": "other"},
            {"parameters_sha256": "0" * 64},
            {"inputs": {"analysis.sps": "0" * 64}},
            {"outputs": {**receipt["outputs"], "output.xml": "0" * 64}},
            {"pid": receipt["pid"] + 1},
            {"pid": True},
            {"dispatched": False},
            {"ok": 1},
            {"data": dict(receipt["data"], warnings=["warning"])},
            {"data": dict(receipt["data"], plugin="different")},
        ):
            with self.subTest(delta=delta):
                engine_worker.publish(path, dict(receipt, **delta))
                changed = dict(record, receipt_sha256=engine.digest(path))
                engine_worker.publish(self.root / "engine.json", changed)
                with self.assertRaises(AppError) as failure:
                    engine.check(self.root)
                self.assertEqual(failure.exception.code, 5)

    def test_question_only_cannot_be_promoted_or_downgraded(self):
        record = self.captured(question="Q1")
        self.assertFalse(engine.check(self.root)["assignment_verified"])
        path = self.root / "engine.json"
        engine_worker.publish(path, dict(record, assignment_id="retrofitted"))
        with self.assertRaises(AppError):
            engine.check(self.root)
        record.pop("assignment_id")
        engine_worker.publish(path, dict(record, version=1))
        with self.assertRaises(AppError):
            engine.check(self.root)

    def test_inconsistent_sidecars_are_not_ignored(self):
        self.captured(assignment_id="A", question="Q1")
        for name in ("request.json", "response.json", "dispatch.json"):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                engine_worker.publish(path, dict(json.loads(original), question="Q2"))
                with self.assertRaisesRegex(AppError, name):
                    engine.check(self.root)
                path.write_bytes(original)

    def test_dispatch_and_retained_request_must_match_the_same_parameters(self):
        self.captured()
        for name, delta in (
            ("dispatch.json", {"parameters_sha256": "0" * 64}),
            ("request.json", {"has_data": 0}),
        ):
            with self.subTest(name=name):
                path = self.root / name
                original = path.read_bytes()
                engine_worker.publish(path, dict(json.loads(original), **delta))
                with self.assertRaisesRegex(AppError, name):
                    engine.check(self.root)
                path.write_bytes(original)

    def test_assignment_without_question_never_starts(self):
        with patch.object(subprocess, "Popen") as popen:
            for submit in (engine.submit, engine_jobs.start):
                with self.assertRaisesRegex(NotDispatched, "question"):
                    submit(*self.args, assignment_id="homework")
            popen.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_late_receipt_without_response_recovers_once(self):
        self.timeout()
        with patch.object(subprocess, "Popen") as launch:
            with self.assertRaisesRegex(AppError, "receipt.json"):
                engine_jobs.recover(self.root)
            self.worker()
            (self.root / "response.json").unlink()
            self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
            record = engine_jobs.recover(self.root)
            self.assertEqual(record["state"], "captured")
            self.assertFalse(record["validated"])
            self.assertTrue(engine_jobs.recover(self.root)["intact"])
            self.api.StartSPSS.assert_called_once()
            launch.assert_not_called()

    def test_recovery_rejects_mismatched_receipt_warnings_and_file_changes(self):
        self.timeout()
        self.worker()
        path = self.root / "receipt.json"
        receipt = json.loads(path.read_bytes())
        for delta in (
            {"job_id": "foreign"},
            {"inputs": {}},
            {"ok": False},
            {"dispatched": False},
            {"data": {"warnings": ["warn"]}},
            {"outputs": {}},
            {"data": {}},
        ):
            with self.subTest(delta=delta):
                engine_worker.publish(path, dict(receipt, **delta))
                with self.assertRaises(AppError):
                    engine_jobs.recover(self.root)
        engine_worker.publish(path, receipt)
        for target in (self.syntax, self.root / "analysis.sps", self.root / "output.spv"):
            content = target.read_bytes()
            target.write_bytes(b"changed")
            with self.assertRaises(AppError):
                engine_jobs.recover(self.root)
            target.write_bytes(content)
        self.assertEqual(engine.load(self.root)["state"], "submitted_or_unknown")

    def test_worker_rejects_changed_copy_before_dispatch(self):
        self.timeout()
        (self.root / "analysis.sps").write_bytes(b"other")
        self.worker()
        self.api.StartSPSS.assert_not_called()
        self.assertFalse(json.loads((self.root / "receipt.json").read_bytes())["dispatched"])
        self.assertFalse((self.root / "dispatch.json").exists())

    def test_worker_recomputes_the_request_and_checks_the_launchers_copy(self):
        record = self.background()
        env = bridge.engine_environment(self.exe, engine.parameters(self.root, record))
        path = self.root / "request.json"
        original = json.loads(path.read_bytes())
        with patch.dict(os.environ, SPSSQ_PARAMETERS_SHA256=env["SPSSQ_PARAMETERS_SHA256"]):
            for rehash in (False, True):
                with self.subTest(rehash=rehash):
                    changed = dict(original, language="en")
                    if rehash:
                        changed["parameters_sha256"] = engine_worker.parameters_sha256(changed)
                    engine_worker.publish(path, changed)
                    self.worker()
                    response = json.loads((self.root / "response.json").read_bytes())
                    self.assertIn("parameters_sha256", response["error"])
                    self.assertFalse(response["dispatched"])
                    self.assertFalse((self.root / "dispatch.json").exists())
                    self.api.StartSPSS.assert_not_called()

    def test_recovery_rejects_rebound_parameters_even_when_request_is_gone(self):
        self.timeout()
        self.worker()
        record = engine.load(self.root)
        request = self.root / "request.json"
        changed = dict(json.loads(request.read_bytes()), language="en")
        request.unlink()
        (self.root / "response.json").unlink()
        path = self.root / "engine.json"
        wrong = dict(record, language="en", parameters_sha256=engine_worker.parameters_sha256(changed))
        engine_worker.publish(path, wrong)
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine_jobs.recover(self.root)
        self.assertEqual(engine.load(self.root), wrong)
        engine_worker.publish(path, record)
        self.assertEqual(engine_jobs.recover(self.root)["state"], "captured")
        self.assertTrue(engine.check(self.root)["parameters_verified"])
        self.api.StartSPSS.assert_called_once()

    def test_bridge_failure_preserves_diagnostics_and_lost_response(self):
        def wait(**kw):
            self.worker()
            (self.root / "response.json").unlink()
            (self.root / "engine.log").write_bytes(b"x" * 5000 + b"launcher error")
            return 7

        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.wait.side_effect = wait
            with self.assertRaisesRegex(AppError, "exit=7.*launcher error"):
                engine.submit(*self.args)
        self.assertEqual(len(engine_jobs.status(self.root)["diagnostic"]), 600)
        self.assertEqual(engine_jobs.recover(self.root)["state"], "captured")

    def test_gui_bridge_stays_temporary(self):
        def respond(command, **kwargs):
            env = kwargs["env"]
            self.assertTrue(env["SPSSQ_SCRIPT"].endswith("ibm_worker.py"))
            self.assertEqual(kwargs["stdout"], subprocess.DEVNULL)
            engine_worker.publish(Path(env["SPSSQ_RES"]), {"ok": True, "data": {"value": 2}})
            return Mock(returncode=0)

        with patch.object(subprocess, "run", side_effect=respond) as run:
            self.assertEqual(bridge.call(self.exe, "identify"), {"value": 2})
        self.assertFalse(Path(run.call_args.kwargs["env"]["SPSSQ_RES"]).exists())

    def test_start_requires_ack_and_no_second_launch(self):
        def ack(command, **kwargs):
            record = engine.load(self.root)
            self.assertEqual(command[-1], record["job_id"])
            self.assertEqual(record["state"], "starting")
            self.assertEqual(kwargs["stdin"], subprocess.DEVNULL)
            engine_worker.publish(self.root / "engine.json", dict(record, state="running", pid=123))
            proc = Mock()
            proc.poll.return_value = None
            return proc

        with patch.object(subprocess, "Popen", side_effect=ack) as popen:
            self.assertEqual(engine_jobs.start(*self.args)["pid"], 123)
            with self.assertRaises(NotDispatched):
                engine_jobs.start(*self.args)
            popen.assert_called_once()

    def test_supervisor_rejects_a_rehashed_replacement_before_launch(self):
        def replaced(command, **kwargs):
            record = engine.load(self.root)
            request = dict(engine.parameters(self.root, record), action="engine", language="en")
            forged = dict(
                record, language="en", parameters_sha256=engine_worker.parameters_sha256(request)
            )
            engine_worker.publish(self.root / "engine.json", forged)
            with patch.dict(os.environ, kwargs["env"]), self.assertRaisesRegex(AppError, "身份"):
                engine_jobs._supervise(self.root, command[-1])
            return Mock(poll=Mock(return_value=1))

        with (
            patch.object(subprocess, "Popen", side_effect=replaced),
            self.assertRaisesRegex(AppError, "启动参数"),
        ):
            engine_jobs.start(*self.args)
        self.assertFalse((self.root / "request.json").exists())
        self.process.CreateProcess.assert_not_called()
        self.job.TerminateJobObject.assert_not_called()

    def test_spawn_failure_is_not_dispatched(self):
        with patch.object(subprocess, "Popen", side_effect=OSError("launcher")):
            with self.assertRaisesRegex(AppError, "not_dispatched"):
                engine_jobs.start(*self.args)
        self.assertEqual(engine_jobs.status(self.root)["state"], "not_dispatched")

    def test_supervisor_exits_before_request(self):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = 1
            with self.assertRaisesRegex(NotDispatched, "exit=1"):
                engine_jobs.start(*self.args)
        self.assertEqual(engine.load(self.root)["state"], "not_dispatched")

    def test_no_ack_after_spawn_is_unknown_and_does_not_replace_child_state(self):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.poll.return_value = None
            with patch.object(engine_jobs.time, "monotonic", side_effect=[0, 12]):
                with self.assertRaisesRegex(AppError, "未确认") as error:
                    engine_jobs.start(*self.args)
            self.assertNotIsInstance(error.exception, NotDispatched)
            popen.return_value.terminate.assert_not_called()
            popen.return_value.kill.assert_not_called()
            popen.assert_called_once()
        self.assertEqual(engine.load(self.root)["state"], "starting")
        self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine_jobs.recover(self.root)
        self.assertEqual(engine.load(self.root)["state"], "starting")
        self.assertFalse((self.root / "request.json").exists())

    def test_starting_probe_neither_interrupts_ack_nor_claims_dispatch(self):
        record = self.background()
        self.assertEqual(engine_jobs.status(self.root)["state"], "starting")
        with self.assertRaisesRegex(AppError, "等待启动确认"):
            engine_jobs.recover(self.root)
        path = self.root / "startup_timeout.json"
        engine_worker.publish(path, dict(job_id="other"))
        self.assertEqual(engine_jobs.status(self.root)["state"], "starting")
        engine_worker.publish(path, dict(job_id=record["job_id"]))
        with engine.lock(self.root):
            status = engine_jobs.status(self.root)
            self.assertTrue(status["supervisor_active"])
            self.assertEqual(status["state"], "starting")
            with self.assertRaisesRegex(AppError, "其他进程"):
                engine_jobs.recover(self.root)
        self.assertEqual(engine.load(self.root), record)
        self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
        self.process.CreateProcess.assert_not_called()
        self.job.TerminateJobObject.assert_not_called()

    def test_late_supervisor_waits_out_probe_and_dispatches_only_once(self):
        record = self.background()
        self.event.WaitForSingleObject.side_effect = lambda *args: self.worker() or 0
        with (
            ExitStack() as probe,
            patch.object(engine.time, "sleep", side_effect=lambda _: probe.close()) as wait,
        ):
            probe.enter_context(engine.lock(self.root))
            engine_jobs._supervise(self.root, record["job_id"])
        wait.assert_called_once()
        self.assertEqual(engine_jobs.status(self.root)["state"], "captured")
        self.process.CreateProcess.assert_called_once()
        self.api.StartSPSS.assert_called_once()

    def test_stale_starting_recovers_only_a_matching_late_receipt(self):
        with patch.object(engine, "now", return_value="2000-01-01T00:00:00+00:00"):
            record = engine.prepare(*self.args, background=True, assignment_id="A", question="Q1")[1]
        with patch.object(subprocess, "Popen") as launch:
            stale = engine_jobs.status(self.root)
            self.assertFalse(stale["supervisor_active"])
            self.assertEqual(stale["state"], "submitted_or_unknown")
            with self.assertRaisesRegex(AppError, "receipt.json"):
                engine_jobs.recover(self.root)
            bridge.engine_environment(self.exe, engine.parameters(self.root, record))
            self.worker()
            (self.root / "response.json").unlink()
            path = self.root / "receipt.json"
            receipt = json.loads(path.read_bytes())
            engine_worker.publish(path, dict(receipt, assignment_id="B"))
            with self.assertRaisesRegex(AppError, "receipt.json"):
                engine_jobs.recover(self.root)
            self.assertEqual(engine.load(self.root), record)
            with self.assertRaises(AppError):
                engine_jobs._supervise(self.root, record["job_id"])
            engine_worker.publish(path, receipt)
            self.assertEqual(engine_jobs.recover(self.root)["state"], "captured")
            self.assertTrue(engine_jobs.recover(self.root)["assignment_verified"])
            launch.assert_not_called()
        self.process.CreateProcess.assert_not_called()
        self.api.StartSPSS.assert_called_once()
        self.job.TerminateJobObject.assert_not_called()

    def test_late_ack_during_timeout_does_not_lose_new_state(self):
        def during_timeout(*args):
            current = engine.load(self.root)
            self.assertEqual(current["assignment_id"], "A")
            self.assertEqual(current["question"], "Q1")
            engine_worker.publish(self.root / "engine.json", dict(current, state="running", pid=678))
            engine_worker.publish(*args)

        with (
            patch.object(subprocess, "Popen") as popen,
            patch.object(engine_jobs.time, "monotonic", side_effect=[0, 12]),
            patch.object(engine_jobs, "publish", side_effect=during_timeout),
        ):
            popen.return_value.poll.return_value = None
            with self.assertRaisesRegex(AppError, "未确认"):
                engine_jobs.start(*self.args, assignment_id="A", question="Q1")
        self.assertEqual(engine.load(self.root)["state"], "running")
        popen.return_value.terminate.assert_not_called()

    def test_early_exit_with_worker_evidence_is_not_safe_to_retry(self):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.poll.side_effect = lambda: (self.root / "dispatch.json").touch() or 1
            with self.assertRaisesRegex(AppError, "勿重复派发") as failure:
                engine_jobs.start(*self.args)
            self.assertNotIsInstance(failure.exception, NotDispatched)
            self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")

    def test_failed_receipt_during_startup_cannot_authorize_replay(self):
        record = self.background()
        bridge.engine_environment(self.exe, engine.parameters(self.root, record))
        self.api.StartSPSS.side_effect = RuntimeError("launcher")
        self.worker()
        with self.assertRaises(AppError) as failure:
            engine_jobs.recover(self.root)
        self.assertNotIsInstance(failure.exception, NotDispatched)
        self.assertEqual(engine.load(self.root), record)
        self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
        self.process.CreateProcess.assert_not_called()
        self.job.TerminateJobObject.assert_not_called()

    def test_resume_uncertain_is_not_a_safe_retry(self):
        record = self.background()
        self.process.ResumeThread.return_value = 0
        with self.assertRaisesRegex(AppError, "submitted_or_unknown"):
            engine_jobs._supervise(self.root, record["job_id"])
        self.process.TerminateProcess.assert_not_called()
        self.job.TerminateJobObject.assert_not_called()

    def test_post_launch_failure_never_downgrades_to_not_dispatched(self):
        record = self.background()
        self.event.WaitForSingleObject.side_effect = OSError("monitor error")
        with self.assertRaisesRegex(AppError, "submitted_or_unknown"):
            engine_jobs._supervise(self.root, record["job_id"])
        with self.assertRaises(AppError):
            engine_jobs.cancel(self.root)
        self.job.TerminateJobObject.assert_not_called()

    def test_status_and_recovery_leave_original_v1_readable(self):
        self.timeout()
        self.worker()
        record = engine_jobs.recover(self.root)
        legacy = {key: record[key] for key in ("run_dir", "state", "sha256", "inputs", "inventory")}
        legacy["version"] = 1
        engine_worker.publish(self.root / "engine.json", legacy)
        for name in ("receipt.json", "dispatch.json", "engine.lock", "request.json", "response.json"):
            (self.root / name).unlink()
        self.assertTrue(engine.check(self.root)["intact"])
        self.assertFalse(engine.check(self.root)["receipt_verified"])
        self.assertFalse(engine.check(self.root)["assignment_verified"])
        self.assertIs(engine.check(self.root)["parameters_verified"], False)
        self.assertTrue(engine_jobs.recover(self.root)["intact"])
        self.assertFalse(engine_jobs.status(self.root)["supervisor_active"])
        with self.assertRaises(AppError):
            engine_jobs.cancel(self.root)
        for key, value in (("job_id", None), ("question", "Q2"), ("background", True), ("version", 2)):
            with self.subTest(key=key):
                engine_worker.publish(self.root / "engine.json", {**legacy, key: value})
                with self.assertRaises(AppError):
                    engine.check(self.root)

    def test_v1_receipt_requires_dispatch_for_live_jobs_but_reads_portable_archive(self):
        record = self.background()
        record.update(version=1, question="Q1", started="2000-01-01T00:00:00+00:00")
        del record["assignment_id"], record["starting_at"], record["parameters_sha256"]
        path = self.root / "engine.json"
        engine_worker.publish(path, record)
        self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
        bridge.engine_environment(self.exe, engine.parameters(self.root, record))
        self.worker()
        captured = engine_jobs.recover(self.root)
        self.assertTrue(engine.check(self.root)["receipt_verified"])
        self.assertFalse(engine.check(self.root)["assignment_verified"])
        (self.root / "dispatch.json").unlink()
        with self.assertRaisesRegex(AppError, "dispatch.json"):
            engine.check(self.root)
        for name in ("engine.lock", "request.json", "response.json"):
            (self.root / name).unlink()
        checked = engine.check(self.root)
        self.assertTrue(checked["intact"])
        self.assertFalse(checked["receipt_verified"] or checked["assignment_verified"])
        for delta in ({"assignment_id": "A"}, {"job_id": "b" * 32}, {"receipt_sha256": None}):
            with self.subTest(delta=delta):
                engine_worker.publish(path, dict(captured, **delta))
                with self.assertRaises(AppError):
                    engine.check(self.root)
        captured.pop("receipt_sha256")
        engine_worker.publish(path, captured)
        (self.root / "receipt.json").unlink()
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine.check(self.root)

    def test_v2_keeps_its_job_binding_without_claiming_parameter_proof(self):
        record = self.background()
        record.update(version=2, assignment_id="A", question="Q1")
        del record["parameters_sha256"]
        path = self.root / "engine.json"
        engine_worker.publish(path, record)
        bridge.engine_environment(self.exe, engine.parameters(self.root, record))
        self.worker()
        captured = engine_jobs.recover(self.root)
        self.assertIs(engine.check(self.root)["parameters_verified"], False)
        for name in ("request.json", "response.json", "engine.lock"):
            (self.root / name).unlink()
        engine_worker.publish(path, dict(captured, parameters_verified=True))
        checked = engine.check(self.root)
        self.assertTrue(checked["receipt_verified"] and checked["assignment_verified"])
        self.assertIs(checked["parameters_verified"], False)
        self.assertIsNone(checked["parameters_sha256"])

    def test_supervisor_assignment_failure_only_terminates_suspended_child(self):
        record = self.background()
        self.job.AssignProcessToJobObject.side_effect = OSError("denied")
        with self.assertRaisesRegex(AppError, "not_dispatched"):
            engine_jobs._supervise(self.root, record["job_id"])
        self.process.ResumeThread.assert_not_called()
        self.process.TerminateProcess.assert_called_once_with(
            self.process.CreateProcess.return_value[0], 1
        )
        self.job.TerminateJobObject.assert_not_called()

    def test_supervisor_runs_once_and_checks_result(self):
        record = self.background()
        self.event.WaitForSingleObject.side_effect = lambda *args: self.worker() or 0
        engine_jobs._supervise(self.root, record["job_id"])
        self.assertEqual(engine_jobs.status(self.root)["state"], "captured")
        self.assertTrue(engine.check(self.root)["intact"])
        self.assertTrue(engine.check(self.root)["parameters_verified"])
        with self.assertRaises(AppError):
            engine_jobs._supervise(self.root, record["job_id"])
        self.process.ResumeThread.assert_called_once()
        self.make_job.assert_called_once_with()
        self.job.AssignProcessToJobObject.assert_called_once_with(
            self.make_job.return_value, self.process.CreateProcess.return_value[0]
        )

    def test_async_timeout_does_not_relaunch_or_terminate(self):
        record = self.background()
        self.event.WaitForSingleObject.side_effect = [258, 0]
        with patch.object(engine_jobs.time, "monotonic", side_effect=[0, 31]):
            with self.assertRaisesRegex(AppError, "超时"):
                engine_jobs._supervise(self.root, record["job_id"])
        self.assertTrue(engine_jobs.status(self.root)["timed_out"])
        self.job.TerminateJobObject.assert_not_called()
        self.worker()
        self.assertEqual(engine_jobs.recover(self.root)["state"], "captured")
        self.process.CreateProcess.assert_called_once()

    def test_cancel_only_by_owner_and_confirm_after_tree_empty(self):
        record = dict(self.background(), state="running", supervisor_pid=os.getpid(), pid=678)
        engine_worker.publish(self.root / "engine.json", record)
        self.event.WaitForSingleObject.return_value = 258
        job, proc = Mock(), Mock()
        with engine.lock(self.root):
            with self.assertRaises(AppError):
                engine_jobs.recover(self.root)
            with patch.object(
                engine_jobs.time,
                "sleep",
                side_effect=lambda _: engine_jobs._monitor(self.root, record, job, proc),
            ):
                self.assertEqual(engine_jobs.cancel(self.root)["state"], "cancelled")
        self.job.IsProcessInJob.assert_called_once_with(proc, job)
        self.job.TerminateJobObject.assert_called_once_with(job, 1)
        self.job.QueryInformationJobObject.assert_called_once()
        with self.assertRaises(AppError):
            engine_jobs.cancel(self.root)

    def test_stale_or_mismatched_owner_and_finished_job_never_killed(self):
        record = dict(self.background(), state="running", supervisor_pid=os.getpid(), pid=678)
        engine_worker.publish(self.root / "engine.json", record)
        self.assertEqual(engine_jobs.status(self.root)["state"], "submitted_or_unknown")
        with self.assertRaises(AppError):
            engine_jobs.cancel(self.root)
        self.assertFalse((self.root / "cancel.json").exists())
        identity = engine_jobs._identity(self.root, record)
        for key in identity:
            engine_worker.publish(self.root / "cancel.json", dict(identity, **{key: "other"}))
            self.assertFalse(engine_jobs._requested(self.root, record))
        engine_worker.publish(self.root / "cancel.json", identity)
        self.event.WaitForSingleObject.return_value = 258
        self.job.IsProcessInJob.return_value = False
        with self.assertRaisesRegex(AppError, "归属"):
            engine_jobs._monitor(self.root, record, Mock(), Mock())
        (self.root / "receipt.json").touch()
        self.assertFalse(engine_jobs._requested(self.root, record))
        self.job.TerminateJobObject.assert_not_called()
