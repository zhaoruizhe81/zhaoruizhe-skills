"""Write native two-dimensional SPV tables without an SPSS installation.

Layout reference: GNU PSPP Developers Guide, SPSS Viewer File Format,
Light Detail Member Format (v3). Display defaults follow the SPSS 27 sample.
"""

import re
import secrets
import sys
import time
from html import escape
from pathlib import Path
from struct import pack
from zipfile import ZIP_DEFLATED, ZipFile

from .errors import AppError
from .light_table import _MAX_CATEGORIES, _MAX_CELLS
from .spv import _MAX_MEMBER, _MAX_MEMBERS, _MAX_XML
from .spv_chart import add_chart, check_output, validate_chart, write_member

_COMMAND = "spssq"
# Format target. Without it Statistics 27 prompts for legacy conversion on open.
_VERSION = "27000100"
_SUBTYPE = "Numeric Table"
# SPSS format type, field width (40), then decimal places in the low byte.
_NUMERIC_FORMATS = {"number": 0x052800, "percent": 0x1F2800}
_INVALID_XML = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]")


def _fields(obj, allowed, key):
    if not isinstance(obj, dict):
        raise ValueError(f"{key} 必须是 JSON 对象")
    for field in obj:
        if field not in allowed:
            raise ValueError(f"{key} 含未知字段 {field!r}")


def _text(value, key):
    if not isinstance(value, str) or not value.strip() or _INVALID_XML.search(value):
        raise ValueError(f"{key} 必须是非空且符合 XML 字符要求的字符串")
    return value


def _array(value, key):
    if not isinstance(value, list) or not value:
        raise ValueError(f"{key} 必须是非空数组")
    return value


def _categories(labels, key):
    # Adjacent paths share a parent. Leaves keep their original matrix indices.
    roots = []
    count = 0
    for i, entry in enumerate(labels):
        path = entry if isinstance(entry, list) else [entry]
        if not 1 <= len(path) <= 33:
            raise ValueError(f"{key}[{i}] 应为标签或包含 1 至 33 个标签的路径")
        children = roots
        for level, label in enumerate(path):
            _text(label, f"{key}[{i}][{level}]")
            if level == len(path) - 1:
                children.append((label, i))
                count += 1
            else:
                if not children or children[-1][0] != label or not isinstance(children[-1][1], list):
                    children.append((label, []))
                    count += 1
                children = children[-1][1]
        if count > _MAX_CATEGORIES:
            raise ValueError(f"{key} 含分组在内的类别数量超过读取上限 {_MAX_CATEGORIES}")
    return roots


def _footnotes(table, key):
    notes = table.get("footnotes", [])
    if not isinstance(notes, list) or len(notes) > 65536:
        raise ValueError(f"{key}.footnotes 应为最多 65536 项的数组")
    refs = {}
    texts = []
    for i, note in enumerate(notes):
        field = f"{key}.footnotes[{i}]"
        target = None
        if isinstance(note, dict):
            _fields(note, {"text", "row", "column"}, field)
            row, col = note.get("row"), note.get("column")
            if not (
                type(row) is int
                and 1 <= row <= len(table["rows"])
                and type(col) is int
                and 1 <= col <= len(table["columns"])
                and table["values"][row - 1][col - 1] is not None
            ):
                raise ValueError(f"{field} 需要从 1 开始的行列号，且目标单元格不能为 null")
            target = (row - 1, col - 1)
            note = note.get("text")
        texts.append(_text(note, field))
        refs.setdefault(target, []).append(i)
    return texts, refs


