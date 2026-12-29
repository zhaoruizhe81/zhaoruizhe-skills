"""Capture an SPSS or explicitly named foreground client and check its files offline."""

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path, PureWindowsPath

from . import data, journal
from .desktop import _TABS, _checked, _client_png, _matches, _one, windows
from .errors import AppError, NotDispatched
from .swing import Swing, desktop, states
from .targets import chain
from .win32desktop import native
from .workflow import choose, now

_PNG = "screenshot.png"
_JSON = "evidence.json"
_UNVERIFIED = ("occlusion", "visual_content")


def _positive(value):
    return type(value) is int and value > 0


def _arguments(pid, hwnd, question, action_id, index, run):
    if not _positive(pid) or not _positive(hwnd):
        raise AppError(2, "请同时指定有效的 PID 和 HWND")
    if not isinstance(question, str) or not question.strip() or not question.isprintable():
        raise AppError(2, "题号不能为空或含控制字符")
    if not isinstance(action_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", action_id):
        raise AppError(2, "动作标识无效")
    if index is not None and (type(index) is not int or index < 0 or run is None):
        raise AppError(2, "--index 需要非负整数及已绑定的 --run-dir")


def _observe(pid, hwnd, run):
    rows = windows()
    row = choose(rows, hwnd, kind=None, pid=pid)
    owners = [choose(rows, h, kind=None, pid=pid) for h in chain(rows, row)]
    if run is not None:
        editor = run.s.get("editor")
        if not editor or editor not in rows or editor["pid"] != pid:
            raise AppError(4, "工作副本编辑器与目标进程不符或已变化")
        # A PID can host several SAVs and several Viewers. Match the actual document.
        doc = next((w for w in [row, *owners] if w["kind"] in ("editor", "viewer")), None)
        if doc is None or (doc["kind"] == "editor" and doc != editor):
            raise AppError(4, "目标窗口不属于本次工作副本")
        if doc["kind"] == "viewer":
            name = f"[{run.s['output']}]".casefold()
            matches = [w for w in rows if w["kind"] == "viewer" and name in w["title"].casefold()]
            if "baseline" not in run.s or matches != [doc] or run.viewer() != doc:
                raise AppError(4, "目标与本次绑定的唯一查看器不符")
    return row, owners


def _editor_view(target):
    if isinstance(target, Swing):
        with target._tree() as tree:
            names = [
                info.name
                for _, _, info in tree.walk(items=False)
                if info.role == "page tab" and "selected" in states(info)
            ]
    else:
        names = [
            tab.element_info.name
            for tab in target._root().descendants(control_type="TabItem")
            if tab.element_info.process_id == target.pid and tab.is_visible() and tab.is_selected()
        ]
    return _one(
        [kind for name in names for kind, labels in _TABS.items() if _matches(name, labels)],
        "选中的数据或变量视图",
    )


def _view(row, owners, index):
    if index is not None:
        if row["kind"] != "viewer":
            raise AppError(4, "只有本次查看器支持按索引截取透视表")
        return "pivot"
    if row["kind"] == "dialog" and any(w["kind"] == "dialog" for w in owners):
        return "subdialog"
    return row["kind"]


def _pivot(run, index, *, selected):
    item = run.ibm("document", family="viewer", op="inspect", params={"index": index})
    if (
        type(item.get("index")) is not int
        or item["index"] != index
        or item.get("kind") != "pivot"
        or not isinstance(item.get("label"), str)
        or item.get("visible") is not True
    ):
        raise AppError(4, f"输出项 {index} 不是可见透视表")
    if selected and (item.get("current") is not True or item.get("selected") is not True):
        raise AppError(4, f"透视表 {index} 并非当前选中项")
    return {k: v for k, v in item.items() if k not in ("current", "selected")}


def _external(pid, hwnd, title):
    win = native()
    row, rect = win.foreground_target(pid, hwnd, title)

    def guard():
        if win.foreground_target(pid, hwnd, title) != (row, rect):
            raise AppError(4, "截图期间前台窗口身份或位置发生变化")

    captured_at = now()
    raw = _client_png(win.gui, hwnd, guard)
    return raw, dict(
        captured_at=captured_at, window=row, owners=[], view="external", index=None, item=None
    )


@_checked
def _capture(pid, hwnd, run, index, title):
    if title is not None and not any(w["hwnd"] == hwnd for w in windows()):
        if run is not None or index is not None:
            raise AppError(2, "其他程序窗口不接受 --run-dir 或 --index")
        return _external(pid, hwnd, title)
    row, owners = _observe(pid, hwnd, run)
    if title is not None and row["title"] != title:
        raise AppError(4, "SPSS 窗口完整标题不符")
    view = _view(row, owners, index)
    target = desktop(row)
    target.focus()
    item = None

    def guard():
        target._guard()
        if _observe(pid, hwnd, run) != (row, owners):
            raise AppError(4, "截图期间目标窗口或父窗口发生变化")

    if index is not None:
        run.check_files()
        item = _pivot(run, index, selected=False)
        guard()
        result = run.ibm("select", index=index)
        if result.get("index") != index or result.get("label") != item["label"]:
            raise AppError(4, "透视表定位回执与目标不符")
    elif view == "editor":
        view = _editor_view(target)

    def confirm():
        if index is not None and _pivot(run, index, selected=True) != item:
            raise AppError(4, "截图期间透视表发生变化")
        guard()

    confirm()
    captured_at = now()
    raw = _client_png(target._win.gui, hwnd, guard)
    if row["kind"] == "editor" and _editor_view(target) != view:
        raise AppError(4, "截图期间编辑器视图发生变化")
    confirm()
    if item is not None:
        item.update(current=True, selected=True)
    return raw, dict(
        captured_at=captured_at, window=row, owners=owners, view=view, index=index, item=item
    )


def _image(raw):
    try:
        from PIL import Image
    except ImportError as exc:
        raise AppError(3, "截图复核需要 Pillow") from exc
    try:
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            im.verify()
        with Image.open(BytesIO(raw), formats=["PNG"]) as im:
            if im.mode != "RGB" or im.n_frames != 1 or min(im.size) < 2:
                raise ValueError("需要单帧 RGB 客户区截图")
            im.load()
            if not any(lo != hi for lo, hi in im.getextrema()):
                raise ValueError("截图为空白")
            return dict(
                screenshot=_PNG,
                width=im.width,
                height=im.height,
                bytes=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),
            )
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        raise AppError(5, f"截图 PNG 校验失败，{exc}") from exc


