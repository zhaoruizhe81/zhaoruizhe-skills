"""SPSS Swing actions. Resolve every target by role and accessible name."""

import os
from pathlib import Path

from .desktop import (
    _DISPLAY,
    _FREQ,
    _PATH,
    _TABS,
    _TARGET,
    Desktop,
    _checked,
    _keys,
    _matches,
    _one,
    _variable,
    _wait,
)
from .errors import AppError
from .jab import Tree


def java_env(exe):
    env = os.environ.copy()
    if (Path(exe).parent / "JRE/lib/ext/access-bridge-64.jar").is_file():
        option = "-Djavax.accessibility.assistive_technologies=com.sun.java.accessibility.AccessBridge"
        env["JAVA_TOOL_OPTIONS"] = (env.get("JAVA_TOOL_OPTIONS", "") + " " + option).strip()
    return env


def desktop(row):
    backend = Swing if row["class_name"].startswith("SunAwt") else Desktop
    obj = backend(row["hwnd"], row["pid"])
    if obj._bound != row:
        raise AppError(4, "窗口信息发生变化，请重新确认")
    return obj


def find(nodes, role, names):
    return _one(
        [(r, i) for _, r, i in nodes if i.role == role and _matches(i.name, names)], f"{role} {names}"
    )


def entries(tree, box):
    ref, info = box
    if not 0 <= info.count <= 5000:
        raise AppError(4, f"列表项数超出读取范围 {info.count}")
    with tree.temporary_refs():
        return [tree.info(tree.child(ref, i)) for i in range(info.count)]


def states(info):
    return {s.strip() for s in info.states.split(",")}


def choice_items(tree, ref, info):
    if info.role != "combo box":
        return entries(tree, (ref, info))
    # Swing exposes a popup (and optionally an editor) as the combo's children.
    with tree.temporary_refs():
        nodes = list(tree.walk(ref, items=False))
        lists = [(r, i) for _, r, i in nodes if i.role == "list"]
        if not lists and all(i.role in ("label", "list item") for _, _, i in nodes[1:]):
            return entries(tree, (ref, info))
        return entries(tree, _one(lists, "组合框选项列表"))


def describe(tree, path, ref, info):
    result = dict(
        source="JAB",
        path=list(path),
        name=info.name,
        role=info.role,
        states=info.states,
        count=info.count,
        selectable=bool(info.selection),
        actions=tree.actions(ref)[:8] if info.action else [],
        enabled="enabled" in states(info),
    )
    if info.description:
        result["description"] = info.description
    if info.role == "combo box" and "showing" in states(info):
        try:
            items = choice_items(tree, ref, info)
            result["items"] = [i.name for i in items]
            result["selected"] = [
                j
                for j in range(len(items))
                if tree.lib.isAccessibleChildSelectedFromContext(tree.vm, ref, j)
            ]
        except AppError as exc:
            result["state_error"] = str(exc)
    if info.text and info.role in ("text", "label", "paragraph", "alert", "editor pane"):
        try:
            result["text"] = tree.read_text(ref)
        except AppError as exc:
            result["text_error"] = str(exc)
    return result


def click_action(info, actions):
    if (
        len(actions) != 1
        or actions[0].casefold() not in ("click", "单击")
        or "enabled" not in states(info)
    ):
        raise AppError(4, f"控件不可单击 {info.name} {actions}")
    return actions[0]


