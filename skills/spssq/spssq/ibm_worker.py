"""One request per statisticspython3.bat invocation. No imports from the CLI.

IBM Statistics 32 Python Reference, ch. 3 (SpssClient and Viewer objects).
Command Syntax Reference, OUTPUT ACTIVATE / OUTPUT NAME: the session name
is bracketed in the Viewer title. Assigning a duplicate would rename its owner.
"""

import hashlib
import json
import ntpath
import os
import re
import sys
from pathlib import Path, PureWindowsPath


def _probe(client, identify=False):
    doc = client.GetActiveDataDoc()
    if doc is None:
        raise RuntimeError("没有活动数据集")
    info = dict(
        path=doc.GetDocumentPath(),
        dataset=doc.GetDatasetName(),
        rows=doc.GetCaseCount(),
        columns=doc.GetVariableCount(),
    )
    if identify:
        ui = doc.GetDataUI()
        info.update(
            title=ui.GetTitleText(), visible=bool(ui.GetVisible()), modified=bool(doc.IsModified())
        )
    return info


def _absolute(value, suffix):
    if not isinstance(value, str) or "\x00" in value or value.endswith(("\\", "/")):
        return False
    path = PureWindowsPath(value)
    reserved = ntpath.isreserved(value) if hasattr(ntpath, "isreserved") else path.is_reserved()
    return (
        (path.is_absolute() or Path(value).is_absolute())
        and path.suffix.lower() == suffix
        and ":" not in path.name
        and not reserved
    )


def _key(path):
    return ntpath.normcase(ntpath.normpath(path))


def _check_data(client, request):
    actual = _probe(client)
    expected = request.get("path")
    if (
        not _absolute(expected, ".sav")
        or not _absolute(actual["path"], ".sav")
        or _key(expected) != _key(actual["path"])
    ):
        raise ValueError(f"工作副本 path 不匹配，期望 {expected!r}，实际 {actual['path']!r}")
    for field in ("rows", "columns"):
        count = request.get(field)
        if type(count) is not int or count < 0 or actual[field] != count:
            raise ValueError(f"{field} 不匹配，期望 {count!r}，实际 {actual[field]!r}")
    name = request.get("dataset")
    if name is not None and (not isinstance(name, str) or name != actual["dataset"]):
        raise ValueError(f"dataset 不匹配，期望 {name!r}，实际 {actual['dataset']!r}")
    if request.get("clean") and client.GetActiveDataDoc().IsModified():
        raise RuntimeError("工作数据已被编辑，停止操作")


def _open(client, request):
    path = _file(request, ".sav")
    doc = client.GetActiveDataDoc()
    if (
        not doc
        or not doc.GetDataUI().GetVisible()
        or doc.GetDataUI().GetTitleText() != request["title"]
    ):
        raise RuntimeError("IBM 客户端和目标数据编辑器不匹配")
    if doc.IsModified() or not os.path.isfile(path):
        raise RuntimeError("原编辑器存在未保存修改或副本不存在")
    opened = client.OpenDataDoc(path)
    if not opened or _key(opened.GetDocumentPath()) != _key(path):
        raise RuntimeError("打开的工作副本路径不匹配")
    return _probe(client)


def _documents(client):
    docs = client.GetOutputDocuments()
    return [docs.GetItemAt(i) for i in range(docs.Size())]


def _viewer_name(doc):
    title = doc.GetOutputUI().GetTitleText()
    names = re.findall(r"\[([^\[\]]+)\]", title)
    if len(names) != 1:
        raise RuntimeError(f"无法唯一识别查看器标题中的 [名称]，实际 {title!r}")
    return names[0].casefold()


def _current(client, name):
    docs = _documents(client)
    matches = [d for d in docs if _viewer_name(d) == name.casefold()]
    if len(matches) != 1 or not matches[0].IsDesignatedOutputDoc():
        raise RuntimeError(f"需要唯一且当前指定的输出 [{name}]，匹配 {len(matches)} 个")
    if any(d is not matches[0] and d.IsDesignatedOutputDoc() for d in docs):
        raise RuntimeError("多个查看器同时标为指定输出，请检查同名 SPV")
    return matches[0]


