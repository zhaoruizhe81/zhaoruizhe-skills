"""Single live edits and explicit, independently checked SAV snapshots."""

import os
import uuid
from pathlib import Path

from . import data, edit_worker, table_model
from .bridge import call
from .desktop import _one, _wait, windows
from .errors import AppError, NotDispatched
from .workflow import digest


def _editor(state, work, wait=False):
    bound = state["editor"]

    def find():
        rows = windows()
        if any(r["kind"] == "dialog" and r["pid"] == bound["pid"] for r in rows):
            raise AppError(4, "存在弹窗，请先核对并处理")
        match = _one(
            [
                r
                for r in rows
                if all(
                    r.get(k) == bound.get(k)
                    for k in ("hwnd", "pid", "exe", "class_name", "owner", "kind")
                )
            ],
            "本次工作窗口",
        )
        if (
            match["kind"] == "editor"
            and work.name in match["title"]
            and f"[{state['document']['dataset']}]" in match["title"]
        ):
            return match
        return None

    result = _wait(5, find, "另存后的编辑器标题") if wait else find()
    if not result:
        raise AppError(4, "编辑器标题与工作副本不匹配")
    return result


def _files(run):
    s = run.s
    work, source = Path(s["work"]), Path(s["source"])
    if (
        work.parent != run.root / "work"
        or work.resolve(strict=True) != work
        or work.samefile(source)
        or not work.is_file()
        or work.stat().st_nlink != 1
        or Path(s["document"]["path"]) != work
        or s["output"] != "Spssq_" + run.root.name[-12:]
    ):
        raise AppError(5, "工作副本路径、文件身份或输出名称异常")
    run.check_files()
    return work


def _request(s, op, variable, row, field, value):
    req = dict(
        op=op,
        variable=variable,
        row=row,
        field=field,
        value=value,
        **s["document"],
        output=s["output"],
        clean=False,
        baseline=s["baseline"],
    )
    if s.get("edit_state") == "edit_unknown":
        req["recover"] = True
    else:
        req["dirty"] = s.get("edit_state") == "dirty"
    if op == "save":
        if any(v is not None for v in (variable, row, field, value)):
            raise AppError(2, "另存不接受变量、行号、字段或值")
        if not req.get("dirty") or not s.get("pending_edits"):
            raise AppError(4, "没有待保存的修改，请勿重复保存")
        target = Path(s["work"]).with_name(f"edited_{uuid.uuid4().hex}.sav")
        if os.path.lexists(target):
            raise AppError(5, f"禁止覆盖 {target}")
        req["file"] = str(target)
        return req
    data._validate_names([variable], "variable")
    meta = s.get("live_metadata", s["metadata"])
    matches = [v for v in meta["variables"] if v["name"].casefold() == variable.casefold()]
    if len(matches) != 1:
        raise AppError(2, "工作副本中缺少唯一匹配的变量")
    var = matches[0]
    req["variable"] = var["name"]
    try:
        req["value"] = edit_worker.validate(req, var["type"], var["format"])
    except ValueError as exc:
        raise AppError(2, str(exc)) from exc
    return req


def _snapshot(path):
    info = data.describe(path)
    values, _ = data._read_sav(path, user_missing=True)
    columns = []
    for var in info["variables"]:
        var["label"] = var["label"] or ""
        var["format"] = table_model._fmt(*table_model.unpack(var["format"]))
        var["missing"].sort(key=lambda a: (a["lo"] == a["hi"], a["lo"]))
        col = values[var["name"]]
        if len(col) != info["rows"]:
            raise AppError(5, "SAV 实际个案数与字典不符")
        columns.append([table_model.raw(v) for v in col])
    return info, columns


def _apply(info, columns, action, params):
    try:
        result = table_model.apply(info["variables"], columns, action, params)
    except (TypeError, ValueError, OverflowError) as exc:
        raise AppError(2, str(exc)) from exc
    data._validate_names([v["name"] for v in info["variables"]], "variables")
    info.update(rows=len(columns[0]), columns=len(columns))
    return result


def _expected(s):
    info, columns = _snapshot(Path(s["work"]))
    for edit in s.get("pending_edits", []):
        if "table_action" in edit:
            _apply(info, columns, edit["table_action"], edit["params"])
            continue
        name, row = edit["variable"], edit["row"]
        index = next((i for i, v in enumerate(info["variables"]) if v["name"] == name), None)
        if index is None or (row is not None and not 1 <= row <= info["rows"]):
            raise AppError(5, "待保存操作与工作副本不符")
        if row is None:
            info["variables"][index][edit["field"]] = edit["value"]
        else:
            columns[index][row - 1] = table_model.raw(edit["value"])
    return info, columns