class Swing(Desktop):
    def _tree(self):
        return Tree(self._bound["exe"], self.hwnd)

    def inspect(self):
        with self._tree() as t:
            info = t.info(t.root)
            return dict(self._bound, source="JAB", role=info.role, states=info.states)

    def tree(self):
        with self._tree() as t:
            return [describe(t, p, r, i) for p, r, i in t.walk()]

    def menus(self):
        paths = {}
        with self._tree() as t:
            for p, _, i in t.walk(menus=True, items=False):
                if i.role in ("menu", "menu item", "check box menu item", "radio button menu item"):
                    parent = p[:-1]
                    while parent and parent not in paths:
                        parent = parent[:-1]
                    paths[p] = [*paths.get(parent, []), i.name]
        return [dict(source="JAB", path=labels) for labels in paths.values()]

    def _prepare_click(self, tree, node):
        r, expected = node
        actual = tree.info(r)
        if expected.name != actual.name or expected.role != actual.role:
            raise AppError(4, "单击前控件身份已改变")
        if actual.role == "push button" and "showing" not in states(actual):
            raise AppError(4, "按钮未显示")
        action = click_action(actual, tree.actions(r))
        self._guard()
        return r, action

    def _click(self, tree, node):
        tree.invoke(*self._prepare_click(tree, node))

    def _open_menu(self):
        with self._tree() as t:
            ref, info = find(t.walk(items=False), "menu", _PATH[0])
            for role, labels in zip(("menu", "menu item"), _PATH[1:], strict=True):
                if "enabled" not in states(info):
                    raise AppError(4, f"菜单不可用 {info.name}")
                children = [t.child(ref, j) for j in range(info.count)]
                ref, info = find((((), r, t.info(r)) for r in children), role, labels)
            self._click(t, (ref, info))

    @_checked
    def view(self, kind):
        self._editor()
        with self._tree() as t:
            nodes = list(t.walk(items=False))
            path, ref, tab = _one(
                [
                    (p, r, i)
                    for p, r, i in nodes
                    if i.role == "page tab" and _matches(i.name, _TABS[kind])
                ],
                kind,
            )
            parent = next(r for p, r, i in nodes if p == path[:-1] and i.role == "page tab list")
            if "selected" not in tab.states:
                self._guard()
                t.lib.addAccessibleSelectionFromContext(t.vm, parent, tab.index)
                _wait(self.timeout, lambda: "selected" in t.info(ref).states, kind)
            self._guard()

    def _controls(self, t, active=True):
        # SPSS 27 keeps the data editor enabled while this dialog is open.
        if (
            not self._parent
            or not _matches(self._bound["title"], _FREQ)
            or t.info(t.root).role != "dialog"
        ):
            raise AppError(4, "无法确认编辑器和频率对话框的归属")
        self._guard(active)
        return [(p, r, i) for p, r, i in t.walk(items=False) if "showing" in states(i)]

    def _read(self, t, active=True):
        with t.temporary_refs():
            nodes = self._controls(t, active)
            names = [_variable(i.name) for i in entries(t, find(nodes, "list", _TARGET))]
            display = "checked" in states(find(nodes, "check box", _DISPLAY)[1])
            ok = "enabled" in states(find(nodes, "push button", ("OK", "确定"))[1])
        return dict(
            variables=names, display_tables=display, ok_enabled=ok, ready=bool(names and display and ok)
        )

    def dialog_state(self):
        with self._tree() as t:
            return self._read(t, False)

    @_checked
    def set_variables(self, names):
        self.focus()
        keys = _keys(names)
        with self._tree() as t:
            self._click(t, find(self._controls(t), "push button", ("重置", "Reset")))
            _wait(self.timeout, lambda: not self._read(t)["variables"], "清空目标变量")
            nodes = self._controls(t)
            box = find(nodes, "list", ("源变量", "Source Variables", "Source Variable List"))
            source = entries(t, box)
            indices = [
                _one([k for k, i in enumerate(source) if _variable(i.name).casefold() == key], key)
                for key in keys
            ]
            self._guard()
            t.lib.clearAccessibleSelectionFromContext(t.vm, box[0])
            for index in indices:
                self._guard()
                t.lib.addAccessibleSelectionFromContext(t.vm, box[0], index)
            selected = [k for k, i in enumerate(entries(t, box)) if "selected" in i.states]
            if selected != sorted(indices):
                raise AppError(4, f"源列表选中项不符 {selected}")
            self._click(
                t,
                find(
                    self._controls(t),
                    "push button",
                    (
                        "向变量添加箭头按钮",
                        "向变量：添加箭头按钮",
                        "Add arrow button to Variable(s):",
                        "Add",
                    ),
                ),
            )
            _wait(self.timeout, lambda: len(self._read(t)["variables"]) == len(keys), "目标变量回读")
            if not self._read(t)["display_tables"]:
                self._click(t, find(self._controls(t), "check box", _DISPLAY))
            return self._confirm(t, names)

    def _confirm(self, t, names):
        state = self._read(t)
        if not state["ready"] or sorted(_keys(state["variables"])) != sorted(_keys(names)):
            raise AppError(4, f"频率对话框与任务不符 {state}")
        return state

    @_checked
    def submit(self, names):
        with self._submission():
            self.focus()
            with self._tree() as t:
                self._confirm(t, names)
                button = find(self._controls(t), "push button", ("确定", "OK"))
                ref, action = self._prepare_click(t, button)
                self._submitted = True
                t.invoke(ref, action)
            _wait(self.timeout, self._closed, "频率对话框关闭且所属编辑器解除阻塞")

    @_checked
    def cancel(self):
        self.focus()
        with self._tree() as t:
            self._click(t, find(self._controls(t), "push button", ("取消", "Cancel")))
        _wait(self.timeout, self._closed, "关闭频率对话框")