def _assert_new(doc, previous):
    if doc is None or any(doc.IsEqualTo(old) for old in previous):
        raise RuntimeError("SPSS 未返回独立的新输出文档")
    if not doc.IsDesignatedOutputDoc():
        raise RuntimeError("新文档未成为指定输出")


def _prepare(client, request, name):
    if request.get("marker"):
        if __package__:
            from .viewer_prepare import checkpoint
        else:
            from viewer_prepare import checkpoint
        with checkpoint(request) as progress:
            return _prepare_once(client, request, name, progress)
    return _prepare_once(client, request, name)


def _prepare_once(client, request, name, progress=None):
    previous = _documents(client)
    if progress and progress.exists():
        doc = progress.resume(previous, _viewer_name)
        previous = [d for d in previous if d is not doc]
        _assert_new(doc, previous)
    else:
        if request.get("resume_only"):
            raise RuntimeError("查看器创建回执已丢失，禁止重复创建")
        if any(_viewer_name(d) == name.casefold() for d in previous):
            raise ValueError(f"输出 [{name}] 已存在，停止重复创建")
        _check_data(client, request)
        if progress:
            progress.start()
        request["_dispatched"] = True
        doc = client.NewOutputDoc()  # Automatically designated, no name argument.
        _assert_new(doc, previous)
        if doc.GetDocumentPath() or not _empty(client, doc):
            raise RuntimeError("新输出文档已有文件或内容")
        if not doc.GetOutputUI().GetVisible():
            _check_data(client, request)
            doc.GetOutputUI().SetVisible(True)
        if progress:
            progress.created(_viewer_name(doc))
    ui = doc.GetOutputUI()
    if doc.GetDocumentPath() or not ui.GetVisible():
        raise RuntimeError("待命名查看器已有文件或不可见")
    command = f"OUTPUT NAME {name}."
    if any(not doc.IsEqualTo(d) and _viewer_name(d) == name.casefold() for d in _documents(client)):
        raise RuntimeError(f"命名前出现同名输出 [{name}]")
    _check_data(client, request)
    _assert_new(doc, previous)
    if _viewer_name(doc) != name.casefold():
        if not _empty(client, doc):
            raise RuntimeError("待命名查看器内容已改变")
        if progress:
            progress.naming()
        request["_dispatched"] = True
        client.RunSyntax(command)
    if not _current(client, name).IsEqualTo(doc) or not ui.GetVisible():
        raise RuntimeError(f"新查看器 [{name}] 身份或可见性校验失败")

    # Some Viewer preferences echo syntax. Only discard our exact single echo.
    items = doc.GetOutputItems()
    if items.Size() == 2 and items.GetItemAt(0).GetType() == client.OutputItemType.ROOT:
        item = items.GetItemAt(1)
        if (
            item.GetType() == client.OutputItemType.LOG
            and item.GetSpecificType().GetTextContents().strip() == command
        ):
            _check_data(client, request)
            doc.ClearSelection()
            item.SetSelected(True)
            if (
                item.IsSelected()
                and doc.IsDesignatedOutputDoc()
                and doc.GetOutputItems().Size() == 2
                and item.GetSpecificType().GetTextContents().strip() == command
            ):
                request["_dispatched"] = True
                doc.Delete()
    if not _empty(client, doc):
        raise RuntimeError("命名后输出文档含有意外内容，已停止")
    if progress:
        progress.named()
    return {"output": name, "title": ui.GetTitleText()}


def _empty(client, doc):
    items = doc.GetOutputItems()
    return items.Size() == 0 or (
        items.Size() == 1 and items.GetItemAt(0).GetType() == client.OutputItemType.ROOT
    )


