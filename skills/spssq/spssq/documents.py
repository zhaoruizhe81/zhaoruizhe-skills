"""One SpssClient document action. IBM Python Reference 27/32, ch. 3, apps. B/D.

All indices are native (zero based). Only positional arguments cross the IBM
bridge. This module also runs beside ibm_worker.py outside the CLI package.
"""

import hashlib
import json
import ntpath
import os
import re
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path, PureWindowsPath

if __package__:
    from . import ibm_worker as worker
else:
    import ibm_worker as worker


def _args(params, required="", optional=""):
    missing = set(required.split()) - params.keys()
    extra = params.keys() - set((required + " " + optional).split())
    if missing or extra:
        raise ValueError(f"缺少参数 {sorted(missing)}，多余参数 {sorted(extra)}")


def _int(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"需要 {low} 至 {high} 的整数，实际 {value!r}")
    return value


def _bool(value):
    if type(value) is not bool:
        raise ValueError("需要布尔值")
    return value


def _text(value, empty=False):
    if (
        not isinstance(value, str)
        or (not empty and not value.strip())
        or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", value)
    ):
        raise ValueError("需要有效文本")
    return value


def _token(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=True, sort_keys=True).encode()).hexdigest()


def _output_type(client, code):
    # SPSS 27 can return an OutputItemType from SPSSSubtype(), despite the
    # documented string return type. Do not leak native objects to json.dumps.
    kinds = (
        "ROOT HEAD LOG NOTE PIVOT WARNING TEXT TITLE PAGETITLE CHART MODEL "
        "TREEMODEL GENERIC GRAPHBOARD IMAGE UNKNOWN"
    ).split()
    for key in kinds:
        native = getattr(client.OutputItemType, key, None)
        if native is not None and (code is native or code == native):
            return key
    name = getattr(code, "name", None)
    label = name if isinstance(name, str) else str(code)
    label = label.rsplit(".", 1)[-1].upper()
    return label if label in kinds else "UNKNOWN"


def _kind(client, item):
    return _output_type(client, item.GetType()).lower()


class _Target:
    def __init__(self, client, request):
        self.client, self.request = client, request
        self.name = _text(request.get("output"))
        self.doc = self.item = None
        self.before_write = None
        self.check()

    def bind(self, index):
        items = self.doc.GetOutputItems()
        self.index = _int(index, 0, items.Size() - 1)
        self.item = items.GetItemAt(index)
        self.kind = _kind(self.client, self.item)

    def check(self):
        worker._check_data(self.client, self.request)
        doc = worker._current(self.client, self.name)
        if self.doc is None:
            self.doc = doc
        if not self.doc.IsEqualTo(doc) or not doc.GetOutputUI().GetVisible():
            raise RuntimeError("指定查看器已更换或不可见")
        if self.item is not None:
            items = doc.GetOutputItems()
            if self.index >= items.Size() or not self.item.IsEqualTo(items.GetItemAt(self.index)):
                raise RuntimeError("输出项已移动或被替换")

    def dispatch(self, action, *args):
        self.check()
        if self.before_write:
            self.before_write()
        self.request["_dispatched"] = True
        return action(*args)

    def change(self, read, write, value):
        before = read()
        if before != value:
            self.dispatch(write, value)
        actual = read()
        if actual != value:
            raise RuntimeError("写入后回读不匹配，请检查现场")
        return dict(before=before, value=actual, changed=actual != before, verified=True)


def _choice(value, choices):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"可选值 {list(choices)}，实际 {value!r}")
    return choices[value]


def _enum(value, choices):
    for key, native in choices.items():
        if native == value:
            return key
    raise RuntimeError(f"未知 IBM 枚举值 {value!r}")


def _enum_change(t, read, write, value, choices):
    _choice(value, choices)
    return t.change(lambda: _enum(read(), choices), lambda v: write(choices[v]), value)


def _state(t, ui, value):
    states = t.client.SpssWindowStates
    return _enum_change(
        t,
        ui.GetWindowState,
        ui.SetWindowState,
        value,
        dict(normal=states.SpssNormal, maximized=states.SpssMaximized, minimized=states.SpssMinimized),
    )


