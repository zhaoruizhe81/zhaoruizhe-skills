"""Explicit Windows session operations. Never infer IBM routing from focus."""

import os
import subprocess
from pathlib import Path

from .bridge import call
from .desktop import _checked, _one, _wait, native, resolve_exe, windows
from .errors import AppError
from .swing import desktop, java_env
from .viewer_identity import matches_viewer


@_checked
def spawn(exe=None, source=None):
    native().check_session()
    before = windows()
    path = resolve_exe(exe, before)
    if not path:
        raise AppError(3, "未找到 SPSS 安装")
    args = [path] + ([str(source)] if source else [])
    proc = subprocess.Popen(args, cwd=str(Path(path).parent), env=java_env(path))

    def ready():
        rows = [w for w in windows() if w["pid"] == proc.pid and w not in before]
        if proc.poll() is not None:
            raise AppError(4, f"新进程 {proc.pid} 已退出，请用 instances 核对")
        dialogs = [w for w in rows if w["kind"] == "dialog"]
        if any(w["class_name"] != "SunAwtWindow" or w["title"] for w in dialogs):
            raise AppError(4, f"新进程 {proc.pid} 出现弹窗，请用 windows --pid {proc.pid} 检查")
        if dialogs:
            return None
        editors = [
            w
            for w in rows
            if w["kind"] == "editor"
            and Path(w["exe"]) == Path(path)
            and (not source or source.name.casefold() in w["title"].casefold())
        ]
        return _one(editors, "新实例编辑器", True)

    return _wait(60, ready, f"进程 {proc.pid} 的独立编辑器")


@_checked
def window(row, action, title=None):
    desk = desktop(row)
    desk._win.check_session()
    gui = desk._win.gui
    h = row["hwnd"]
    if row not in windows():
        raise AppError(4, "窗口身份已变")
    if action == "close":
        if title != row["title"] or row["kind"] not in ("editor", "viewer", "syntax"):
            raise AppError(4, "关闭文档需要 --title 精确匹配窗口标题")
        desk._guard(False)
        gui.PostMessage(h, 0x10, 0, 0)

        def closed():
            rows = windows()
            if not any(w["hwnd"] == h for w in rows):
                return dict(closed=True, hwnd=h)
            children = [w for w in rows if w["owner"] == h and w["pid"] == row["pid"]]
            if children:
                return dict(closed=False, children=children)

        return _wait(8, closed, "文档关闭或出现提示，勿重发关闭请求")
    cmd = {"maximize": 3, "minimize": 6, "restore": 9}[action]
    gui.ShowWindow(h, cmd)

    def changed():
        if row not in windows():
            raise AppError(4, "目标窗口已变化")
        state = gui.GetWindowPlacement(h)[1]
        if state in {"maximize": (3,), "minimize": (2, 6, 7), "restore": (1, 3, 9)}[action]:
            return dict(hwnd=h, show_command=state)

    return _wait(5, changed, "窗口状态变化")


def rebind(run, row):
    s = run.s
    if s.get("edit_state") not in (None, "saved", "clean") or s.get("dialog"):
        raise AppError(4, "存在未保存修改或对话框，请先核对原现场")
    run.check_files()
    if any(w["kind"] == "dialog" and w["exe"] == row["exe"] for w in windows()):
        raise AppError(4, "请先处理同一安装的弹窗")
    doc = call(row["exe"], "identify")
    rows = windows()
    if (
        not doc["visible"]
        or doc["modified"]
        or not doc["dataset"]
        or not doc["path"]
        or Path(doc["path"]) != Path(s["work"])
        or not os.path.samefile(doc["path"], s["work"])
        or [w for w in rows if w["kind"] == "editor" and w["title"] == doc["title"]] != [row]
        or any(w["kind"] == "dialog" and w["pid"] == row["pid"] for w in rows)
        or (doc["rows"], doc["columns"]) != (s["metadata"]["rows"], s["metadata"]["columns"])
    ):
        raise AppError(4, "IBM 所连的工作文件、编辑器或修改状态不符")
    bound = {k: doc[k] for k in ("path", "dataset", "rows", "columns")}
    viewers = [w for w in rows if w["kind"] == "viewer" and matches_viewer(w["title"], s["output"])]
    if s.get("viewer_protocol") and "baseline" in s:
        run.bound_viewer(rows)
    if viewers:
        if len(viewers) != 1 or viewers[0]["pid"] != row["pid"]:
            raise AppError(4, "原查看器身份不明确")
        items = call(row["exe"], "list", **bound, clean=True, output=s["output"])["items"]
        baseline = s.get("baseline", [])
        if items[: len(baseline)] != baseline:
            raise AppError(4, "查看器基线不符")
    elif (
        s["submission"] != "pending"
        or s.get("snapshot")
        or s.get("delivery")
        or ("baseline" in s and any(w == s.get("editor") for w in rows))
        or any(i["kind"] != "root" for i in s.get("baseline", []))
    ):
        raise AppError(4, "缺少原查看器，保留断点和已有输出")
    else:
        s.pop("baseline", None)
        s.pop("selection", None)
    from .workflow import status_labels

    s.update(
        editor=row,
        document=bound,
        status_labels=status_labels(row),
        backend=desktop(row).inspect()["source"],
    )
    run.record("rebound", pid=row["pid"], hwnd=row["hwnd"])
    return dict(run.summary(), needs_prepare="baseline" not in s)
