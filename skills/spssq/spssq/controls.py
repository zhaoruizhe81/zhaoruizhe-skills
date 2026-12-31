"""One guarded JAB operation against an exact ui tree identity."""

from collections import Counter

from .data import strict_json
from .desktop import _checked, _matches, _norm, _one, _wait, windows
from .errors import AppError
from .jab import check_text
from .swing import Swing, choice_items, click_action, describe, desktop, states
from .targets import inspect_popup

_TOGGLES = ("check box", "radio button", "toggle button")
_CHOICES = ("list", "page tab list", "combo box")


def _indices(value, role):
    if isinstance(value, str):
        if value.isascii() and value.isdecimal() and len(value) <= 10:
            return [int(value)]
        try:
            value = strict_json(value)
        except (ValueError, RecursionError) as exc:
            raise AppError(2, "select 需要非负索引或 JSON 整数数组") from exc
    if (
        not isinstance(value, list)
        or len(value) > 5000
        or (role != "list" and len(value) != 1)
        or any(type(i) is not int or i < 0 for i in value)
        or len(set(value)) != len(value)
    ):
        raise AppError(2, "索引必须是无重复的非负整数，仅列表支持多选或清空")
    return sorted(value)


def _request(action, path, name, role, value):
    if not isinstance(path, list) or len(path) > 30 or any(type(i) is not int or i < 0 for i in path):
        raise AppError(2, "path 需要 ui tree 中的非负整数列表")
    if not isinstance(name, str) or not isinstance(role, str) or not role:
        raise AppError(2, "请原样指定控件 name 和 role，空名称请传空字符串")
    if action in ("inspect", "click") and value is None:
        return None
    if action == "open-child" and role == "push button" and value is None:
        return None
    if action == "toggle" and role in _TOGGLES and value in ("true", "false"):
        return "checked", value == "true"
    if action == "select" and role in _CHOICES:
        return "selected", _indices(value, role)
    if action == "input" and role in ("text", "editor pane") and isinstance(value, str):
        check_text(value)
        return "text", value
    raise AppError(2, f"控件动作、角色或参数不匹配 {action!r} {role!r}")


def _owners(row):
    rows = windows()
    chain = []
    seen = {row["hwnd"]}
    owner = row["owner"]
    while owner:
        parent = _one([r for r in rows if r["hwnd"] == owner], "所属窗口")
        if owner in seen or parent["pid"] != row["pid"] or parent["exe"] != row["exe"]:
            raise AppError(4, "窗口归属循环或所属进程不符")
        chain.append(parent)
        seen.add(owner)
        owner = parent["owner"]
    return chain


class _WindowGuard:
    def __init__(self, desk, owners):
        self.desk, self.owners = desk, owners

    def _windows(self):
        self.desk._win.check_session()
        rows = windows()
        if any(parent not in rows for parent in self.owners):
            raise AppError(4, "所属窗口身份已改变")
        return rows

    def guard(self, write):
        if self.desk._bound not in self._windows():
            raise AppError(4, "目标窗口身份已改变")
        if write:
            self.desk._guard()