def capture_window(
    *, pid, hwnd, out: Path, question, action_id, run=None, index=None, title=None
) -> dict:
    """The CLI holds the desktop lock. Publish only after the second live readback."""
    if action_id is None:
        action_id = uuid.uuid4().hex
    _arguments(pid, hwnd, question, action_id, index, run)
    if run is not None and run.s.get("question", question) != question:
        raise AppError(4, "运行目录与截图题号不一致")
    if title is not None and (not isinstance(title, str) or not title.strip() or "\0" in title):
        raise AppError(2, "--title 需要非空完整标题")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError as exc:
        raise AppError(2, f"目录已存在，请另选 --out {out}") from exc
    out = out.resolve()
    try:
        raw, live = _capture(pid, hwnd, run, index, title)
    except NotDispatched as exc:
        # A failed IBM readback can follow a successful select.
        raise AppError(exc.code, str(exc)) from exc
    binding = None
    if run is not None:
        binding = dict(
            run_id=run.s["run_id"],
            run_dir=str(run.root),
            output=run.s["output"],
            editor_hwnd=run.s["editor"]["hwnd"],
        )
    record = dict(
        version=1,
        question=question,
        action_id=action_id,
        run=binding,
        requested_title=title,
        validated=False,
        unverified=list(_UNVERIFIED),
        **live,
        **_image(raw),
    )
    record["record_sha256"] = journal.checksum(record)
    with (out / _PNG).open("xb") as stream:
        stream.write(raw)
    with (out / _JSON).open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    return dict(record, directory=str(out))


