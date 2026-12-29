"""SPSS 27 Python Reference pp. 37–48, 53–77, 82, 101, 104–106. Python 3.8.

Only _program runs inside the visible client's Python integration plug-in.
The external scripting interpreter must never import spss or start a processor.
"""

import json
import math
import os
import re
import runpy
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

if __package__:
    from . import table_model as model
else:
    # run_path in the embedded interpreter does not add this directory to sys.path.
    model = SimpleNamespace(**runpy.run_path(str(Path(__file__).with_name("table_model.py"))))

FIELDS = ("name", "type", "format", "label", "measure")
WRITABLE = ("label", "measure")


def validate(req, kind, fmt, width=None):
    """Validate before dispatch, and again against the live variable."""
    op, row, field = req["op"], req.get("row"), req.get("field")
    if op in ("cell-get", "cell-set"):
        if type(row) is not int or not 1 <= row <= req["rows"] or field is not None:
            raise ValueError("单元格行号须从 1 开始且在个案范围内，不接受 field")
    elif op in ("variable-get", "variable-set"):
        allowed = WRITABLE if op == "variable-set" else (*FIELDS, None)
        if row is not None or field not in allowed:
            raise ValueError("变量属性无效，允许 %s" % (allowed,))
    else:
        raise ValueError("未知编辑操作")
    if op.endswith("-get"):
        if req.get("value") is not None:
            raise ValueError("读取不接受 value")
        return None
    if "value" not in req:
        raise ValueError("缺少 value")
    value = req["value"]
    if field == "measure":
        if not isinstance(value, str) or value.lower() not in ("nominal", "ordinal", "scale"):
            raise ValueError("measure 应为 nominal、ordinal 或 scale")
        if kind == "string" and value.lower() == "scale":
            raise ValueError("字符串变量不支持 scale")
        return value.lower()
    if field == "label" or kind == "string":
        if not isinstance(value, str) or re.search(r"[\x00-\x1f\ud800-\udfff]", value):
            raise ValueError("需要不含控制字符的字符串")
        if field == "label":
            width = 256
        elif width is None and re.fullmatch(r"A[0-9]+", fmt or ""):
            width = int(fmt[1:])
        if not width or len(value.encode("utf-8")) > width:
            raise ValueError("字符串超出字节宽度或宽度未知")
        return value.rstrip(" ")
    if value is not None:
        if type(value) not in (int, float) or (type(value) is int and abs(value) > 2**53):
            raise ValueError("数值变量需要可精确表示的数字或 null")
        if not math.isfinite(value):
            raise ValueError("数值必须有限")
        if re.match(r"(?:A?DATE|DATETIME|EDATE|JDATE|SDATE|W[KD]|MO|QYR|YMDHMS)", fmt or ""):
            raise ValueError("日期格式不接受直接写入数字")
    return value


def _read(spss, req):
    if (
        spss.ActiveDataset() != req["dataset"]
        or spss.GetVariableCount() != req["columns"]
        or spss.GetCaseCount() != req["rows"]
    ):
        raise RuntimeError("活动数据集或行列数已变化")
    names = [spss.GetVariableName(i) for i in range(req["columns"])]
    matches = [i for i, name in enumerate(names) if name.casefold() == req["variable"].casefold()]
    if len(matches) != 1:
        raise ValueError("活动数据集未找到唯一匹配变量")
    index = matches[0]
    width = spss.GetVariableType(index)
    kind = "string" if width else "numeric"
    fmt = spss.GetVariableFormat(index)
    target = validate(req, kind, fmt, width)
    if req["op"].startswith("variable-"):
        attrs = dict(
            name=names[index],
            type=kind,
            format=fmt,
            label=spss.GetVariableLabel(index) or "",
            measure=spss.GetVariableMeasurementLevel(index).lower(),
        )
        return (attrs[req["field"]] if req.get("field") else attrs), target
    if spss.GetWeightVar() or spss.GetSplitVariableNames():
        raise RuntimeError("数据已加权或拆分，无法核实行号")
    # Cursor honors filters. Count the whole column to prove no case was skipped.
    cursor = spss.Cursor([index], accessType="r")
    try:
        cursor.SetUserMissingInclude(True)
        count = 0
        while True:
            rows = cursor.fetchmany(4096)
            if not rows:
                break
            if count < req["row"] <= count + len(rows):
                value = rows[req["row"] - count - 1][0]
            count += len(rows)
        if count != req["rows"]:
            raise RuntimeError("游标个案数不符，请检查筛选设置")
        return (value.rstrip(" ") if width else value), target
    finally:
        cursor.close()