class _Control(_WindowGuard):
    def __init__(self, desk, tree, owners, path, name, role):
        super().__init__(desk, owners)
        self.tree = tree
        self.path, self.name, self.role = path, name, role
        self.ref = None

    def locate(self):
        tree = self.tree
        ref = tree.root
        info = tree.info(ref)
        if self.desk._bound["kind"] == "dialog" and info.role != "dialog":
            raise AppError(4, "JAB 根控件与对话框身份不符")
        for index in self.path:
            if index >= info.count:
                raise AppError(4, f"控件路径已失效 {self.path}")
            ref = tree.child(ref, index)
            info = tree.info(ref)
        if info.name != self.name or info.role != self.role:
            raise AppError(4, f"控件身份不符，实际为 {info.name!r} {info.role!r}")
        if self.ref is not None and not tree.lib.isSameObject(tree.vm, self.ref, ref):
            raise AppError(4, "路径上的 Java 控件已被替换")
        return ref, info

    def read(self, ref, info):
        result = describe(self.tree, self.path, ref, info)
        for key in ("text_error", "state_error"):
            if key in result:
                raise AppError(4, result[key])
        if info.role in _TOGGLES:
            flags = states(info)
            result["checked"] = None if "indeterminate" in flags else "checked" in flags
        elif info.role in _CHOICES and "items" not in result:
            items = choice_items(self.tree, ref, info)
            result["items"] = [i.name for i in items]
            result["selected"] = [k for k, item in enumerate(items) if "selected" in states(item)]
        return result

    def check_choice(self, ref, info, indices, before):
        if not info.selection or (indices and indices[-1] >= len(before["items"])):
            raise AppError(4, "控件不支持选择、项目数已改变或索引越界")
        if len(indices) > 1 and "multiselectable" not in states(info):
            raise AppError(4, "列表不支持多选")
        items = choice_items(self.tree, ref, info)
        if [i.name for i in items] != before["items"] or any(
            "enabled" not in states(items[j]) for j in indices
        ):
            raise AppError(4, "待选项目已改变或不可用")
        if (
            self.role == "list"
            and [j for j, item in enumerate(items) if "selected" in states(item)] != before["selected"]
        ):
            raise AppError(4, "选择前列表选中项已改变")

    def prepare(self, action, target, before):
        ref, info = self.locate()
        flags = states(info)
        if not {"enabled", "showing"} <= flags:
            raise AppError(4, "控件未显示或不可用")
        if action in ("click", "toggle", "open-child"):
            if action == "toggle":
                if before["checked"] is None or (self.role == "radio button" and not target):
                    raise AppError(4, "勾选状态不明确或无法单独取消单选按钮")
                if ("checked" in flags) != before["checked"] or "indeterminate" in flags:
                    raise AppError(4, "勾选状态已改变")
            click = click_action(info, self.tree.actions(ref))
            if action == "open-child" or (self.role == "push button" and _ellipsis(self.name)):
                return self.open_child
            return lambda: self.tree.invoke(ref, click)
        if action == "input":
            if not info.text or "editable" not in flags:
                raise AppError(4, "控件不支持编辑文本")
            if self.tree.read_text(ref) != before["text"]:
                raise AppError(4, "写入前文本已改变")
            return lambda: self.tree.set_text(ref, target)
        self.check_choice(ref, info, target, before)

        def select():
            lib, vm = self.tree.lib, self.tree.vm
            if self.role == "list" and before["selected"]:
                lib.clearAccessibleSelectionFromContext(vm, ref)
            for index in target:
                with self.tree.temporary_refs():
                    current, box = self.locate()
                    if (
                        not {"showing", "enabled"} <= states(box)
                        or not box.selection
                        or box.count != before["count"]
                    ):
                        raise AppError(4, "选择期间目标已变化")
                    if self.role != "combo box":
                        item = self.tree.info(self.tree.child(current, index))
                        if item.name != before["items"][index] or "enabled" not in states(item):
                            raise AppError(4, "选择期间项目已变化")
                    self.guard(True)
                    lib.addAccessibleSelectionFromContext(vm, ref, index)

        return select

    def open_child(self):
        # Synchronous JAB invocation blocks the entire bridge inside a modal dialog.
        # Ask Swing to focus the exact button, then post Space to this HWND only.
        t, desk = self.tree, self.desk
        if not t.lib.requestFocus(t.vm, self.ref):
            raise AppError(4, "子窗口按钮未接受焦点")
        _wait(3, lambda: "focused" in states(t.info(self.ref)), "子窗口按钮获得焦点")
        if not {"focused", "showing", "enabled"} <= states(self.locate()[1]):
            raise AppError(4, "子窗口按钮状态已变")
        self.guard(True)
        gui = desk._win.gui
        gui.PostMessage(desk.hwnd, 0x100, 32, 0x390001)
        gui.PostMessage(desk.hwnd, 0x101, 32, 0xC0390001)

        def opened():
            rows = self._windows()
            if desk._bound not in rows:
                raise AppError(4, "打开子对话框时父窗口已改变")
            child = _one([w for w in rows if w["owner"] == desk.hwnd], "新子对话框", True)
            if not child:
                return False
            if (
                child["pid"] != desk.pid
                or child["exe"] != desk._bound["exe"]
                or child["kind"] != "dialog"
            ):
                raise AppError(4, "子对话框归属或类型不符")
            return gui.GetForegroundWindow() == child["hwnd"] and gui.IsWindowEnabled(child["hwnd"])

        _wait(6, opened, "目标子对话框出现并获得前台")

    def after_click(self):
        rows = self._windows()
        desk = self.desk
        gui = desk._win.gui
        if desk._bound not in rows:
            if gui.IsWindowVisible(desk.hwnd) or any(r["hwnd"] == desk.hwnd for r in rows):
                raise AppError(4, "点击后窗口身份已改变")
            return {"closed": True, "foreground": gui.GetForegroundWindow()}
        children = [r for r in rows if r["owner"] == desk.hwnd]
        if children:
            child = _one(children, "点击后出现的子窗口")
            if child["pid"] != desk.pid or child["exe"] != desk._bound["exe"]:
                raise AppError(4, "点击后子窗口进程不符")
            return {"child": child, "foreground": gui.GetForegroundWindow()}
        state = self.read(*self.locate())
        self.guard(True)
        return state


