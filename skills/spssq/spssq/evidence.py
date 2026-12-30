"""Capture an SPSS or explicitly named foreground client and check its files offline."""

import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path, PureWindowsPath

from . import data, journal, results
from .assignment import identifier
from .desktop import _TABS, _checked, _client_png, _matches, _one, windows
from .errors import AppError, NotDispatched
from .swing import Swing, desktop, states
from .targets import chain
from .viewer_identity import matches_viewer, validate_output
from .win32desktop import _kind, native
from .workflow import Run, choose, now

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
        if not editor or editor not in rows or editor["kind"] != "editor" or editor["pid"] != pid:
            raise AppError(4, "工作副本编辑器与目标进程不符或已变化")
        if run.s.get("assignment_id") and any(
            w["kind"] == "editor" and w["title"] == editor["title"] and w != editor for w in rows
        ):
            raise AppError(4, "存在同名编辑器，工作副本不唯一")
        # A PID can host several SAVs and several Viewers. Match the actual document.
        doc = next((w for w in [row, *owners] if w["kind"] in ("editor", "viewer")), None)
        if doc is None or (doc["kind"] == "editor" and doc != editor):
            raise AppError(4, "目标窗口不属于本次工作副本")
        if doc["kind"] == "viewer":
            name = f"[{run.s['output']}]".casefold()
            matches = [w for w in rows if w["kind"] == "viewer" and name in w["title"].casefold()]
            if (
                "baseline" not in run.s
                or matches != [doc]
                or not matches_viewer(doc["title"], run.s["output"])
                or run.viewer() != doc
            ):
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