def _write(spss, req, expected):
    if spss.ActiveDataset() != req["dataset"]:
        raise RuntimeError("活动数据集已切换")
    # DataStep() would silently execute unrelated pending transformations.
    spss.StartDataStep()
    try:
        ds = spss.Dataset(req["dataset"])
        if ds.name != req["dataset"] or len(ds) != req["columns"] or len(ds.cases) != req["rows"]:
            raise RuntimeError("数据集名称或行列数发生变化")
        var = ds.varlist[req["variable"]]
        if var.name.casefold() != req["variable"].casefold():
            raise RuntimeError("变量名不匹配")
        kind = "string" if var.type else "numeric"
        value = validate(req, kind, var.format, var.type)
        field = req.get("field")
        if req["op"].startswith("cell-"):
            row = req["row"] - 1
            before = ds.cases[row, var.index][0]
            if kind == "string":
                before = before.rstrip(" ")
            if before != expected:
                raise RuntimeError("写入前单元格已变化")
            ds.cases[row, var.index] = value
        else:
            before = (var.label or "") if field == "label" else var.measurementLevel.lower()
            if before != expected:
                raise RuntimeError("写入前变量属性已变化")
            if field == "label":
                var.label = value
            elif field == "measure":
                var.measurementLevel = value.upper()
    finally:
        spss.EndDataStep()


def _dictionary(var):
    prefix, width, decimals = model.unpack(var.format)
    code, a, b, c = var.missingValues
    if code not in (0, 1, 2, 3, -2, -3):
        raise ValueError("未识别的缺失值定义")
    missing = [dict(lo=model.raw(a), hi=model.raw(b))] if code < 0 else []
    single = [c] if code == -3 else [a, b, c][: max(0, code)]
    missing.extend(dict(lo=x, hi=x) for x in sorted(model.raw(v) for v in single))
    labels = sorted((model.raw(k), v) for k, v in var.valueLabels.data.items())
    return dict(
        name=var.name,
        type="string" if var.type else "numeric",
        width=var.type or width,
        decimals=decimals,
        format=model._fmt(prefix, width, decimals),
        label=var.label or "",
        measure=var.measurementLevel.lower(),
        columns=var.columnWidth,
        align=model.ALIGN[var.alignment],
        role=var.role.lower(),
        values=[dict(value=k, label=v) for k, v in labels],
        missing=missing,
    )


def _set_properties(var, attrs, fields):
    if "name" in fields:
        var.name = attrs["name"]
    if "format" in fields:
        prefix, width, decimals = model.unpack(attrs["format"])
        var.format = (model.FORMATS[prefix], width, decimals)
    if "label" in fields:
        var.label = attrs["label"]
    if "measure" in fields and attrs["measure"] != "unknown":
        var.measurementLevel = attrs["measure"].upper()
    if "columns" in fields:
        var.columnWidth = attrs["columns"]
    if "align" in fields:
        var.alignment = model.ALIGN.index(attrs["align"])
    if "role" in fields:
        var.role = attrs["role"].title()
    if "values" in fields:
        if attrs["values"]:
            var.valueLabels = {a["value"]: a["label"] for a in attrs["values"]}
        elif var.valueLabels.data:
            del var.valueLabels
    if "missing" in fields:
        parts = []
        ranges = False
        for pair in attrs["missing"]:
            parts.append(pair["lo"])
            if pair["hi"] != pair["lo"]:
                ranges = True
                parts.append(pair["hi"])
        count = len(parts)
        var.missingValues = [-count if ranges else count] + parts + [None] * (3 - count)