def _validate_table(table, key):
    _fields(table, {"title", "rows", "columns", "values", "decimals", "formats", "footnotes"}, key)
    _text(table.get("title"), f"{key}.title")
    height = len(_array(table.get("rows"), f"{key}.rows"))
    width = len(_array(table.get("columns"), f"{key}.columns"))
    if max(height, width) > _MAX_CATEGORIES:
        raise ValueError(f"{key} 行数或列数超过读取上限 {_MAX_CATEGORIES}")
    if height * width > _MAX_CELLS:
        raise ValueError(f"{key} 行数与列数的乘积超过读取上限 {_MAX_CELLS}")
    decimals = table.get("decimals", 2)
    if not isinstance(decimals, list):
        decimals = [decimals] * width
    if len(decimals) != width or any(type(d) is not int or not 0 <= d <= 16 for d in decimals):
        raise ValueError(f"{key}.decimals 应为 0 至 16 的整数，或每列一个这样的整数")
    formats = table.get("formats", "number")
    if not isinstance(formats, list):
        formats = [formats] * width
    if len(formats) != width or any(
        not isinstance(f, str) or f not in _NUMERIC_FORMATS for f in formats
    ):
        raise ValueError(f"{key}.formats 应为 number、percent 或每列一个这样的格式")
    codes = [_NUMERIC_FORMATS[f] | d for f, d in zip(formats, decimals, strict=True)]
    values = _array(table.get("values"), f"{key}.values")
    if len(values) != len(table["rows"]):
        raise ValueError(f"{key}.values 行数与 rows 不一致")
    cells = 0
    record_bytes = 0
    for r, row in enumerate(values):
        if not isinstance(row, list) or len(row) != width:
            raise ValueError(f"{key}.values[{r}] 列数与 columns 不一致")
        for c, value in enumerate(row):
            if value is None:
                continue
            cells += 1
            # Even before headers and modifiers, a number takes 22 bytes. A text
            # record needs 23 bytes plus both copies of its UTF-8 payload.
            record_bytes += 23 + 2 * len(value) if isinstance(value, str) else 22
            if record_bytes > _MAX_MEMBER:
                raise ValueError(f"{key} 单元格数据超过读取上限 {_MAX_MEMBER} 字节")
            if isinstance(value, str):
                if _INVALID_XML.search(value):
                    raise ValueError(f"{key}.values[{r}][{c}] 含无效文本字符")
                continue
            # SPSS reserves the most negative double for system missing.
            if type(value) not in (int, float) or not -sys.float_info.max < value <= sys.float_info.max:
                raise ValueError(f"{key}.values[{r}][{c}] 需要有效的 SPSS 双精度数值、字符串或 null")
            if type(value) is int and float(value) != value:
                raise ValueError(f"{key}.values[{r}][{c}] 转换为双精度会丢失整数精度")
    return codes, cells, _footnotes(table, key)


def _block(data):
    return pack("<I", len(data)) + data


def _string(text):
    return _block(text.encode("utf-8"))


def _modifier(refs):
    if not refs:
        return b"X"
    # IBM 27 regression tables use zero-based 16-bit references and empty style overrides.
    settings = _block(pack("<II", 5, 0) + b"XX") + b"XX"
    return b"1" + pack(f"<I{len(refs)}HI", len(refs), *refs, 0) + _block(settings)


def _label(text, fixed=False, refs=None):
    # RawValue 03: localized text, modifier, empty resource ID, original text, fixed flag.
    if len(text) > _MAX_MEMBER // 2:
        raise ValueError("表格文字超过成员大小上限")
    encoded = _string(text)
    if len(encoded) * 2 > _MAX_MEMBER:
        raise ValueError("表格文字超过成员大小上限")
    return b"\x03" + encoded + _modifier(refs) + pack("<I", 0) + encoded + bytes([fixed])


def _appearance():
    areas = bytearray()
    # Title, caption, footer, corner, column labels, row labels, data, layers.
    for i, (horizontal, vertical, top, bottom) in enumerate(
        [
            (0, 0, 1, 8),
            (2, 1, 1, 1),
            (2, 1, 3, 4),
            (2, 3, 4, 1),
            (0, 3, 3, 3),
            (2, 1, 4, 3),
            (64173, 1, 4, 3),
            (2, 3, 1, 4),
        ],
        1,
    ):
        areas += bytes([i, 0x31]) + _string("SansSerif")
        areas += pack("<fI?II", 15 if i == 1 else 12, i == 1, False, horizontal, vertical)
        areas += _string("#264a60" if i in (4, 5, 6) else "#010205")
        areas += _string({6: "#e0e0e0", 7: "#f9f9fb"}.get(i, "#ffffff"))
        areas += bytes(9)  # No alternating colors.
        left, right = (24, 24) if i == 3 else (8, 11)
        areas += pack("<4I", left, right, top, bottom)

    # These three sections use big-endian fields inside little-endian length prefixes.
    borders = pack(">II", 1, 19)
    for i in range(19):
        color = 0xFF152935 if i <= 10 else 0xFFE0E0E0 if i == 18 else 0xFFAEAEAE
        borders += pack(">III", i, i in (8, 10, 15, 18), color)
    borders += bytes(4)
    printing = pack(">I6BII", 1, 0, 0, 0, 0, 0, 0, 2, 0)
    settings = pack(">III5BI", 1, 4, 0, 1, 1, 1, 1, 0, 24) + bytes(24)
    settings += pack(">II", 0, 7) + b"default" + bytes(82)
    return bytes(areas) + _block(borders) + _block(printing) + _block(settings)