def _validate(record):
    if (
        type(record["version"]) is not int
        or record["version"] != 1
        or record["validated"] is not False
        or record["unverified"] != list(_UNVERIFIED)
    ):
        raise ValueError("版本或核验范围不符")
    if datetime.fromisoformat(record["captured_at"]).tzinfo != timezone.utc:
        raise ValueError("截图时间缺少 UTC 时区")
    row, owners, run = record["window"], record["owners"], record["run"]
    if not isinstance(owners, list):
        raise ValueError("父窗口链格式错误")
    title = record["requested_title"]
    if title is not None and (not isinstance(title, str) or not title.strip() or title != row["title"]):
        raise ValueError("指定标题与窗口记录不符")
    if row["kind"] == "external" and (title is None or run is not None or owners):
        raise ValueError("其他程序的窗口确认记录不符")
    index, item = record["index"], record["item"]
    _arguments(row["pid"], row["hwnd"], record["question"], record["action_id"], index, run)
    rows = [row, *owners]
    for w in rows:
        if not (
            _positive(w["hwnd"])
            and _positive(w["pid"])
            and type(w["owner"]) is int
            and isinstance(w["title"], str)
            and w["kind"] in ("editor", "viewer", "dialog", "syntax", "other", "external")
            and all(isinstance(w[k], str) and w[k] for k in ("exe", "class_name"))
        ):
            raise ValueError("窗口记录不完整")
    if chain(rows, row) != [w["hwnd"] for w in owners]:
        raise ValueError("父窗口链不符")
    view = _view(row, owners, index)
    if record["view"] not in (_TABS if view == "editor" else [view]):
        raise ValueError("窗口视图不符")
    if run is not None:
        if PureWindowsPath(run["run_dir"]).name != run["run_id"] or not _positive(run["editor_hwnd"]):
            raise ValueError("运行目录或编辑器记录不符")
        doc = next((w for w in rows if w["kind"] in ("viewer", "editor")), None)
        if (
            not doc
            or (doc["kind"] == "editor" and doc["hwnd"] != run["editor_hwnd"])
            or (doc["kind"] == "viewer" and f"[{run['output']}]" not in doc["title"])
        ):
            raise ValueError("运行记录与文档不符")
    if index is None:
        if item is not None:
            raise ValueError("缺少透视表索引")
    elif (
        type(item["index"]) is not int
        or item["index"] != index
        or item["kind"] != "pivot"
        or not isinstance(item["label"], str)
        or not all(item[k] is True for k in ("visible", "current", "selected"))
    ):
        raise ValueError("透视表定位记录不符")


def verify(directory: Path) -> dict:
    """Check local files only. A checksum does not authenticate the capture source."""
    try:
        image, manifest = directory / _PNG, directory / _JSON
        if any(p.is_symlink() or not p.is_file() for p in (image, manifest)):
            raise ValueError("需要目录内的 screenshot.png 与 evidence.json 普通文件")
        record = json.loads(
            manifest.read_text(encoding="utf-8"),
            object_pairs_hook=data._unique_object,
            parse_constant=data._invalid_constant,
        )
        if not isinstance(record, dict):
            raise ValueError("截图记录需为 JSON 对象")
        digest = record.pop("record_sha256")
        if digest != journal.checksum(record):
            raise ValueError("记录 SHA-256 不符")
        _validate(record)
        actual = _image(image.read_bytes())
        if any(record[k] != v for k, v in actual.items()):
            raise ValueError("截图文件名、尺寸、字节数或 SHA-256 不符")
        return dict(record, record_sha256=digest, directory=str(directory.resolve()), verified=True)
    except (OSError, ValueError, TypeError, KeyError, RecursionError, AppError) as exc:
        if isinstance(exc, AppError) and exc.code == 3:
            raise
        raise AppError(5, f"截图证据复核失败，{exc}") from exc