def _mutate(ds, action, p, variables, columns, result):
    # IBM 27 Python Reference pp. 59–68. Both insert methods take the index last.
    r, c = p.get("row", 1) - 1, p.get("column", 1) - 1
    if action == "write":
        for i, row in enumerate(result, r):
            for j, value in enumerate(row, c):
                if model.raw(ds.cases[i, j][0]) != value:
                    ds.cases[i, j] = value
    elif action == "insert-rows":
        for i in range(r, r + result):
            ds.cases.insert([col[i] for col in columns], i)
    elif action == "delete-rows":
        for i in reversed(range(r, r + result)):
            del ds.cases[i]
    elif action == "insert-columns":
        for i in range(c, c + result):
            attrs = variables[i]
            ds.varlist.insert(attrs["name"], attrs["width"] if attrs["type"] == "string" else 0, i)
            _set_properties(ds.varlist[i], attrs, set(model.FIELDS) - {"name"})
    elif action == "delete-columns":
        for i in reversed(range(c, c + result)):
            del ds.varlist[i]
    elif action == "property":
        index = next(
            i for i in range(len(ds)) if ds.varlist[i].name.casefold() == p["variable"].casefold()
        )
        var, attrs = ds.varlist[index], variables[index]
        target_type = attrs["width"] if attrs["type"] == "string" else 0
        if var.type != target_type:
            var.type = target_type
            _set_properties(var, attrs, set(model.FIELDS) - {"name"})
            for row, v in enumerate(columns[index]):
                if model.raw(ds.cases[row, index][0]) != v:
                    ds.cases[row, index] = v
        else:
            field = p["field"]
            _set_properties(var, attrs, {"format" if field in ("width", "decimals") else field})


def _table_step(spss, req, verify):
    rows, width = (req["after_rows"], req["after_columns"]) if verify else (req["rows"], req["columns"])
    if (
        spss.ActiveDataset() != req["dataset"]
        or spss.GetWeightVar()
        or spss.GetSplitVariableNames()
        or spss.GetCaseCount() != rows
        or spss.GetVariableCount() != width
    ):
        raise RuntimeError("数据集、行列数、加权或拆分状态不符")
    if rows:
        cursor = spss.Cursor([0], accessType="r")
        try:
            cursor.SetUserMissingInclude(True)
            count = 0
            while True:
                chunk = cursor.fetchmany(4096)
                if not chunk:
                    break
                count += len(chunk)
            if count != rows:
                raise RuntimeError("游标个案数不符，请检查筛选设置")
        finally:
            cursor.close()
    spss.StartDataStep()
    try:
        ds = spss.Dataset(req["dataset"])
        if (
            ds.name != req["dataset"]
            or not spss.IsActive(ds)
            or len(ds) != width
            or len(ds.cases) != rows
        ):
            raise RuntimeError("写入前数据集已变化")
        variables = [_dictionary(ds.varlist[i]) for i in range(width)]
        columns = [[] for _ in variables]
        for i in range(rows):
            row = ds.cases[i]
            if len(row) != width:
                raise RuntimeError("个案宽度与字典不符")
            for j, value in enumerate(row):
                columns[j].append(model.raw(value))
        current = model.fingerprint(variables, columns)
        expected = req["after_digest" if verify else "before_digest"]
        if current != expected:
            mismatch = ", ".join(k for k in current if current[k] != expected.get(k))
            raise RuntimeError("实时数据或变量字典回读不一致（%s），保留现场" % mismatch)
        if verify or current == req["after_digest"]:
            return current
        action, params = req["table_action"], req["params"]
        result = model.apply(variables, columns, action, params)
        if model.fingerprint(variables, columns) != req["after_digest"]:
            raise RuntimeError("表格操作预期结果不符")
        req["_mutating"] = True
        _mutate(ds, action, params, variables, columns, result)
    finally:
        spss.EndDataStep()


