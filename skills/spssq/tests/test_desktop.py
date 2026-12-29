"""No Windows calls. Model observable UIA state separately from requested actions."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from spssq import desktop as d
from spssq.errors import AppError, NotDispatched
from spssq.targets import inspect_popup
from spssq.win32desktop import Win32, _kind, _spss_path


def row(hwnd, title, kind, owner=0):
    return dict(
        hwnd=hwnd,
        pid=7,
        owner=owner,
        kind=kind,
        title=title,
        exe=r"C:\IBM\SPSS Statistics\stats.exe",
        class_name="Test",
    )


class Control:
    def __init__(self, role, name, hwnd=0):
        self.element_info = SimpleNamespace(
            control_type=role,
            name=name,
            process_id=7,
            handle=hwnd,
            visible=True,
            enabled=True,
            automation_id="",
            framework_id="fake",
        )
        self.nodes = []
        self.selected = False
        self.checked = 1
        self.invoke = MagicMock()

    def children(self):
        return self.nodes

    def iter_children(self):
        return iter(self.nodes)

    def descendants(self, control_type):
        return [n for n in self.nodes if n.element_info.control_type == control_type]

    def is_enabled(self):
        return self.element_info.enabled

    def is_visible(self):
        return self.element_info.visible

    def is_selected(self):
        return self.selected

    def select(self):
        self.selected = True

    def get_toggle_state(self):
        return self.checked

    def toggle(self):
        self.checked = 1 - self.checked


class DiscoveryTests(unittest.TestCase):
    @unittest.skipIf(sys.platform == "win32", "非 Windows 导入检查")
    def test_import_and_doctor(self):
        report = d.doctor()
        self.assertFalse(report["interactive"])
        self.assertIsNone(report["exe"])
        self.assertEqual(report["windows"], [])
        with self.assertRaises(AppError) as caught:
            d.windows()
        self.assertEqual(caught.exception.code, 3)

    def test_filter_and_localization(self):
        self.assertTrue(_spss_path(r"C:\Program Files\IBM\SPSS Statistics\stats.exe"))
        self.assertFalse(_spss_path(r"C:\Other\stats.exe"))
        self.assertFalse(_spss_path(r"C:\SPSS\notepad.exe"))
        self.assertEqual(_kind("练习.sav - IBM SPSS Statistics 数据编辑器", "", 0), "editor")
        self.assertEqual(_kind("Output1 - IBM SPSS Statistics Viewer", "", 0), "viewer")
        self.assertEqual(_kind("IBM SPSS Statistics 语法编辑器", "", 0), "syntax")
        self.assertEqual(_kind("Frequencies", "#32770", 5), "dialog")
        self.assertTrue(d._matches("频率(&F)...", d._FREQ))
        self.assertTrue(d._matches("F&requencies…", d._FREQ))
        self.assertFalse(d._matches("Frequencies Chart", d._FREQ))

    def test_enum_uses_process_image_and_native_owner(self):
        win = Win32.__new__(Win32)
        win.gui, win.proc, win.api = MagicMock(), MagicMock(), MagicMock()
        win.api.error = OSError
        win.gui.EnumWindows.side_effect = lambda cb, arg: [cb(h, arg) for h in (1, 2, 3, 4)]
        win.gui.IsWindowVisible.side_effect = lambda h: h != 4
        win.proc.GetWindowThreadProcessId.side_effect = lambda h: (123, 7 if h < 3 else 8)
        win.proc.GetModuleFileNameEx.side_effect = [
            r"C:\IBM\SPSS Statistics\stats.exe",
            r"C:\Other\other.exe",
        ]
        win.gui.GetWindowText.side_effect = lambda h: "频率" if h == 2 else "SPSS Data Editor"
        win.gui.GetClassName.side_effect = lambda h: "SunAwtDialog" if h == 2 else "SunAwtFrame"
        win.gui.GetWindow.side_effect = lambda h, flag: 1 if h == 2 else None
        rows = win.windows()
        self.assertEqual(
            [(r["hwnd"], r["kind"], r["owner"]) for r in rows], [(1, "editor", 0), (2, "dialog", 1)]
        )
        self.assertEqual(win.proc.GetModuleFileNameEx.call_count, 2)

    def test_secure_input_desktop_is_rejected(self):
        win = Win32.__new__(Win32)
        win.ts, win.api, win.service = MagicMock(), MagicMock(), MagicMock()
        win.api.error = OSError
        win.ts.WTSQuerySessionInformation.return_value = win.ts.WTSActive
        win.service.GetUserObjectInformation.return_value = "Winlogon"
        with self.assertRaises(AppError) as caught:
            win.check_session()
        self.assertEqual(caught.exception.code, 3)


class DesktopTests(unittest.TestCase):
    def setUp(self):
        self.editor = row(10, "test - Data Editor", "editor")
        self.dialog = row(20, "频率", "dialog", 10)
        self.rows = [self.editor, self.dialog]
        self.win = MagicMock()
        self.gui = self.win.gui
        self.gui.IsWindowEnabled.side_effect = lambda h: h == 20 or self.dialog not in self.rows
        self.gui.IsWindowVisible.side_effect = lambda h: any(r["hwnd"] == h for r in self.rows)
        self.gui.IsIconic.return_value = False
        self.gui.GetForegroundWindow.return_value = 20
        self.win.windows.side_effect = lambda: [r.copy() for r in self.rows]
        self.main = Control("Window", "test", 10)
        self.root = Control("Window", "频率", 20)
        for stub in (
            patch.object(d, "native", return_value=self.win),
            patch.object(d, "_uia", side_effect={10: self.main, 20: self.root}.__getitem__),
        ):
            stub.start()
            self.addCleanup(stub.stop)
        self.source = Control("List", "可用变量")
        self.target = Control("List", "变量(&V)：")
        self.group = Control("ListItem", "重名标签 [group]")
        self.previous = Control("ListItem", "重名标签 [id]")
        self.source.nodes = [self.group]
        self.target.nodes = [self.previous]
        self.reset = Control("Button", "重置(&R)")
        self.arrow = Control("Button", "→")
        self.ok = Control("Button", "确定")
        self.cancel = Control("Button", "Cancel")
        self.display = Control("CheckBox", "显示频率表(&D)")
        self.root.nodes = [
            self.target,
            self.source,
            self.reset,
            self.arrow,
            self.ok,
            self.cancel,
            self.display,
        ]

        def reset():
            self.source.nodes.extend(self.target.nodes)
            self.target.nodes.clear()

        def transfer():
            for item in list(self.source.nodes):
                if item.selected:
                    self.source.nodes.remove(item)
                    self.target.nodes.append(item)

        self.reset.invoke.side_effect = reset
        self.arrow.invoke.side_effect = transfer
        self.bound = d.Desktop(20, 7, timeout=0)

    def close(self):
        self.rows.remove(self.dialog)
        self.gui.GetForegroundWindow.return_value = 10

    def test_launch_reuse_or_stop_on_duplicates(self):
        self.close()
        self.main.nodes = [Control("TabItem", "Data View")]
        with patch.object(d.subprocess, "Popen") as start:
            self.assertEqual(d.launch(timeout=0), self.editor)
            self.rows.append(dict(self.editor, hwnd=30))
            with self.assertRaisesRegex(AppError, "--hwnd"):
                d.launch(timeout=0)
            start.assert_not_called()

    def test_doctor_reports_license_and_desktop_separately(self):
        self.win.check_session.side_effect = AppError(3, "桌面锁定")
        self.win.dpi.return_value = 144
        self.win.version.return_value = "27.0.0.0"
        self.rows.append(row(30, "License Authorization", "dialog"))
        with patch.object(d, "bitness", return_value=64):
            report = d.doctor()
        self.assertEqual(report["status"], "license_dialog")
        self.assertEqual(report["scale_percent"], 150)
        self.assertFalse(report["interactive"])
        self.assertEqual(report["diagnostics"], ["桌面锁定"])

    def test_launch_does_not_follow_foreign_process(self):
        self.rows.clear()
        with (
            patch.object(d, "resolve_exe", return_value="stats.exe"),
            patch.object(d.subprocess, "Popen") as start,
        ):

            def started(*args, **kwargs):
                self.rows.append(self.editor)
                return SimpleNamespace(pid=8)

            start.side_effect = started
            with self.assertRaisesRegex(AppError, "身份"):
                d.launch(timeout=0)
            start.assert_called_once()

    def test_tabs_menus_and_new_owned_dialog(self):
        self.close()
        tab = Control("TabItem", "变量视图")
        analyze = Control("MenuItem", "&Analyze")
        stats = Control("MenuItem", "描述统计(&E)")
        freq = Control("MenuItem", "Frequencies...")
        self.main.nodes = [tab, analyze]
        analyze.expand = lambda: self.main.nodes.append(stats)
        stats.expand = lambda: self.main.nodes.append(freq)

        def opened():
            self.rows.append(self.dialog)
            self.gui.GetForegroundWindow.return_value = 20

        freq.invoke.side_effect = opened
        editor = d.Desktop(10, 7, timeout=0)
        self.assertFalse(editor.menus()[0]["verified"])
        self.assertEqual(editor.tree()[1]["parent"], 0)
        editor.view("variables")
        self.assertTrue(tab.selected)
        self.assertEqual(editor.open_frequencies(), self.dialog)
        freq.invoke.assert_called_once()

    def test_stale_state_reset_label_disambiguation_and_submit(self):
        self.assertEqual(self.bound.dialog_state()["variables"], ["id"])
        self.display.checked = 0
        state = self.bound.set_variables(["GROUP", "id"])
        self.assertTrue(state["ready"])
        self.assertEqual(state["variables"], ["group", "id"])
        self.assertEqual(self.arrow.invoke.call_count, 2)
        self.ok.invoke.side_effect = self.close
        self.bound.submit(["group", "id"])
        self.ok.invoke.assert_called_once()

    def test_bad_names_fail_before_reset(self):
        for names in ([], ["id", "ID"], ["missing"]):
            with self.assertRaises(AppError):
                self.bound.set_variables(names)
        self.reset.invoke.assert_not_called()

    def test_no_blind_transfer_or_submit(self):
        self.group.select = MagicMock()
        with self.assertRaisesRegex(AppError, "仅选中"):
            self.bound.set_variables(["group"])
        self.arrow.invoke.assert_not_called()
        self.ok.invoke.assert_not_called()

    def test_no_transfer_replay_on_timeout(self):
        self.arrow.invoke.side_effect = None
        with self.assertRaisesRegex(AppError, "超时"):
            self.bound.set_variables(["group"])
        self.arrow.invoke.assert_called_once()

    def test_recheck_variables_checkbox_enabled_and_uniqueness(self):
        with self.assertRaises(AppError):
            self.bound.submit(["group"])
        for value in (0, 2):
            self.display.checked = value
            with self.assertRaises(AppError):
                self.bound.submit(["id"])
        self.display.checked = 1
        self.ok.element_info.enabled = False
        with self.assertRaises(AppError):
            self.bound.submit(["id"])
        self.ok.element_info.enabled = True
        self.root.nodes.append(Control("Button", "&OK"))
        with self.assertRaisesRegex(AppError, "唯一"):
            self.bound.submit(["id"])
        self.ok.invoke.assert_not_called()

    def test_identity_and_popup_guards(self):
        for changed in (dict(owner=99), dict(pid=8), dict(title="另一个弹窗")):
            self.rows[1] = dict(self.dialog, **changed)
            with self.assertRaises(AppError):
                self.bound.cancel()
        self.rows[1] = self.dialog
        self.rows.append(row(30, "unexpected", "dialog", 20))
        with self.assertRaises(AppError):
            self.bound.cancel()
        self.rows.pop()
        self.editor["title"] = "other - Data Editor"
        with self.assertRaises(AppError):
            self.bound.cancel()
        self.cancel.invoke.assert_not_called()

    def test_foreign_owner_at_bind(self):
        self.editor["pid"] = 8
        with self.assertRaisesRegex(AppError, "同一进程"):
            d.Desktop(20, 7, timeout=0).submit(["id"])
        self.ok.invoke.assert_not_called()

    def test_unknown_popup_and_unreadable_targets(self):
        self.rows.append(row(40, "警告", "dialog"))
        with self.assertRaisesRegex(AppError, "弹窗"):
            self.bound.submit(["id"])
        self.rows.pop()
        self.target.nodes.append(Control("ScrollBar", ""))
        with self.assertRaisesRegex(AppError, "可滚动"):
            self.bound.submit(["id"])
        self.target.nodes.pop()
        self.target.element_info.process_id = 99
        self.previous.element_info.process_id = 99
        with self.assertRaisesRegex(AppError, "归属"):
            self.bound.submit(["id"])
        self.ok.invoke.assert_not_called()

    def test_delayed_transfer_only_polls_for_readback(self):
        self.bound.timeout = 1
        transfer = self.arrow.invoke.side_effect
        self.arrow.invoke.side_effect = None
        with patch.object(d, "Event") as event:
            event.return_value.wait.side_effect = lambda delay: transfer()
            self.assertTrue(self.bound.set_variables(["group"])["ready"])
            event.return_value.wait.assert_called_once()
        self.arrow.invoke.assert_called_once()

    def test_focus_loss_after_reset(self):
        self.reset.invoke.side_effect = lambda: setattr(
            self.gui.GetForegroundWindow, "return_value", 99
        )
        with self.assertRaisesRegex(AppError, "前台"):
            self.bound.set_variables(["group"])
        self.gui.SetForegroundWindow.assert_not_called()
        self.arrow.invoke.assert_not_called()

    def test_timeout_does_not_resubmit(self):
        with self.assertRaisesRegex(AppError, "submission_unknown"):
            self.bound.submit(["id"])
        with self.assertRaisesRegex(AppError, "重复"):
            self.bound.submit(["id"])
        self.ok.invoke.assert_called_once()

    def test_only_failed_preflight_allows_resubmission(self):
        with self.assertRaises(NotDispatched) as caught:
            self.bound.submit(["other"])
        self.assertEqual(caught.exception.code, 4)
        with patch.object(self.bound, "_prepare_action", side_effect=OSError("控件离线")):
            with self.assertRaisesRegex(NotDispatched, "控件离线"):
                self.bound.submit(["id"])
        self.ok.invoke.assert_not_called()
        self.ok.invoke.side_effect = NotDispatched(4, "底层异常")
        with self.assertRaisesRegex(AppError, "submission_unknown") as caught:
            self.bound.submit(["id"])
        self.assertNotIsInstance(caught.exception, NotDispatched)
        self.assertNotIsInstance(caught.exception.__cause__, NotDispatched)
        with self.assertRaisesRegex(AppError, "重复"):
            self.bound.submit(["id"])
        self.ok.invoke.assert_called_once()

    def test_popup_uia_real_text_edit_value_and_password(self):
        label = Control("Text", "提示")
        label.element_info.rich_text = "是否保存更改？"
        edit = Control("Edit", "路径")
        edit.get_value = MagicMock(return_value="abc.sav")
        password = Control("Edit", "口令")
        password.element_info.element = SimpleNamespace(CurrentIsPassword=True)
        password.get_value = MagicMock(return_value="private")
        self.root.nodes = [label, edit, password, self.cancel, self.display]
        before = inspect_popup(self.dialog)
        self.assertIn("是否保存更改？", before["messages"])
        self.assertIn("abc.sav", before["messages"])
        self.assertEqual(before["category"], "unsaved")
        edit.get_value.return_value = "other.sav"
        after = inspect_popup(self.dialog)
        self.assertNotEqual(before["token"], after["token"])
        self.display.checked = 0
        self.assertNotEqual(after["token"], inspect_popup(self.dialog)["token"])
        password.get_value.assert_not_called()

    def test_cancel_never_submits(self):
        self.cancel.invoke.side_effect = self.close
        self.bound.cancel()
        self.cancel.invoke.assert_called_once()
        self.ok.invoke.assert_not_called()

    def test_capture_only_bound_client_and_reject_blank(self):
        self.gui.GetClientRect.return_value = (0, 0, 600, 400)
        pil = MagicMock()
        image = pil.ImageGrab.grab.return_value.__enter__.return_value
        image.size = (600, 400)
        image.convert.return_value.getextrema.return_value = [(0, 0)] * 3
        with patch.dict(sys.modules, {"PIL": pil}), patch.object(Path, "open") as output:
            with self.assertRaisesRegex(AppError, "空白"):
                self.bound.capture(Path("capture.png"))
            pil.ImageGrab.grab.assert_called_once_with(window=20)
            output.assert_not_called()
