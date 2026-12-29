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

from PIL import Image

from spssq import cli, desktop, evidence, journal
from spssq.errors import AppError, NotDispatched
from spssq.win32desktop import Win32
from spssq.workflow import Run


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
        self.viewer = window(20, "viewer", "[Spssq_abc] - Viewer")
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
        self.run = Run(
            self.root / "run1",
            dict(editor=self.editor.copy(), run_id="run1", output="Spssq_abc", baseline=[]),
        )
        self.run.check_files = MagicMock()
        self.run.ibm = MagicMock()
        self.item = dict(kind="pivot", index=3, label="频率", visible=True, selected=True, current=True)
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

    def test_nested_dialog_uses_full_owner_chain_and_offline_verification(self):
        self.rows.extend([self.dialog, self.child])
        self.gui.GetForegroundWindow.return_value = 40
        record = self.capture(hwnd=40, run=self.run)
        self.grab.assert_called_once_with(window=40)
        self.run.ibm.assert_not_called()
        self.assertEqual(record["view"], "subdialog")
        self.assertEqual(record["owners"], [self.dialog, self.editor])
        self.assertEqual(record["run"]["run_id"], "run1")
        self.assertEqual(record["question"], "第 1 题")
        self.assertEqual(record["action_id"], "test-1")
        self.assertEqual(record["unverified"], ["occlusion", "visual_content"])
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
        self.run.check_files.assert_called_once_with()
        self.assertEqual(record["item"], self.item)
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
        self.capture(title=" 题目.pdf ")
        self.grab.assert_called_once_with(window=11)
        self.gui.SetForegroundWindow.assert_not_called()
        record = evidence.verify(self.out)
        self.assertEqual(record["window"]["title"], " 题目.pdf ")
        self.assertEqual(record["view"], "external")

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