def _matrix(array):
    rows, columns = array.GetNumRows(), array.GetNumColumns()
    result = [[array.GetValueAt(r, c) for c in range(columns)] for r in range(rows)]
    if any(not isinstance(value, str) for row in result for value in row):
        raise RuntimeError("SPSS 未返回单元格显示字符串")
    return result


def _item_state(item, result):
    # Keep the root stable as the pre-submission baseline. Selection and focus
    # are transient and are checked separately by the indexed capture operation.
    if result["kind"] == "root":
        return
    if hasattr(item, "GetTreeLevel"):
        level = item.GetTreeLevel()
        if type(level) is int:
            result["level"] = level
    if result["kind"] == "head":
        return
    for key, getter in (("visible", "IsVisible"), ("page_break", "GetPageBreak")):
        method = getattr(item, getter, None)
        if method is not None:
            value = method()
            if type(value) in (bool, int) and value in (0, 1):
                result[key] = bool(value)


def _text_contents(obj):
    value = obj.GetTextContents()
    if not isinstance(value, str):
        raise RuntimeError("SPSS 未返回输出项正文")
    return value


def _table_contents(table, result):
    pivot = result["kind"] == "pivot"
    result["cells"] = _matrix(table.DataCellArray())
    for key, getter in (("row_labels", "RowLabelArray"), ("column_labels", "ColumnLabelArray")):
        if pivot or hasattr(table, getter):
            result[key] = _matrix(getattr(table, getter)())
    if pivot or hasattr(table, "GetTitleText"):
        result["title"] = table.GetTitleText()
    if hasattr(table, "GetCaptionText"):
        result["caption"] = table.GetCaptionText()


def _output_type_name(client, code):
    # IBM runs this file both as a script and as an import of documents.py.
    if __package__:
        from .documents import _output_type
    else:
        from documents import _output_type
    return _output_type(client, code)


def _chart_contents(client, item, result):
    # Static image charts lack a visualization XML document. Never publish the
    # XML itself, which can include individual cases and private data labels.
    chart = item.GetSpecificType()
    if not hasattr(chart, "SPSSSubtype"):
        return
    result["chart_type"] = _output_type_name(client, chart.SPSSSubtype())
    if result["chart_type"] not in ("CHART", "GRAPHBOARD") or not hasattr(item, "GetXML"):
        return
    xml = item.GetXML()
    if not isinstance(xml, str) or not xml.strip():
        raise RuntimeError("SPSS 未返回可读取的图表 XML")
    result["xml_sha256"] = hashlib.sha256(xml.encode("utf-8")).hexdigest()


def _describe(client, item, index):
    kind = _output_type_name(client, item.GetType()).lower()
    subtype = item.GetSubType() or ""
    if not isinstance(subtype, str):
        subtype = _output_type_name(client, subtype)
    result = dict(
        index=index,
        kind=kind,
        label=item.GetDescription(),
        subtype=subtype,
        procedure=str(item.GetProcedureName() or ""),
    )
    _item_state(item, result)
    if kind == "pivot":
        _table_contents(item.GetSpecificType(), result)
    elif kind in ("log", "text"):
        result["text"] = _text_contents(item.GetSpecificType())
    elif kind in ("title", "pagetitle"):
        # results.parse reserves 'text' for logs and the active dataset caption.
        result["title_text"] = _text_contents(item.GetSpecificType())
    elif kind in ("warning", "note"):
        obj = item.GetSpecificType()
        if hasattr(obj, "DataCellArray"):
            _table_contents(obj, result)
        elif hasattr(obj, "GetTextContents"):
            result["note_text" if kind == "note" else "text"] = _text_contents(obj)
    elif kind in ("chart", "graphboard"):
        _chart_contents(client, item, result)
    return result


def _list(client, doc):
    items = doc.GetOutputItems()
    return {"items": [_describe(client, items.GetItemAt(i), i) for i in range(items.Size())]}