def _path(value, extensions, new=True):
    path = Path(_text(value))
    ext = path.suffix.lower()
    win = PureWindowsPath(value)
    if (
        ext not in extensions
        or not path.is_absolute()
        or not worker._absolute(value, ext)
        or win.drive.startswith(("\\\\?", "\\\\."))
        or any(
            part.endswith((".", " ")) or re.search(r'[<>:"|?*\x00-\x1f]', part)
            for part in win.parts[1:]
        )
    ):
        raise ValueError(f"需要 {list(extensions)} 中一种文件的绝对路径")
    if not new:
        if not path.is_file():
            raise FileNotFoundError(value)
    else:
        try:
            path.lstat()
        except FileNotFoundError:
            pass
        else:
            raise FileExistsError(f"禁止覆盖 {path}")
    return path


def _publish(t, destination, write):
    # Never hand IBM an existing path or the final name. Even a racing creator
    # wins over us: rename fails on Windows, link fails on POSIX if dst exists.
    with tempfile.TemporaryDirectory(dir=str(destination.parent)) as folder:
        stage = Path(folder) / ("item" + destination.suffix.lower())
        t.dispatch(write, str(stage))
        if not stage.is_file() or stage.is_symlink() or not stage.stat().st_size:
            raise RuntimeError("未生成非空导出文件")
        t.check()
        if os.name == "nt":
            os.rename(stage, destination)
        else:
            os.link(stage, destination)
    return dict(file=str(destination), bytes=destination.stat().st_size)


def _export(t, file):
    if t.kind == "chart":
        path = _path(file, (".png", ".jpg", ".tiff", ".bmp", ".eps", ".emf"))
        fmt = getattr(t.client.ChartExportFormat, path.suffix[1:].lower())
        export = t.item.ExportToImage
    else:
        if t.kind not in ("pivot", "note", "text", "log", "title", "pagetitle", "warning"):
            raise ValueError("此项不支持单项导出")
        formats = {".pdf": "Pdf", ".txt": "Text", ".xls": "Xls", ".doc": "Doc", ".ppt": "Ppt"}
        path = _path(file, formats)
        fmt = getattr(t.client.DocExportFormat, "SpssFormat" + formats[path.suffix.lower()])
        export = t.item.ExportToDocument
    return _publish(t, path, lambda name: export(name, fmt))


def _outline(client, item, index):
    kind = _kind(client, item)
    result = dict(
        index=index,
        kind=kind,
        label=item.GetDescription(),
        level=item.GetTreeLevel(),
        subtype=str(item.GetSubType() or ""),
        procedure=str(item.GetProcedureName() or ""),
        selected=bool(item.IsSelected()),
        current=bool(item.IsCurrentItem()),
    )
    if kind in ("root", "head"):
        header = item.GetSpecificType()
        result.update(expanded=bool(header.IsExpanded()), children=header.GetChildCount())
    else:
        result.update(visible=bool(item.IsVisible()), page_break=bool(item.GetPageBreak()))
    return result


def _insert(t, p, image=False):
    _args(p, "index file label" if image else "index kind text", "position")
    parent = t.item.GetSpecificType()
    count = parent.GetChildCount()
    pos = _int(p.get("position", count), 0, count)
    if image:
        path = _path(p["file"], (".png", ".jpg", ".gif"), new=False)
        child = t.dispatch(t.doc.CreateImageChartItem, str(path), _text(p["label"]))
    else:
        text = _text(p["text"])
        factories = {
            "head": lambda: t.doc.CreateHeaderItem(text),
            "text": lambda: t.doc.CreateTextItem(text),
            "title": lambda: t.doc.CreateTitleItem(text, False),
            "pagetitle": lambda: t.doc.CreateTitleItem(text, True),
        }
        child = t.dispatch(_choice(p["kind"], factories))
    if child is None:
        raise RuntimeError("SPSS 未创建输出项")
    if parent.GetChildCount() != count:
        raise RuntimeError("父节点子项已变化")
    t.dispatch(parent.InsertChildItem, child, pos)
    if parent.GetChildCount() != count + 1 or not child.IsEqualTo(parent.GetChildItem(pos)):
        raise RuntimeError("插入位置回读不匹配")
    return dict(position=pos, label=child.GetDescription(), kind=_kind(t.client, child), verified=True)


