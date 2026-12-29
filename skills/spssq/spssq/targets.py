"""Select a live window and describe its owner chain without guessing by title."""

import hashlib
import json
import re

from .desktop import _checked, _norm, _one, _wait, windows
from .errors import AppError
from .swing import desktop


def instances(rows):
    groups = {}
    for r in rows:
        group = groups.setdefault(r["pid"], dict(pid=r["pid"], exe=r["exe"], windows=[]))
        group["windows"].append({k: r[k] for k in ("hwnd", "kind", "owner", "title")})
    return list(groups.values())


def chain(rows, row):
    owners = []
    seen = {row["hwnd"]}
    while row["owner"]:
        if row["owner"] in seen:
            raise AppError(4, "检测到循环窗口归属")
        seen.add(row["owner"])
        owners.append(row["owner"])
        row = _one(
            [
                r
                for r in rows
                if r["hwnd"] == row["owner"] and r["pid"] == row["pid"] and r["exe"] == row["exe"]
            ],
            "同一进程的父窗口",
        )
    return owners


def classification(title, messages, nested):
    text = "\n".join([title, *messages])
    for kind, pattern in (
        ("license", r"许可|授权|\b(?:licen[cs]e[ds]?|licensing|activation)\b"),
        (
            "overwrite",
            r"覆盖(?!率|范围|区间)|替换现有|已存在[\s\S]*替换|\boverwrite\b|\breplace (?:the )?existing\b|already exists[\s\S]*replace",
        ),
        (
            "unsaved",
            r"保存.*(?:更改|修改|变更|更动)|未保存|放弃.*更改|\b(?:save|discard) (?:the |your )?changes\b|\bunsaved\b",
        ),
        ("crash_report", r"发送.*报告|错误报告|\b(?:error|crash|send) report\b"),
        ("recovery", r"恢复会话|会话恢复|恢复文档|\brecover(?:y| session)\b"),
        ("error", r"错误|失败|\berrors?\b|\bfailed\b"),
        ("warning", r"警告|\bwarnings?\b"),
        ("confirmation", r"确认|\bconfirm(?:ation)?\b"),
    ):
        if kind == "error":
            # These are statistical terms, frequently displayed as dialog labels.
            text = re.sub(
                r"\b(?:standard|sampling|squared|type (?:i{1,2}|[12])) errors?\b|\berror bars?\b|(?:[一二12ⅠⅡ]类|标准)错误",
                "",
                text,
                flags=re.I,
            )
        if re.search(pattern, text, re.I):
            return kind
    if nested:
        return "subdialog"
    if _norm(title) in ("频率", "频数", "frequencies"):
        return "procedure"
    return "unknown"


@_checked
def inspect_popup(row, *, include_controls=False):
    if row["kind"] != "dialog":
        raise AppError(4, "目标不是对话框")
    target = desktop(row)
    initial = windows()
    owners = chain(initial, row)
    parents = [next(r for r in initial if r["hwnd"] == h) for h in owners]
    nodes = target.tree()
    rows = windows()
    if row not in rows or row not in initial or any(parent not in rows for parent in parents):
        raise AppError(4, "读取期间弹窗已变化")
    if chain(rows, row) != owners:
        raise AppError(4, "读取期间弹窗归属已变化")
    buttons, messages, controls, prompts = [], [], [], []
    data_paths = set()
    data_nodes = set()
    complete = bool(nodes) and not any(n.get("truncated") for n in nodes)
    for index, n in enumerate(nodes):
        role = n["role"].lower()
        path = tuple(n.get("path", ()))
        if (
            role in ("list", "combo box", "combobox", "table", "tree", "datagrid")
            or n.get("parent") in data_nodes
        ):
            data_nodes.add(index)
            if path:
                data_paths.add(path)
        flags = {v.strip() for v in n.get("states", "").split(",")}
        stable = dict(n)
        if "states" in n:
            stable["states"] = sorted(flags - {"focused", "active", "armed", "pressed"})
            stable["enabled"] = "enabled" in flags
        controls.append(stable)
        if not n.get("visible", True) or ("states" in n and "showing" not in flags):
            continue
        if n.get("text_error") or n.get("state_error"):
            complete = False
        if role in ("push button", "button"):
            buttons.append(
                {
                    k: stable[k]
                    for k in ("name", "role", "path", "automation_id", "enabled")
                    if k in stable
                }
            )
        elif role in ("label", "text", "alert", "paragraph", "edit", "document", "editor pane"):
            if index in data_nodes or any(path[:j] in data_paths for j in range(1, len(path))):
                continue
            message = n.get("text") or n.get("name") or n.get("description")
            if message and message.strip():
                messages.append(message)
                if "editable" not in flags and (role != "edit" or n.get("read_only")):
                    prompts.append(message)
    nested = any(r["kind"] == "dialog" for r in parents)
    category = classification(row["title"], prompts, nested)
    names = {_norm(b["name"]) for b in buttons}
    if category == "unknown" and names & {"确定", "ok"} and names & {"paste", "粘贴"}:
        category = "procedure"
    info = dict(
        window=row,
        owners=owners,
        messages=messages,
        buttons=buttons,
        category=category,
        complete=complete,
    )
    digest = json.dumps([info, parents, controls], sort_keys=True).encode()
    info["token"] = hashlib.sha256(digest).hexdigest()[:24]
    if include_controls:
        info["controls"] = nodes
    return info


def dismiss(row, token, name):
    info = inspect_popup(row)
    if not info["complete"]:
        raise AppError(4, "弹窗内容读取不完整，请先核对界面")
    if token != info["token"]:
        raise AppError(4, "弹窗与上次读取不符，请重新检查")
    if _norm(name) not in ("cancel", "取消", "close", "关闭", "back", "返回"):
        raise AppError(2, "dismiss 仅支持明确的取消、关闭或返回按钮")
    button = _one([b for b in info["buttons"] if b["name"] == name], "可见的指定按钮")
    if not button.get("enabled", True):
        raise AppError(4, "弹窗按钮不可用")
    if "path" in button:
        from .controls import act

        act(row, "click", button["path"], name, button["role"])
    else:
        target = desktop(row)
        match = _one(
            [
                b
                for b in target._root().descendants(control_type="Button")
                if b.is_visible()
                and b.element_info.name == name
                and b.element_info.automation_id == button.get("automation_id")
            ],
            "目标 UIA 按钮",
        )
        target._act(match, "invoke")
    _wait(5, lambda: all(w["hwnd"] != row["hwnd"] for w in windows()), "弹窗关闭")
    return dict(closed=row["hwnd"], category=info["category"], owner=row["owner"])