def _formats():
    locale = _string("zh_Hans_CN.UTF-8")
    numeric = pack("<I", time.localtime().tm_year - 69) + b".,"
    currencies = pack("<I", 5) + _string("-,,,") * 5
    prefix = pack("<I", 0) + locale + bytes([0, 0, 0, 0, 0, 0, 1]) + numeric + currencies
    # X1 display flags, X2 automatic heights and no style overrides, X3 provenance.
    display = pack("<6Bii", 0, 1, 0, 9, 2, 2, -1, -1) + bytes(18) + b"\x01"
    overrides = bytes(12) + _block(bytes(8))
    source = pack("<HI", 1, 5) + _string(_COMMAND) + _string("")
    source += _string("zh-cn") + _string("UTF-8") + locale + bytes([0, 1, 1, 1]) + numeric
    source += pack("<dB", 0.0001, 1) + _string("") + _string("") + pack("<III", 0, int(time.time()), 0)
    source += currencies + b".\x00" + pack("<II", 2_000_000, 0)
    return prefix + _block(_block(display + _block(overrides)) + _block(source))


def _append(data, record):
    if len(data) + len(record) > _MAX_MEMBER:
        raise ValueError(f"表格成员超过读取上限 {_MAX_MEMBER} 字节")
    data.extend(record)


def _dimension(data, index, categories):
    def emit(nodes):
        for label, child in nodes:
            _append(data, _label(label))
            if isinstance(child, list):
                data.extend(pack("<2xBIII", 1, 2, 0xFFFFFFFF, len(child)))
                emit(child)
            else:
                data.extend(pack("<3xIII", 2, child, 0))

    data.extend(_label(("行", "列")[index]))
    data.extend(pack("<BBI3BII", 0, index, 2, 1, 0, 1, index, len(categories)))
    emit(categories)


def _light_table(table, table_id, codes, cells, notes):
    data = bytearray(pack("<HI5B5Iq", 1, 3, 1, 0, 0, 0, 1, 21, 67, 96, 48, 160, table_id))
    texts, refs = notes
    data += _label(table["title"], refs=refs.get(None)) + _label(_SUBTYPE, fixed=True) + b"1"
    _append(data, _label(table["title"]))
    data += b"XX" + pack("<I", len(texts))
    for text in texts:
        _append(data, _label(text) + b"X" + pack("<I", 1))
    data += _appearance() + _formats()
    data += pack("<I", 2)
    for i, axis in enumerate(("rows", "columns")):
        _dimension(data, i, _categories(table[axis], axis))
    width = len(codes)
    data += pack("<6I", 0, 1, 1, 0, 1, cells)
    # SPSS 27 emits columns in turn with row-major indices. Only null omits a record.
    for c, code in enumerate(codes):
        for r, row in enumerate(table["values"]):
            value = row[c]
            if value is None:
                continue
            index = r * width + c
            references = refs.get((r, c))
            if isinstance(value, str):
                _append(data, pack("<Q", index) + _label(value, refs=references))
            else:
                _append(data, pack("<QB", index, 1) + _modifier(references) + pack("<Id", code, value))
    return data


def _text_container(kind, label, value):
    body = escape(value, quote=False).replace("\r\n", "\n").replace("\r", "\n").replace("\n", "<BR>")
    return (
        '<container text-align="left" visibility="visible" width="1651px">'
        f'<label>{label}</label><vtx:text commandName="{_COMMAND}" creator-version="{_VERSION}" type="{kind}">'
        '<html xmlns="http://www.w3.org/1999/xhtml" lang="en"><![CDATA['
        f'<head><style type="text/css"></style></head><BR>{body}]]></html></vtx:text></container>'
    )