def _viewer(t, op, p):
    doc, ui = t.doc, t.doc.GetOutputUI()
    if op == "list":
        _args(p)
        items = doc.GetOutputItems()
        return dict(items=[_outline(t.client, items.GetItemAt(i), i) for i in range(items.Size())])
    if op == "inspect" and "index" not in p:
        _args(p)
        return dict(
            title=ui.GetTitleText(),
            file=doc.GetDocumentPath(),
            modified=bool(doc.IsModified()),
            header=doc.GetHeaderText(),
            footer=doc.GetFooterText(),
            splitter=ui.GetSplitterPosition(),
        )
    if op in ("header", "footer", "splitter", "state"):
        _args(p, "value")
        if op == "state":
            return _state(t, ui, p["value"])
        if op == "splitter":
            return t.change(
                ui.GetSplitterPosition, ui.SetSplitterPosition, _int(p["value"], 0, ui.GetWidth())
            )
        name = op.title() + "Text"
        return t.change(getattr(doc, "Get" + name), getattr(doc, "Set" + name), _text(p["value"], True))
    t.bind(p.get("index"))
    item = t.item
    if op == "inspect":
        _args(p, "index")
        result = _outline(t.client, item, t.index)
        if t.kind in ("text", "log", "title", "pagetitle"):
            result["text"] = item.GetSpecificType().GetTextContents()
        return result
    if op == "rename":
        _args(p, "index value")
        return t.change(item.GetDescription, item.SetDescription, _text(p["value"]))
    if t.kind in ("head", "root"):
        if op == "insert":
            return _insert(t, p)
        if op in ("expand", "collapse"):
            _args(p, "index")
            header = item.GetSpecificType()
            return t.change(header.IsExpanded, header.SetExpanded, op == "expand")
        raise ValueError("标题节点只支持 inspect、rename、expand、collapse、insert")
    if op in ("show", "hide"):
        _args(p, "index")
        return t.change(item.IsVisible, item.SetVisible, op == "show")
    if op == "export":
        _args(p, "index file")
        return _export(t, p["file"])
    _args(p, "index value")
    if op == "page-break":
        return t.change(item.GetPageBreak, item.SetPageBreak, _bool(p["value"]))
    if op == "text" and t.kind in ("text", "title", "pagetitle"):
        obj = item.GetSpecificType()
        return t.change(obj.GetTextContents, obj.SetTextContents, _text(p["value"], True))
    if op == "align":
        return _align(t, p["value"])
    raise ValueError(f"{t.kind} 不支持 viewer {op}")


def _align(t, value):
    a = t.client.OutputItemAlignment
    return _enum_change(
        t,
        t.item.GetAlignment,
        t.item.SetAlignment,
        value,
        dict(left=a.Left, center=a.Center, right=a.Right),
    )


def _chart_xml(text):
    if re.search(r"<!\s*(?:DOCTYPE|ENTITY)\b", _text(text), re.I):
        raise ValueError("图表 XML 不接受 DTD 或实体声明")
    try:
        root = ET.fromstring(text)
        if root.tag.split("}")[-1] != "visualization":
            raise ValueError("需要 visualization 根元素")
        return ET.canonicalize(text)
    except ET.ParseError as exc:
        raise ValueError("图表 XML 格式无效") from exc


def _chart(t, op, p):
    item = t.item
    if op == "insert":
        return _insert(t, p, image=True)
    if op == "inspect":
        _args(p, "index")
        result = _outline(t.client, item, t.index)
        result.update(
            chart_type=_output_type(t.client, item.GetSpecificType().SPSSSubtype()),
            width=item.GetWidth(),
            height=item.GetHeight(),
            editable=bool(item.IsEditable()),
        )
        return result
    if op == "export":
        _args(p, "index file")
        return _export(t, p["file"])
    if op in ("xml", "set-xml"):
        _args(p, "index" if op == "xml" else "index token value")
        chart = item.GetSpecificType()
        if _output_type(t.client, chart.SPSSSubtype()) not in ("CHART", "GRAPHBOARD"):
            raise ValueError("此图表类型不支持 XML")
        xml = _text(item.GetXML())
        token = _token(t.name, t.index, xml)
        if op == "xml":
            return dict(xml=xml, token=token)
        expected = _chart_xml(p["value"])
        if not item.IsEditable() or p["token"] != token or item.GetXML() != xml:
            raise RuntimeError("图表不可编辑或 XML 已变化")
        t.dispatch(chart.SetXML, p["value"])
        actual = item.GetXML()
        if _chart_xml(actual) != expected:
            raise RuntimeError("图表 XML 回读不匹配，请重新读取")
        return dict(token=_token(t.name, t.index, actual), verified=True)
    _args(p, "index value")
    if op == "align":
        return _align(t, p["value"])
    if op in ("width", "height"):
        return t.change(
            getattr(item, "Get" + op.title()),
            getattr(item, "Set" + op.title()),
            _int(p["value"], 1, 32767),
        )
    raise ValueError(f"未知 chart 操作 {op!r}")