def _verify_saved(s, target):
    work = Path(s["work"])
    if (
        target.resolve(strict=True) != target
        or target.stat().st_nlink != 1
        or target.samefile(work)
        or target.samefile(s["source"])
    ):
        raise AppError(5, "另存文件身份异常")
    checksum = digest(target)
    expected, columns = _expected(s)
    actual, values = _snapshot(target)
    for field in (expected.keys() | actual.keys()) - {"variables"}:
        if expected.get(field) != actual.get(field):
            raise AppError(5, f"另存后 {field} 回读不一致")
    for i, var in enumerate(expected["variables"]):
        other = actual["variables"][i]
        for field in var.keys() | other.keys():
            if var.get(field) != other.get(field):
                raise AppError(5, f"另存后 {var['name']} 的 {field} 回读不一致")
        if columns[i] != values[i]:
            row = next(
                r for r, (a, b) in enumerate(zip(columns[i], values[i], strict=True), 1) if a != b
            )
            raise AppError(5, f"另存后 {var['name']} 的第 {row} 行回读不一致")
    meta = data.describe(target)
    if digest(target) != checksum or digest(work) != s.get("work_sha256", s["sha256"]):
        raise AppError(5, "复核期间文件有变化")
    return meta, checksum


def act(run, op, variable=None, row=None, field=None, value=None):
    s = run.s
    if s.get("submission") != "pending" or s.get("dialog") or "baseline" not in s:
        raise AppError(4, "需要尚未提交分析且没有对话框的独立工作副本")
    previous = s.get("edit_state", "clean")
    write = op in ("cell-set", "variable-set", "save")
    if previous == "save_unknown" or (write and previous not in ("clean", "dirty", "saved")):
        raise AppError(4, f"{previous}，请核对现场，禁止重复操作")
    work = _files(run)
    req = _request(s, op, variable, row, field, value)
    editor = _editor(s, work)
    location = {k: req[k] for k in ("variable", "row", "field")}
    if write:
        # A timeout or process death after dispatch must not authorize a retry.
        s["edit_state"] = "save_unknown" if op == "save" else "edit_unknown"
        s["pending_edit"] = dict(
            location, op=op, value=req["value"], file=req.get("file"), previous=previous
        )
        run.record(s["edit_state"], op=op, file=req.get("file"), **location)
    try:
        reply = call(editor["exe"], "edit", **req)
    except NotDispatched:
        if write:
            s["edit_state"] = previous
            s.pop("pending_edit", None)
            run.record("not_dispatched", op=op, edit_state=previous, **location)
        raise
    _files(run)
    return _finish(run, req, reply, previous)


def table(run, action, params):
    """One live rectangular, structural or variable-property action. Indexes start at 1."""
    return _table(run, action, params)


def _table(run, action, params, pending=None):
    s = run.s
    recovering = pending is not None
    if not isinstance(params, dict):
        raise AppError(2, "params 应为 JSON 对象")
    if s.get("submission") != "pending" or s.get("dialog") or "baseline" not in s:
        raise AppError(4, "需要尚未提交分析且没有对话框的独立工作副本")
    previous = pending["previous"] if recovering else s.get("edit_state", "clean")
    if previous not in ("clean", "saved", "dirty"):
        raise AppError(4, f"{previous}，请先核实待处理操作")
    work = _files(run)
    info, columns = _expected(s)
    before = table_model.fingerprint(info["variables"], columns)
    value = _apply(info, columns, action, params)
    after = table_model.fingerprint(info["variables"], columns)
    write = table_model.is_write(action, params)
    changed = before != after
    # Probing an unmodified document through Dataset marks it modified in SPSS 27.
    dirty = previous == "dirty" or (recovering and changed)
    from_disk = not dirty and not changed
    if from_disk and s.get("pending_edits"):
        raise AppError(4, "已保存状态与待保存操作不一致")
    req = dict(
        s["document"],
        op="table-probe" if recovering else "table",
        table_action=action,
        params=params,
        output=s["output"],
        clean=from_disk,
        dirty=dirty,
        baseline=s["baseline"],
        before_digest=before,
        after_digest=after,
        after_rows=info["rows"],
        after_columns=info["columns"],
        recover=recovering,
    )
    if recovering:
        # ibm_worker checks the binding before routing to the edit worker.
        req.update(rows=info["rows"], columns=info["columns"])
    editor = _editor(s, work)
    if write and not recovering:
        s["pending_edit"] = dict(op="table", table_action=action, params=params, previous=previous)
        s["edit_state"] = "edit_unknown"
        run.record("edit_unknown", op="table", table_action=action)
    try:
        reply = call(editor["exe"], "edit", **req)
        if "preflight_error" in reply:
            s["baseline"] = reply["baseline"]
            raise NotDispatched(4, reply["preflight_error"])
    except NotDispatched:
        if write and not recovering:
            s["edit_state"] = previous
            s.pop("pending_edit", None)
            run.record("not_dispatched", op="table", table_action=action, edit_state=previous)
        raise
    _files(run)
    editor = _editor(s, work)
    state = "dirty" if changed else previous
    if reply.get("digest") != after or reply.get("modified") != (state == "dirty"):
        raise AppError(4, "表格回读或修改标记与预期不符，保留现场")
    if changed:
        s.setdefault("pending_edits", []).append(dict(table_action=action, params=params))
        s.update(
            live_metadata=info, document=dict(s["document"], rows=info["rows"], columns=info["columns"])
        )
        s.pop("expected", None)
        s.pop("selection", None)
    s.update(editor=editor, baseline=reply["baseline"], edit_state=state)
    s.pop("pending_edit", None)
    result = dict(
        op="table",
        table_action=action,
        rows=info["rows"],
        columns=info["columns"],
        edit_state=state,
        recovered=recovering,
        changed=changed,
    )
    run.record("table", **result)
    return dict(result, value=value, modified=reply["modified"])


