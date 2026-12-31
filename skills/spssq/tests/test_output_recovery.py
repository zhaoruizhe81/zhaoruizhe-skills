"""Exercise the real worker/CLI write protocol with an offline Viewer and real PDFs."""

import json
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from spssq import ibm_worker, report, results
from spssq.errors import AppError
from spssq.output_files import completed_digest, publish_new, receipt_path
from spssq.workflow import Run, digest, write
from tests import test_ibm_worker, test_results, test_workflow


class OutputRecoveryTests(unittest.TestCase):
    def setUp(self):
        fixture = test_workflow.WorkflowTests()
        worker = test_ibm_worker.WorkerTests()
        pdf = test_results.PdfTests()
        for case in (fixture, worker, pdf):
            self.addCleanup(case.doCleanups)
            case.setUp()
        fixture.pending_save()
        self.run = fixture.run
        s = self.run.s
        s.update(metadata=test_results.META, viewer_protocol=1)
        s["editor"].update(kind="editor", exe="stats.exe")
        self.run.parse.return_value = pdf.results
        worker.data.GetDocumentPath.return_value = s["work"]
        worker.data.GetDatasetName.return_value = s["document"]["dataset"]
        worker.data.IsModified.return_value = False
        worker.request.update(s["document"], output=s["output"])
        doc = worker.document(s["output"], [test_ibm_worker.pivot()])
        items = worker.run_action("list")["items"]
        self.run.items.return_value = items
        write(self.run.root / "items.json", items)
        viewer = dict(kind="viewer", pid=17, hwnd=55, title=f"输出 [{s['output']}] - Viewer")
        self.mock("spssq.workflow.windows", return_value=[s["editor"], viewer])
        self.mock("spssq.viewer_prepare._hwnd", return_value=55)
        write(
            self.run.root / "work/viewer.json",
            dict(stage="named", identity=dict(editor_pid=17, output=s["output"]), hwnd=55),
        )
        pdf.write(test_results.PDF_TEXT)
        self.original = pdf.path.read_bytes()
        self.other = self.original.replace(b"/Helvetica", b"/Courier  ")
        self.assertNotEqual(self.original, self.other)
        self.native = self.run.root / "work/native.pdf"
        self.target = self.run.root / "output.pdf"
        self.stage = self.run.root / "work/typeset.pdf"
        self.export = doc.ExportDocument
        self.export.side_effect = lambda subset, file, fmt: Path(file).write_bytes(self.original)
        self.lose_response = False

        def bridge(exe, action, **params):
            reply = ibm_worker.handle(worker.client, dict(params, action=action))
            if self.lose_response:
                raise AppError(4, "timeout")
            return reply

        self.mock("spssq.workflow.call", side_effect=bridge)

    def mock(self, name, **params):
        mock = patch(name, **params)
        self.addCleanup(mock.stop)
        return mock.start()

    def reload(self):
        run = Run.load(self.run.root)
        run.items, run.parse = self.run.items, self.run.parse
        self.run = run
        return run

    def timeout(self, raw=False):
        self.lose_response = True
        if raw:
            snap = self.run.snapshot()
            self.target = (self.run.root / snap["file"]).with_suffix(".pdf")
        with self.assertRaisesRegex(AppError, "timeout"):
            (self.run.archive if raw else self.run.deliver)("export")
        op = "raw-export" if raw else "export"
        self.assertEqual(self.reload().pending_writes(), [op])
        return receipt_path(self.run.s["work"], self.run.s["write_ids"][op])

    def force_typeset(self):
        self.mock("spssq.report.needs_label_encoding", return_value=True)

        def render(path, question, parsed):
            path.write_bytes(self.other)
            return digest(path)

        return self.mock("spssq.report.render", side_effect=render)

    def test_checkpoint_rechecks_both_published_and_retained_pdf_without_mutation(self):
        self.force_typeset()
        self.run.deliver("export")
        history = (self.run.root / "run.json").read_bytes()
        self.assertTrue(all(row["intact"] for row in self.reload().published_files().values()))
        self.target.write_bytes(self.original)
        self.native.unlink()
        files = self.reload().published_files()
        self.assertFalse(files["output.pdf"]["intact"])
        self.assertFalse(files["work/native.pdf"]["intact"])
        self.assertEqual((self.run.root / "run.json").read_bytes(), history)
        self.export.assert_called_once()

    def test_checkpoint_separates_raw_pending_from_later_replacement(self):
        self.timeout(raw=True)
        self.assertEqual(self.run.published_files(), {})
        self.run.reconcile("raw-export")
        self.assertTrue(self.reload().published_files()[self.target.name]["intact"])
        self.target.write_bytes(self.other)
        self.assertFalse(self.reload().published_files()[self.target.name]["intact"])

    def test_lost_response_requires_exact_receipt_even_for_valid_native(self):
        receipt = self.timeout()
        saved = json.loads(receipt.read_bytes())
        for key in ("write_id", "operation", "file", "work_sha256", "viewer_hwnd", "items_sha256"):
            with self.subTest(key=key):
                write(receipt, dict(saved, binding={**saved["binding"], key: "other"}))
                with self.assertRaisesRegex(AppError, "回执不符"):
                    self.reload().reconcile("export")
                self.assertFalse(self.target.exists())
        write(receipt, saved)
        self.assertEqual(self.reload().reconcile("export"), str(self.target))
        self.assertEqual(self.run.s["pdf_method"], report.NATIVE)
        self.assertEqual(set(self.run.s["pdf_checksums"].values()), {digest(self.target)})
        self.assertEqual(self.run.pending_writes(), [])
        self.export.assert_called_once()

    def test_late_native_replacement_or_unannounced_target_stays_pending(self):
        self.timeout()
        self.native.write_bytes(self.other)
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("export")
        self.assertFalse(self.target.exists())
        self.native.write_bytes(self.original)
        self.target.write_bytes(self.other)
        with self.assertRaisesRegex(AppError, "缺少发布前"):
            self.reload().reconcile("export")
        self.assertEqual(self.target.read_bytes(), self.other)
        self.assertEqual(self.run.pending_writes(), ["export"])
        self.export.assert_called_once()

    def test_replacement_after_native_publication_survives_reload(self):
        def replaced(source, target):
            self.assertEqual(Run.load(self.run.root).s["pdf_checksums"][target.name], digest(source))
            publish_new(source, target)
            target.write_bytes(self.other)

        with patch("spssq.report.publish_new", replaced), self.assertRaisesRegex(AppError, "发布期间"):
            self.run.deliver("export")
        self.assertEqual(results.verify_pdf(self.target, self.run.parse(), test_results.META), 1)
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("export")
        self.assertNotIn("pdf", self.run.s["artifacts"])
        self.target.write_bytes(self.original)
        self.assertEqual(self.reload().reconcile("export"), str(self.target))
        self.export.assert_called_once()

    def test_replacement_during_header_check_prevents_render(self):
        render = self.force_typeset()

        def headers(path, parsed):
            path.write_bytes(self.other)
            return False

        with (
            patch("spssq.report.headers_present", headers),
            self.assertRaisesRegex(AppError, "原生 PDF"),
        ):
            self.run.deliver("export")
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("export")
        render.assert_not_called()
        self.assertFalse(self.target.exists())

    def test_replaced_staged_file_blocks_publication_and_rerender(self):
        render = self.force_typeset()

        def changed(path, *args, **kwargs):
            pages = results.verify_pdf(path, *args, **kwargs)
            path.write_bytes(self.original)
            return pages

        with patch("spssq.report.verify_pdf", changed), self.assertRaisesRegex(AppError, "候选 PDF"):
            self.run.deliver("export")
        with self.assertRaisesRegex(AppError, "候选 PDF"):
            self.reload().reconcile("export")
        self.assertFalse(self.target.exists())
        self.assertEqual(self.stage.read_bytes(), self.original)
        self.stage.write_bytes(self.other)
        self.reload().reconcile("export")
        self.assertEqual(self.target.read_bytes(), self.other)
        render.assert_called_once()
        self.export.assert_called_once()

    def test_typeset_recovery_checks_both_files_before_and_after_readback(self):
        render = self.force_typeset()

        def interrupted(source, target):
            publish_new(source, target)
            raise InterruptedError("lost after publish")

        with patch("spssq.report.publish_new", interrupted), self.assertRaises(AppError):
            self.run.deliver("export")
        for path, original, replacement in (
            (self.target, self.other, self.original),
            (self.native, self.original, self.other),
        ):
            with self.subTest(file=path.name):
                path.write_bytes(replacement)
                with self.assertRaisesRegex(AppError, "校验值不符"):
                    self.reload().reconcile("export")
                path.write_bytes(original)

                def changed(*args, path=path, replacement=replacement, **kwargs):
                    path.write_bytes(replacement)
                    return 1

                with patch("spssq.results.verify_pdf", changed), self.assertRaises(AppError):
                    self.reload().reconcile("export")
                path.write_bytes(original)
        self.reload().reconcile("export")
        self.assertEqual(self.run.s["pdf_method"], report.TYPESET)
        self.assertEqual(self.run.s["pdf_checksums"]["typeset.pdf"], digest(self.target))
        render.assert_called_once()
        self.export.assert_called_once()

    def test_late_raw_pdf_needs_receipt_and_unchanged_bytes(self):
        receipt = self.timeout(raw=True)
        delayed = receipt.with_suffix(".late")
        receipt.rename(delayed)
        with self.assertRaisesRegex(AppError, "未收到"):
            self.reload().reconcile("raw-export")
        delayed.rename(receipt)
        self.target.write_bytes(self.other)
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("raw-export")
        self.target.write_bytes(self.original)
        result = self.reload().reconcile("raw-export")
        self.assertEqual(result["sha256"], digest(self.target))
        self.assertFalse(result["validated"])
        self.export.assert_called_once()

    def test_raw_replacement_during_page_read_is_never_adopted(self):
        from pypdf import PdfReader

        path = (self.run.root / self.run.snapshot()["file"]).with_suffix(".pdf")

        def replaced(stream):
            reader = PdfReader(stream)
            path.write_bytes(self.other)
            return reader

        with patch("pypdf.PdfReader", replaced), self.assertRaisesRegex(AppError, "校验值不符"):
            self.run.archive("export")
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("raw-export")
        self.assertEqual(self.run.pending_writes(), ["raw-export"])
        self.export.assert_called_once()

    def test_concurrent_target_creation_does_not_overwrite_or_replay(self):
        def conflict(source, target):
            target.write_bytes(self.other)
            publish_new(source, target)

        with patch("spssq.report.publish_new", conflict), self.assertRaises(AppError):
            self.run.deliver("export")
        with self.assertRaisesRegex(AppError, "校验值不符"):
            self.reload().reconcile("export")
        self.assertEqual(self.target.read_bytes(), self.other)
        self.assertEqual(self.native.read_bytes(), self.original)
        self.export.assert_called_once()

    def test_undocumented_typeset_file_is_never_overwritten(self):
        self.timeout()
        render = self.force_typeset()
        self.stage.write_bytes(self.original)
        with self.assertRaisesRegex(AppError, "禁止覆盖"):
            self.reload().reconcile("export")
        self.assertEqual(self.stage.read_bytes(), self.original)
        self.assertFalse(self.target.exists())
        render.assert_not_called()

    def test_old_unbound_pdf_cannot_be_adopted(self):
        self.run.s["delivery"] = {"export": "writing"}
        self.target.write_bytes(self.original)
        self.run.record("export", path=self.target.name)
        with self.assertRaisesRegex(AppError, "旧版 PDF"):
            self.reload().reconcile("export")
        self.assertEqual(self.reload().pending_writes(), ["export"])
        self.assertNotIn("pdf_checksums", self.run.s)
        self.export.assert_not_called()

    def test_spv_accepts_full_comments_including_eocd_bytes(self):
        path = self.run.root / "other.spv"
        base = test_workflow.make_spv(path)[:-2]
        for comment in (b"", b"PK\x05\x06", b"x" * 65535):
            with self.subTest(length=len(comment)):
                data = base + len(comment).to_bytes(2, "little") + comment
                path.write_bytes(data)
                self.assertEqual(completed_digest(path), digest(path))
                path.write_bytes(data[:-1])
                with self.assertRaisesRegex(ValueError, "尚未写完"):
                    completed_digest(path)

    def test_zip64_directory_and_comment_are_complete(self):
        path = self.run.root / "large.spv"
        test_workflow.make_spv(path)
        with patch("zipfile.ZIP_FILECOUNT_LIMIT", 1), zipfile.ZipFile(path, "a") as archive:
            archive.comment = b"comment"
        data = path.read_bytes()
        self.assertIn(b"PK\x06\x06", data)
        self.assertEqual(completed_digest(path), digest(path))
        eocd = data.rindex(b"PK\x05\x06")
        path.write_bytes(data[: eocd + 8] + b"\xff" * 12 + data[eocd + 20 :])
        self.assertEqual(completed_digest(path), digest(path))
        path.write_bytes(data[:-1])
        with self.assertRaisesRegex(ValueError, "尚未写完"):
            completed_digest(path)

    def test_last_member_comment_must_fit_inside_directory(self):
        path = self.run.root / "member.spv"
        data = bytearray(test_workflow.make_spv(path))
        member = data.rindex(b"PK\x01\x02")
        data[member + 32 : member + 34] = b"\x04\x00"
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError, "目录条目长度"):
            completed_digest(path)