_AREAS = {"data": "DataCellArray", "row_labels": "RowLabelArray", "column_labels": "ColumnLabelArray"}
_FIELDS = {
    "value": "Value",
    "font": "TextFont",
    "size": "TextSize",
    "style": "TextStyle",
    "underline": "TextUnderlined",
    "hidden": "TextHidden",
    "color": "TextColor",
    "background": "BackgroundColor",
    "halign": "HAlign",
    "valign": "VAlign",
    "margin_left": "LeftMargin",
    "margin_right": "RightMargin",
    "margin_top": "TopMargin",
    "margin_bottom": "BottomMargin",
}


def _cell_choices(client, field):
    if field == "style":
        s = client.SpssTextStyleTypes
        return dict(
            regular=s.SpssTSRegular,
            bold=s.SpssTSBold,
            italic=s.SpssTSItalic,
            bold_italic=s.SpssTSBoldItalic,
        )
    if field == "halign":
        h = client.SpssHAlignTypes
        return dict(
            left=h.SpssHAlLeft,
            center=h.SpssHAlCenter,
            right=h.SpssHAlRight,
            decimal=h.SpssHAlDecimal,
            mixed=h.SpssHAlMixed,
        )
    if field == "valign":
        v = client.SpssVAlignTypes
        return dict(top=v.SpssVAlTop, center=v.SpssVAlCenter, bottom=v.SpssVAlBottom)
    return None


def _cell_value(field, value):
    if field in ("underline", "hidden"):
        return _bool(value)
    if field == "size":
        return _int(value, 1, 255)
    if field == "width":
        return _int(value, 1, 32767)
    if field.startswith("margin_"):
        return _int(value, 0, 36)
    if field in ("color", "background"):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", _text(value)):
            raise ValueError("颜色格式为 #RRGGBB")
        # IBM stores red in the least significant byte (Appendix B).
        return int.from_bytes(bytes.fromhex(value[1:]), "little")
    if field == "decimal_alignment":
        return _int(value, 0, 16)
    return _text(value, empty=field == "value")


def _decimals(t, array, row, column, op, p):
    # HDecDigits controls decimal alignment only. Verify actual precision on
    # simple fixed-point formats from the displayed value without footnotes.
    fmt = array().GetNumericFormatAt(row, column)
    separator = _choice(
        fmt, {"#.#": ".", "#,###.##": ".", "#.###,##": ",", "##.#%": ".", "$#,###.##": "."}
    )

    def read():
        cells = array()
        display = cells.GetValueAt(row, column, False).strip().rstrip("%").strip()
        if cells.GetNumericFormatAt(row, column) != fmt or not re.fullmatch(r"[-+$−]*[\d.,]+", display):
            raise RuntimeError("当前单元格不支持按显示值核对小数位数")
        fraction = display.partition(separator)[2]
        if fraction and not fraction.isdigit():
            raise RuntimeError("当前数字格式与显示值不匹配")
        return len(fraction)

    def write(value):
        array().SetNumericFormatAtWithDecimal(row, column, fmt, value)

    if op == "get":
        return dict(value=read())
    return t.change(read, write, _int(p["value"], 0, 16))


def _cell(t, table, op, p):
    required = {"get": "", "set": "value", "format": "field value"}[op]
    _args(p, "index row column " + required, "area field" if op == "get" else "area")
    area = p.get("area", "data")
    array = getattr(table, _choice(area, _AREAS))
    cells = array()
    row = _int(p["row"], 0, cells.GetNumRows() - 1)
    column = _int(p["column"], 0, cells.GetNumColumns() - 1)
    fields = _FIELDS.copy()
    if area == "data":
        fields.update(
            raw="UnformattedValue",
            numeric_format="NumericFormat",
            decimal_alignment="HDecDigits",
            decimals="NumericFormat",
        )
    else:
        fields["width"] = "RowLabelWidth" if area == "row_labels" else "ColumnLabelWidth"
    field = p.get("field", "value")
    suffix = _choice(field, fields) + "At"
    if op == "format" and field in ("raw", "value"):
        raise ValueError("format 仅支持格式属性，修改单元格内容请用 set")
    choices = _cell_choices(t.client, field)

    def read():
        get = getattr(array(), "Get" + suffix)
        value = get(row, column, False) if field == "value" else get(row, column)
        return _enum(value, choices) if choices else value

    def write(value):
        getattr(array(), "Set" + suffix)(row, column, choices[value] if choices else value)

    if field == "decimals":
        result = _decimals(t, array, row, column, op, p)
    elif op == "get":
        result = dict(value=read())
    else:
        if choices:
            _choice(p["value"], choices)
        value = _cell_value(field, p["value"])
        result = t.change(read, write, value)
    if field in ("color", "background"):
        for key in ("value", "before"):
            code = result.get(key)
            if type(code) is int and 0 <= code <= 0xFFFFFF:
                result[key] = "#" + code.to_bytes(3, "little").hex().upper()
    result.update(
        area=area, row=row, column=column, field=field, display=array().GetValueAt(row, column)
    )
    return result


