import json
import os
import subprocess
import sys
import unittest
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

    def test_sync_uses_receipt_and_checks_later_tampering(self):
        with patch.object(subprocess, "Popen") as popen:
            popen.return_value.wait.side_effect = lambda **kw: self.worker() or 0
            record = engine.submit(*self.args)
        self.assertEqual(record["state"], "captured")
        self.assertEqual(record["plugin"], "27")
        self.assertTrue(engine.check(self.root)["intact"])
        (self.root / "receipt.json").write_bytes(b"{}")
        with self.assertRaisesRegex(AppError, "receipt.json"):
            engine.check(self.root)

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
        self.assertEqual(engine.load(self.root)["state"], "starting")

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
        legacy = {
            key: record[key] for key in ("version", "run_dir", "state", "sha256", "inputs", "inventory")
        }
        engine_worker.publish(self.root / "engine.json", legacy)
        for name in ("receipt.json", "dispatch.json", "engine.lock", "request.json", "response.json"):
            (self.root / name).unlink()
        self.assertTrue(engine.check(self.root)["intact"])
        self.assertTrue(engine_jobs.recover(self.root)["intact"])
        self.assertFalse(engine_jobs.status(self.root)["supervisor_active"])
        with self.assertRaises(AppError):
            engine_jobs.cancel(self.root)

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
