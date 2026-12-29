"""Exercise JAB against in-memory objects only, including on Windows."""

import unittest
from unittest.mock import MagicMock, patch

from spssq import desktop, jab, targets
from spssq.controls import act, dialog, menu
from spssq.errors import AppError, NotDispatched
from spssq.swing import Swing


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.lib = MagicMock()
        with patch.object(jab, "load", return_value=self.lib):
            self.tree = jab.Tree("stats.exe", 30)
        self.tree.root = 1
        self.tree.refs.append(1)
        self.lib.getAccessibleChildFromContext.side_effect = lambda vm, ref, i: ref * 1000 + i

    def test_walk_budget_is_local_even_with_other_reads_and_retained_nodes(self):
        tree = self.tree
        tree.info = lambda r: jab.Info(role="panel", count={1: 3, 1000: 2}.get(r, 0))
        for _ in range(900):
            tree.child(1, 2)
        paths = [(), (0,), (0, 0), (0, 1), (1,), (2,)]
        for limit in (900, 4, 900):
            self.assertEqual([p for p, _, _ in tree.walk(limit=limit)], paths[:limit])
        self.lib.releaseJavaObject.assert_not_called()
        tree.__exit__()
        self.assertEqual(self.lib.releaseJavaObject.call_count, 1 + 900 + 5 + 3 + 5)

    def test_interleaved_walks_have_separate_limits(self):
        tree = self.tree
        tree.info = lambda r: jab.Info(role="panel", count=950 if r == 1 else 0)
        outer = tree.walk()
        next(outer)
        self.assertEqual(len(list(tree.walk(limit=900))), 900)
        self.assertEqual(len(list(outer)), 950)
        self.assertEqual(list(tree.walk())[-1][0], (949,))
        with patch.object(jab, "MAX_NODES", 900), self.assertRaisesRegex(AppError, "完整性"):
            list(tree.walk())

    def test_long_text_chunk_boundary_splits_surrogate_pair(self):
        text = "甲" * (jab.MAX_BUFFER_SIZE - 2) + "😀尾"
        data = text.encode("utf-16-le")

        def read_info(vm, ref, info, x, y):
            info._obj.count = len(data) // 2
            return True

        def read_range(vm, ref, first, last, buf, size):
            self.assertEqual(size, last - first + 2)
            buf.value = data[first * 2 : (last + 1) * 2].decode("utf-16-le", "surrogatepass")
            return True

        self.lib.getAccessibleTextInfo.side_effect = read_info
        self.lib.getAccessibleTextRange.side_effect = read_range
        self.assertEqual(self.tree.read_text(1), text)
        self.assertEqual(self.lib.getAccessibleTextRange.call_count, 2)

    def test_nested_readback_releases_only_temporary_refs_on_error(self):
        tree = self.tree
        with tree.temporary_refs():
            ref = tree.child(1, 0)
            with self.assertRaises(AppError), tree.temporary_refs():
                tree.child(ref, 2)
                raise AppError(4, "读取失败")
            self.assertEqual(tree.refs, [1, ref])
        self.assertEqual(tree.refs, [1])
        self.assertEqual(self.lib.releaseJavaObject.call_count, 2)


def row(hwnd, owner=0):
    return dict(
        hwnd=hwnd,
        pid=7,
        title=f"窗口 {hwnd}",
        kind="dialog" if owner else "viewer",
        owner=owner,
        class_name="SunAwtDialog" if owner else "SunAwtFrame",
        exe=r"C:\IBM\SPSS\stats.exe",
    )


def node(role, name="", flags="enabled,showing", **kwargs):
    return jab.Info(role=role, name=name, states=flags, **kwargs)