def _select(client, request, doc):
    index = request.get("index")
    items = doc.GetOutputItems()
    if type(index) is not int or not 0 <= index < items.Size():
        raise ValueError(f"输出 index 越界或无效，实际 {index!r}，共 {items.Size()} 项")
    item = items.GetItemAt(index)
    _check_data(client, request)
    if not doc.IsDesignatedOutputDoc() or _viewer_name(doc) != request["output"].casefold():
        raise RuntimeError("选择前指定输出已切换")
    doc.ClearSelection()
    item.SetCurrentItem()
    item.SetSelected(True)
    if not item.IsCurrentItem() or not item.IsSelected():
        raise RuntimeError(f"未定位到输出项 {index}")
    return {"index": index, "label": item.GetDescription()}


def _file(request, suffix):
    path = request.get("file")
    if not _absolute(path, suffix):
        raise ValueError(f"file 应为 {suffix} 绝对路径，实际 {path!r}")
    return path


def _write(client, request, doc):
    if __package__:
        from .engine_worker import digest
        from .output_files import completed_digest, receipt_path, write_binding, write_receipt
    else:
        from engine_worker import digest
        from output_files import completed_digest, receipt_path, write_binding, write_receipt

    save = request["action"] == "save"
    path = _file(request, ".spv" if save else ".pdf")
    _check_data(client, request)
    expected = request.get("expected_items")
    receipt = None
    if "write_id" in request:
        if expected is None or request["operation"] not in (
            request["action"],
            "raw-" + request["action"],
        ):
            raise ValueError("写入动作或预期输出项无效")
        work = Path(request["path"])
        receipt = receipt_path(work, request["write_id"])
        binding = write_binding(request)
        if os.path.lexists(receipt) or os.path.lexists(receipt.with_suffix(".tmp")):
            raise FileExistsError("已有本次写入回执或临时文件，禁止重放")
        if digest(work) != binding["work_sha256"]:
            raise RuntimeError("写入前工作副本已改变")
    if "viewer_hwnd" in request:
        if __package__:
            from .viewer_prepare import _hwnd
        else:
            from viewer_prepare import _hwnd
        if _hwnd(request["editor_pid"], {request["output"].casefold()}) != request["viewer_hwnd"]:
            raise RuntimeError("写入前查看器句柄已变化")
    if save and any(
        ntpath.basename(d.GetDocumentPath() or "").casefold() == ntpath.basename(path).casefold()
        for d in _documents(client)
    ):
        raise ValueError(f"已有同名 SPV 打开 {path}")
    if expected is not None and _list(client, doc)["items"] != expected:
        raise RuntimeError("写入前查看器内容已变化")
    if not doc.IsDesignatedOutputDoc() or _viewer_name(doc) != request["output"].casefold():
        raise RuntimeError("写入前指定输出已切换")
    # Only ENOENT permits a write. Check after the potentially slow HWND lookup.
    try:
        os.lstat(path)
    except FileNotFoundError:
        pass
    else:
        raise FileExistsError(f"禁止覆盖 {path}")
    request["_dispatched"] = True
    if save:
        doc.SaveAs(path)
    else:
        doc.ExportDocument(
            client.SpssExportSubset.SpssVisible, path, client.DocExportFormat.SpssFormatPdf
        )
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        raise RuntimeError(f"未生成非空文件 {path}")
    reply = {"file": path}
    if expected is not None:
        reply["sha256"] = completed_digest(path)
        if receipt is not None:
            _check_data(client, request)
            if digest(work) != binding["work_sha256"]:
                raise RuntimeError("写入期间工作副本已改变")
            if not doc.IsDesignatedOutputDoc() or _list(client, doc)["items"] != expected:
                raise RuntimeError("写入期间指定查看器或内容已变化")
            write_receipt(receipt, binding, reply["sha256"])
            reply["write_id"] = binding["write_id"]
    return reply