def _table(spss, req):
    if req["op"] == "table-probe":
        return dict(digest=_table_step(spss, req, True))
    digest = _table_step(spss, req, False)
    if digest is None:
        digest = _table_step(spss, req, True)
    return dict(digest=digest)


def _program(spss, folder):
    folder = Path(folder)
    req = {}
    try:
        req = json.loads((folder / "request.json").read_text(encoding="utf-8"))
        if req["op"] in ("table", "table-probe"):
            result = _table(spss, req)
        else:
            before, target = _read(spss, req)
            result = dict(value=before, changed=False)
        if req["op"].endswith("-set"):
            actual = before
            if before != target:
                _write(spss, req, before)
                actual, _ = _read(spss, req)
            if actual != target:
                raise RuntimeError("写入后回读值不匹配")
            result.update(before=before, value=actual, changed=before != actual)
        payload = json.dumps(result, allow_nan=False)
    except Exception as exc:
        key = "preflight_error" if req.get("op") == "table" and not req.get("_mutating") else "error"
        payload = json.dumps({key: "%s: %s" % (type(exc).__name__, exc)})
    with (folder / "result.json").open("x", encoding="utf-8") as stream:
        stream.write(payload)


def _literal(path):
    # SPSS 27 limits each Python program line to 251 bytes, even in Unicode mode.
    return "(\n" + "\n".join(ascii(path[i : i + 20]) for i in range(0, len(path), 20)) + "\n)"


def _run(client, req):
    with tempfile.TemporaryDirectory(prefix="spssq-edit-") as folder:
        root = Path(folder)
        args = {
            k: req[k]
            for k in (
                "op",
                "dataset",
                "rows",
                "columns",
                "variable",
                "row",
                "field",
                "value",
                "table_action",
                "params",
                "before_digest",
                "after_digest",
                "after_rows",
                "after_columns",
            )
            if k in req
        }
        (root / "request.json").write_text(json.dumps(args, allow_nan=False), encoding="utf-8")
        # Keep variable names, values and data paths out of syntax and Viewer logs.
        script = _literal(str(Path(__file__).resolve()))
        client.RunSyntax(
            "BEGIN PROGRAM PYTHON3.\nimport spss\n"
            f"__import__('runpy').run_path({script})['_program'](spss, {_literal(folder)})\n"
            "END PROGRAM."
        )
        reply = root / "result.json"
        if not reply.is_file():
            raise RuntimeError("客户端 Python 未返回结果，请检查专用查看器")
        result = json.loads(reply.read_text(encoding="utf-8"))
        if "error" in result:
            raise RuntimeError(result["error"])
        return result


def _save(doc, req, ibm):
    target = Path(ibm._file(req, ".sav"))
    if target.parent != Path(req["path"]).parent or not re.fullmatch(
        "edited_[0-9a-f]{32}\\.sav", target.name
    ):
        raise ValueError("另存目标必须为本次工作目录中的新副本")
    try:
        os.lstat(target)
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError("禁止覆盖 %s" % target)
    doc.SaveAs(str(target))
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if not doc.IsActiveDataDoc():
            raise RuntimeError("另存时活动数据集已切换")
        if ibm._key(doc.GetDocumentPath() or "") == ibm._key(str(target)) and not doc.IsModified():
            try:
                with target.open("rb") as stream:
                    if stream.read(4) in (b"$FL2", b"$FL3"):
                        return {"file": str(target)}
            except (FileNotFoundError, PermissionError):
                pass
        time.sleep(0.1)
    raise RuntimeError("另存超时，保留现场，请勿重复保存")