@_checked
def act(row, action, path, name, role, value=None):
    """Require foreground for writes. A click reports observations, never business success."""
    request = _request(action, path, name, role, value)
    desk = desktop(row)
    if not isinstance(desk, Swing):
        raise AppError(4, "此操作需要 JAB 窗口")
    owners = _owners(row)
    with desk._tree() as tree:
        control = _Control(desk, tree, owners, path, name, role)
        control.guard(action != "inspect")
        control.ref, info = control.locate()
        before = control.read(control.ref, info)
        control.guard(action != "inspect")
        result = dict(action=action, hwnd=desk.hwnd, before=before, performed=False, verified=True)
        field, target = request or (None, None)
        if action == "inspect" or (field in before and before[field] == target):
            return dict(result, after=before)
        perform = control.prepare(action, target, before)
        control.guard(True)

        def readback():
            with tree.temporary_refs():
                after = control.read(*control.locate())
                control.guard(True)
                if action == "select" and after["items"] != before["items"]:
                    raise AppError(4, "选择后列表或页签项目已改变")
                return after if after.get(field) == target else None

        try:
            perform()
            result["performed"] = True
            if action in ("click", "open-child"):
                after = control.after_click()
                if action == "open-child" and after.get("child", {}).get("kind") != "dialog":
                    raise AppError(4, "未确认目标子对话框")
                result.update(after=after, verified=action == "open-child")
            else:
                result["after"] = _wait(desk.timeout, readback, f"{action} 控件状态回读一致")
            return result
        except Exception as exc:
            raise AppError(4, f"{action} 结果未知，请先核对界面，勿重复操作，{exc}") from exc


def _ellipsis(name):
    return name.split("\t")[0].rstrip().endswith(("...", "…"))


def _menu_children(tree, ref, info):
    if not 0 <= info.count <= 5000:
        raise AppError(4, "菜单项数异常")
    for j in range(info.count):
        child = tree.child(ref, j)
        item = tree.info(child)
        if item.role == "popup menu" and info.role == "menu":
            yield from _menu_children(tree, child, item)
        else:
            yield child, item


def _resolve_menu(tree, labels):
    candidates = [(r, i) for _, r, i in tree.walk(items=False) if i.role == "menu"]
    resolved = []
    for depth, label in enumerate(labels):
        leaf = depth == len(labels) - 1
        roles = ("menu item", "check box menu item", "radio button menu item") if leaf else ("menu",)
        ref, info = _one(
            [(r, i) for r, i in candidates if i.role in roles and _matches(i.name, (label,))],
            f"第 {depth + 1} 级菜单 {label!r}",
        )
        if "enabled" not in states(info) or (depth == 0 and "showing" not in states(info)):
            raise AppError(4, f"菜单不可用 {info.name}")
        resolved.append((ref, info))
        if not leaf:
            candidates = list(_menu_children(tree, ref, info))
    return resolved


@_checked
def menu(row, path):
    """Invoke a unique leaf once. The caller decides what the resulting window means."""
    if (
        not isinstance(path, list)
        or not 2 <= len(path) <= 30
        or any(not isinstance(name, str) or not _norm(name) or "\0" in name for name in path)
    ):
        raise AppError(2, "菜单路径需要至少两级非空字符串数组")
    desk = desktop(row)
    if not isinstance(desk, Swing):
        raise AppError(4, "逐级菜单需要 JAB 窗口")
    guard = _WindowGuard(desk, _owners(row))
    with desk._tree() as tree:
        guard.guard(True)
        resolved = _resolve_menu(tree, path)
        ref, info = resolved[-1]
        action = click_action(info, tree.actions(ref))
        current = _resolve_menu(tree, path)
        for (old, a), (new, b) in zip(resolved, current, strict=True):
            if a.name != b.name or a.role != b.role or not tree.lib.isSameObject(tree.vm, old, new):
                raise AppError(4, "菜单路径上的控件已被替换")
        before = {w["hwnd"] for w in windows()}

        def observe():
            rows = guard._windows()
            opened = [w for w in rows if w["hwnd"] not in before and w["pid"] == row["pid"]]
            if _ellipsis(info.name) and not opened and row in rows:
                return None
            children = [w for w in opened if w["owner"] == row["hwnd"]]
            after = dict(foreground=desk._win.gui.GetForegroundWindow(), opened=opened)
            if children:
                child = _one(children, "新出现的菜单子窗口")
                if child["exe"] != row["exe"]:
                    raise AppError(4, "菜单子窗口进程不符")
                after["child"] = child
            return after

        guard.guard(True)
        try:
            tree.invoke(ref, action)
            after = _wait(desk.timeout, observe, "菜单打开新窗口")
            return dict(
                action="menu",
                hwnd=desk.hwnd,
                path=[i.name for _, i in resolved],
                before=row,
                after=after,
                performed=True,
                verified=False,
            )
        except Exception as exc:
            raise AppError(4, f"菜单执行结果未知，请核对窗口，勿重复操作，{exc}") from exc