def reconcile(run):
    """Accept a proven outcome without replaying the interrupted write."""
    s = run.s
    state, pending = s.get("edit_state"), s.get("pending_edit")
    if not pending or s.get("submission") != "pending" or s.get("dialog"):
        raise AppError(4, "缺少待核实操作，或已提交分析、存在弹窗")
    work = _files(run)
    op = pending["op"]
    if state == "edit_unknown" and op == "table":
        return _table(run, pending["table_action"], pending["params"], pending)
    if state == "edit_unknown" and op in ("cell-set", "variable-set"):
        editor = _editor(s, work)
        req = _request(
            s, op.replace("-set", "-get"), pending["variable"], pending["row"], pending["field"], None
        )
        reply = call(editor["exe"], "edit", **req)
        if reply["value"] != pending["value"]:
            raise AppError(4, "edit_unknown，目标值或修改标记未能证实写入")
        info, columns = _expected(s)
        idx = next(i for i, v in enumerate(info["variables"]) if v["name"] == pending["variable"])
        before = (
            info["variables"][idx][pending["field"]]
            if pending["row"] is None
            else columns[idx][pending["row"] - 1]
        )
        reply.update(changed=before != reply["value"], before=before)
    elif state == "save_unknown" and op == "save" and s.get("pending_edits"):
        target = Path(pending["file"])
        if (
            target.parent != work.parent
            or target == work
            or not target.is_file()
            or target.resolve() != target
            or target.stat().st_nlink != 1
        ):
            raise AppError(4, "save_unknown，缺少唯一独立的目标副本")
        editor = _editor(s, target)
        req = dict(
            s["document"],
            op="verify-save",
            path=str(target),
            output=s["output"],
            clean=True,
            dirty=False,
            baseline=s["baseline"],
            recover=True,
        )
        reply = call(editor["exe"], "edit", **req)
    else:
        raise AppError(4, "无匹配的待核实编辑操作")
    _files(run)
    return _finish(run, pending, reply, state, recovered=True)


def _finish(run, req, reply, previous, recovered=False):
    s = run.s
    op = req["op"]
    write = op.endswith("-set")
    location = {k: req[k] for k in ("variable", "row", "field")}
    baseline = reply.pop("baseline")
    if op == "save":
        target = Path(req["file"])
        if reply.get("file") != str(target) or reply["modified"]:
            raise AppError(5, "另存后的文档路径或修改状态不一致")
        meta, checksum = _verify_saved(s, target)
        editor = _editor(s, target, wait=True)
        _files(run)
        s.update(
            work=str(target),
            document=dict(s["document"], path=str(target), rows=meta["rows"], columns=meta["columns"]),
            metadata=meta,
            work_sha256=checksum,
            pending_edits=[],
        )
        s["artifacts"]["sav"] = str(target.relative_to(run.root))
        s.pop("live_metadata", None)
        s.pop("expected", None)
        s.pop("selection", None)
        reply["sha256"] = checksum
        state = "saved"
    else:
        editor = _editor(s, Path(s["work"]))
        state = previous
        if recovered:
            state = (
                "dirty"
                if reply["changed"]
                else req.get("previous", "dirty" if s.get("pending_edits") else "clean")
            )
        elif write:
            if reply["value"] != req["value"] or reply["changed"] != (
                reply["before"] != reply["value"]
            ):
                raise AppError(4, "客户端回读结果与请求不符")
            if reply["changed"]:
                state = "dirty"
        if state != "edit_unknown" and reply["modified"] != (state == "dirty"):
            raise AppError(4, "客户端修改标记与回读结果不符")
        if write and reply["changed"]:
            pending = s.setdefault("pending_edits", [])
            # Row numbers and variable names can be reused across structural changes.
            start = max((i + 1 for i, e in enumerate(pending) if "table_action" in e), default=0)
            pending[start:] = [
                e for e in pending[start:] if any(e[k] != v for k, v in location.items())
            ]
            pending.append(dict(location, value=reply["value"]))
    s.update(editor=editor, baseline=baseline, edit_state=state)
    if write or op == "save":
        s.pop("pending_edit", None)
    run.record(
        op,
        **location,
        edit_state=state,
        changed=reply.get("changed"),
        file=reply.get("file"),
        recovered=recovered,
    )
    return dict(reply, op=op, edit_state=state, recovered=recovered, **location)