def handle(client, request):
    if __package__:
        from . import ibm_worker as ibm
    else:
        import ibm_worker as ibm

    op, name = request["op"], request["output"]
    path = Path(request["path"])
    if (
        not request.get("dataset")
        or request["dataset"] == "*"
        or path.parent.name != "work"
        or not re.fullmatch(r"Spssq_[0-9a-f]{12}", name)
        or not (
            path.name == "input_" + name[6:] + ".sav"
            or re.fullmatch(r"edited_[0-9a-f]{32}\.sav", path.name)
        )
    ):
        raise ValueError("需要本次工作副本、命名数据集和专用输出")
    if op not in (
        "cell-get",
        "cell-set",
        "variable-get",
        "variable-set",
        "save",
        "verify-save",
        "table",
        "table-probe",
    ):
        raise ValueError("未知编辑操作")
    ibm._check_data(client, request)
    doc, viewer = client.GetActiveDataDoc(), ibm._current(client, name)
    if not doc.GetDataUI().GetVisible() or not viewer.GetOutputUI().GetVisible():
        raise RuntimeError("数据编辑器或专用查看器不可见")
    before = ibm._list(client, viewer)["items"]
    baseline = request.get("baseline", before)
    recovering = request.get("recover") and op in (
        "cell-get",
        "variable-get",
        "verify-save",
        "table-probe",
    )
    if (
        before[: len(baseline)] != baseline
        or (not recovering and before != baseline)
        or any(i["kind"] not in ("root", "log") for i in before)
        or any(i["kind"] != "log" for i in before[len(baseline) :])
    ):
        raise RuntimeError("专用输出内容已变化")
    if "dirty" in request and bool(doc.IsModified()) != request["dirty"]:
        raise RuntimeError("工作副本修改状态不匹配")
    ibm._check_data(client, request)
    if not doc.IsActiveDataDoc() or not viewer.IsEqualTo(ibm._current(client, name)):
        raise RuntimeError("操作前数据或输出已切换")
    if op in ("table", "table-probe") and request.get("clean"):
        # The host checked the SAV digest and computed this result from that SAV.
        # Even an empty StartDataStep/EndDataStep can dirty a clean document.
        if (
            request.get("dirty") is not False
            or doc.IsModified()
            or request["before_digest"] != request["after_digest"]
            or (request["rows"], request["columns"])
            != (request["after_rows"], request["after_columns"])
        ):
            raise RuntimeError("已保存数据与读取请求不符")
        result = dict(digest=request["before_digest"])
    elif op == "verify-save":
        if (
            not path.is_file()
            or not re.fullmatch(r"edited_[0-9a-f]{32}\.sav", path.name)
            or doc.IsModified()
        ):
            raise RuntimeError("活动数据不是已保存的目标副本")
        result = {"file": str(path)}
    elif op == "save":
        if not doc.IsModified():
            raise RuntimeError("没有待保存的修改")
        request["_dispatched"] = True
        result = _save(doc, request, ibm)
        request = dict(request, path=result["file"])
    else:
        request["_dispatched"] = True
        result = _run(client, request)
        if "preflight_error" in result:
            if bool(doc.IsModified()) != request["dirty"]:
                raise RuntimeError(result["preflight_error"] + "，预检期间修改标记发生变化")
        elif op == "table":
            request = dict(request, rows=request["after_rows"], columns=request["after_columns"])
    ibm._check_data(client, request)
    if not doc.IsEqualTo(client.GetActiveDataDoc()) or not viewer.IsEqualTo(ibm._current(client, name)):
        raise RuntimeError("操作后数据或输出已切换")
    after = ibm._list(client, viewer)["items"]
    if after[: len(before)] != before or any(i["kind"] != "log" for i in after[len(before) :]):
        raise RuntimeError("专用查看器出现意外输出，保留现场")
    modified = bool(doc.IsModified())
    if "preflight_error" in result and modified != request["dirty"]:
        raise RuntimeError(result["preflight_error"] + "，预检期间修改标记发生变化")
    return dict(result, baseline=after, modified=modified)
