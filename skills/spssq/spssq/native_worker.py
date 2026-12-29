"""IBM Python 3.8. Only the new, independently opened validation copy is touched."""

from pathlib import Path


def examine(client, doc, request, guard, result):
    guard()
    if doc.IsModified():
        raise RuntimeError("新打开的输出已有修改，请检查现场")
    source = Path(request["file"])
    edit = request.get("edit_copy", False)
    render = request.get("render", False)
    items = doc.GetOutputItems()
    details = result["objects"] = []
    for info in result["items"]:
        kind = info["kind"]
        if kind not in ("pivot", "chart"):
            continue
        index = info["index"]
        item = items.GetItemAt(index)
        # In SPSS 27 IsEditable describes chart editing, not pivot cell formatting.
        record = dict(kind=kind, index=index)
        details.append(record)
        if kind == "pivot":
            cells = item.GetSpecificType().DataCellArray()
            if not info["cells"] or not info["cells"][0]:
                raise RuntimeError("透视表没有可核验的单元格")
            current = cells.GetBackgroundColorAt(0, 0)
            expected = 0xF9EEE5 if current != 0xF9EEE5 else 0xF9EFE5
            if edit:
                guard()
                cells.SetBackgroundColorAt(0, 0, expected)
            value = cells.GetBackgroundColorAt(0, 0)
            record["background"] = value
        else:
            if render:
                png = source.parent / ("chart-%d.png" % index)
                if png.exists():
                    raise FileExistsError(str(png))
                guard()
                item.ExportToImage(str(png), client.ChartExportFormat.png)
                record["png"] = png.name
            current = item.GetWidth()
            expected = current + 12 if current < 32000 else current - 12
            if edit:
                guard()
                item.SetWidth(expected)
            value = item.GetWidth()
            record.update(width=value, height=item.GetHeight(), editable=bool(item.IsEditable()))
        if edit:
            if value != expected or value == current:
                raise RuntimeError("编辑未生效，保留现场")
            record["before"] = current
    if edit:
        if not details:
            raise RuntimeError("该文件没有可测试的透视表或图表")
        target = source.with_name("edited_" + source.name)
        if target.exists():
            raise FileExistsError(str(target))
        guard()
        doc.SaveAs(str(target))
        if Path(doc.GetDocumentPath()) != target or not target.is_file():
            raise RuntimeError("SPV 验收副本另存失败")
        result["saved"] = str(target)
    return result