def _shape(table):
    result = {}
    for name, method in _AREAS.items():
        cells = getattr(table, method)()
        result[name] = dict(rows=cells.GetNumRows(), columns=cells.GetNumColumns())
    return result


def _pivot(t, op, p):
    if op == "export":
        _args(p, "index file")
        return _export(t, p["file"])
    table = t.item.GetSpecificType()
    if op == "inspect":
        _args(p, "index")
        return dict(
            title=table.GetTitleText(),
            caption=table.GetCaptionText(),
            areas=_shape(table),
            rotate_rows=bool(table.GetRotateRowLabels()),
            rotate_columns=bool(table.GetRotateColumnLabels()),
        )
    if op in ("get", "set", "format"):
        return _cell(t, table, op, p)
    if op == "transpose":
        _args(p, "index")
        before = _shape(table)["data"]
        t.dispatch(table.PivotManager().TransposeRowsWithColumns)
        after = _shape(t.item.GetSpecificType())["data"]
        if (before["rows"], before["columns"]) != (after["columns"], after["rows"]):
            raise RuntimeError("转置后的行列数不匹配")
        return dict(before=before, value=after, verified=before != after)
    if op == "autofit":
        _args(p, "index")
        before = table.GetWidth()
        t.dispatch(table.Autofit)
        after = table.GetWidth()
        return dict(before=before, value=after, verified=before != after)
    _args(p, "index value")
    fields = {
        "title": "TitleText",
        "caption": "CaptionText",
        "rotate-rows": "RotateRowLabels",
        "rotate-columns": "RotateColumnLabels",
    }
    name = _choice(op, fields)
    value = _bool(p["value"]) if op.startswith("rotate-") else _text(p["value"], True)
    return t.change(getattr(table, "Get" + name), getattr(table, "Set" + name), value)


def _syntax_docs(client):
    docs = client.GetSyntaxDocuments()
    return [docs.GetItemAt(i) for i in range(docs.Size())]


def _syntax_info(t, doc):
    ui = doc.GetSyntaxUI()
    info = dict(
        title=ui.GetTitleText(),
        file=doc.GetDocumentPath(),
        modified=bool(doc.IsModified()),
        visible=bool(ui.GetVisible()),
        designated=bool(doc.IsDesignatedSyntaxDoc()),
    )
    if info["visible"] and info["designated"]:
        info["token"] = _token(t.name, worker._key(t.request["path"]), info, doc.GetSyntax())
    return info


def _syntax_current(t, token=None, expected=None, visible=True):
    docs = _syntax_docs(t.client)
    matches = [d for d in docs if d.IsDesignatedSyntaxDoc()]
    if len(matches) != 1 or (expected is not None and not expected.IsEqualTo(matches[0])):
        raise RuntimeError("指定语法窗口已切换或不唯一")
    doc = matches[0]
    info = _syntax_info(t, doc)
    if not info["designated"] or (
        visible
        and (
            not info["title"]
            or not info["visible"]
            or any(
                not doc.IsEqualTo(other) and other.GetSyntaxUI().GetTitleText() == info["title"]
                for other in docs
            )
        )
    ):
        raise RuntimeError("语法窗口标题不唯一、不可见或已切换")
    if token is not None and token != info.get("token"):
        raise RuntimeError("语法窗口或内容已变化，请重新读取 token")
    return doc, info