_BUTTONS = {
    "ok": ("确定", "OK"),
    "cancel": ("取消", "Cancel"),
    "reset": ("重置", "复位", "Reset"),
    "continue": ("继续", "Continue"),
    "paste": ("粘贴", "Paste"),
}
_IDENTITY = {"path", "name", "role"}


def _transfer(row, params):
    roles = {"source": "list", "target": "list", "button": "push button"}
    if params.keys() != roles.keys():
        raise AppError(2, "transfer 需要 source、target 和 button 三个控件")
    for key, role in roles.items():
        data = params[key]
        if not isinstance(data, dict) or data.keys() != _IDENTITY or data["role"] != role:
            raise AppError(2, f"{key} 需要指定 path、name 和角色 {role}")
        _request("inspect", **data, value=None)
    if params["source"]["path"] == params["target"]["path"]:
        raise AppError(2, "源列表和目标列表必须不同")
    if _ellipsis(params["button"]["name"]):
        raise AppError(2, "移入按钮不可是子对话框入口")
    desk = desktop(row)
    if not isinstance(desk, Swing):
        raise AppError(4, "列表移入需要 JAB 窗口")
    owners = _owners(row)
    with desk._tree() as tree:
        controls = {k: _Control(desk, tree, owners, **v) for k, v in params.items()}
        button = controls["button"]
        button.guard(True)
        before = {}
        for key, control in controls.items():
            control.ref, info = control.locate()
            if not {"enabled", "showing"} <= states(info):
                raise AppError(4, f"{key} 未显示或不可用")
            before[key] = control.read(control.ref, info)
        source, target = before["source"], before["target"]
        moved = [source["items"][j] for j in source["selected"]]
        if not moved or any(not name.strip() for name in moved):
            raise AppError(4, "需要先在源列表选中有名称的项目")
        if tree.lib.isSameObject(tree.vm, controls["source"].ref, controls["target"].ref):
            raise AppError(4, "源和目标指向同一列表")
        expected = Counter(target["items"]) + Counter(moved)
        original = Counter(source["items"])

        def lists():
            with tree.temporary_refs():
                values = {}
                for key in ("source", "target"):
                    control = controls[key]
                    ref, info = control.locate()
                    if "showing" not in states(info):
                        raise AppError(4, "移入列表已隐藏")
                    values[key] = control.read(ref, info)
                button.guard(True)
                return values

        def transferred():
            after = lists()
            if Counter(after["target"]["items"]) == expected and Counter(after["source"]["items"]) in (
                original,
                original - Counter(moved),
            ):
                return after

        current = lists()
        if any(current[k] != before[k] for k in current):
            raise AppError(4, "移入前列表发生变化")
        perform = button.prepare("click", None, before["button"])
        button.guard(True)
        try:
            perform()
            after = _wait(desk.timeout, transferred, "源和目标列表与移入项一致")
        except Exception as exc:
            raise AppError(4, f"移入结果未知，请核对列表，勿重复操作，{exc}") from exc
        return dict(
            action="transfer",
            hwnd=desk.hwnd,
            before=before,
            after=after,
            moved=moved,
            performed=True,
            verified=True,
        )


@_checked
def dialog(row, action, params):
    """One explicitly chosen dialog action. No procedure setup, reset or submit is implied."""
    if not isinstance(params, dict):
        raise AppError(2, "对话框参数需要 JSON 对象")
    if row["kind"] != "dialog":
        raise AppError(4, "目标不是对话框")
    if action == "inspect" and not params:
        return inspect_popup(row, include_controls=True)
    if action == "transfer":
        return _transfer(row, params)
    if action in _BUTTONS and params.keys() <= {"name"}:
        if "name" in params and not isinstance(params["name"], str):
            raise AppError(2, "name 需要按钮名称字符串")
        info = inspect_popup(row)
        button = _one(
            [
                b
                for b in info["buttons"]
                if _matches(b["name"], _BUTTONS[action])
                and ("name" not in params or params["name"] == b["name"])
            ],
            f"{action} 按钮",
        )
        if "path" not in button:
            raise AppError(4, "通用对话框写入需要 JAB 窗口")
        result = act(row, "click", button["path"], button["name"], button["role"])
        return dict(result, action=action)
    if action in ("click", "open-child", "toggle", "input", "select"):
        required = _IDENTITY if action in ("click", "open-child") else _IDENTITY | {"value"}
        if params.keys() == required:
            if action == "toggle" and type(params["value"]) is bool:
                params = dict(params, value="true" if params["value"] else "false")
            if action == "select" and type(params["value"]) is int:
                params = dict(params, value=[params["value"]])
            return act(row, action, **params)
    raise AppError(2, f"对话框动作或参数不匹配 {action!r}")
