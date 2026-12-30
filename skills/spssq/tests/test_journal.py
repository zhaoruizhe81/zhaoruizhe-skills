import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq import journal, sessions
from spssq.cli import parser
from spssq.errors import AppError, NotDispatched


class Receipts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, LOCALAPPDATA=tmp.name)
        env.start()
        self.addCleanup(env.stop)
        p = parser()
        self.args = p.parse_args(
            [
                "--action-id",
                "t1",
                "form",
                "input",
                "--pid",
                "5",
                "--hwnd",
                "10",
                "--params",
                '{"value":"sensitive"}',
            ]
        )
        self.query = p.parse_args(["history", "--id", "t1"])

    def test_id_never_reused_and_no_plaintext(self):
        def callback(_):
            self.assertEqual(journal.history(self.query)[0]["state"], "started")
            return {"value": "sensitive"}

        fn = Mock(side_effect=callback)
        journal.perform(self.args, fn)
        with self.assertRaises(AppError):
            journal.perform(self.args, fn)
        fn.assert_called_once()
        self.assertEqual(journal.history(self.query)[0]["state"], "returned")
        self.assertNotIn(b"sensitive", (self.home / "spssq/actions.sqlite3").read_bytes())

    def test_not_dispatched_keeps_directory(self):
        def fail(_):
            journal.bind(Mock(root=self.home, s={}))
            raise NotDispatched(4, "no click")

        with self.assertRaises(NotDispatched):
            journal.perform(self.args, fail)
        receipt = journal.history(self.query)[0]
        self.assertEqual(receipt["state"], "not_dispatched")
        self.assertEqual(receipt["run_dir"], str(self.home))

    def test_old_cli_can_still_record_an_action_after_upgrade(self):
        self.args.assignment_id = "survey-01"
        journal.perform(self.args, lambda _: {})
        db = journal.connect()
        self.addCleanup(db.close)
        with db:
            db.execute(
                "INSERT INTO actions VALUES('old','start',NULL,'open',NULL,NULL,NULL,NULL,'started','abc',NULL,NULL,'Q1')"
            )
        self.assertEqual(journal.history(self.query)[0]["assignment_id"], "survey-01")
        self.query.id = "old"
        self.assertIsNone(journal.history(self.query)[0]["assignment_id"])

    def test_failed_readback_is_not_permission_to_resend(self):
        def fail(_):
            raise AppError(5, "already sent") from NotDispatched(4, "read blocked")

        with self.assertRaises(AppError):
            journal.perform(self.args, fail)
        self.assertEqual(journal.history(self.query)[0]["state"], "failed")

    def test_cold_start_waits_for_temporary_java_popup(self):
        row = dict(pid=2, hwnd=4, kind="editor", title="input.sav", exe="stats.exe")
        other = dict(row, pid=3)
        popup = dict(row, kind="dialog", class_name="SunAwtWindow", title="")
        with (
            patch("spssq.sessions.windows", side_effect=[[other], [other, popup], [other, row]]),
            patch("spssq.sessions.native"),
            patch("spssq.sessions.resolve_exe", return_value="stats.exe"),
            patch("spssq.sessions.subprocess.Popen", return_value=Mock(pid=2, poll=lambda: None)),
        ):
            self.assertEqual(sessions.spawn(source=Path("input.sav")), row)
