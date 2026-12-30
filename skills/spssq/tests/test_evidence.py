"""Use real PNGs and simulated Win32, UIA, JAB and IBM observations only."""

import hashlib
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch
from zipfile import ZipFile

from PIL import Image

from spssq import acceptance, cli, desktop, evidence, journal
from spssq.errors import AppError, NotDispatched
from spssq.viewer_identity import matches_viewer, validate_output
from spssq.win32desktop import Win32
from spssq.workflow import Run, digest


def window(hwnd, kind, title, owner=0):
    return dict(
        pid=7,
        hwnd=hwnd,
        kind=kind,
        title=title,
        owner=owner,
        exe=r"C:\IBM\SPSS Statistics\stats.exe",
        class_name="SunAwtFrame",
    )


def picture():
    image = Image.new("RGB", (32, 24), "white")
    image.putpixel((10, 10), (0, 0, 0))
    return image


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "capture"
        self.editor = window(10, "editor", "Data - 数据编辑器")
        self.viewer = window(20, "viewer", "[Spssq_0123456789ab] - Viewer")
        self.dialog = window(30, "dialog", "频率", 10)
        self.child = window(40, "dialog", "统计", 30)
        self.rows = [self.editor, self.viewer]
        self.win = MagicMock()
        self.win.windows.side_effect = lambda: [w.copy() for w in self.rows]
        self.gui = self.win.gui
        self.gui.IsIconic.return_value = False
        self.gui.IsWindowEnabled.return_value = True
        self.gui.GetClientRect.return_value = (0, 0, 32, 24)
        self.gui.GetForegroundWindow.return_value = 20
        self.capture_args = dict(pid=7, hwnd=20, out=self.out, question="第 1 题", action_id="test-1")
        run_id = "20261230-030550-0123456789ab"
        self.run = Run(
            self.root / run_id,
            dict(
                editor=self.editor.copy(),
                run_id=run_id,
                output="Spssq_0123456789ab",
                baseline=[],
                question="第 1 题",
            ),
        )
        self.run.check_files = MagicMock()
        self.run.ibm = MagicMock()
        self.item = dict(kind="pivot", index=3, label="频率", visible=True, selected=True, current=True)
        self.content = dict(
            kind="pivot",
            index=3,
            label="频率",
            title="group",
            visible=True,
            procedure="Frequencies",
            subtype="Frequencies",
            cells=[["2", "40.0"], ["3", "60.0"]],
            row_labels=[["甲"], ["乙"]],
            column_labels=[["频数", "有效百分比"]],
        )
        self.items = [
            dict(index=0, kind="root"),
            dict(index=1, kind="log", text="private syntax", visible=False),
            dict(self.content, index=2, cells=[["1", "20.0"], ["4", "80.0"]]),
            self.content,
        ]
        self.run.items = MagicMock(return_value=self.items)
        self.selection = dict(index=3, label="频率")
        self.run.ibm.side_effect = [
            dict(self.item, selected=False, current=False),
            self.selection,
            self.item,
            self.item,
        ]
        self.stub(patch.object(desktop, "native", return_value=self.win))
        self.grab = self.stub(patch("PIL.ImageGrab.grab", side_effect=lambda **kw: picture()))

    def stub(self, patcher):
        self.addCleanup(patcher.stop)
        return patcher.start()

    def capture(self, **kwargs):
        return evidence.capture_window(**{**self.capture_args, **kwargs})

    def bound_run(self, *, saved=False, dialog=False):
        source = self.root.resolve() / "source.sav"
        source.write_bytes(b"original")
        run = Run.create(self.root.resolve(), source, question="Q1", assignment_id="hw-8")
        work = Path(run.s["work"])
        work.write_bytes(source.read_bytes())
        if saved:
            work = work.with_name("edited_" + "a" * 32 + ".sav")
            work.write_bytes(b"edited")
            run.s.update(work=str(work), work_sha256=digest(work), edit_state="saved", pending_edits=[])
        self.editor["title"] = f"{work.name} [数据集1] - IBM SPSS Statistics 数据编辑器"
        self.viewer["title"] = f"*输出1 [{run.s['output']}] - IBM SPSS Statistics 查看器"
        doc = dict(path=str(work), dataset="数据集1", rows=6, columns=2)
        run.s.update(
            sha256=digest(source), editor=self.editor.copy(), document=doc, baseline=self.items[:1]
        )
        if dialog:
            self.rows.append(self.dialog)
            run.s["dialog"] = self.dialog.copy()
        run.record("prepared")
        self.capture_args.update(run=run, question="Q1")
        self.live = dict(doc, visible=True, modified=False, title=self.editor["title"])
        self.item.update(subtype="Frequencies", procedure="Frequencies")

        def ibm(exe, action, **kwargs):
            self.assertEqual(exe, self.editor["exe"])
            self.assertIs(kwargs["clean"], True)
            self.assertEqual(kwargs["path"], str(work))
            self.assertEqual(kwargs["output"], run.s["output"])
            return dict(
                identify=self.live,
                document=self.item,
                select=self.selection,
                list=dict(items=self.items),
            )[action]

        self.bridge = self.stub(patch("spssq.workflow.call", side_effect=ibm))
        return run

    def test_nested_dialog_uses_full_owner_chain_and_offline_verification(self):
        self.rows.extend([self.dialog, self.child])
        self.gui.GetForegroundWindow.return_value = 40
        record = self.capture(hwnd=40, run=self.run)
        self.grab.assert_called_once_with(window=40)
        self.run.ibm.assert_not_called()
        self.assertEqual(record["view"], "subdialog")
        self.assertEqual(record["owners"], [self.dialog, self.editor])
        self.assertEqual(record["run"]["run_id"], self.run.root.name)
        self.assertEqual(record["question"], "第 1 题")
        self.assertEqual(record["action_id"], "test-1")
        self.assertEqual(record["binding"]["level"], "run")
        self.assertIsNone(record["binding"]["sav_sha256"])
        self.assertIn("sav_binding", record["unverified"])
        self.assertEqual(
            sorted(p.name for p in self.out.iterdir()), ["evidence.json", "screenshot.png"]
        )
        raw = (self.out / "screenshot.png").read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), record["sha256"])
        self.assertEqual((record["width"], record["height"], record["bytes"]), (32, 24, len(raw)))
        self.win.windows.side_effect = AssertionError("offline")
        self.assertEqual(evidence.verify(self.out), dict(record, verified=True))

    def test_missing_foreign_or_cyclic_owner_is_rejected_before_grab(self):
        self.rows.append(self.child)
        for i, owner in enumerate((None, dict(self.dialog, pid=9), dict(self.dialog, owner=40))):
            self.rows = [self.editor, self.child] + ([owner] if owner else [])
            with self.subTest(owner=owner), self.assertRaises(AppError):
                self.capture(hwnd=40, out=self.root / str(i))
        self.grab.assert_not_called()

    def test_ancestor_change_during_grab_never_publishes(self):
        self.rows.extend([self.dialog, self.child])
        self.gui.GetForegroundWindow.return_value = 40

        def change(**kw):
            self.editor["title"] = "另一个文档"
            return picture()

        self.grab.side_effect = change
        with self.assertRaisesRegex(AppError, "父窗口"):
            self.capture(hwnd=40)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_wrong_pid_hwnd_run_or_duplicate_viewer_prevents_selection(self):
        self.rows.append(window(21, "viewer", "[other] - Viewer"))
        for i, args in enumerate(
            (
                dict(pid=8),
                dict(hwnd=21),
                dict(hwnd=22),
                dict(hwnd=10),
                dict(title="wrong"),
                dict(index=3, run=None),
                dict(index=-1),
            )
        ):
            with self.subTest(args=args), self.assertRaises(AppError):
                self.capture(out=self.root / str(i), **{**dict(run=self.run, index=3), **args})
        self.rows.append(dict(self.viewer, pid=8, hwnd=22))
        with self.assertRaisesRegex(AppError, "唯一查看器"):
            self.capture(run=self.run, index=3)
        self.run.ibm.assert_not_called()
        self.grab.assert_not_called()

    def test_existing_directory_kept_even_when_empty(self):
        self.out.mkdir()
        with self.assertRaisesRegex(AppError, "目录已存在"):
            self.capture(run=self.run, index=3)
        self.assertEqual(list(self.out.iterdir()), [])
        self.win.windows.assert_not_called()
        self.run.ibm.assert_not_called()

    def test_only_canonical_run_output_and_one_bracketed_name(self):
        name = self.run.s["output"]
        run_id = self.run.root.name
        self.assertEqual(validate_output(run_id, name), name)
        for invalid in (None, "", "run-0123456789ab", run_id + "0", "../" + run_id):
            with self.subTest(run=invalid), self.assertRaises(ValueError):
                validate_output(invalid, name)
        for invalid in (None, "", name.lower(), name + "0", "Spssq_fedcba987654"):
            with self.subTest(output=invalid), self.assertRaises(ValueError):
                validate_output(run_id, invalid)
        self.assertTrue(matches_viewer(f"*输出 [{name.upper()}] - 查看器", name))
        for title in (None, name, f"[{name}0]", f"[[{name}]]", f"[other] [{name}]", f"[{name}] []"):
            self.assertFalse(matches_viewer(title, name), title)

    def test_foreign_designated_output_rejected_before_focus_or_selection(self):
        run = self.bound_run()
        other = Run.create(
            self.root.resolve(), Path(run.s["source"]), question="Q2", assignment_id="hw-8"
        )
        self.rows.append(dict(self.viewer, hwnd=21, title=f"[{other.s['output']}] - Viewer"))
        self.gui.GetForegroundWindow.return_value = 21
        run.s["output"] = other.s["output"]
        run.record("changed")
        for hwnd, index in ((21, 3), (21, None), (10, None)):
            with self.subTest(hwnd=hwnd, index=index):
                with self.assertRaises(AppError) as exc:
                    self.capture(hwnd=hwnd, index=index, out=self.root / f"{hwnd}-{index}")
                self.assertEqual(exc.exception.code, 4)
        self.gui.SetForegroundWindow.assert_not_called()
        self.bridge.assert_not_called()
        self.grab.assert_not_called()

    def test_ambiguous_viewer_title_rejected_before_selection(self):
        self.bound_run()
        self.viewer["title"] = "[other] " + self.viewer["title"]
        with self.assertRaises(AppError):
            self.capture(index=3)
        self.bridge.assert_not_called()
        self.grab.assert_not_called()

    def test_racing_creation_does_not_overwrite(self):
        image = self.out / "screenshot.png"

        def race(**kwargs):
            image.write_bytes(b"existing")
            return picture()

        self.grab.side_effect = race
        with self.assertRaises(FileExistsError):
            self.capture()
        self.assertEqual(image.read_bytes(), b"existing")
        self.assertFalse((self.out / "evidence.json").exists())

    def test_invalid_arguments_do_not_touch_desktop(self):
        for args in (
            dict(pid=None),
            dict(hwnd=0),
            dict(pid=True),
            dict(question="  "),
            dict(action_id="!"),
            dict(assignment_id="../hw"),
            dict(title="  "),
            dict(index=True, run=self.run),
        ):
            with self.subTest(args=args), self.assertRaises(AppError) as caught:
                self.capture(**args)
            self.assertEqual(caught.exception.code, 2)
        self.win.windows.assert_not_called()

    def test_jab_view_change_aborts(self):
        self.gui.GetForegroundWindow.return_value = 10
        tree = self.stub(patch("spssq.swing.Tree")).return_value.__enter__.return_value
        tree.walk.side_effect = [
            [((), 1, SimpleNamespace(role="page tab", name=n, states="selected"))]
            for n in ("变量视图", "数据视图")
        ]
        with self.assertRaisesRegex(AppError, "视图发生变化"):
            self.capture(hwnd=10)
        self.assertFalse((self.out / "screenshot.png").exists())

    def test_uia_view(self):
        self.editor["class_name"] = "Test"
        self.gui.GetForegroundWindow.return_value = 10
        root = self.stub(patch.object(desktop, "_uia")).return_value
        root.element_info.handle, root.element_info.process_id = 10, 7
        tab = MagicMock()
        tab.element_info.name, tab.element_info.process_id = "Data View", 7
        root.descendants.return_value = [tab]
        self.capture(hwnd=10, action_id=None)
        record = evidence.verify(self.out)
        self.assertEqual(record["view"], "data")
        self.assertTrue(record["action_id"])
        tab.select.assert_not_called()

    def test_cli_automatic_action_id_matches_history_and_offline_question(self):
        self.stub(patch.dict(os.environ, LOCALAPPDATA=str(self.root)))
        lock = self.stub(patch.object(cli, "exclusive"))
        with redirect_stdout(StringIO()) as output:
            code = cli.main(
                [
                    "evidence",
                    "capture",
                    "--pid",
                    "7",
                    "--hwnd",
                    "0x14",
                    "--out",
                    str(self.out),
                    "--question",
                    "Q1",
                    "--json",
                ]
            )
        self.assertEqual(code, 0)
        receipt = json.loads(output.getvalue())
        args = cli.parser().parse_args(["history", "--id", receipt["action_id"]])
        self.assertEqual(journal.history(args)[0]["result_hash"], journal.checksum(receipt))
        verify = ["evidence", "verify", str(self.out), "--json", "--question"]
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(cli.main([*verify, "Q1"]), 0)
        self.assertEqual(json.loads(output.getvalue())["action_id"], receipt["action_id"])
        with redirect_stderr(StringIO()):
            self.assertEqual(cli.main([*verify, "Q2"]), 5)
        lock.assert_called_once_with()

    def test_pivot_select_once_and_cross_check_both_sides_of_grab(self):
        record = self.capture(run=self.run, index=3)
        inspect = call("document", family="viewer", op="inspect", params={"index": 3})
        self.assertEqual(
            self.run.ibm.call_args_list, [inspect, call("select", index=3), inspect, inspect]
        )
        self.assertEqual(self.run.check_files.call_count, 2)
        self.assertEqual(self.run.items.call_count, 2)
        self.assertEqual(record["item"], dict(self.item, content=self.content))
        self.assertEqual(record["binding"]["level"], "run")
        self.assertIsNone(record["binding"]["sav_sha256"])
        self.assertEqual(record["view"], "pivot")
        self.assertEqual(evidence.verify(self.out)["index"], 3)

    def test_pivot_mismatch_and_failed_late_read_never_certify(self):
        for i, (stage, bad) in enumerate(
            (
                (0, dict(kind="chart")),
                (0, dict(visible=False)),
                (1, dict(index=4)),
                (2, dict(current=False)),
                (3, dict(selected=False)),
                (3, dict(label="other")),
                (3, NotDispatched(4, "late")),
            )
        ):
            replies = [self.item, self.selection, self.item, self.item]
            replies[stage] = bad if isinstance(bad, Exception) else dict(replies[stage], **bad)
            self.run.ibm.side_effect = replies
            folder = self.root / str(i)
            self.grab.reset_mock()
            with self.subTest(stage=stage, bad=bad), self.assertRaises(AppError) as caught:
                self.capture(run=self.run, index=3, out=folder)
            self.assertNotIsInstance(caught.exception, NotDispatched)
            self.assertEqual(self.grab.call_count, int(stage == 3))
            self.assertEqual(list(folder.iterdir()), [])

    def test_saved_edit_and_exact_pivot_survive_moving_the_evidence_alone(self):
        run = self.bound_run(saved=True)
        captured = self.capture(index=3, assignment_id="hw-8")
        self.assertEqual(
            [c.args[1] for c in self.bridge.call_args_list],
            ["document", "select", "list", "document", "list", "document"],
        )
        run.root.rename(self.root / "moved-run")
        moved = self.out.rename(self.root / "delivery")
        self.win.windows.side_effect = AssertionError("offline")
        record = evidence.verify(moved)
        self.assertEqual(record["version"], 2)
        binding = record["binding"]
        self.assertEqual(binding, captured["binding"])
        self.assertEqual(binding["level"], "assignment_sav")
        self.assertEqual(binding["assignment_id"], "hw-8")
        self.assertEqual(binding["question"], "Q1")
        self.assertEqual(binding["run_id"], run.s["run_id"])
        self.assertEqual(binding["sav_sha256"], hashlib.sha256(b"edited").hexdigest())
        self.assertNotEqual(binding["sav_sha256"], run.s["sha256"])
        self.assertEqual(binding["document_sha256"], journal.checksum(record["run"]["document"]))
        self.assertEqual(binding["item_sha256"], journal.checksum(self.items[3]))
        self.assertNotEqual(binding["item_sha256"], journal.checksum(self.items[2]))
        self.assertEqual(
            binding["output_sha256"], journal.checksum([journal.checksum(i) for i in self.items])
        )
        self.assertIn("output_origin", record["unverified"])
        self.assertNotIn("sav_binding", record["unverified"])
        text = (moved / "evidence.json").read_text(encoding="utf-8")
        self.assertNotIn("private syntax", text)
        self.assertNotIn("run_dir", text)
        self.assertNotIn(str(run.root), text)

    def test_editor_inherits_assignment_and_checks_clean_active_document_twice(self):
        run = self.bound_run()
        self.gui.GetForegroundWindow.return_value = 10
        self.stub(patch.object(evidence, "_editor_view", return_value="variables"))
        self.capture(hwnd=10)
        self.assertEqual([c.args[1] for c in self.bridge.call_args_list], ["identify", "identify"])
        binding = evidence.verify(self.out)["binding"]
        self.assertEqual(binding["assignment_id"], "hw-8")
        self.assertEqual(binding["sav_sha256"], run.s["sha256"])
        self.assertIsNone(binding["output_sha256"])
        self.assertIsNone(binding["item_sha256"])

    def test_saved_copy_requires_its_own_hash_document_path_and_unique_editor(self):
        run = self.bound_run(saved=True)
        for i, changes in enumerate(
            (
                dict(work_sha256=None),
                dict(work_sha256=run.s["sha256"]),
                dict(document=dict(run.s["document"], path=run.s["source"])),
            )
        ):
            with self.subTest(changes=changes), patch.dict(run.s, changes):
                run.record("saved")
                with self.assertRaises(AppError):
                    self.capture(index=3, out=self.root / str(i))
        run.record("saved")
        self.rows.append(dict(self.editor, pid=8, hwnd=11))
        with self.assertRaisesRegex(AppError, "同名编辑器"):
            self.capture(index=3)
        self.bridge.assert_not_called()
        self.grab.assert_not_called()

    def test_bound_frequency_dialog_and_nested_dialog_have_distinct_coverage(self):
        run = self.bound_run(dialog=True)
        self.gui.GetForegroundWindow.return_value = 30
        self.capture(hwnd=30)
        self.assertEqual(evidence.verify(self.out)["binding"]["sav_sha256"], run.s["sha256"])
        self.rows.append(self.child)
        self.gui.GetForegroundWindow.return_value = 40
        self.bridge.reset_mock()
        child = self.root / "child"
        self.capture(hwnd=40, out=child)
        self.bridge.assert_not_called()
        partial = evidence.verify(child)
        self.assertEqual(partial["binding"]["level"], "run")
        self.assertIsNone(partial["binding"]["sav_sha256"])
        self.assertIn("sav_binding", partial["unverified"])

    def test_rehashed_dialog_cannot_claim_a_different_or_dirty_editor(self):
        self.bound_run(dialog=True)
        self.gui.GetForegroundWindow.return_value = 30
        self.capture(hwnd=30)
        path = self.out / "evidence.json"
        original = path.read_text(encoding="utf-8")
        for title in (
            "*" + self.editor["title"],
            "other.sav [数据集2] - IBM SPSS Statistics 数据编辑器",
            "input_0123456789ab.sav [数据集1] - IBM SPSS Statistics 数据编辑器",
            "other_" + self.editor["title"],
        ):
            record = json.loads(original)
            record["owners"][0]["title"] = title
            del record["record_sha256"]
            record["record_sha256"] = journal.checksum(record)
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.subTest(title=title), self.assertRaisesRegex(AppError, "编辑器标题"):
                evidence.verify(self.out)

    def test_unbound_window_cannot_be_upgraded_by_an_assignment_label(self):
        self.capture(assignment_id="hw-8")
        record = evidence.verify(self.out)
        self.assertEqual(record["binding"]["level"], "window")
        self.assertIsNone(record["binding"]["sav_sha256"])
        self.assertIn("sav_binding", record["unverified"])
        self.assertIn("output_content", record["unverified"])

    def test_bound_viewer_hashes_current_items_without_selecting(self):
        run = self.bound_run()
        before = self.capture()["binding"]
        self.assertEqual([c.args[1] for c in self.bridge.call_args_list], ["list", "list"])
        self.assertEqual(before["sav_sha256"], run.s["sha256"])
        self.assertIsNone(before["item_sha256"])
        self.content["cells"][0][0] = "7"
        next_out = self.root / "next"
        self.capture(out=next_out)
        after = evidence.verify(next_out)["binding"]
        self.assertNotEqual(before["output_sha256"], after["output_sha256"])
        self.assertEqual(before["document_sha256"], after["document_sha256"])

    def test_mismatched_or_unbound_run_cannot_be_relabelled(self):
        with self.assertRaisesRegex(AppError, "作业编号"):
            self.capture(assignment_id="hw-8", run=self.run)
        self.bound_run()
        with self.assertRaisesRegex(AppError, "作业编号"):
            self.capture(assignment_id="other")
        with self.assertRaisesRegex(AppError, "题号"):
            self.capture(question="Q2")
        self.win.windows.assert_not_called()
        self.assertFalse(self.out.exists())

    def test_dirty_pending_or_uncertain_edits_prevent_selection(self):
        run = self.bound_run()
        for i, changes in enumerate(
            (
                dict(edit_state="dirty"),
                dict(edit_state="edit_unknown"),
                dict(edit_state="save_unknown"),
                dict(pending_edit={"op": "save"}),
                dict(pending_edits=[{"op": "table"}]),
            )
        ):
            with self.subTest(changes=changes), patch.dict(run.s, changes):
                run.record("editing")
                with self.assertRaisesRegex(AppError, "未保存"):
                    self.capture(index=3, out=self.root / str(i))
        self.bridge.assert_not_called()
        self.grab.assert_not_called()

    def test_live_doc_change_after_grab_prevents_publication(self):
        self.bound_run(dialog=True)
        self.gui.GetForegroundWindow.return_value = 30
        for i, bad in enumerate(
            (
                dict(modified=True),
                dict(path="other.sav"),
                dict(dataset="数据集2"),
                dict(title="wrong"),
                dict(visible=False),
                dict(rows=7),
            )
        ):
            self.bridge.side_effect = [self.live, dict(self.live, **bad)]
            out = self.root / str(i)
            with self.subTest(change=bad), self.assertRaisesRegex(AppError, "活动文档"):
                self.capture(hwnd=30, out=out)
            self.assertEqual(list(out.iterdir()), [])

    def test_file_or_persisted_run_changes_during_capture(self):
        run = self.bound_run(saved=True)
        work = Path(run.s["work"])
        for i, change in enumerate(
            (
                lambda: run.record("changed"),
                lambda: Run.load(run.root).record("changed-on-disk"),
                lambda: work.write_bytes(b"stale"),
            )
        ):
            run.record("prepared")

            def grab(change=change, **kw):
                change()
                return picture()

            self.grab.side_effect = grab
            out = self.root / str(i)
            with self.subTest(i=i), self.assertRaisesRegex(AppError, "变化"):
                self.capture(index=3, out=out)
            self.assertEqual(self.grab.call_count, i + 1)
            self.assertEqual(list(out.iterdir()), [])

    def test_pivot_content_missing_misaligned_or_different_from_inspection(self):
        self.bound_run()
        for i, changes in enumerate(
            (
                dict(cells=[]),
                dict(cells=None),
                dict(row_labels=None),
                dict(index=2),
                dict(label="other"),
                dict(kind="chart"),
                dict(visible=False),
                dict(visible=1),
                dict(row_labels=[["甲"]]),
                dict(column_labels=[["频数"]]),
                dict(subtype="other"),
                dict(procedure="other"),
            )
        ):
            with (
                self.subTest(changes=changes),
                patch.dict(self.content, changes),
                self.assertRaises(AppError),
            ):
                self.capture(index=3, out=self.root / str(i))
        self.grab.assert_not_called()

    def test_live_cell_or_other_output_change_even_with_stable_selection(self):
        self.bound_run()
        for i, target in enumerate((self.content, self.items[2])):

            def grab(target=target, **kw):
                target["cells"][0][0] = "99"
                return picture()

            self.grab.side_effect = grab
            out = self.root / str(i)
            with self.subTest(i=i), self.assertRaisesRegex(AppError, "输出内容发生变化"):
                self.capture(index=3, out=out)
            self.assertEqual(list(out.iterdir()), [])

    def test_skipped_text_or_visibility_readback_never_publishes(self):
        self.bound_run()
        bad_items = (
            dict(kind="title", visible=True),
            dict(kind="pagetitle", visible=True, title_text=None),
            dict(kind="text", visible=True),
            dict(kind="log", text="syntax"),
            dict(kind="pivot", visible=None),
        )
        for i, item in enumerate(bad_items):
            self.items[1] = dict(item, index=1)
            with self.subTest(item=item), self.assertRaises(AppError):
                self.capture(out=self.root / str(i))
        self.grab.assert_not_called()

    def test_opaque_output_is_explicitly_partial(self):
        self.bound_run()
        self.items.append(dict(index=4, kind="model", label="model", visible=True))
        self.capture(index=3)
        checked = evidence.verify(self.out)
        self.assertEqual(checked["unread_items"], [4])
        self.assertIn("output_content", checked["unverified"])
        self.assertNotIn("pivot_content", checked["unverified"])

    def test_unselected_table_also_requires_complete_readback(self):
        self.bound_run()
        invalid = (dict(cells=[[None]]), dict(title=None), dict(row_labels=[["甲"]]))
        for i, changes in enumerate(invalid):
            with self.subTest(changes=changes), patch.dict(self.items[2], changes):
                with self.assertRaises(AppError):
                    self.capture(index=3, out=self.root / str(i))
        self.grab.assert_not_called()

    def test_rehashed_capture_still_checks_binding_and_item_membership(self):
        self.bound_run()
        self.capture(index=3)
        path = self.out / "evidence.json"
        original = path.read_text(encoding="utf-8")

        def swap_viewer(record):
            other = "Spssq_0123456789ab"
            record["run"]["output"] = other
            record["window"]["title"] = f"[{other}] - Viewer"

        for edit in (
            swap_viewer,
            lambda r: r["binding"].update(level="window"),
            lambda r: r["binding"].update(sav_sha256="a" * 64),
            lambda r: r["binding"].update(item_sha256=None),
            lambda r: r["run"].update(question="Q2"),
            lambda r: r["run"]["document"].update(rows=12),
            lambda r: r.update(assignment_id="other"),
            lambda r: r.update(item_digests=None),
            lambda r: r.update(unread_items=[3]),
            lambda r: r.update(unread_items=[4]),
            lambda r: r.update(unread_items=[False]),
            lambda r: r.update(unread_items=[1, 1]),
            lambda r: r["item_digests"].reverse(),
            lambda r: r["item"]["content"].update(cells=[["0"]]),
            lambda r: r["unverified"].clear(),
        ):
            record = json.loads(original)
            edit(record)
            del record["record_sha256"]
            record["record_sha256"] = journal.checksum(record)
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.subTest(edit=edit), self.assertRaises(AppError) as caught:
                evidence.verify(self.out)
            self.assertEqual(caught.exception.code, 5)

    def test_legacy_pivot_verifies_without_inferring_a_data_binding(self):
        self.capture(run=self.run, index=3)
        path = self.out / "evidence.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        for k in ("binding", "assignment_id", "item_digests", "unread_items", "record_sha256"):
            del record[k]
        record.update(
            version=1,
            unverified=["occlusion", "visual_content"],
            item=self.item,
            run=dict(
                run_id="run1", run_dir=r"D:\old\run1", output=self.run.s["output"], editor_hwnd=10
            ),
        )
        record["record_sha256"] = journal.checksum(record)
        path.write_text(json.dumps(record), encoding="utf-8")
        checked = evidence.verify(self.out)
        self.assertTrue(checked["verified"])
        self.assertEqual(checked["binding"]["level"], "legacy")
        self.assertIsNone(checked["binding"]["sav_sha256"])
        self.assertIn("pivot_content", checked["unverified"])
        self.assertIn("sav_binding", checked["unverified"])
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), record)

    def test_real_08_archive_and_rehashed_mixed_window_records(self):
        archive = Path(__file__).resolve().parents[1] / "dist/spssq-0.8-demo.zip"
        if not archive.is_file():
            self.skipTest("需要 0.8 合成截图归档")
        with ZipFile(archive) as bundle:
            for name in ("screenshots.json", "data/练习 01.sav"):
                bundle.extract(name, self.root)
            for view in ("data", "dialog", "pivot"):
                for name in ("screenshot.png", "evidence.json"):
                    bundle.extract(f"shot-{view}/{name}", self.root)
        plan = self.root / "screenshots.json"
        self.assertTrue(acceptance.verify(plan)["passed"])
        path = self.root / "shot-pivot/evidence.json"
        original = path.read_bytes()
        for case in ("other_viewer", "duplicate_name", "same_hwnd", "wrong_kind", "hidden"):
            record = json.loads(original)
            run, window = record["run"], record["window"]
            if case == "other_viewer":
                window["title"] = window["title"].replace(run["output"], "Spssq_0123456789ab")
                run["output"] = "Spssq_0123456789ab"
            elif case == "duplicate_name":
                window["title"] = "[other] " + window["title"]
            elif case == "same_hwnd":
                run["editor_hwnd"] = window["hwnd"]
            elif case == "wrong_kind":
                window["class_name"] = "SunAwtDialog"
            else:
                record["item"]["content"]["visible"] = False
                digest = journal.checksum(record["item"]["content"])
                record["item_digests"][record["index"]] = digest
                record["binding"].update(
                    item_sha256=digest, output_sha256=journal.checksum(record["item_digests"])
                )
            del record["record_sha256"]
            record["record_sha256"] = journal.checksum(record)
            path.write_text(json.dumps(record), encoding="utf-8")
            with self.subTest(case=case):
                with self.assertRaises(AppError) as exc:
                    evidence.verify(path.parent)
                self.assertEqual(exc.exception.code, 5)
                self.assertEqual(acceptance.verify(plan)["coverage"]["requirements"]["passed"], 2)
        self.win.windows.assert_not_called()

    def test_blank_wrong_size_and_lost_focus(self):
        for i, image in enumerate((Image.new("RGB", (32, 24)), Image.new("RGB", (40, 24)), picture())):

            def grab(image=image, lost_focus=i == 2, **kw):
                if lost_focus:
                    self.gui.GetForegroundWindow.return_value = 99
                return image

            self.grab.side_effect = grab
            with self.subTest(i=i), self.assertRaises(AppError):
                self.capture(out=self.root / str(i))
            self.assertEqual(list((self.root / str(i)).iterdir()), [])

    def test_offline_rejects_altered_or_rehashed_inconsistent_record(self):
        self.capture(run=self.run, index=3)
        manifest = self.out / "evidence.json"
        original = json.loads(manifest.read_text(encoding="utf-8"))
        for change in (
            dict(question="Q2"),
            dict(view="data"),
            dict(index=4),
            dict(screenshot="../other.png"),
            dict(captured_at="bad"),
            dict(run=None),
            dict(item=None),
            dict(owners=[{}]),
            dict(validated=True),
            dict(width=31),
        ):
            record = dict(original, **change)
            if "question" not in change:
                del record["record_sha256"]
                record["record_sha256"] = journal.checksum(record)
            manifest.write_text(json.dumps(record), encoding="utf-8")
            with self.subTest(change=change), self.assertRaises(AppError) as caught:
                evidence.verify(self.out)
            self.assertEqual(caught.exception.code, 5)

    def test_offline_rejects_changed_blank_truncated_and_missing_png(self):
        self.capture()
        image = self.out / "screenshot.png"
        raw = image.read_bytes()
        changed = picture()
        changed.putpixel((0, 0), (1, 2, 3))
        changed.save(image)
        with self.assertRaisesRegex(AppError, "SHA-256"):
            evidence.verify(self.out)
        Image.new("RGB", (32, 24)).save(image)
        with self.assertRaisesRegex(AppError, "空白"):
            evidence.verify(self.out)
        image.write_bytes(raw[: len(raw) // 2])
        with self.assertRaisesRegex(AppError, "PNG"):
            evidence.verify(self.out)
        image.unlink()
        with self.assertRaises(AppError):
            evidence.verify(self.out)

    def external(self):
        win = Win32.__new__(Win32)
        win.gui = self.gui
        win.check_session = MagicMock()
        win.proc = MagicMock()
        win.proc.GetWindowThreadProcessId.return_value = (4, 9)
        win._process_path = MagicMock(return_value=r"C:\reader.exe")
        self.stub(patch.object(evidence, "native", return_value=win))
        self.gui.EnumWindows.side_effect = lambda cb, arg: [cb(h, arg) for h in (11, 12)]
        self.gui.GetWindow.side_effect = lambda h, flag: 12 if (h, flag) == (11, 3) else 0
        self.gui.GetWindowRect.return_value = (32, 0, 44, 24)
        self.gui.ClientToScreen.side_effect = lambda h, point: point
        self.gui.GetForegroundWindow.return_value = 11
        self.gui.GetWindowText.return_value = " 题目.pdf "
        self.gui.GetClassName.return_value = "Reader"
        self.capture_args.update(pid=9, hwnd=11)
        return win

    def test_external_requires_exact_title_then_only_grabs_foreground_client(self):
        self.external()
        for i, args in enumerate(
            (
                dict(),
                dict(title="题目.pdf"),
                dict(title=" 题目.pdf ", pid=8),
                dict(title=" 题目.pdf ", run=self.run),
                dict(title=" 题目.pdf ", hwnd=12),
            )
        ):
            with self.subTest(args=args), self.assertRaises(AppError):
                self.capture(out=self.root / str(i), **args)
        self.grab.assert_not_called()
        self.capture(title=" 题目.pdf ", assignment_id="hw-8")
        self.grab.assert_called_once_with(window=11)
        self.gui.SetForegroundWindow.assert_not_called()
        record = evidence.verify(self.out)
        self.assertEqual(record["window"]["title"], " 题目.pdf ")
        self.assertEqual(record["view"], "external")
        self.assertEqual(record["binding"]["level"], "external")
        self.assertEqual(record["binding"]["assignment_id"], "hw-8")
        self.assertIsNone(record["binding"]["sav_sha256"])
        self.assertIn("sav_binding", record["unverified"])

    def test_external_blocked_hidden_minimized_or_overlapped(self):
        self.external()
        for i, (method, val) in enumerate(
            (
                ("GetForegroundWindow", 12),
                ("IsWindowVisible", False),
                ("IsIconic", True),
                ("IsWindowEnabled", False),
                ("GetWindowRect", (31, 0, 44, 24)),
            )
        ):
            with (
                self.subTest(method=method),
                patch.object(self.gui, method, return_value=val),
                self.assertRaises(AppError),
            ):
                self.capture(title=" 题目.pdf ", out=self.root / str(i))
        self.grab.assert_not_called()

    def test_external_title_change_during_capture(self):
        self.external()
        self.gui.GetWindowText.side_effect = [" 题目.pdf ", "another"]
        with self.assertRaisesRegex(AppError, "标题不符"):
            self.capture(title=" 题目.pdf ")
        self.assertEqual(list(self.out.iterdir()), [])

    def test_external_overlay_appears_during_grab(self):
        self.external()
        self.gui.GetWindowRect.side_effect = [(32, 0, 44, 24), (8, 0, 44, 24)]
        with self.assertRaisesRegex(AppError, "遮挡"):
            self.capture(title=" 题目.pdf ")
        self.grab.assert_called_once_with(window=11)
        self.assertEqual(list(self.out.iterdir()), [])
