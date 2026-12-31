import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from spssq.cli import main
from spssq.errors import AppError, NotDispatched
from spssq.output_files import completed_digest, receipt_path, write_binding, write_receipt
from spssq.spv_write import write_spv
from spssq.workflow import Run, choose, digest, write

JOB = Path(__file__).resolve().parents[1] / "examples" / "homework.json"


def make_spv(path):
    write_spv(json.loads(JOB.with_name("table.json").read_bytes()), path)
    return path.read_bytes()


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
            editor={"pid": 17},
            document=dict(path=s["work"], dataset="A", rows=6, columns=2),
            variables=["group"],
            baseline=[],
            dialog={},
            selection={"variables": ["group"], "ready": True},
        )
        self.run.items = Mock(return_value=[])
        self.dialog = Mock()
        self.dialog.dialog_state.return_value = s["selection"]
        self.run.dialog = Mock(return_value=self.dialog)

    def receipt(self, checksum=None):
        params = self.run.ibm.call_args.kwargs
        s = self.run.s
        binding = write_binding(dict(s["document"], output=s["output"], **params))
        path = receipt_path(s["work"], params["write_id"])
        checksum = checksum or completed_digest(params["file"])
        write_receipt(path, binding, checksum)
        return dict(file=params["file"], sha256=checksum, write_id=params["write_id"])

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

    def test_same_name_different_viewer_is_not_dispatched(self):
        editor = dict(kind="editor", pid=17, exe="stats.exe")
        output = self.run.s["output"]
        viewer = dict(kind="viewer", pid=17, hwnd=55, title=f"输出 [{output}] - Viewer")
        self.run.s.update(editor=editor, document={"path": "work.sav"}, viewer_protocol=1)
        marker = self.run.root / "work" / "viewer.json"
        write(marker, dict(stage="named", identity=dict(editor_pid=17, output=output), hwnd=55))
        with (
            patch("spssq.workflow.windows", return_value=[editor, viewer]),
            patch("spssq.workflow.call") as call,
        ):
            self.run.ibm("list")
            call.assert_called_once()
            call.reset_mock()
            viewer["hwnd"] = 56
            with self.assertRaisesRegex(NotDispatched, "创建回执"):
                self.run.ibm("list")
            viewer["hwnd"] = 55
            marker.unlink()
            with self.assertRaisesRegex(NotDispatched, "创建回执"):
                self.run.ibm("list")
            call.assert_not_called()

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
        make_spv(path)
        self.receipt()
        self.run.ibm = Mock(return_value={"items": self.run.items.return_value})
        self.assertFalse(self.run.archive("save", recover=True)["validated"])
        self.assertEqual(self.run.ibm.call_args.args, ("verify",))

    def test_snapshot_changed_blocks_archive(self):
        self.run.items.return_value = [{"kind": "chart", "index": 1}]
        self.run.snapshot()
        self.run.items.return_value[0]["index"] = 3
        with self.assertRaises(AppError):
            self.run.archive("save")

    def test_run_rejects_other_output_even_if_name_is_valid(self):
        other = Run.create(self.base, self.source)
        self.run.s["output"] = other.s["output"]
        self.run.record("changed")
        with self.assertRaisesRegex(AppError, "查看器名称"):
            Run.load(self.run.root)

    @patch("spssq.workflow.windows", return_value=[])
    def test_lost_create_marker_never_recreates(self, _windows):
        s = self.run.s
        del s["baseline"]
        s.update(editor={"pid": 17}, document={"dataset": "A"}, status_labels=[])
        self.run.ibm = Mock(side_effect=[NotDispatched(4, "popup"), AppError(4, "timeout")])
        with self.assertRaises(NotDispatched):
            self.run.prepare()
        with self.assertRaisesRegex(AppError, "timeout"):
            self.run.reconcile("prepare")
        with self.assertRaisesRegex(AppError, "缺少查看器创建回执"):
            self.run.reconcile("prepare")
        self.assertEqual(self.run.ibm.call_count, 2)

    def pending_save(self, generic=False):
        self.run.items.return_value = [{"kind": "title", "title_text": "频率"}]
        if generic:
            snap = self.run.snapshot()
            return (self.run.root / snap["file"]).with_suffix(".spv")
        self.run.s.update(submission="submitted", artifacts={"results": "results.json"})
        write(self.run.root / "items.json", self.run.items.return_value)
        self.run.parse = Mock(return_value={})
        return self.run.root / (self.run.s["output"] + ".spv")

    def test_replacement_before_local_read_persists_worker_checksum(self):
        path = self.pending_save()
        original = digest(self.source)

        def save(action, file, expected_items, **params):
            self.assertEqual(action, "save")
            self.assertEqual(expected_items, self.run.items.return_value)
            Path(file).write_bytes(b"replaced")
            return self.receipt(original)

        self.run.ibm = Mock(side_effect=save)
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.run.deliver("save")
        self.assertEqual(Run.load(self.run.root).s["spv_checksums"][path.name], original)
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.run.reconcile("save")
        self.run.ibm.assert_called_once()
        self.assertEqual(self.run.s["delivery"]["save"], "writing")

    def test_replaced_original_during_reopen_blocks_save_and_resume(self):
        path = self.pending_save()

        def dispatch(action, file, **params):
            if action == "save":
                make_spv(path)
                return self.receipt()
            self.assertEqual(Path(file).read_bytes(), path.read_bytes())
            path.write_bytes(b"correlation")
            return {"items": self.run.items.return_value}

        self.run.ibm = Mock(side_effect=dispatch)
        with self.assertRaisesRegex(AppError, "核对期间"):
            self.run.deliver("save")
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.run.reconcile("save")
        self.assertNotIn("spv", self.run.s["artifacts"])
        self.assertEqual([c.args[0] for c in self.run.ibm.call_args_list], ["save", "verify"])

    def test_raw_resume_rechecks_copy_and_viewer_without_resaving(self):
        path = self.pending_save(generic=True)
        items = self.run.items.return_value

        def dispatch(action, file, **params):
            if action == "save":
                make_spv(path)
                return self.receipt()
            Path(file).write_bytes(b"altered copy")
            return {"items": items}

        self.run.ibm = Mock(side_effect=dispatch)
        with self.assertRaisesRegex(AppError, "核对期间"):
            self.run.archive("save")
        self.assertEqual(self.run.s["archives"]["raw-save"]["state"], "writing")
        self.run.ibm.side_effect = None
        self.run.ibm.return_value = {"items": items}
        self.run.items.side_effect = [items, [{"kind": "title", "title_text": "其他分析"}]]
        with self.assertRaisesRegex(AppError, "当前查看器"):
            self.run.reconcile("raw-save")
        self.run.items.side_effect = None
        self.assertEqual(self.run.reconcile("raw-save")["sha256"], digest(path))
        self.assertEqual(
            [c.args[0] for c in self.run.ibm.call_args_list], ["save", "verify", "verify", "verify"]
        )

    def test_standard_timeout_prevents_raw_write_and_snapshot_after_reload(self):
        self.pending_save()
        self.run.snapshot()
        self.run.ibm = Mock(side_effect=AppError(4, "timeout"))
        with self.assertRaisesRegex(AppError, "timeout"):
            self.run.deliver("save")
        restored = Run.load(self.run.root)
        restored.ibm = Mock()
        self.assertEqual(restored.summary()["pending_writes"], ["save"])
        with self.assertRaisesRegex(AppError, "resume save"):
            restored.snapshot()
        for op in ("save", "export"):
            with self.assertRaisesRegex(AppError, "resume save"):
                restored.archive(op)
            with self.assertRaisesRegex(AppError, "resume save"):
                restored.deliver(op)
            with self.assertRaisesRegex(AppError, "没有待核验"):
                restored.reconcile("raw-" + op)
        restored.ibm.assert_not_called()
        self.run.ibm.assert_called_once()

    def test_raw_timeout_prevents_standard_write_until_matching_resume(self):
        self.pending_save()
        path = self.pending_save(generic=True)
        self.run.ibm = Mock(side_effect=AppError(4, "timeout"))
        with self.assertRaisesRegex(AppError, "timeout"):
            self.run.archive("save")
        with self.assertRaisesRegex(AppError, "resume raw-save"):
            self.run.deliver("save")
        self.run.ibm.assert_called_once()
        self.run.ibm.side_effect = None
        self.run.ibm.return_value = {"items": self.run.items.return_value}
        make_spv(path)
        self.receipt()
        self.run.reconcile("raw-save")
        self.assertEqual(self.run.summary()["pending_writes"], [])
        self.assertEqual([c.args[0] for c in self.run.ibm.call_args_list], ["save", "verify"])

    def test_resume_defers_checksum_until_spv_is_complete(self):
        path = self.pending_save()
        full = make_spv(self.base / "full.spv")
        self.run.ibm = Mock(side_effect=AppError(4, "timeout"))
        with self.assertRaisesRegex(AppError, "timeout"):
            self.run.deliver("save")
        corrupt = bytearray(full)
        corrupt[full.index(b"PK\x01\x02") + 16] ^= 1  # member CRC in the central directory
        commented = full[:-2] + b"\x04\x00test"
        for partial in (b"", full[:-1], full[: len(full) // 2], corrupt, commented[:-1]):
            path.write_bytes(partial)
            with self.assertRaisesRegex(AppError, "尚未写完"):
                self.run.reconcile("save")
            self.assertNotIn(path.name, self.run.s.get("spv_checksums", {}))
        self.run.ibm.assert_called_once()
        path.write_bytes(commented)
        with self.assertRaisesRegex(AppError, "未收到本次 IBM 写入回执"):
            self.run.reconcile("save")
        self.receipt()
        self.run.ibm.side_effect = None
        self.run.ibm.return_value = {"items": self.run.items.return_value}
        self.assertEqual(self.run.reconcile("save"), str(path))
        self.assertEqual(self.run.s["spv_checksums"][path.name], digest(path))
        self.assertEqual([c.args[0] for c in self.run.ibm.call_args_list], ["save", "verify"])

    def test_truncated_raw_pdf_does_not_block_late_file(self):
        from pypdf import PdfWriter

        self.pending_save()
        path = self.pending_save(generic=True).with_suffix(".pdf")
        self.run.ibm = Mock(side_effect=AppError(4, "timeout"))
        with self.assertRaisesRegex(AppError, "timeout"):
            self.run.archive("export")
        with self.assertRaisesRegex(AppError, "resume raw-export"):
            self.run.deliver("export")
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        full = io.BytesIO()
        writer.write(full)
        wrong_xref = full.getvalue().rsplit(b"startxref", 1)[0] + b"startxref\n1\n%%EOF\n"
        for damaged in (full.getvalue()[:-5], wrong_xref):
            path.write_bytes(damaged)
            with self.assertRaisesRegex(AppError, "尚未写完"):
                self.run.reconcile("raw-export")
            self.assertNotIn(path.name, self.run.s.get("pdf_checksums", {}))
        path.write_bytes(full.getvalue())
        with self.assertRaisesRegex(AppError, "未收到本次 IBM 写入回执"):
            self.run.reconcile("raw-export")
        self.receipt()
        self.assertEqual(self.run.reconcile("raw-export")["sha256"], digest(path))
        self.run.ibm.assert_called_once()

    def test_empty_legacy_checksum_can_recover_only_after_complete_write(self):
        path = self.pending_save()
        path.touch()
        self.run.s.update(delivery={"save": "writing"}, spv_checksums={path.name: digest(path)})
        self.run.ibm = Mock(return_value={"items": self.run.items.return_value})
        with self.assertRaisesRegex(AppError, "尚未写完"):
            self.run.reconcile("save")
        self.run.ibm.assert_not_called()
        path.unlink()
        make_spv(path)
        self.assertEqual(self.run.reconcile("save"), str(path))
        self.assertEqual(self.run.s["spv_checksums"][path.name], digest(path))
        self.assertEqual([c.args[0] for c in self.run.ibm.call_args_list], ["verify"])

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
