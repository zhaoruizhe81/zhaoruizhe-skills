"""Bound SPSS desktop operations. All input is directed to UIA patterns."""

from __future__ import annotations

import re
import subprocess
import sys
import time
from contextlib import contextmanager
from functools import wraps
from importlib import metadata
from io import BytesIO
from pathlib import Path
from threading import Event

from .errors import AppError, NotDispatched
from .win32desktop import bitness, native, resolve_exe


def _checked(fn):
    @wraps(fn)
    def call(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except AppError:
            raise
        except Exception as e:
            code = 3 if isinstance(e, ImportError) or fn.__name__ in ("windows", "launch") else 4
            raise AppError(code, f"{fn.__name__} 失败，{type(e).__name__} {e}") from e

    return call


def _wait(timeout, probe, expected):
    deadline = time.monotonic() + timeout
    pause, event = 0.04, Event()
    while True:
        result = probe()
        if result:
            return result
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise AppError(4, f"等待超时，期望{expected}")
        event.wait(min(remaining, pause))
        pause = min(0.35, pause * 1.5)


@_checked
def windows() -> list[dict]:
    return native().windows()


def _uia(hwnd):
    from pywinauto.controls.uiawrapper import UIAWrapper
    from pywinauto.uia_element_info import UIAElementInfo

    return UIAWrapper(UIAElementInfo(hwnd))


def doctor(exe=None) -> dict:
    notes = []
    info = dict(
        exe=None,
        interactive=False,
        windows=[],
        version=None,
        bitness=None,
        language=None,
        dpi=None,
        scale_percent=None,
        diagnostics=notes,
        platform=sys.platform,
        dependencies={},
        status="unavailable",
        uia=False,
    )
    for package in ("pywin32", "pywinauto", "Pillow"):
        try:
            info["dependencies"][package] = metadata.version(package)
        except metadata.PackageNotFoundError:
            info["dependencies"][package] = None
    try:
        win = native()
    except AppError as e:
        notes.append(str(e))
        return info
    try:
        win.check_session()
        info["interactive"] = True
    except Exception as e:
        notes.append(str(e))
    try:
        info["windows"] = windows()
        info["exe"] = resolve_exe(exe, info["windows"])
    except Exception as e:
        notes.append(str(e))
    rows, path = info["windows"], info["exe"]
    editor = next((r for r in rows if r["kind"] == "editor"), None)
    if editor:
        info["language"] = "zh" if "数据编辑器" in editor["title"] else "en"
    if any(r["kind"] == "dialog" and re.search("license|许可|授权", r["title"], re.I) for r in rows):
        info["status"] = "license_dialog"
    elif rows:
        info["status"] = "running" if editor else "no_editor"
    else:
        info["status"] = "not_running" if path else "not_found"
    if path:
        home = Path(path).parent
        info["ibm_python"] = (home / "statisticspython3.bat").is_file()
        info["jab_dll"] = [str(p) for p in (home / "JRE" / "bin").glob("WindowsAccessBridge*.dll")]
        for key, read in (("version", win.version), ("bitness", bitness)):
            try:
                info[key] = read(path)
            except Exception as e:
                notes.append(f"{key} 读取失败，{e}")
    try:
        info["dpi"] = win.dpi(editor["hwnd"] if editor else None)
        if info["dpi"]:
            info["scale_percent"] = round(info["dpi"] * 100 / 96)
    except Exception as e:
        notes.append(f"DPI 读取失败，{e}")
    if info["interactive"]:
        try:
            hwnd = editor["hwnd"] if editor else win.gui.GetDesktopWindow()
            info["uia"] = _uia(hwnd).element_info.handle == hwnd
        except Exception as e:
            notes.append(f"UIA 连接失败，{e}")
    return info


def _one(items, label, optional=False):
    if len(items) == 1:
        return items[0]
    if optional and not items:
        return None
    raise AppError(4, f"需要唯一的{label}，实际找到 {len(items)} 个")


@_checked
def launch(exe=None, timeout=60, *, source=None) -> dict:
    win = native()
    win.check_session()
    before = windows()
    path = resolve_exe(exe, before)
    pid = None
    if not before:
        if not path:
            raise AppError(3, "未找到 SPSS 安装，请指定 --exe")
        from .swing import java_env

        args = [path, str(source)] if source else [path]
        pid = subprocess.Popen(args, cwd=str(Path(path).parent), env=java_env(path)).pid
    else:
        if source:
            raise AppError(4, "启动期间已有其他 SPSS 实例，请重新确认窗口")
        existing = _one(
            [r for r in before if r["kind"] == "editor"], "已有数据编辑器，请检查弹窗或指定 --hwnd"
        )
        if exe and Path(path) != Path(existing["exe"]):
            raise AppError(4, "已有数据编辑器与指定安装路径不符")

    def ready():
        rows = windows()
        if any(r["kind"] == "dialog" for r in rows):
            raise AppError(4, f"存在阻塞弹窗，{[r['title'] for r in rows if r['kind'] == 'dialog']}")
        editor = _one([r for r in rows if r["kind"] == "editor"], "数据编辑器，请指定 --hwnd", True)
        if not editor:
            return False
        if source and source.name.casefold() not in editor["title"].casefold():
            return False
        if (pid is not None and editor["pid"] != pid) or (pid is None and editor != existing):
            raise AppError(4, "编辑器身份与启动时不符，请检查 windows 并指定 --hwnd")
        if win.gui.IsWindowEnabled(editor["hwnd"]) and not win.gui.IsIconic(editor["hwnd"]):
            root = _uia(editor["hwnd"])
            # A Java editor may expose its children only through the access bridge.
            if (
                root.element_info.process_id == editor["pid"]
                and root.element_info.handle == editor["hwnd"]
                and root.is_enabled()
                and root.is_visible()
            ):
                return editor
        return False

    return _wait(timeout, ready, "可见且可操作的数据编辑器")


def _norm(text):
    text = re.sub(r"[（(]&?[a-zA-Z][)）]", "", text.split("\t")[0])
    return re.sub(r"[\s&]", "", text).rstrip(".…:：").casefold()


_FREQ = ("Frequencies", "频率", "频数")
_PATH = [("Analyze", "分析"), ("Descriptive Statistics", "描述统计"), _FREQ]
_TABS = {"data": ("Data View", "数据视图"), "variables": ("Variable View", "变量视图")}
_TARGET = ("Variable(s)", "Variables", "变量")
_DISPLAY = ("Display frequency tables", "显示频率表", "显示频数表")
_MOVE = ("Move right", "Move to right", "Add", "移入", "向右移动", "添加", "→", ">", "▶")


def _matches(text, labels):
    return _norm(text) in {_norm(label) for label in labels}


def _find(root, role, labels, optional=False):
    hits = [
        c
        for c in root.descendants(control_type=role)
        if c.is_visible() and _matches(c.element_info.name, labels)
    ]
    if any(c.element_info.process_id != root.element_info.process_id for c in hits):
        raise AppError(4, f"{role} {labels} 进程归属不符")
    return _one(hits, f"{role} {labels}", optional)


def _label(ctrl):
    if ctrl.element_info.name:
        return ctrl.element_info.name
    label = ctrl.element_info.element.CurrentLabeledBy
    return label.CurrentName if label else ""


def _lists(root):
    lists = [c for c in root.descendants(control_type="List") if c.is_visible()]
    if len(lists) != 2:
        raise AppError(4, f"期望源和目标两个 UIA 列表，实际 {len(lists)} 个")
    if any(c.element_info.process_id != root.element_info.process_id for c in lists):
        raise AppError(4, "变量列表进程归属不符")
    target = _one([c for c in lists if _matches(_label(c), _TARGET)], "变量目标列表")
    return next(c for c in lists if c is not target), target


def _variable(text):
    # SPSS can show a label followed by the bracketed variable name.
    m = re.fullmatch(r"(?:.*\[([^\[\]\s]+)\]|([^\[\]\s]+))", text.strip())
    if not m:
        raise AppError(4, f"不能从列表项确认变量名 {text!r}")
    return m[1] or m[2]


def _items(box, *, target=False):
    out = {}
    # iter_children propagates COM read failures instead of returning an empty list.
    for item in box.iter_children():
        role = item.element_info.control_type
        if role == "ScrollBar":
            if target and item.is_visible() and item.is_enabled():
                raise AppError(4, "目标列表可滚动，无法确认完整变量集合")
            continue
        if role != "ListItem" or item.element_info.process_id != box.element_info.process_id:
            raise AppError(4, f"变量列表含无法确认的项目 {role}")
        name = _variable(item.element_info.name)
        if name.casefold() in out:
            raise AppError(4, f"变量列表中 {name} 重名")
        out[name.casefold()] = (name, item)
    return out


def _target_names(box):
    return [name for name, _ in _items(box, target=True).values()]


def _keys(names):
    keys = [n.casefold() for n in names]
    if not keys or any(not n.strip() for n in keys) or len(set(keys)) != len(keys):
        raise AppError(4, "变量名必须非空且无重复")
    return keys


def _client_png(gui, hwnd, guard):
    from PIL import ImageGrab

    rect = gui.GetClientRect(hwnd)
    with ImageGrab.grab(window=hwnd) as image:
        guard()
        if gui.GetClientRect(hwnd) != rect or image.size != rect[2:]:
            raise AppError(4, "截图期间窗口大小改变或客户区不完整")
        if not any(a != b for a, b in image.convert("RGB").getextrema()):
            raise AppError(4, "窗口截图为空白")
        data = BytesIO()
        image.save(data, "PNG")
        return data.getvalue()


class Desktop:
    @_checked
    def __init__(self, hwnd: int, pid: int, timeout=15):
        self.hwnd, self.pid, self.timeout = hwnd, pid, timeout
        self._win = native()
        self._submitted = False
        rows = windows()
        self._bound = _one(
            [r for r in rows if r["hwnd"] == hwnd and r["pid"] == pid], "绑定的 SPSS 窗口"
        )
        self._parent = next(
            (
                r
                for r in rows
                if r["hwnd"] == self._bound["owner"] and r["pid"] == pid and r["kind"] == "editor"
            ),
            None,
        )

    def _guard(self, active=True, menu=False):
        self._win.check_session()
        rows = windows()
        if self._bound not in rows or (self._parent and self._parent not in rows):
            raise AppError(4, "目标已关闭或进程、标题、所属窗口发生变化")
        gui = self._win.gui
        popups = [
            r
            for r in rows
            if r["owner"] == self.hwnd
            or (r["pid"] == self.pid and r["kind"] == "dialog" and not r["owner"] and r != self._bound)
        ]
        allowed = [
            r for r in popups if menu and r["pid"] == self.pid and r.get("class_name") == "#32768"
        ]
        if any(r not in allowed for r in popups) or not gui.IsWindowEnabled(self.hwnd):
            raise AppError(4, f"窗口被阻塞，请检查弹窗 {[r['title'] for r in popups]}")
        if gui.IsIconic(self.hwnd):
            raise AppError(4, "目标已最小化，请还原窗口")
        if active and gui.GetForegroundWindow() != self.hwnd:
            raise AppError(4, "前台窗口变化，已停止输入")
        return allowed

    def _root(self):
        root = _uia(self.hwnd)
        if root.element_info.handle != self.hwnd or root.element_info.process_id != self.pid:
            raise AppError(4, "UIA 窗口与绑定目标不符")
        return root

    def _prepare_action(self, ctrl, pattern, *, menu=False):
        if ctrl.element_info.process_id != self.pid or not ctrl.is_enabled() or not ctrl.is_visible():
            raise AppError(4, f"控件不可用或归属不符 {ctrl.element_info.name!r}")
        invoke = getattr(ctrl, pattern)
        self._guard(menu=menu)
        return invoke

    def _act(self, ctrl, pattern, *, menu=False):
        self._prepare_action(ctrl, pattern, menu=menu)()

    @_checked
    def focus(self) -> None:
        self._guard(False)
        gui = self._win.gui
        if gui.GetForegroundWindow() != self.hwnd:
            gui.SetForegroundWindow(self.hwnd)
            _wait(self.timeout, lambda: gui.GetForegroundWindow() == self.hwnd, "目标窗口获得焦点")
        self._guard()

    @_checked
    def inspect(self) -> dict:
        if self._bound not in windows():
            raise AppError(4, "绑定窗口已改变")
        root = self._root()
        return dict(
            self._bound,
            source="UIA",
            active=self._win.gui.GetForegroundWindow() == self.hwnd,
            enabled=root.is_enabled(),
            framework=root.element_info.framework_id,
            automation_id=root.element_info.automation_id,
            role=root.element_info.control_type,
        )

    @_checked
    def tree(self) -> list:
        self.inspect()
        result = []

        def visit(ctrl, parent):
            e = ctrl.element_info
            index = len(result)
            actions = []
            for pattern in ("invoke", "expand_collapse", "selection_item", "toggle"):
                try:
                    if getattr(ctrl, "iface_" + pattern):
                        actions.append(pattern)
                except Exception:
                    pass  # Diagnostics only. Unsupported patterns are normal.
            result.append(
                dict(
                    source="UIA",
                    parent=parent,
                    role=e.control_type,
                    name=e.name,
                    automation_id=e.automation_id,
                    enabled=e.enabled,
                    visible=e.visible,
                    actions=actions,
                )
            )
            node = result[-1]
            if e.visible and e.control_type in ("Edit", "Document", "Text"):
                if e.control_type == "Text":
                    node["text"] = getattr(e, "rich_text", "") or e.name
                elif not getattr(getattr(e, "element", None), "CurrentIsPassword", False):
                    try:
                        if e.control_type == "Edit":
                            node["text"] = ctrl.get_value()
                            node["read_only"] = bool(
                                getattr(getattr(ctrl, "iface_value", None), "CurrentIsReadOnly", False)
                            )
                        else:
                            node["text"] = e.rich_text
                    except Exception:
                        node["text_error"] = "UIA 无法回读文本"
            if e.control_type in ("CheckBox", "RadioButton", "ListItem", "TabItem") and e.visible:
                try:
                    if e.control_type == "CheckBox":
                        node["checked"] = ctrl.get_toggle_state()
                    else:
                        node["selected"] = ctrl.is_selected()
                except Exception:
                    node["state_error"] = "UIA 无法回读选项状态"
            for child in ctrl.iter_children():
                if len(result) >= 1000:
                    result[0]["truncated"] = True
                    break
                visit(child, index)

        visit(self._root(), None)
        return result

    @_checked
    def menus(self) -> list:
        self.inspect()
        return [
            dict(
                source="UIA",
                name=c.element_info.name,
                automation_id=c.element_info.automation_id,
                enabled=c.is_enabled(),
                verified=False,
            )
            for c in self._root().descendants(control_type="MenuItem")
            if c.is_visible()
        ]

    @_checked
    def capture(self, path: Path) -> None:
        self.focus()
        raw = _client_png(self._win.gui, self.hwnd, self._guard)
        with path.open("xb") as f:
            f.write(raw)

    def _editor(self):
        if self._bound["kind"] != "editor":
            raise AppError(4, "需要数据编辑器")
        self.focus()

    @_checked
    def view(self, kind) -> None:
        if kind not in _TABS:
            raise AppError(4, f"未知视图 {kind}")
        self._editor()

        def tab():
            self._guard()
            return _find(self._root(), "TabItem", _TABS[kind])

        control = tab()
        if not control.is_selected():
            self._act(control, "select")
            _wait(self.timeout, lambda: tab().is_selected(), f"{kind} 视图已选中")

    @_checked
    def open_frequencies(self) -> dict:
        self._editor()
        before = {r["hwnd"] for r in windows()}
        self._open_menu()
        return self._wait_dialog(before)

    def _open_menu(self):
        for index, labels in enumerate(_PATH):

            def menu_item(labels=labels):
                popups = self._guard(menu=True)
                roots = [_uia(r["hwnd"]) for r in popups] or [self._root()]
                hits = [_find(root, "MenuItem", labels, True) for root in roots]
                return _one([m for m in hits if m is not None], str(labels), True)

            item = _wait(self.timeout, menu_item, f"可见菜单 {labels}")
            self._act(item, "expand" if index < 2 else "invoke", menu=True)

    def _wait_dialog(self, before):
        def opened():
            rows = windows()
            if self._bound not in rows:
                raise AppError(4, "打开频率对话框时编辑器已改变")
            children = [r for r in rows if r["owner"] == self.hwnd and r.get("class_name") != "#32768"]
            dialog = _one(children, "所属对话框", True)
            if not dialog:
                return False
            if (
                dialog["hwnd"] in before
                or dialog["pid"] != self.pid
                or dialog["kind"] != "dialog"
                or not _matches(dialog["title"], _FREQ)
            ):
                raise AppError(4, f"出现非预期窗口 {dialog['title']!r}")
            gui = self._win.gui
            if (
                gui.GetForegroundWindow() == dialog["hwnd"]
                and gui.IsWindowEnabled(dialog["hwnd"])
                and (dialog.get("class_name") == "SunAwtDialog" or not gui.IsWindowEnabled(self.hwnd))
            ):
                return dialog
            return False

        return _wait(self.timeout, opened, "目标编辑器所属的频率对话框")

    def _dialog(self, active=True):
        if (
            self._bound["kind"] != "dialog"
            or not self._parent
            or not _matches(self._bound["title"], _FREQ)
        ):
            raise AppError(4, "需要同一进程数据编辑器直接拥有的频率对话框")
        self._guard(active)
        if self._win.gui.IsWindowEnabled(self._parent["hwnd"]):
            raise AppError(4, "所属编辑器仍可操作，不能确认模态对话框")
        return self._root()

    def _prepare(self):
        if self._submitted:
            raise AppError(4, "已尝试提交，请先核对输出，禁止重复操作")
        self._dialog(False)
        self.focus()

    def _state(self, active):
        root = self._dialog(active)
        _, target = _lists(root)
        variables = _target_names(target)
        display = _find(root, "CheckBox", _DISPLAY).get_toggle_state()
        if display not in (0, 1):
            raise AppError(4, "显示频率表的勾选状态不确定")
        ok = _find(root, "Button", ("OK", "确定"))
        enabled = bool(ok.is_enabled())
        self._guard(active)
        return dict(
            variables=variables,
            display_tables=bool(display),
            ok_enabled=enabled,
            ready=bool(variables and display and enabled),
        ), ok

    @_checked
    def dialog_state(self) -> dict:
        return self._state(False)[0]

    @_checked
    def set_variables(self, names: list[str]) -> dict:
        keys = _keys(names)
        self._prepare()
        source, target = _lists(self._dialog())
        available = _items(source).keys() | _items(target, target=True).keys()
        missing = [n for n in keys if n not in available]
        if missing:
            raise AppError(4, f"找不到变量 {missing}，请检查列表是否显示变量名")
        self._act(_find(self._dialog(), "Button", ("Reset", "重置", "复位")), "invoke")

        def reset_done():
            source, target = _lists(self._dialog())
            return not _target_names(target) and set(keys) <= _items(source).keys()

        _wait(self.timeout, reset_done, "重置后目标列表为空且源列表包含指定变量")
        for index, key in enumerate(keys):
            source, _ = _lists(self._dialog())
            self._act(_items(source)[key][1], "select")

            def selected(index=index, key=key):
                source, target = _lists(self._dialog())
                if list(_items(target, target=True)) != keys[:index]:
                    raise AppError(4, "移入前目标变量意外变化")
                return [n for n, (_, item) in _items(source).items() if item.is_selected()] == [key]

            _wait(self.timeout, selected, f"仅选中源变量 {key}")
            self._act(_find(self._dialog(), "Button", _MOVE), "invoke")

            def transferred(index=index, key=key):
                source, target = _lists(self._dialog())
                return (
                    key not in _items(source) and list(_items(target, target=True)) == keys[: index + 1]
                )

            _wait(self.timeout, transferred, f"目标列表精确包含 {keys[: index + 1]}")

        if not self._state(True)[0]["display_tables"]:
            self._act(_find(self._dialog(), "CheckBox", _DISPLAY), "toggle")

        def ready():
            state, _ = self._state(True)
            return state if state["ready"] and _keys(state["variables"]) == keys else None

        return _wait(self.timeout, ready, f"目标变量为 {names}、显示频率表已勾选且确定按钮可用")

    def _closed(self):
        self._win.check_session()
        gui = self._win.gui
        rows = windows()
        if self._parent not in rows:
            raise AppError(4, "对话框所属编辑器已改变")
        if gui.IsWindowVisible(self.hwnd):
            if self._bound not in rows or any(r["owner"] == self.hwnd for r in rows):
                raise AppError(4, "对话框已变化或出现新弹窗")
            return False
        return gui.IsWindowEnabled(self._parent["hwnd"]) and not any(
            r["owner"] == self._parent["hwnd"] and r["kind"] == "dialog" for r in rows
        )

    @contextmanager
    def _submission(self):
        if self._submitted:
            raise AppError(4, "已尝试提交，请先核对输出，禁止重复操作")
        try:
            yield
        except Exception as e:
            if not self._submitted:
                raise NotDispatched(4, f"提交未派发，{e}") from e
            # Do not propagate a NotDispatched cause to the receipt after entering invoke.
            cause = None if isinstance(e, NotDispatched) else e
            raise AppError(4, f"submission_unknown，请核对新增输出，禁止重复提交，{e}") from cause

    @_checked
    def submit(self, names: list[str]) -> None:
        """Confirm once. Closure alone does not verify the resulting output."""
        with self._submission():
            keys = _keys(names)
            self._prepare()
            state, ok = self._state(True)
            if not state["ready"] or _keys(state["variables"]) != keys:
                raise AppError(4, f"提交前状态不符，期望 {names}，实际 {state}")
            invoke = self._prepare_action(ok, "invoke")
            self._submitted = True
            invoke()
            _wait(self.timeout, self._closed, "频率对话框关闭且所属编辑器解除阻塞")

    @_checked
    def cancel(self) -> None:
        self._prepare()
        self._act(_find(self._dialog(), "Button", ("Cancel", "取消")), "invoke")
        _wait(self.timeout, self._closed, "取消后对话框关闭且所属编辑器解除阻塞")