def _unopened(docs, path):
    for doc in docs:
        other = doc.GetDocumentPath()
        if other and (
            ntpath.basename(other).casefold() == path.name.casefold()
            or (path.exists() and os.path.exists(other) and path.samefile(other))
        ):
            raise ValueError("同名语法文件或同一文件已打开")


def _new_syntax(t, op, p, previous):
    if op == "new":
        _args(p)
        doc = t.dispatch(t.client.NewSyntaxDoc)
        path = None
    else:
        _args(p, "file")
        path = _path(p["file"], (".sps",), new=False)
        _unopened(previous, path)
        doc = t.dispatch(t.client.OpenSyntaxDoc, str(path))
    if doc is None or any(doc.IsEqualTo(old) for old in previous):
        raise RuntimeError("SPSS 未返回独立的语法窗口")
    actual = doc.GetDocumentPath()
    if (path is None and (actual or doc.GetSyntax().strip())) or (
        path is not None and (not actual or worker._key(actual) != worker._key(str(path)))
    ):
        raise RuntimeError("新语法窗口的路径或内容不匹配")
    ui = doc.GetSyntaxUI()
    if not ui.GetVisible():
        t.before_write = lambda: _syntax_current(t, expected=doc, visible=False)
        t.dispatch(ui.SetVisible, True)
    return _syntax_current(t, expected=doc)[1]


def _syntax(t, op, p):
    if op == "list":
        _args(p)
        return dict(items=[_syntax_info(t, doc) for doc in _syntax_docs(t.client)])
    if op in ("new", "open"):
        return _new_syntax(t, op, p, _syntax_docs(t.client))
    params = {
        "get": "",
        "inspect": "",
        "set": "value",
        "append": "value",
        "replace": "start end value",
        "state": "value",
        "save": "file",
        "close": "",
    }
    _args(p, "token " + _choice(op, params))
    token = _text(p["token"])
    doc, info = _syntax_current(t, token)
    if op == "inspect":
        return info
    text = doc.GetSyntax()
    if op == "get":
        _syntax_current(t, token, doc)
        return dict(info, value=text)
    t.before_write = lambda: _syntax_current(t, token, doc)
    if op == "save":
        path = _path(p["file"], (".sps",))
        _unopened(_syntax_docs(t.client), path)

        def save_copy(name):
            raw = text.encode("utf-8-sig")
            with open(name, "xb") as stream:
                stream.write(raw)
            if Path(name).read_bytes() != raw:
                raise RuntimeError("语法副本回读不匹配")

        # SaveAs could overwrite a concurrent file and rebind the editor.
        return dict(_publish(t, path, save_copy), copy=True, token=token)
    if op == "close":
        if doc.IsModified():
            raise RuntimeError("语法窗口有未保存修改，保留现场")
        t.dispatch(doc.CloseDocument)
        if any(other.IsEqualTo(doc) for other in _syntax_docs(t.client)):
            raise RuntimeError("语法窗口未关闭")
        return dict(closed=True)
    if op == "state":
        result = _state(t, doc.GetSyntaxUI(), p["value"])
    else:
        value = _text(p["value"], empty=True)
        target = text + value if op == "append" else value
        if op == "replace":
            start = _int(p["start"], 0, len(text))
            end = _int(p["end"], start, len(text))
            target = text[:start] + value + text[end:]
        if target != text:
            t.dispatch(doc.SetSyntax, target)
        if doc.GetSyntax().replace("\r\n", "\n") != target.replace("\r\n", "\n"):
            raise RuntimeError("语法内容回读不匹配")
        result = dict(changed=target != text, verified=True)
    return dict(_syntax_current(t, expected=doc)[1], **result)


def handle(client, request):
    """Validate a single request against the live working dataset and designated Viewer."""
    family = request.get("family")
    op = _text(request.get("op"))
    params = request.get("params")
    if not isinstance(params, dict) or not all(isinstance(k, str) for k in params):
        raise ValueError("params 应为 JSON 对象")
    action = _choice(family, dict(viewer=_viewer, pivot=_pivot, chart=_chart, syntax=_syntax))
    target = _Target(client, request)
    if family in ("pivot", "chart"):
        target.bind(params.get("index"))
        kinds = ("head", "root") if family == "chart" and op == "insert" else (family,)
        if target.kind not in kinds:
            raise ValueError(f"输出项类型应为 {kinds}，实际为 {target.kind}")
    result = action(target, op, params)
    target.check()
    if target.item is not None:
        result["index"] = target.index
    return result