def _heading(spec, entries):
    namespace = "http://xml.spss.com/spss/viewer/viewer-"
    xml = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        f'<heading xmlns="{namespace}tree" xmlns:vtx="{namespace}text" xmlns:vtb="{namespace}table" '
        f'creator="{_COMMAND}" creator-version="{_VERSION}" lockReader="false"><label>输出</label>',
        f'<heading commandName="{_COMMAND}" creator-version="{_VERSION}" locale="zh-Hans-CN" olang="zh-cn">',
        f"<label>{escape(spec['title'], quote=False)}</label>",
        _text_container("title", "标题", spec["title"]),
    ]
    if "text" in spec:
        xml.append(_text_container("text", "说明", spec["text"]))
    for table, table_id, member in entries:
        xml.append(
            '<container text-align="left" visibility="visible">'
            f"<label>{escape(table['title'], quote=False)}</label>"
            f'<vtb:table commandName="{_COMMAND}" creator-version="{_VERSION}" subType="{_SUBTYPE}" tableId="{table_id}" type="table">'
            f"<vtb:tableStructure><vtb:dataPath>{member}</vtb:dataPath></vtb:tableStructure>"
            "</vtb:table></container>"
        )
    return "".join(xml) + "</heading></heading>"


def write_spv(spec: dict, path: Path) -> dict:
    """Write a new SPV. See examples/mixed-table.json. Raise ValueError for invalid input.

    Strings are literal, null leaves a cell blank. Numeric formats (number or percent)
    and decimals can be scalar or per column. PCT adds a percent sign without scaling.
    Rows and columns can include outer-to-inner paths. Footnote strings refer to the
    title; objects with text, row and column refer to a 1-based, non-null cell.
    """
    path = Path(path)
    if path.suffix.lower() != ".spv":
        raise ValueError("输出文件扩展名应为 .spv")
    _fields(spec, {"title", "text", "tables", "charts"}, "spec")
    title = _text(spec.get("title"), "title")
    if "text" in spec:
        _text(spec["text"], "text")
    tables = _array(spec.get("tables"), "tables")
    charts = spec.get("charts", [])
    if not isinstance(charts, list):
        raise ValueError("charts 必须是数组")
    if len(tables) + 3 * len(charts) + 2 > _MAX_MEMBERS:
        raise ValueError("SPV 成员数量超过读取上限")
    formats = [_validate_table(table, f"tables[{i}]") for i, table in enumerate(tables)]
    if 2 * len(title) + len(spec.get("text", "")) + sum(len(t["title"]) for t in tables) > _MAX_XML:
        raise ValueError("输出标题和说明超过 XML 大小上限")
    for chart in charts:
        validate_chart(chart)
    first_id = secrets.randbits(62) - (1 << 63)
    entries = [
        (table, first_id + i, f"{i:011d}_lightTableData.bin")
        for i, table in enumerate(tables, start=1 + int("text" in spec))
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    output = path.open("xb")
    try:
        with output, ZipFile(output, "w", ZIP_DEFLATED) as archive:
            for (table, table_id, member), options in zip(entries, formats, strict=True):
                write_member(archive, member, _light_table(table, table_id, *options))
            write_member(archive, "outputViewer0000000000_heading.xml", _heading(spec, entries))
            for index, chart in enumerate(charts, 1):
                add_chart(archive, chart, index)
            write_member(archive, "META-INF/MANIFEST.MF", b"allowPivoting=true")
        check_output(path)
    except AppError as exc:
        path.unlink(missing_ok=True)
        raise ValueError(str(exc)) from exc
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    summary = []
    for table, (_, cells, _) in zip(tables, formats, strict=True):
        rows, columns = len(table["rows"]), len(table["columns"])
        summary.append({"title": table["title"], "rows": rows, "columns": columns, "cells": cells})
    return {
        "path": str(path),
        "title": title,
        "table_count": len(tables),
        "tables": summary,
        "chart_count": len(charts),
    }