def _sha256(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _editor_file(title, run_id, dataset):
    # The original copy carries the run tag. save-data allocates a new UUID instead.
    filename = rf"input_{run_id[-12:]}\.sav|edited_[0-9a-f]{{32}}\.sav"
    match = re.search(rf"(?:^|[\\/])((?i:{filename}))\s+\[{re.escape(dataset)}\]", title)
    return match[1].casefold() if match else None


def _run_state(run, row, index):
    if run is None:
        return None
    s = run.s
    state = dict(
        run_id=s["run_id"],
        assignment_id=s.get("assignment_id"),
        question=s["question"],
        output=s["output"],
        editor_hwnd=s["editor"]["hwnd"],
        document=None,
    )
    if state["assignment_id"] is None:
        if index is not None:
            run.check_files()
        return state
    if (
        s.get("edit_state") not in (None, "clean", "saved")
        or s.get("pending_edit")
        or s.get("pending_edits")
        or s["editor"]["title"].lstrip().startswith("*")
    ):
        raise AppError(4, "工作数据有未保存修改或编辑状态未知，请先核对并保存")
    if Run.load(run.root).s != s:
        raise AppError(4, "运行记录已变化，请重新核对工作副本")
    work, doc = Path(s["work"]), s["document"]
    checksum = s.get("work_sha256", s.get("sha256"))
    if (
        not _sha256(checksum)
        or (s.get("edit_state") == "saved" and not s.get("work_sha256"))
        or work.suffix.casefold() != ".sav"
        or work.resolve(strict=True) != work
        or Path(doc["path"]) != work
        or _editor_file(s["editor"]["title"], s["run_id"], doc["dataset"]) != work.name.casefold()
    ):
        raise AppError(4, "已保存的工作副本与绑定文档不符")
    run.check_files()  # Checks work_sha256 after save-data, sha256 for the initial copy.
    if row["kind"] != "viewer":
        # Run.ibm blocks unrelated and nested modal dialogs. Keep these window-only.
        if row["kind"] != "editor" and (row != s.get("dialog") or row["owner"] != state["editor_hwnd"]):
            return state
        live = run.ibm("identify")
        if (
            live.get("modified") is not False
            or live.get("visible") is not True
            or live.get("title") != s["editor"]["title"]
            or Path(live["path"]) != work
            or any(live.get(k) != doc[k] for k in ("dataset", "rows", "columns"))
        ):
            raise AppError(4, "IBM 活动文档与已保存工作副本不符")
    # Viewer readback uses Run.items(), which checks the active clean data document too.
    state["document"] = dict(
        dataset=doc["dataset"], rows=doc["rows"], columns=doc["columns"], sav_sha256=checksum
    )
    return state


def _check_table(content):
    for field in ("cells", "row_labels", "column_labels"):
        matrix = content.get(field)
        if not isinstance(matrix, list) or not all(
            isinstance(row, list) and all(isinstance(v, str) for v in row) for row in matrix
        ):
            raise AppError(4, "缺少透视表单元格或行列标签")
    if not content["cells"] or not content["cells"][0]:
        raise AppError(4, "透视表没有可核对的单元格")
    if any(len(row) != len(content["cells"][0]) for row in content["cells"]):
        raise AppError(4, "透视表单元格列数不一致")
    labels = content["row_labels"]
    if (
        (labels and len(labels) != len(content["cells"]))
        or any(len(row) != len(labels[0]) for row in labels)
        or any(len(row) != len(content["cells"][0]) for row in content["column_labels"])
    ):
        raise AppError(4, "透视表行列标签与数据区域维度不符")


def _check_content(item, content, *, legacy=False):
    fields = ("index", "kind", "label", "subtype", "procedure")
    if not legacy:
        fields += ("level", "page_break", "visible")
    if (
        not isinstance(content, dict)
        or type(content.get("index")) is not int
        or ("visible" in content and content["visible"] is not True)
        or any(content.get(k) != item[k] for k in fields if k in item)
    ):
        raise AppError(4, "透视表内容与定位的输出项不符")


def _readable(item):
    kind = item.get("kind")
    if kind in ("root", "head"):
        return True
    if type(item.get("visible")) is not bool:
        raise AppError(4, f"未读到输出项 {item['index']} 的可见性")
    if kind in ("title", "pagetitle", "text", "log"):
        field = "title_text" if kind in ("title", "pagetitle") else "text"
        if not isinstance(item.get(field), str):
            raise AppError(4, f"未读到输出项 {item['index']} 的正文")
        return True
    if kind == "pivot":
        _check_table(item)
        if not isinstance(item.get("title"), str):
            raise AppError(4, f"未读到透视表 {item['index']} 的标题")
        return True
    if kind in ("warning", "note"):
        field = "note_text" if kind == "note" else "text"
        return isinstance(item.get("cells"), list) or isinstance(item.get(field), str)
    if kind in ("chart", "graphboard"):
        return _sha256(item.get("xml_sha256"))
    return False


def _output(run, item):
    # The outline returned by viewer inspect has no cells. Read the live IBM list,
    # keeping other tables and potentially private syntax out of the evidence file.
    items = results.snapshot(run.items())["items"]
    if any(
        not isinstance(v, dict) or type(v.get("index")) is not int or v["index"] != i
        for i, v in enumerate(items)
    ):
        raise AppError(4, "查看器输出项索引不连续或重复")
    content = None
    if item is not None:
        if item["index"] >= len(items):
            raise AppError(4, "查看器缺少指定透视表")
        content = items[item["index"]]
        _check_content(item, content)
    unread = [v["index"] for v in items if not _readable(v)]
    return [journal.checksum(v) for v in items], content, unread


def _external(pid, hwnd, title):
    win = native()
    row, rect = win.foreground_target(pid, hwnd, title)

    def guard():
        if win.foreground_target(pid, hwnd, title) != (row, rect):
            raise AppError(4, "截图期间前台窗口身份或位置发生变化")

    captured_at = now()
    raw = _client_png(win.gui, hwnd, guard)
    return raw, dict(
        captured_at=captured_at,
        window=row,
        owners=[],
        view="external",
        index=None,
        item=None,
        run=None,
        item_digests=None,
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
    revision = journal.checksum(run.s) if run is not None else None
    state = _run_state(run, row, index)

    def guard():
        target._guard()
        if _observe(pid, hwnd, run) != (row, owners):
            raise AppError(4, "截图期间目标窗口或父窗口发生变化")

    if index is not None:
        item = _pivot(run, index, selected=False)
        guard()
        result = run.ibm("select", index=index)
        if (
            type(result.get("index")) is not int
            or result["index"] != index
            or result.get("label") != item["label"]
        ):
            raise AppError(4, "透视表定位回执与目标不符")
    elif view == "editor":
        view = _editor_view(target)

    def confirm():
        output = (None, None, None)
        if row["kind"] == "viewer" and state and (state["document"] or item):
            output = _output(run, item)
        if index is not None and _pivot(run, index, selected=True) != item:
            raise AppError(4, "截图期间透视表发生变化")
        guard()
        return output

    digests, content, unread = confirm()
    captured_at = now()
    raw = _client_png(target._win.gui, hwnd, guard)
    if row["kind"] == "editor" and _editor_view(target) != view:
        raise AppError(4, "截图期间编辑器视图发生变化")
    if confirm() != (digests, content, unread):
        raise AppError(4, "截图期间查看器输出内容发生变化")
    if run is not None and (
        journal.checksum(run.s) != revision or _run_state(run, row, index) != state
    ):
        raise AppError(4, "截图期间工作文档发生变化")
    guard()
    if item is not None:
        item.update(current=True, selected=True, content=content)
    return raw, dict(
        captured_at=captured_at,
        window=row,
        owners=owners,
        view=view,
        index=index,
        item=item,
        run=state,
        item_digests=digests,
        **({"unread_items": unread} if unread is not None else {}),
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


def _binding(record):
    """Derive the maximum supported claim from the recorded observations only."""
    run, view = record["run"], record["view"]
    legacy = record["version"] == 1
    assignment_id = None if legacy else record["assignment_id"]
    if assignment_id is not None:
        identifier(assignment_id)
    document = None
    if legacy:
        level = "legacy"
    elif run is None:
        level = "external" if view == "external" else "window"
    else:
        validate_output(run["run_id"], run["output"])
        if run["assignment_id"] != assignment_id or run["question"] != record["question"]:
            raise ValueError("运行目录与截图作业编号或题号不一致")
        document = run["document"]
        level = "run"
        if document is not None:
            if (
                not assignment_id
                or view not in (*_TABS, "dialog", "viewer", "pivot")
                or not _sha256(document["sav_sha256"])
                or not isinstance(document["dataset"], str)
                or not document["dataset"]
                or type(document["rows"]) is not int
                or document["rows"] < 0
                or not _positive(document["columns"])
            ):
                raise ValueError("已保存文档绑定不完整")
            if view in (*_TABS, "dialog"):
                if view == "dialog" and record["window"]["owner"] != run["editor_hwnd"]:
                    raise ValueError("对话框与工作副本归属不符")
                editor = record["owners"][0] if view == "dialog" else record["window"]
                if (
                    editor["kind"] != "editor"
                    or editor["title"].lstrip().startswith("*")
                    or not _editor_file(editor["title"], run["run_id"], document["dataset"])
                ):
                    raise ValueError("工作文档与编辑器标题或修改标记不符")
            level = "assignment_sav"
    digests = None if legacy else record["item_digests"]
    # 0.8 recorded the item hashes without a list of partially readable items.
    unread = record.get("unread_items", [])
    if "unread_items" in record and (
        not isinstance(digests, list)
        or not isinstance(unread, list)
        or any(type(i) is not int or not 0 <= i < len(digests) for i in unread)
        or unread != sorted(set(unread))
    ):
        raise ValueError("查看器未读项索引不符")
    item_hash = None
    if digests is not None:
        if (
            run is None
            or view not in ("viewer", "pivot")
            or not isinstance(digests, list)
            or not all(_sha256(d) for d in digests)
        ):
            raise ValueError("查看器内容摘要不符")
        if view == "pivot":
            index, item = record["index"], record["item"]
            old_snapshot = "unread_items" not in record
            _check_content(item, item["content"], legacy=old_snapshot)
            if old_snapshot:
                _check_table(item["content"])
            elif index in unread or not _readable(item["content"]):
                raise ValueError("目标透视表的内容或可见性未核实")
            item_hash = journal.checksum(item["content"])
            if index >= len(digests) or digests[index] != item_hash:
                raise ValueError("透视表内容与对应的查看器输出摘要不符")
    elif not legacy and (view == "pivot" or (view == "viewer" and document)):
        raise ValueError("缺少查看器内容摘要")
    binding = dict(
        level=level,
        assignment_id=assignment_id,
        question=record["question"],
        run_id=run["run_id"] if run else None,
        sav_sha256=document["sav_sha256"] if document else None,
        document_sha256=journal.checksum(document) if document else None,
        output_sha256=journal.checksum(digests) if digests is not None else None,
        item_sha256=item_hash,
    )
    unverified = [*_UNVERIFIED, "capture_source"]
    if level != "assignment_sav":
        unverified.extend(("assignment_binding", "sav_binding"))
    if view in ("viewer", "pivot"):
        unverified.append("output_origin")
        if digests is None or unread:
            unverified.append("output_content")
        if view == "pivot" and item_hash is None:
            unverified.append("pivot_content")
    return binding, unverified


def capture_window(
    *, pid, hwnd, out: Path, question, action_id, run=None, index=None, title=None, assignment_id=None
) -> dict:
    """The CLI holds the desktop lock. Publish only after the second live readback."""
    if action_id is None:
        action_id = uuid.uuid4().hex
    _arguments(pid, hwnd, question, action_id, index, run)
    if run is not None:
        if run.s.get("question") != question:
            raise AppError(4, "运行目录与截图题号不一致")
        if assignment_id is not None and run.s.get("assignment_id") != assignment_id:
            raise AppError(4, "运行目录与截图作业编号不一致")
        assignment_id = run.s.get("assignment_id")
        try:
            validate_output(run.s.get("run_id"), run.s.get("output"))
        except ValueError as exc:
            raise AppError(4, str(exc)) from exc
        if run.root.name != run.s["run_id"]:
            raise AppError(4, "运行目录与运行编号不符")
    if assignment_id is not None:
        identifier(assignment_id)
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
    record = dict(
        version=2,
        assignment_id=assignment_id,
        question=question,
        action_id=action_id,
        requested_title=title,
        validated=False,
        **live,
        **_image(raw),
    )
    try:
        record["binding"], record["unverified"] = _binding(record)
    except (KeyError, TypeError, ValueError) as exc:
        raise AppError(4, f"截图绑定不完整，{exc}") from exc
    record["record_sha256"] = journal.checksum(record)
    with (out / _PNG).open("xb") as stream:
        stream.write(raw)
    with (out / _JSON).open("x", encoding="utf-8") as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
    return dict(record, directory=str(out))


def _validate(record):
    if (
        type(record["version"]) is not int
        or record["version"] not in (1, 2)
        or record["validated"] is not False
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
        if (
            record["version"] == 2
            and w["kind"] != "external"
            and _kind(w["title"], w["class_name"], w["owner"]) != w["kind"]
        ):
            raise ValueError("窗口种类与标题、类名或归属不符")
    if chain(rows, row) != [w["hwnd"] for w in owners]:
        raise ValueError("父窗口链不符")
    view = _view(row, owners, index)
    if record["view"] not in (_TABS if view == "editor" else [view]):
        raise ValueError("窗口视图不符")
    if run is not None:
        if (
            not isinstance(run["run_id"], str)
            or not run["run_id"]
            or PureWindowsPath(run["run_id"]).name != run["run_id"]
            or (record["version"] == 1 and PureWindowsPath(run["run_dir"]).name != run["run_id"])
            or not _positive(run["editor_hwnd"])
        ):
            raise ValueError("运行目录或编辑器记录不符")
        doc = next((w for w in rows if w["kind"] in ("viewer", "editor")), None)
        if (
            not doc
            or (doc["kind"] == "editor" and doc["hwnd"] != run["editor_hwnd"])
            or (
                doc["kind"] == "viewer"
                and (
                    doc["hwnd"] == run["editor_hwnd"] or not matches_viewer(doc["title"], run["output"])
                )
            )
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
    binding, unverified = _binding(record)
    if record["version"] == 1:
        if record["unverified"] != list(_UNVERIFIED) or any(
            k in record for k in ("binding", "assignment_id", "item_digests")
        ):
            raise ValueError("旧版截图核验范围不符")
        record.update(binding=binding, unverified=unverified)
    elif record["binding"] != binding or record["unverified"] != unverified:
        raise ValueError("截图绑定或未核验范围不符")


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
