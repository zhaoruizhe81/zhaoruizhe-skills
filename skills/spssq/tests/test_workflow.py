import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq.cli import main
from spssq.errors import AppError, NotDispatched
from spssq.workflow import Run, choose, digest, write

JOB = Path(__file__).resolve().parents[1] / "examples" / "homework.json"


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.source = self.base / "原始 01.sav"
        self.source.write_bytes(b"sample")
        self.run = Run.create(self.base, self.source)
        s = self.run.s
        Path(s["work"]).write_bytes(self.source.read_bytes())
        s.update(
            sha256=digest(self.source),
            variables=["group"],
            baseline=[],
            dialog={},
            selection={"variables": ["group"], "ready": True},
        )
        self.run.items = Mock(return_value=[])
        self.dialog = Mock()
        self.dialog.dialog_state.return_value = s["selection"]
        self.run.dialog = Mock(return_value=self.dialog)

    def test_check_is_read_only(self):
        out = self.base / "not-created"
        stream = io.StringIO()
        with patch("spssq.cli.exclusive", side_effect=AssertionError), redirect_stdout(stream):
            self.assertEqual(main(["run", str(JOB), "--json", "--out", str(out), "--check"]), 0)
        self.assertTrue(json.loads(stream.getvalue())["checked"])
        self.assertFalse(out.exists())

    def test_output_conflict_is_diagnostic_only(self):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = main(["run", str(JOB), "--check", "--out", str(self.source), "--json"])
        self.assertEqual(code, 5)
        self.assertEqual(json.loads(stderr.getvalue())["code"], 5)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(self.source.read_bytes(), b"sample")

    def test_unwritable_directory(self):
        with (
            patch("spssq.workflow.os.access", return_value=False),
            self.assertRaises(AppError) as error,
        ):
            Run.create(self.base, self.source)
        self.assertEqual(error.exception.code, 5)

    def test_same_title_needs_handle(self):
        rows = [dict(kind="editor", hwnd=h, title="work.sav") for h in (1, 2)]
        with self.assertRaises(AppError):
            choose(rows, None)
        self.assertEqual(choose(rows, 2), rows[1])

    def test_timeout_persists_before_click_and_blocks_retry(self):
        def click(_):
            self.assertEqual(Run.load(self.run.root).s["submission"], "submission_unknown")

        self.dialog.submit.side_effect = click
        with (
            patch("spssq.workflow._wait", side_effect=AppError(4, "timeout")),
            self.assertRaises(AppError),
        ):
            self.run.submit()
        with self.assertRaisesRegex(AppError, "submission_unknown"):
            Run.load(self.run.root).submit()
        self.dialog.submit.assert_called_once_with(["group"])
        self.assertFalse((self.run.root / "results.json").exists())

    def test_preclick_failure_allows_new_attempt(self):
        self.dialog.submit.side_effect = NotDispatched(4, "selection changed")
        with self.assertRaises(NotDispatched):
            self.run.submit()
        s = Run.load(self.run.root).s
        self.assertEqual(s["submission"], "pending")
        self.assertEqual(s["status"], "not_dispatched")
        self.dialog.submit.side_effect = AppError(4, "post click timeout")
        with self.assertRaises(AppError):
            self.run.submit()
        self.assertEqual(Run.load(self.run.root).s["submission"], "submission_unknown")

    def test_selection_failure_discards_previous_observation(self):
        self.dialog.set_variables.side_effect = AppError(4, "missing item")
        with (
            patch("spssq.workflow.data.expected", return_value={"id": {}}),
            self.assertRaises(AppError),
        ):
            self.run.set_variables(["id"])
        self.assertNotIn("selection", Run.load(self.run.root).s)
        self.assertEqual(self.run.s["variables"], ["group"])

    def test_dirty_designation_keeps_identity_and_baseline(self):
        editor = {"pid": 4, "exe": "stats.exe", "kind": "editor"}
        self.run.s.update(editor=editor, edit_state="dirty", document={"path": "a.sav"})
        with (
            patch("spssq.workflow.windows", return_value=[editor]),
            patch("spssq.workflow.call") as call,
        ):
            self.run.ibm("designate")
            self.assertFalse(call.call_args.kwargs["clean"])
            self.assertTrue(call.call_args.kwargs["dirty"])
            self.assertEqual(call.call_args.kwargs["baseline"], [])
            self.run.ibm("list")
            self.assertTrue(call.call_args.kwargs["clean"])

    def test_generic_snapshot_never_validates_or_replays(self):
        self.run.items.return_value = [{"kind": "chart", "index": 1}]
        snap = self.run.snapshot()
        self.assertFalse(snap["validated"])
        self.assertNotIn("results", self.run.s["artifacts"])
        self.run.ibm = Mock(side_effect=AppError(4, "timeout"))
        with self.assertRaises(AppError):
            self.run.archive("save")
        with self.assertRaises(AppError):
            self.run.snapshot()
        with self.assertRaises(AppError):
            self.run.archive("save")
        self.run.ibm.assert_called_once()
        path = (self.run.root / snap["file"]).with_suffix(".spv")
        path.write_bytes(b"test")
        self.run.ibm = Mock(return_value={"items": self.run.items.return_value})
        self.assertFalse(self.run.archive("save", recover=True)["validated"])
        self.assertEqual(self.run.ibm.call_args.args, ("verify",))

    def test_snapshot_changed_blocks_archive(self):
        self.run.items.return_value = [{"kind": "chart", "index": 1}]
        self.run.snapshot()
        self.run.items.return_value[0]["index"] = 3
        with self.assertRaises(AppError):
            self.run.archive("save")

    def test_selection_changed(self):
        self.dialog.dialog_state.return_value = {"variables": ["id"], "ready": True}
        with self.assertRaises(AppError):
            self.run.submit()
        self.dialog.submit.assert_not_called()

    def test_stale_viewer(self):
        self.run.items.return_value = [{"kind": "pivot"}]
        with self.assertRaises(AppError):
            self.run.submit()
        self.dialog.submit.assert_not_called()

    def test_changed_file(self):
        Path(self.run.s["work"]).write_bytes(b"changed")
        with self.assertRaises(AppError) as error:
            self.run.submit()
        self.assertEqual(error.exception.code, 5)
        self.dialog.submit.assert_not_called()

    def test_cancel_does_not_submit(self):
        self.assertEqual(self.run.cancel()["status"], "cancelled")
        self.assertNotIn("selection", Run.load(self.run.root).s)
        self.dialog.cancel.assert_called_once()
        self.dialog.submit.assert_not_called()
        self.run.items.assert_called_once()

    def test_unknown_submission_preserves_dialog(self):
        self.run.s["submission"] = "submission_unknown"
        for op in (self.run.cancel, lambda: self.run.set_variables(["group"])):
            with self.assertRaises(AppError):
                op()
        self.run.dialog.assert_not_called()

    def test_popup_after_dispatch_does_not_allow_retry(self):
        self.run.items.side_effect = [[], NotDispatched(4, "popup")]
        with self.assertRaisesRegex(AppError, "resume submission") as caught:
            self.run.submit()
        self.assertNotIsInstance(caught.exception, NotDispatched)
        self.assertEqual(Run.load(self.run.root).s["submission"], "submission_unknown")
        self.dialog.submit.assert_called_once_with(["group"])

    def test_capture_cannot_replace_artifact(self):
        for name in ("sav", "spv", "pdf", "results"):
            with self.assertRaises(AppError):
                self.run.capture(name, {})

    def test_output_preflight_does_not_consume_write(self):
        self.run.s.update(submission="submitted", artifacts={"results": "results.json"})
        write(self.run.root / "items.json", [])
        self.run.parse = Mock(return_value={})
        self.run.ibm = Mock(side_effect=NotDispatched(4, "viewer changed"))
        with self.assertRaises(NotDispatched):
            self.run.deliver("save")
        self.assertNotIn("save", Run.load(self.run.root).s["delivery"])

    def test_export_failure_preserves_results(self):
        self.run.s.update(submission="submitted", artifacts={"results": "results.json"})
        write(self.run.root / "items.json", [])
        write(self.run.root / "results.json", {"q1": {}})
        self.run.parse = Mock(return_value={})
        self.run.ibm = Mock(side_effect=AppError(4, "export failed"))
        with self.assertRaises(AppError) as error:
            self.run.deliver("export")
        self.assertEqual(error.exception.code, 5)
        self.assertEqual(self.run.s["artifacts"], {"results": "results.json"})
        self.assertTrue((self.run.root / "results.json").is_file())
        self.assertFalse((self.run.root / "output.pdf").exists())
        with self.assertRaisesRegex(AppError, "resume export"):
            self.run.deliver("export")
        self.run.ibm.assert_called_once()