def _verify(client, request):
    path = _file(request, ".spv")
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    previous = _documents(client)
    original = _current(client, request["output"])
    for doc in previous:
        opened = doc.GetDocumentPath()
        if opened and (
            ntpath.basename(opened).casefold() == ntpath.basename(path).casefold()
            or (os.path.exists(opened) and os.path.samefile(opened, path))
        ):
            raise ValueError(f"SPV 已打开或同名，请提供另一个文件名的独立副本，实际 {opened}")
    _check_data(client, request)
    fresh = client.OpenOutputDoc(path)
    _assert_new(fresh, previous)
    if _key(fresh.GetDocumentPath()) != _key(path):
        raise RuntimeError("重新打开的 SPV 路径不匹配")
    try:
        if request.get("native_report"):
            if __package__:
                from .native_worker import examine
            else:
                from native_worker import examine

            def guard():
                _check_data(client, request)
                if not fresh.IsDesignatedOutputDoc() or _key(fresh.GetDocumentPath()) != _key(path):
                    raise RuntimeError("验收副本已切换")

            return examine(client, fresh, request, guard, _list(client, fresh))
        return _list(client, fresh)
    finally:
        _check_data(client, request)
        if not fresh.IsDesignatedOutputDoc() or fresh.IsModified():
            raise RuntimeError("复核文档已切换或被编辑，保留现场")
        original.SetAsDesignatedOutputDoc()
        _current(client, request["output"])
        fresh.CloseDocument()


def handle(client, request):
    """Return the data payload for one connected client, raising on failure."""
    action = request["action"]
    if action in ("probe", "identify"):
        return _probe(client, identify=action == "identify")
    if action == "open":
        return _open(client, request)
    if action not in (
        "prepare",
        "list",
        "select",
        "save",
        "export",
        "verify",
        "edit",
        "designate",
        "document",
    ):
        raise ValueError(f"未知 action {action!r}")
    _check_data(client, request)
    if action == "verify":
        return _verify(client, request)
    name = request.get("output")
    if (
        not isinstance(name, str)
        or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", name)
        or name.upper() in "ALL AND BY EQ GE GT LE LT NE NOT OR TO WITH".split()
    ):
        raise ValueError(f"无效的 output 标识符 {name!r}")
    if action == "prepare":
        return _prepare(client, request, name)
    if action == "designate":
        docs = [d for d in _documents(client) if _viewer_name(d) == name.casefold()]
        if len(docs) != 1 or not docs[0].GetOutputUI().GetVisible():
            raise RuntimeError("未找到唯一可见的本次输出")
        _check_data(client, request)
        if request.get("dirty"):
            if not client.GetActiveDataDoc().IsModified() or _list(client, docs[0])[
                "items"
            ] != request.get("baseline"):
                raise RuntimeError("未保存的工作副本状态或查看器内容不符")
            _check_data(client, request)
        docs[0].SetAsDesignatedOutputDoc()
        return _list(client, _current(client, name))
    doc = _current(client, name)
    if action == "document":
        if __package__:
            from . import documents
        else:
            import documents
        return documents.handle(client, request)
    if action == "edit":
        if __package__:
            from . import edit_worker
        else:
            import edit_worker
        return edit_worker.handle(client, request)
    if action == "list":
        return _list(client, doc)
    if action == "select":
        return _select(client, request, doc)
    return _write(client, request, doc)


def main(request_path, response_path):
    request = {}
    try:
        with open(request_path, encoding="utf-8-sig") as stream:
            request = json.load(stream)
        import SpssClient

        try:
            SpssClient.StartClient()
            data = handle(SpssClient, request)
        finally:
            SpssClient.StopClient()
        response = json.dumps({"ok": True, "data": data}, ensure_ascii=False)
    except Exception as exc:
        failure = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
        if isinstance(request, dict) and request.get("action") in (
            "prepare",
            "edit",
            "save",
            "export",
            "document",
        ):
            failure["dispatched"] = bool(request.get("_dispatched"))
        response = json.dumps(failure, ensure_ascii=False)
    with open(response_path, "w", encoding="utf-8") as stream:
        stream.write(response)


if __name__ == "__main__":
    main(*sys.argv[1:])