class ControlsTests(unittest.TestCase):
    def setUp(self):
        self.rows = [row(10), row(20, 10), row(30, 20)]
        self.window = self.rows[2].copy()
        self.win = MagicMock()
        self.win.windows.side_effect = lambda: [r.copy() for r in self.rows]
        self.gui = self.win.gui
        self.gui.IsIconic.return_value = False
        self.gui.IsWindowEnabled.return_value = True
        self.gui.GetForegroundWindow.return_value = 30
        self.gui.IsWindowVisible.side_effect = lambda hwnd: any(r["hwnd"] == hwnd for r in self.rows)
        self.nodes = {
            1: node("dialog", count=2),
            10: node("push button", "继续(&C)", action=1),
            11: node("check box", "显示", action=1),
        }
        self.lib = MagicMock()
        self.lib.getAccessibleContextFromHWND.side_effect = self.root
        self.lib.getAccessibleChildFromContext.side_effect = lambda vm, ref, i: ref * 10 + i
        self.lib.isSameObject.side_effect = lambda vm, a, b: a == b
        self.invoke = MagicMock()
        self.actions = MagicMock(return_value=["单击"])
        self.lib.setTextContents.side_effect = self.set_text
        self.lib.getAccessibleTextInfo.side_effect = self.text_info
        self.lib.getAccessibleTextRange.side_effect = self.text_range
        self.text = "原文"
        for stub in (
            patch.object(desktop, "native", return_value=self.win),
            patch.object(jab, "load", return_value=self.lib),
            patch.object(jab, "pump"),
            patch.object(jab.Tree, "info", side_effect=self.nodes.__getitem__),
            patch.object(jab.Tree, "actions", self.actions),
            patch.object(jab.Tree, "invoke", self.invoke),
        ):
            stub.start()
            self.addCleanup(stub.stop)

    def root(self, hwnd, vm, ref):
        self.assertEqual(hwnd, self.window["hwnd"])
        ref._obj.value = 1
        return True

    def text_info(self, vm, ref, out, x, y):
        out._obj.count = len(self.text.encode("utf-16-le")) // 2
        return True

    def text_range(self, vm, ref, first, last, buf, length):
        units = len(self.text.encode("utf-16-le")) // 2
        self.assertEqual((first, last, length, len(buf)), (0, units - 1, units + 1, units + 1))
        buf.value = self.text
        return True

    def set_text(self, vm, ref, text):
        self.text = text
        return True

    def click(self):
        return act(self.window, "click", [0], "继续(&C)", "push button")

    def toggle(self, value="true"):
        return act(self.window, "toggle", [1], "显示", "check box", value)

    def test_inspect_inactive_root_and_exact_empty_label(self):
        self.gui.GetForegroundWindow.return_value = 99
        result = act(self.window, "inspect", [], "", "dialog")
        self.assertEqual(result["after"]["count"], 2)
        self.assertFalse(result["performed"])
        self.assertFalse(act(self.window, "inspect", [1], "显示", "check box")["after"]["checked"])
        self.gui.SetForegroundWindow.assert_not_called()

    def test_ui_tree_path_round_trips_without_json_conversion(self):
        button = Swing(30, 7).tree()[1]
        result = act(self.window, "click", button["path"], button["name"], button["role"])
        self.assertEqual(result["before"], button)
        self.invoke.assert_called_once_with(10, "单击")

    def test_invalid_requests_are_rejected_before_binding(self):
        for path in ([True], [-1], [0.0], ["0"], [0] * 31, None, "0"):
            with self.subTest(path=path), self.assertRaises(AppError) as caught:
                act(self.window, "inspect", path, "", "dialog")
            self.assertEqual(caught.exception.code, 2)
        for action, role, value in (
            ("click", "push button", ""),
            ("select", "list", "-1"),
            ("select", "list", 1),
            ("select", "page tab list", "1,2"),
            ("toggle", "check box", "True"),
            ("toggle", "push button", "true"),
            ("input", "text", None),
            ("input", "text", "a\0b"),
            ("input", "text", "😀" * 512),
            ("unknown", "text", ""),
        ):
            with self.subTest(action=action), self.assertRaises(AppError) as caught:
                act(self.window, action, [1], "", role, value)
            self.assertEqual(caught.exception.code, 2)
        self.win.windows.assert_not_called()

    def test_requires_exact_path_name_role_and_live_target(self):
        for path, name, role in (
            ([0], "继续", "push button"),
            ([0], "继续(&C)", "Push Button"),
            ([1], "继续(&C)", "push button"),
            ([2], "继续(&C)", "push button"),
        ):
            with self.assertRaises(AppError):
                act(self.window, "click", path, name, role)
        self.lib.isSameObject.side_effect = lambda *args: False
        with self.assertRaisesRegex(AppError, "替换"):
            self.click()
        self.invoke.assert_not_called()

    def test_ownership_and_foreground_guards(self):
        for index, change in ((0, {"pid": 8}), (1, {"owner": 30}), (2, {"title": "改名"})):
            old = self.rows[index]
            self.rows[index] = dict(old, **change)
            with self.assertRaises(AppError):
                self.click()
            self.rows[index] = old
        self.rows.append(row(40, 30))
        with self.assertRaisesRegex(AppError, "弹窗"):
            self.click()
        self.rows.pop()
        self.gui.GetForegroundWindow.return_value = 99
        with self.assertRaisesRegex(AppError, "前台"):
            self.click()
        self.gui.SetForegroundWindow.assert_not_called()
        self.invoke.assert_not_called()

    def test_rechecks_grandparent_before_dispatch(self):
        def changed(ref):
            self.rows[0]["title"] = "另一份文档"
            return ["click"]

        self.actions.side_effect = changed
        with self.assertRaisesRegex(AppError, "所属窗口"):
            self.click()
        self.invoke.assert_not_called()

    def test_disabled_hidden_or_ambiguous_actions_do_not_click(self):
        for flags in ("showing", "enabled", "not enabled,showing"):
            self.nodes[10].states = flags
            with self.assertRaises(AppError):
                self.click()
        self.nodes[10].states = "enabled,showing"
        self.actions.return_value = ["click", "expand"]
        with self.assertRaises(AppError):
            self.click()
        self.invoke.assert_not_called()

    def test_click_on_viewer_reports_child_window_once(self):
        self.rows = self.rows[:1]
        self.window = self.rows[0].copy()
        self.nodes[1].role = "frame"
        self.gui.GetForegroundWindow.return_value = 10

        def opened(*args):
            self.rows.append(row(20, 10))
            self.gui.GetForegroundWindow.return_value = 20

        self.invoke.side_effect = opened
        result = self.click()
        self.assertEqual(result["after"]["child"], self.rows[1])
        self.assertFalse(result["verified"])
        self.invoke.assert_called_once_with(10, "单击")

    def test_click_closing_child_does_not_touch_invalid_control(self):
        def closed(*args):
            self.rows.pop()
            self.gui.GetForegroundWindow.return_value = 20
            self.nodes.clear()

        self.invoke.side_effect = closed
        self.assertEqual(self.click()["after"], dict(closed=True, foreground=20))
        self.invoke.assert_called_once()

    def test_modal_waits_for_child_without_blocking_jab(self):
        self.nodes[10].name = "统计(S)..."
        self.nodes[10].states += ",focused"

        def post(hwnd, msg, key, flags):
            self.assertEqual((hwnd, key), (30, 32))
            if msg == 0x101:
                self.rows.append(row(40, 30))
                self.gui.GetForegroundWindow.return_value = 40

        self.gui.PostMessage.side_effect = post
        result = act(self.window, "click", [0], "统计(S)...", "push button")
        self.assertEqual(result["after"]["child"]["hwnd"], 40)
        self.assertEqual(self.gui.PostMessage.call_count, 2)
        self.invoke.assert_not_called()

    def test_modal_rejects_missing_focus(self):
        self.nodes[10].name = "统计…"
        self.lib.requestFocus.return_value = False
        with self.assertRaisesRegex(AppError, "焦点"):
            act(self.window, "click", [0], "统计…", "push button")
        self.gui.PostMessage.assert_not_called()
        self.invoke.assert_not_called()

    def test_failed_click_is_never_replayed(self):
        self.invoke.side_effect = AppError(4, "JAB 调用失败")
        with self.assertRaisesRegex(AppError, "结果未知"):
            self.click()
        self.invoke.assert_called_once()

    def test_click_reads_same_control_without_claiming_success(self):
        self.invoke.side_effect = lambda *args: setattr(self.nodes[10], "states", "showing")
        result = self.click()
        self.assertTrue(result["performed"])
        self.assertFalse(result["verified"])
        self.assertEqual(result["after"]["states"], "showing")
        self.invoke.assert_called_once()

    def test_toggle_observes_delayed_state_and_skips_second_request(self):
        with patch.object(desktop, "Event") as event:
            event.return_value.wait.side_effect = lambda _: setattr(
                self.nodes[11], "states", "enabled,showing,checked"
            )
            result = self.toggle()
            event.return_value.wait.assert_called_once()
        self.assertTrue(result["after"]["checked"])
        self.assertFalse(self.toggle()["performed"])
        self.invoke.assert_called_once_with(11, "单击")
        self.invoke.side_effect = lambda *args: setattr(self.nodes[11], "states", "enabled,showing")
        self.assertFalse(self.toggle("false")["after"]["checked"])

    def test_toggle_timeout_and_indeterminate_are_not_retried(self):
        with patch.object(desktop.time, "monotonic", side_effect=[0, 0, 0, 20]):
            with self.assertRaisesRegex(AppError, "超时"):
                self.toggle()
        self.nodes[11].states = "enabled,showing,indeterminate"
        with self.assertRaises(AppError):
            self.toggle()
        self.invoke.assert_called_once()

    def choices(self, role):
        self.nodes[11] = node(role, "来源", count=2, selection=1)
        self.nodes[110] = node("label", "甲", "enabled,selected")
        self.nodes[111] = node("label", "乙", "enabled")

        def choose(vm, ref, index):
            self.nodes[110].states = "enabled"
            self.nodes[111].states = "enabled,selected"

        self.lib.addAccessibleSelectionFromContext.side_effect = choose

    def test_single_selection_is_exact_and_idempotent(self):
        self.choices("list")
        args = (self.window, "select", [1], "来源", "list")
        with self.assertRaisesRegex(AppError, "越界"):
            act(*args, "2")
        result = act(*args, "1")
        self.assertEqual(result["before"]["selected"], [0])
        self.assertEqual(result["after"]["selected"], [1])
        self.assertFalse(act(*args, "1")["performed"])
        self.lib.clearAccessibleSelectionFromContext.assert_called_once()
        self.lib.addAccessibleSelectionFromContext.assert_called_once()

    def test_tab_selection_never_clears(self):
        self.choices("page tab list")
        result = act(self.window, "select", [1], "来源", "page tab list", "1")
        self.assertEqual(result["after"]["items"], ["甲", "乙"])
        self.assertEqual(result["after"]["selected"], [1])
        self.lib.clearAccessibleSelectionFromContext.assert_not_called()

    def test_focus_loss_between_clear_and_select_stops_input(self):
        self.choices("list")
        self.lib.clearAccessibleSelectionFromContext.side_effect = lambda *args: setattr(
            self.gui.GetForegroundWindow, "return_value", 99
        )
        with self.assertRaisesRegex(AppError, "前台"):
            act(self.window, "select", [1], "来源", "list", "1")
        self.lib.addAccessibleSelectionFromContext.assert_not_called()

    def test_extra_selected_items_do_not_count_as_success(self):
        self.choices("list")
        self.lib.addAccessibleSelectionFromContext.side_effect = lambda *args: setattr(
            self.nodes[111], "states", "enabled,selected"
        )
        with patch.object(desktop.time, "monotonic", side_effect=[0, 0, 0, 20]):
            with self.assertRaisesRegex(AppError, "超时"):
                act(self.window, "select", [1], "来源", "list", "1")
        self.lib.addAccessibleSelectionFromContext.assert_called_once()

    def test_input_round_trip_and_empty_text(self):
        self.nodes[11] = node("text", "", "enabled,editable,showing", text=1)
        args = (self.window, "input", [1], "", "text")
        result = act(*args, "中文😀 ")
        self.assertEqual(result["before"]["text"], "原文")
        self.assertEqual(result["after"]["text"], "中文😀 ")
        self.assertFalse(act(*args, "中文😀 ")["performed"])
        self.assertEqual(act(*args, "")["after"]["text"], "")
        self.assertEqual(self.lib.setTextContents.call_count, 2)

    def test_readonly_or_truncated_text_is_never_overwritten(self):
        self.nodes[11] = node("text", text=1)
        args = (self.window, "input", [1], "", "text", "新内容")
        with self.assertRaisesRegex(AppError, "编辑"):
            act(*args)
        self.nodes[11].states = "enabled,showing,editable"
        self.lib.getAccessibleTextRange.side_effect = None
        with self.assertRaisesRegex(AppError, "长度不符"):
            act(*args)
        self.lib.setTextContents.assert_not_called()

    def test_write_acknowledgment_is_not_text_readback(self):
        self.nodes[11] = node("text", "", "enabled,showing,editable", text=1)
        self.lib.setTextContents.side_effect = None
        self.lib.setTextContents.return_value = True
        with patch.object(desktop.time, "monotonic", side_effect=[0, 0, 0, 20]):
            with self.assertRaisesRegex(AppError, "超时"):
                act(self.window, "input", [1], "", "text", "新内容")
        self.lib.setTextContents.assert_called_once()

    def test_alert_text_and_token_include_values_owners_and_states_not_focus(self):
        self.nodes[10].name = "取消"
        self.nodes[11] = node("text", "消息", text=1)
        self.text = "已有同名文件，是否覆盖？"
        first = targets.inspect_popup(self.window)
        self.assertEqual(first["messages"], [self.text])
        self.assertEqual(first["category"], "overwrite")
        self.nodes[10].states += ",focused"
        self.assertEqual(first["token"], targets.inspect_popup(self.window)["token"])
        self.text = "是否保存对文档的更改？"
        current = targets.inspect_popup(self.window)
        self.assertEqual(current["category"], "unsaved")
        self.assertNotEqual(first["token"], current["token"])
        with self.assertRaisesRegex(AppError, "重新检查"):
            targets.dismiss(self.window, first["token"], "取消")
        for change in (
            lambda: setattr(self.nodes[10], "states", "showing"),
            lambda: self.rows[0].update(title="新标题"),
            lambda: setattr(self.nodes[11], "states", "enabled,showing,editable"),
        ):
            change()
            updated = targets.inspect_popup(self.window)
            self.assertNotEqual(current["token"], updated["token"])
            current = updated
        self.assertEqual(current["category"], "subdialog")
        self.invoke.assert_not_called()

    def test_incomplete_text_blocks_dismiss(self):
        self.nodes[10].name = "取消"
        self.nodes[11] = node("text", "消息", text=1)
        self.lib.getAccessibleTextRange.side_effect = None
        info = targets.inspect_popup(self.window)
        self.assertFalse(info["complete"])
        with self.assertRaisesRegex(AppError, "不完整"):
            targets.dismiss(self.window, info["token"], "取消")
        self.invoke.assert_not_called()

    def test_statistical_labels_and_variable_names_do_not_classify_alerts(self):
        self.choices("list")
        self.nodes[110] = node("label", "Warning: license error")
        self.nodes[10] = node("label", "Standard error of mean")
        self.assertEqual(targets.inspect_popup(self.window)["category"], "subdialog")
        self.nodes[10] = node("label", "出现错误")
        self.assertEqual(targets.inspect_popup(self.window)["category"], "error")

    def test_token_binds_list_selection_and_checkbox_not_just_their_names(self):
        self.choices("list")
        self.nodes[10] = node("check box", "启用", action=1)
        original = targets.inspect_popup(self.window)
        self.nodes[10].states += ",checked"
        checked = targets.inspect_popup(self.window)
        self.assertNotEqual(original["token"], checked["token"])
        self.nodes[110].states = "enabled"
        self.assertNotEqual(checked["token"], targets.inspect_popup(self.window)["token"])

    def test_wrong_owner_during_popup_read_rejected(self):
        def change(ref):
            self.rows[0]["title"] = "被替换"
            return ["click"]

        self.actions.side_effect = change
        with self.assertRaisesRegex(AppError, "变化"):
            targets.inspect_popup(self.window)

    def test_multi_select_and_clear_are_exact_and_idempotent(self):
        self.choices("list")
        self.nodes[11].states += ",multiselectable"

        def clear(vm, ref):
            self.nodes[110].states = self.nodes[111].states = "enabled"

        def add(vm, ref, index):
            self.nodes[110 + index].states += ",selected"

        self.lib.clearAccessibleSelectionFromContext.side_effect = clear
        self.lib.addAccessibleSelectionFromContext.side_effect = add
        args = (self.window, "select", [1], "来源", "list")
        self.assertEqual(act(*args, "[1,0]")["after"]["selected"], [0, 1])
        self.assertFalse(act(*args, [0, 1])["performed"])
        self.assertEqual(act(*args, [])["after"]["selected"], [])
        calls = self.lib.addAccessibleSelectionFromContext.call_args_list
        self.assertEqual([c.args[1:] for c in calls], [(11, 0), (11, 1)])

    def test_multi_select_preflights_every_index_before_clearing(self):
        self.choices("list")
        args = (self.window, "select", [1], "来源", "list")
        for value in ("[1,1]", "[true]", "[-1]", "[0,1]", [0, 8]):
            with self.assertRaises(AppError):
                act(*args, value)
        self.nodes[11].states += ",multiselectable"
        self.nodes[111].states = "showing"
        with self.assertRaises(AppError):
            act(*args, [0, 1])
        self.lib.clearAccessibleSelectionFromContext.assert_not_called()
        self.lib.addAccessibleSelectionFromContext.assert_not_called()

    def test_combo_uses_popup_entries_and_writes_combo_not_popup(self):
        self.nodes[11] = node("combo box", "顺序", count=1, selection=1)
        self.nodes[110] = node("popup menu", count=1)
        self.nodes[1100] = node("list", count=2)
        self.nodes[11000] = node("label", "甲")
        self.nodes[11001] = node("label", "乙")
        selected = 0

        def choose(vm, ref, index):
            nonlocal selected
            self.assertEqual(ref, 11)
            selected = index

        self.lib.addAccessibleSelectionFromContext.side_effect = choose
        self.lib.isAccessibleChildSelectedFromContext.side_effect = lambda vm, ref, i: i == selected
        args = dict(path=[1], name="顺序", role="combo box", value="1")
        result = dialog(self.window, "select", args)
        self.assertEqual(result["before"]["items"], ["甲", "乙"])
        self.assertEqual(result["after"]["selected"], [1])
        self.assertFalse(dialog(self.window, "select", args)["performed"])
        self.lib.clearAccessibleSelectionFromContext.assert_not_called()
        self.lib.addAccessibleSelectionFromContext.assert_called_once()

    def test_explicit_child_checks_focus_and_observes_direct_owner(self):
        self.nodes[10].states += ",focused"

        def post(hwnd, msg, key, flags):
            if msg == 0x101:
                self.rows.append(row(40, 30))
                self.gui.GetForegroundWindow.return_value = 40

        self.gui.PostMessage.side_effect = post
        result = dialog(self.window, "open-child", dict(path=[0], name="继续(&C)", role="push button"))
        self.assertTrue(result["verified"])
        self.assertEqual(result["after"]["child"]["owner"], 30)
        self.invoke.assert_not_called()

    def test_generic_dialog_inspection_and_button_uniqueness(self):
        result = dialog(self.window, "inspect", {})
        self.assertEqual(result["controls"][1]["name"], "继续(&C)")
        self.nodes[11] = node("push button", "Continue", action=1)
        with self.assertRaisesRegex(AppError, "唯一"):
            dialog(self.window, "continue", {})
        with self.assertRaises(AppError):
            dialog(self.window, "ok", {"name": "Continue"})
        result = dialog(self.window, "continue", {"name": "Continue"})
        self.assertFalse(result["verified"])
        self.invoke.assert_called_once_with(11, "单击")

    def test_transfer_only_one_click_and_verifies_both_lists(self):
        self.choices("list")
        self.nodes[1].count = 3
        self.nodes[12] = node("list", "目标", selection=1)
        params = dict(
            source=dict(path=[1], role="list", name="来源"),
            target=dict(path=[2], role="list", name="目标"),
            button=dict(path=[0], role="push button", name="继续(&C)"),
        )

        def move(*args):
            self.nodes[12].count = 1
            self.nodes[120] = self.nodes[110]
            self.nodes[110] = self.nodes[111]
            self.nodes[11].count = 1

        self.invoke.side_effect = move
        result = dialog(self.window, "transfer", params)
        self.assertEqual(result["moved"], ["甲"])
        self.assertEqual(result["after"]["target"]["items"], ["甲"])
        with self.assertRaisesRegex(AppError, "选中"):
            dialog(self.window, "transfer", params)
        self.invoke.assert_called_once_with(10, "单击")

    def test_failed_transfer_is_never_replayed(self):
        self.choices("list")
        self.nodes[1].count = 3
        self.nodes[12] = node("list", "目标", selection=1)
        params = dict(
            source=dict(path=[1], role="list", name="来源"),
            target=dict(path=[2], role="list", name="目标"),
            button=dict(path=[0], role="push button", name="继续(&C)"),
        )
        with patch.object(desktop.time, "monotonic", side_effect=[0, 0, 0, 20]):
            with self.assertRaisesRegex(AppError, "移入结果未知"):
                dialog(self.window, "transfer", params)
        self.invoke.assert_called_once_with(10, "单击")

    def test_exact_menu_branch_and_wrapper_with_duplicate_leaf_elsewhere(self):
        self.nodes[10] = node("menu", "分析(&A)", count=1)
        self.nodes[100] = node("popup menu", count=1)
        self.nodes[1000] = node("menu", "统计", "enabled", count=1)
        self.nodes[10000] = node("menu item", "频率...", "enabled", action=1)
        self.nodes[11] = node("menu", "帮助", count=1)
        self.nodes[110] = node("menu item", "频率...", "enabled", action=1)
        labels = ["分析", "统计", "频率"]
        for bad in (["分析"], ["分析", "频率"], ["帮助", "统计", "频率"], ["分析", "统计"]):
            with self.assertRaises(AppError):
                menu(self.window, bad)
        self.nodes[1000].count = 2
        self.nodes[10001] = node("menu item", "频率", "enabled", action=1)
        with self.assertRaisesRegex(AppError, "唯一"):
            menu(self.window, labels)
        self.nodes[1000].count = 1
        self.invoke.side_effect = lambda *args: self.rows.append(row(40, 30))
        result = menu(self.window, labels)
        self.assertEqual(result["path"], ["分析(&A)", "统计", "频率..."])
        self.assertIn(dict(source="JAB", path=result["path"]), Swing(30, 7).menus())
        self.assertEqual(result["after"]["child"]["hwnd"], 40)
        self.invoke.assert_called_once_with(10000, "单击")

    def test_delayed_menu_observation_and_foreground_loss(self):
        self.nodes[10] = node("menu", "分析", count=1)
        self.nodes[100] = node("menu item", "回归...", "enabled", action=1)
        self.gui.GetForegroundWindow.return_value = 99
        with self.assertRaisesRegex(AppError, "前台"):
            menu(self.window, ["分析", "回归"])
        self.invoke.assert_not_called()
        self.gui.GetForegroundWindow.return_value = 30
        with patch.object(desktop, "Event") as event:
            event.return_value.wait.side_effect = lambda _: self.rows.append(row(40, 30))
            result = menu(self.window, ["分析", "回归"])
            event.return_value.wait.assert_called_once()
        self.assertEqual(result["after"]["child"]["hwnd"], 40)
        self.assertFalse(result["verified"])
        self.invoke.assert_called_once_with(100, "单击")

    def test_dialog_beyond_900_items_is_not_silently_cut_off(self):
        self.nodes[10] = node("list", "变量", count=905)
        self.nodes[11] = node("push button", "取消", action=1)
        for j in range(905):
            self.nodes[100 + j] = node("label", f"变量 {j}")
        info = dialog(self.window, "inspect", {})
        self.assertTrue(info["complete"])
        self.assertEqual(info["buttons"][0]["path"], [1])
        self.assertEqual(info["messages"], [])

    def test_swing_only_preflight_failures_are_not_dispatched(self):
        desk = Swing(30, 7, timeout=0)
        self.nodes[10].name = "确定"
        with (
            patch.object(desk, "_confirm"),
            patch.object(desk, "_controls", return_value=[((0,), 10, self.nodes[10])]),
        ):
            self.actions.return_value = []
            with self.assertRaises(NotDispatched):
                desk.submit(["id"])
            self.invoke.assert_not_called()
            self.actions.return_value = ["click"]
            self.invoke.side_effect = NotDispatched(4, "调用中断")
            with self.assertRaisesRegex(AppError, "submission_unknown") as caught:
                desk.submit(["id"])
            self.assertNotIsInstance(caught.exception, NotDispatched)
            self.assertNotIsInstance(caught.exception.__cause__, NotDispatched)
            with self.assertRaisesRegex(AppError, "重复"):
                desk.submit(["id"])
            self.invoke.assert_called_once()
