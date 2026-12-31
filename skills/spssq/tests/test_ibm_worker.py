import hashlib
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from spssq.ibm_worker import handle, main
from spssq.output_files import receipt_path
from tests.test_workflow import make_spv

TYPES = SimpleNamespace(ROOT=6, LOG=3, PIVOT=5, WARNING=8, TEXT=7)
SAV = r"C:\练习 01\work\input.sav"
NAME = "Spssq_q1"


def collection(values):
    return SimpleNamespace(Size=values.__len__, GetItemAt=values.__getitem__)


def matrix(values):
    return SimpleNamespace(
        GetNumRows=values.__len__, GetNumColumns=values[0].__len__, GetValueAt=lambda r, c: values[r][c]
    )


def item(kind, label, specific=None, subtype=""):
    obj = Mock()
    obj.GetType.return_value = kind
    obj.GetDescription.return_value = label
    obj.GetSpecificType.return_value = specific
    obj.GetSubType.return_value = subtype
    obj.GetProcedureName.return_value = "Frequencies" if subtype else None
    obj.IsCurrentItem.side_effect = lambda: obj.SetCurrentItem.called
    obj.IsSelected.side_effect = lambda: obj.SetSelected.called
    return obj


def pivot():
    table = SimpleNamespace(
        GetTitleText=lambda: "group",
        DataCellArray=lambda: matrix([["2", "33.3", "40.0"], ["3", "50,0", "60,0"], ["1", "16.7", ""]]),
        RowLabelArray=lambda: matrix([["有效", "1"], ["", "2"], ["缺失", "系统"]]),
        ColumnLabelArray=lambda: matrix([["频率", "百分比", "有效百分比"]]),
    )
    return item(TYPES.PIVOT, "分组", table, "Frequencies")


class WorkerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.request = dict(
            path="c:/练习 01/work/INPUT.SAV", rows=6, columns=2, dataset="数据集1", output=NAME
        )
        self.client = Mock(
            spec=[
                "StartClient",
                "StopClient",
                "GetActiveDataDoc",
                "GetOutputDocuments",
                "NewOutputDoc",
                "RunSyntax",
                "OpenOutputDoc",
                "OutputItemType",
                "SpssExportSubset",
                "DocExportFormat",
            ]
        )
        self.client.OutputItemType = TYPES
        self.client.SpssExportSubset.SpssVisible = "visible"
        self.client.DocExportFormat.SpssFormatPdf = "pdf"
        self.data = self.client.GetActiveDataDoc.return_value
        self.data.GetDocumentPath.return_value = SAV
        self.data.GetDatasetName.return_value = "数据集1"
        self.data.GetCaseCount.return_value = 6
        self.data.GetVariableCount.return_value = 2
        self.docs = []
        self.client.GetOutputDocuments.return_value = collection(self.docs)
        self.old = self.document("Older", [pivot()])
        self.client.NewOutputDoc.side_effect = lambda: self.document("Output2")
        self.client.RunSyntax.side_effect = self.rename

    def document(self, name, contents=(), path=""):
        doc = Mock()
        doc.name_in_title = name
        doc.items = [item(TYPES.ROOT, "输出")] + list(contents)
        doc.GetOutputItems.return_value = collection(doc.items)
        doc.GetDocumentPath.return_value = path
        doc.IsModified.return_value = False
        doc.IsEqualTo.side_effect = lambda other: doc is other
        doc.IsDesignatedOutputDoc.side_effect = lambda: doc is self.current
        doc.SetAsDesignatedOutputDoc.side_effect = lambda: setattr(self, "current", doc)
        doc.CloseDocument.side_effect = lambda: self.docs.remove(doc)
        ui = doc.GetOutputUI.return_value
        ui.GetTitleText.side_effect = lambda: f"*结果.spv [{doc.name_in_title}] - 查看器"
        ui.GetVisible.return_value = True
        self.docs.append(doc)
        self.current = doc
        return doc

    def rename(self, command):
        self.assertEqual(command, f"OUTPUT NAME {NAME}.")
        self.current.name_in_title = NAME

    def run_action(self, action, **params):
        return handle(self.client, {**self.request, "action": action, **params})

    def test_probe_does_not_touch_viewers_and_reports_empty_path(self):
        self.data.GetDocumentPath.return_value = ""
        self.assertEqual(
            handle(self.client, {"action": "probe"}),
            dict(path="", dataset="数据集1", rows=6, columns=2),
        )
        self.client.GetOutputDocuments.assert_not_called()
        with self.assertRaisesRegex(ValueError, "path"):
            self.run_action("prepare", path="")
        self.client.NewOutputDoc.assert_not_called()

    def test_identity_checked_before_every_action(self):
        for action in ("prepare", "list", "select", "save", "export", "verify"):
            for field, value in [
                ("path", r"D:\work\input.sav"),
                ("path", "input.sav"),
                ("rows", 7),
                ("columns", 3),
                ("rows", 6.0),
                ("dataset", "其他"),
            ]:
                with self.subTest(action=action, field=field, value=value):
                    with self.assertRaisesRegex(ValueError, field):
                        self.run_action(action, **{field: value})
        self.client.GetOutputDocuments.assert_not_called()
        self.client.NewOutputDoc.assert_not_called()
        self.client.OpenOutputDoc.assert_not_called()

    def test_prepare_once_and_read_back(self):
        del self.request["dataset"]
        self.assertEqual(self.run_action("prepare")["output"], NAME)
        self.assertEqual(self.current.name_in_title, NAME)
        self.assertEqual(len(self.current.items), 1)
        with self.assertRaisesRegex(ValueError, "已存在"):
            self.run_action("prepare", output=NAME.lower())
        self.client.NewOutputDoc.assert_called_once_with()
        self.client.RunSyntax.assert_called_once_with(f"OUTPUT NAME {NAME}.")
        self.old.Delete.assert_not_called()
        self.old.CloseDocument.assert_not_called()
        self.assertEqual(self.old.name_in_title, "Older")

    def test_prepare_only_removes_own_log_echo(self):
        def echo(command):
            self.rename(command)
            log = SimpleNamespace(GetTextContents=lambda: command + "\n")
            self.current.items.append(item(TYPES.LOG, "日志", log))
            self.current.Delete.side_effect = self.current.items.pop

        self.client.RunSyntax.side_effect = echo
        self.run_action("prepare")
        self.assertEqual(len(self.current.items), 1)
        self.old.Delete.assert_not_called()

    def prepare_with_marker(self):
        return self.run_action("prepare", marker=str(self.folder / "viewer.json"), editor_pid=17)

    def test_uncertain_creation_never_opens_another_document(self):
        def interrupted():
            self.document("Output2")
            raise InterruptedError

        self.client.NewOutputDoc.side_effect = interrupted
        with self.assertRaises(InterruptedError):
            self.prepare_with_marker()
        with self.assertRaisesRegex(RuntimeError, "创建结果未知"):
            self.prepare_with_marker()
        self.client.NewOutputDoc.assert_called_once()
        self.client.RunSyntax.assert_not_called()

    @patch("spssq.viewer_prepare._hwnd", return_value=55)
    def test_resume_before_name_requires_same_empty_window(self, hwnd):
        with (
            patch("spssq.viewer_prepare.Progress.naming", side_effect=InterruptedError),
            self.assertRaises(InterruptedError),
        ):
            self.prepare_with_marker()
        hwnd.return_value = 56
        with self.assertRaisesRegex(RuntimeError, "句柄"):
            self.prepare_with_marker()
        hwnd.return_value = 55
        self.current.items.append(pivot())
        with self.assertRaisesRegex(RuntimeError, "内容"):
            self.prepare_with_marker()
        self.client.RunSyntax.assert_not_called()
        self.current.items.pop()
        self.assertEqual(self.prepare_with_marker()["output"], NAME)
        self.client.NewOutputDoc.assert_called_once()
        self.client.RunSyntax.assert_called_once()
        self.assertEqual(
            json.loads((self.folder / "viewer.json").read_text(encoding="utf-8"))["stage"], "named"
        )

    @patch("spssq.viewer_prepare._hwnd", return_value=55)
    def test_lost_naming_response_does_not_dispatch_twice(self, _hwnd):
        def interrupted(command):
            self.rename(command)
            raise InterruptedError

        self.client.RunSyntax.side_effect = interrupted
        with self.assertRaises(InterruptedError):
            self.prepare_with_marker()
        self.assertEqual(self.prepare_with_marker()["output"], NAME)
        self.client.NewOutputDoc.assert_called_once()
        self.client.RunSyntax.assert_called_once()

    @patch("spssq.viewer_prepare._hwnd", return_value=55)
    def test_ambiguous_naming_keeps_checkpoint(self, _hwnd):
        self.client.RunSyntax.side_effect = InterruptedError
        with self.assertRaises(InterruptedError):
            self.prepare_with_marker()
        with self.assertRaisesRegex(RuntimeError, "确认命名"):
            self.prepare_with_marker()
        self.client.NewOutputDoc.assert_called_once()
        self.client.RunSyntax.assert_called_once()

    def test_worker_requires_marker_for_resume(self):
        with self.assertRaisesRegex(RuntimeError, "回执已丢失"):
            self.run_action(
                "prepare", marker=str(self.folder / "missing.json"), editor_pid=17, resume_only=True
            )
        self.client.NewOutputDoc.assert_not_called()

    def test_write_requires_unchanged_viewer_at_last_preflight(self):
        doc = self.document(NAME, [pivot()])
        expected = self.run_action("list")["items"]
        doc.items.append(pivot())
        with self.assertRaisesRegex(RuntimeError, "写入前查看器"):
            self.run_action("save", file=str(self.folder / "lost.spv"), expected_items=expected)
        doc.SaveAs.assert_not_called()

    @patch("spssq.viewer_prepare._hwnd", return_value=56)
    def test_last_preflight_verifies_live_viewer_handle(self, hwnd):
        doc = self.document(NAME, [pivot()])
        for action, ext in (("save", "spv"), ("export", "pdf")):
            with self.assertRaisesRegex(RuntimeError, "查看器句柄"):
                self.run_action(
                    action, file=str(self.folder / f"other.{ext}"), editor_pid=17, viewer_hwnd=55
                )
        hwnd.assert_called_with(17, {NAME.casefold()})
        doc.SaveAs.assert_not_called()
        doc.ExportDocument.assert_not_called()

    def test_prepare_fails_closed_on_unexpected_content_or_reused_viewer(self):
        self.client.NewOutputDoc.side_effect = lambda: self.old
        with self.assertRaisesRegex(RuntimeError, "独立"):
            self.run_action("prepare")
        self.client.NewOutputDoc.side_effect = lambda: self.document("Output2", [pivot()])
        with self.assertRaisesRegex(RuntimeError, "内容"):
            self.run_action("prepare")
        self.client.RunSyntax.assert_not_called()
        self.current.Delete.assert_not_called()

    def test_prepare_never_removes_unrelated_log_text(self):
        def extra_log(command):
            self.rename(command)
            log = SimpleNamespace(GetTextContents=lambda: command + "\n额外内容")
            self.current.items.append(item(TYPES.LOG, "日志", log))

        self.client.RunSyntax.side_effect = extra_log
        with self.assertRaisesRegex(RuntimeError, "意外内容"):
            self.run_action("prepare")
        self.current.Delete.assert_not_called()

    def test_name_collision_after_new_document_blocks_rename(self):
        def concurrent_name():
            self.old.name_in_title = NAME.lower()
            return self.document("Output2")

        self.client.NewOutputDoc.side_effect = concurrent_name
        with self.assertRaisesRegex(RuntimeError, "同名"):
            self.run_action("prepare")
        self.client.RunSyntax.assert_not_called()

    def test_prepare_refuses_invalid_name_and_ambiguous_titles(self):
        for name in ("", "123", "ALL", "ok.\nFREQUENCIES x.", "a" * 65):
            with self.assertRaises(ValueError):
                self.run_action("prepare", output=name)
        self.old.name_in_title = "Older] [another"
        with self.assertRaisesRegex(RuntimeError, "标题"):
            self.run_action("prepare")
        self.client.NewOutputDoc.assert_not_called()

    def test_renaming_aborts_after_active_data_changed(self):
        self.data.GetDocumentPath.side_effect = [SAV, SAV, ""]
        with self.assertRaisesRegex(ValueError, "path"):
            self.run_action("prepare")
        self.client.RunSyntax.assert_not_called()

    def test_list_uses_native_indexes_and_display_values(self):
        log = item(TYPES.LOG, "日志", SimpleNamespace(GetTextContents=lambda: "FREQUENCIES group."))
        warning = item(
            TYPES.WARNING, "警告", SimpleNamespace(DataCellArray=lambda: matrix([["有缺失"]]))
        )
        text = item(TYPES.TEXT, "文本", SimpleNamespace(GetTextContents=lambda: "> 错误"))
        self.document(NAME, [log, warning, pivot(), text])
        items = self.run_action("list")["items"]
        self.assertEqual([x["kind"] for x in items], ["root", "log", "warning", "pivot", "text"])
        self.assertEqual(items[4]["text"], "> 错误")
        self.assertEqual(items[1]["text"], "FREQUENCIES group.")
        self.assertEqual(items[2]["cells"], [["有缺失"]])
        self.assertEqual(
            items[3],
            dict(
                index=3,
                kind="pivot",
                label="分组",
                title="group",
                subtype="Frequencies",
                procedure="Frequencies",
                cells=[["2", "33.3", "40.0"], ["3", "50,0", "60,0"], ["1", "16.7", ""]],
                row_labels=[["有效", "1"], ["", "2"], ["缺失", "系统"]],
                column_labels=[["频率", "百分比", "有效百分比"]],
            ),
        )

    def test_select_only_the_requested_item(self):
        target = pivot()
        doc = self.document(NAME, [target])
        for invalid in (-1, 2, True, 1.0, None):
            with self.assertRaises(ValueError):
                self.run_action("select", index=invalid)
        doc.ClearSelection.assert_not_called()
        self.assertEqual(self.run_action("select", index=1)["index"], 1)
        doc.ClearSelection.assert_called_once_with()
        target.SetCurrentItem.assert_called_once_with()
        target.SetSelected.assert_called_once_with(True)
        self.old.ClearSelection.assert_not_called()

    def test_wrong_designation_or_duplicate_stops_writes(self):
        target = self.document(NAME, [pivot()])
        self.current = self.old
        for action in ("select", "save", "export"):
            with self.assertRaisesRegex(RuntimeError, "指定"):
                self.run_action(action)
        self.document(NAME.lower())
        with self.assertRaisesRegex(RuntimeError, "匹配 2"):
            self.run_action("list")
        target.SaveAs.assert_not_called()
        target.ExportDocument.assert_not_called()

    def test_spv_same_basename_across_directories(self):
        target = self.document(NAME, [pivot()])
        self.old.GetDocumentPath.return_value = r"C:\other\Output.spv"
        with self.assertRaisesRegex(ValueError, "同名"):
            self.run_action("save", file=str(self.folder / "output.spv"))
        target.SaveAs.assert_not_called()
        self.old.IsDesignatedOutputDoc.side_effect = lambda: True
        with self.assertRaisesRegex(RuntimeError, "多个查看器"):
            self.run_action("list")
        with self.assertRaisesRegex(RuntimeError, "多个查看器"):
            self.run_action("select", index=1)
        copy = self.folder / "verify.spv"
        copy.touch()
        with self.assertRaisesRegex(RuntimeError, "多个查看器"):
            self.run_action("verify", file=str(copy))
        self.client.OpenOutputDoc.assert_not_called()
        target.ClearSelection.assert_not_called()

    def test_save_and_export_no_overwrite(self):
        doc = self.document(NAME, [pivot()])
        doc.SaveAs.side_effect = lambda file: Path(file).write_bytes(b"spv")
        doc.ExportDocument.side_effect = lambda subset, file, fmt: Path(file).write_bytes(b"pdf")
        for action, extension in [("save", "spv"), ("export", "pdf")]:
            path = self.folder / ("结果 01." + extension)
            with self.assertRaisesRegex(ValueError, "file"):
                self.run_action(action, file=path.name)
            self.assertEqual(self.run_action(action, file=str(path)), {"file": str(path)})
            with self.assertRaises(FileExistsError):
                self.run_action(action, file=str(path))
            self.assertEqual(path.read_bytes(), extension.encode())
        doc.SaveAs.assert_called_once_with(str(self.folder / "结果 01.spv"))
        doc.ExportDocument.assert_called_once_with("visible", str(self.folder / "结果 01.pdf"), "pdf")

    def test_empty_export_fails(self):
        self.document(NAME, [pivot()])
        with self.assertRaisesRegex(RuntimeError, "非空"):
            self.run_action("export", file=str(self.folder / "missing.pdf"))

    def bound_save(self):
        work = self.folder / "work.sav"
        work.write_bytes(b"work")
        self.data.GetDocumentPath.return_value = str(work)
        self.request["path"] = str(work)
        doc = self.document(NAME, [pivot()])
        request = dict(
            self.request,
            action="save",
            operation="raw-save",
            write_id="a" * 32,
            work_sha256=hashlib.sha256(b"work").hexdigest(),
            file=str(self.folder / "result.spv"),
            editor_pid=17,
            expected_items=self.run_action("list")["items"],
        )
        return doc, request, receipt_path(work, request["write_id"])

    def test_receipt_survives_lost_bridge_reply_and_prevents_reuse(self):
        doc, request, receipt = self.bound_save()
        doc.SaveAs.side_effect = lambda file: make_spv(Path(file))
        self.client.StopClient.side_effect = RuntimeError("bridge closed")
        req, res = self.folder / "req.json", self.folder / "res.json"
        req.write_text(json.dumps(request), encoding="utf-8")
        with patch.dict(sys.modules, SpssClient=self.client):
            main(req, res)
        self.assertFalse(json.loads(res.read_bytes())["ok"])
        record = json.loads(receipt.read_bytes())
        for key in ("write_id", "operation", "file", "output", "editor_pid", "path", "work_sha256"):
            self.assertEqual(record["binding"][key], request[key])
        file = Path(request["file"])
        self.assertEqual(record["sha256"], hashlib.sha256(file.read_bytes()).hexdigest())
        file.unlink()
        with self.assertRaisesRegex(FileExistsError, "禁止重放"):
            handle(self.client, request)
        doc.SaveAs.assert_called_once()

    def test_incomplete_spv_and_changed_sav_never_receive_receipts(self):
        doc, request, receipt = self.bound_save()
        full = make_spv(self.folder / "template.spv")
        path = Path(request["file"])
        doc.SaveAs.side_effect = lambda file: path.write_bytes(full[:-2] + b"\x04\x00abc")
        with self.assertRaisesRegex(ValueError, "尚未写完"):
            handle(self.client, request.copy())
        self.assertFalse(receipt.exists())
        path.unlink()

        def changed(file):
            path.write_bytes(full)
            Path(request["path"]).write_bytes(b"changed")

        doc.SaveAs.side_effect = changed
        with self.assertRaisesRegex(RuntimeError, "写入期间工作副本"):
            handle(self.client, request.copy())
        with self.assertRaisesRegex(RuntimeError, "写入前工作副本"):
            handle(self.client, request.copy())
        self.assertEqual(doc.SaveAs.call_count, 2)
        self.assertFalse(receipt.exists())

    def test_late_file_conflict_is_preserved(self):
        doc = self.document(NAME, [pivot()])
        path = self.folder / "已存在.spv"

        def late_file():
            path.write_bytes(b"prior contents")
            return True

        doc.IsDesignatedOutputDoc.side_effect = late_file
        with self.assertRaises(FileExistsError):
            self.run_action("save", file=str(path))
        doc.SaveAs.assert_not_called()
        self.assertEqual(path.read_bytes(), b"prior contents")

    def test_verify_reads_fresh_copy_and_restores_designation_even_on_error(self):
        path = self.folder / "复核.spv"
        path.touch()
        original = self.document(NAME, path=str(self.folder / "结果.spv"))
        table = pivot()
        self.client.OpenOutputDoc.side_effect = lambda f: self.document("Output3", [table], f)
        items = self.run_action("verify", file=str(path))["items"]
        self.assertEqual(items[1]["cells"][1][0], "3")
        table.GetSpecificType.side_effect = RuntimeError("读取失败")
        with self.assertRaisesRegex(RuntimeError, "读取失败"):
            self.run_action("verify", file=str(path))
        self.assertEqual(self.docs, [self.old, original])
        self.assertIs(self.current, original)
        original.CloseDocument.assert_not_called()
        self.old.CloseDocument.assert_not_called()

    def test_verify_never_closes_existing_document(self):
        path = self.folder / "结果.spv"
        path.touch()
        original = self.document(NAME, path=str(path))
        with self.assertRaisesRegex(ValueError, "副本"):
            self.run_action("verify", file=str(path))
        self.client.OpenOutputDoc.assert_not_called()
        other = self.folder / "复核.spv"
        other.touch()
        self.client.OpenOutputDoc.return_value = original
        with self.assertRaisesRegex(RuntimeError, "独立"):
            self.run_action("verify", file=str(other))
        original.CloseDocument.assert_not_called()

    def test_verify_leaves_modified_document_open(self):
        original = self.document(NAME)
        path = self.folder / "复核.spv"
        path.touch()

        def modified(f):
            doc = self.document("Output3", [pivot()], f)
            doc.IsModified.return_value = True
            return doc

        self.client.OpenOutputDoc.side_effect = modified
        with self.assertRaisesRegex(RuntimeError, "保留现场"):
            self.run_action("verify", file=str(path))
        self.current.CloseDocument.assert_not_called()
        original.SetAsDesignatedOutputDoc.assert_not_called()
        self.old.SetAsDesignatedOutputDoc.assert_not_called()

    def test_utf8_response_and_stop_on_success_failure_and_start_error(self):
        req, res = self.folder / "请求.json", self.folder / "响应.json"
        with patch.dict(sys.modules, SpssClient=self.client):
            req.write_text(json.dumps({"action": "probe"}), encoding="utf-8-sig")
            main(req, res)
            self.assertEqual(
                json.loads(res.read_text(encoding="utf-8")),
                {"ok": True, "data": self.run_action("probe")},
            )
            req.write_text('{"action":"未知"}', encoding="utf-8")
            for start_error in (None, RuntimeError("启动失败")):
                self.client.StartClient.side_effect = start_error
                main(req, res)
                reply = json.loads(res.read_text(encoding="utf-8"))
                self.assertFalse(reply["ok"])
                self.assertIn("启动失败" if start_error else "未知", reply["error"])
        self.assertEqual(self.client.StopClient.call_count, 3)
