"""Match supported numeric OMS results to the data in the delivered Viewer file."""

import re
from decimal import Decimal

from . import oxml
from .light_table import read_table
from .oxml import _label, _number, _only, _require
from .oxml_cells import check_cell, check_visible
from .spv import inspect_spv
from .workflow import digest


def _cells(node, row=(), column=(), axis=None, dimension=None, group=()):
    if node.tag == "dimension":
        axis = node.get("axis")
        _require(axis in ("row", "column"), "仅支持行列坐标")
        dimension, group = _label(node), ()
    elif node.tag == "group":
        if node.get("hide") != "true":
            group += (_label(node),)
    elif node.tag == "category":
        # The same leaf (e.g. Total) may occur inside a group and as a margin.
        part = (dimension, group, _label(node))
        if axis == "row":
            row += (part,)
        else:
            column += (part,)
    elif node.tag == "cell":
        yield (row, column), node
        return
    elif node.tag == "caption":
        # The reader exposes footnotes but not the separate caption field.
        _require(not len(node) and _label(node).strip(), "透视表说明结构异常")
        return
    elif node.tag == "footnote":
        return
    else:
        _require(node.tag == "pivotTable", f"未知透视表节点 {node.tag}")
    for child in node:
        yield from _cells(child, row, column, axis, dimension, group)


def _paths(table, axis, first):
    """Attach SPV group spans to leaves in outer-to-inner display order."""
    dims = [d for d in table["dimensions"] if d["axis"] == axis]
    if not dims:
        _require(not first and table[axis + "s"] == [None], f"SPV {axis} 空轴异常")
        return [()]
    paths = table.get(axis + "_paths") or [[v] for v in table[axis + "s"]]
    names = [part[0] for part in first]
    # The binary dimension list is in storage order. Supported axes have at
    # most two dimensions, with the leaf paths specifying their display order.
    for ordered in (dims, dims[::-1]):
        if [d["name"] for d in ordered] != names:
            continue
        result = [()]
        for dim in ordered:
            labels = dim["labels"]
            groups = [()] * len(labels)
            # The reader emits each parent after its children, including when
            # both spans are identical (pair name and variable in a paired t).
            for span in reversed(dim["groups"]):
                start, stop = span["start"], span["stop"]
                _require(0 <= start < stop <= len(labels), "SPV 分组范围异常")
                parent = groups[start]
                for i in range(start, stop):
                    _require(groups[i] == parent, "SPV 分组范围交叉")
                    groups[i] = parent + (span["label"],)
            parts = [(dim["name"], groups[i], label) for i, label in enumerate(labels)]
            result = [prefix + (part,) for prefix in result for part in parts]
        if [[part[2] for part in path] for path in result] == paths:
            return result
    _require(False, f"SPV {axis} 维度或标签路径不符 {table['title']}")


def _matches(cell, value):
    if cell is None:
        return value is None
    if cell.get("null") == "true":
        check_cell(cell, "null")
        return value is None
    if "number" not in cell.attrib:
        check_cell(cell, "text")
        return value == _label(cell)
    check_visible(cell)
    if type(value) not in (float, int):
        return False
    expected = _number(cell)
    actual = Decimal(str(value))
    # IBM writes fewer significant digits to OMS than to the binary table.
    tolerance = 0
    if cell.get("decimals"):
        half_unit = Decimal("0.5").scaleb(-int(cell.get("decimals")))
        tolerance = min(abs(expected) * Decimal("1e-12"), half_unit)
    return abs(actual - expected) <= tolerance


def _notes_match(node, notes):
    expected = [_label(note) for note in node.iter("note")]
    subtype = node.get("subType", "")
    if subtype == "Correlations" or subtype.endswith(" Effect Sizes"):
        # OMS repeats notes at each reference. SPV stores one definition and
        # can list the table-wide listwise N after the cell-specific notes.
        return len(notes) == len(set(notes)) and set(expected) == set(notes)
    if subtype == "Chi Square Tests" and len(expected) == len(notes) == 1:
        # SPV template arguments are raw numbers. Only normalize the known
        # percentage and minimum slots, leaving the statement and counts intact.
        number = r"(\d+|\d*\.\d+)"
        for pattern in (
            rf"(\d+) cells \({number}(%)?\) have expected count less than 5\. "
            rf"The minimum expected count is {number}\.",
            rf"(\d+) 个单元格 \({number}(%)?\) 的期望计数小于 5。最小期望计数为 {number}。",
        ):
            shown = re.fullmatch(pattern, expected[0])
            raw = re.fullmatch(pattern, notes[0])
            if shown and raw:
                return (
                    shown[1] == raw[1]
                    and shown[3] == "%"
                    and Decimal(shown[2]) == Decimal(raw[2])
                    and Decimal(shown[4]) == Decimal(raw[4])
                )
    return expected == notes


def _body(node, table):
    layers = [d for d in table["dimensions"] if d["axis"] == "layer"]
    if not layers:
        return node
    layer = _only(node, "dimension", "layer")
    category = _only(layer, "category")
    _require(
        len(layers) == 1
        and not layers[0]["groups"]
        and layers[0]["name"] == _label(layer)
        and layers[0]["labels"] == [_label(category)],
        f"SPV 单层维度或类别不符 {_label(node)}",
    )
    return _only(category, "dimension")


def _compare_table(node, table):
    title = _label(node)
    _require(
        table["title"] == title and table["subtype"] == node.get("subType"),
        f"SPV 表头或类型不符 {title}",
    )
    _require(_notes_match(node, table.get("footnotes", [])), f"SPV 脚注内容不符 {title}")
    hidden = [_label(g) for g in node.iter("group") if g.get("hide") == "true"]
    _require(
        not hidden or (table["subtype"] == "Chi Square Tests" and hidden == ["A", "B"]),
        f"未知隐藏分组 {title}",
    )
    expected = {}
    order = {}
    for key, cell in _cells(_body(node, table)):
        _require(key not in expected, f"表中存在重名坐标 {title} {key}")
        expected[key] = cell
        order.setdefault(key[0], []).append(key[1])
    _require(expected, f"空表 {title}")
    first_row, first_column = next(iter(expected))
    rows = _paths(table, "row", first_row)
    columns = _paths(table, "column", first_column)
    wanted = list(order)
    # IBM retains the unused 2x2 correction in larger contingency tables.
    # It must be the second row and every cell still has to match None below.
    if (
        table["subtype"] == "Chi Square Tests"
        and len(rows) == len(wanted) + 1
        and rows[1] not in order
        and rows[1]
        in (
            (("Statistics", (), "Continuity Correction"),),
            (("统计", (), "连续性修正"),),
        )
    ):
        wanted.insert(1, rows[1])
    _require(rows == wanted, f"SPV 行分组、标签或次序不符 {title}")
    _require(len(set(columns)) == len(columns), f"SPV 列标签重复 {title}")
    column_set = {col for _, col in expected}
    _require(
        set(columns[: len(column_set)]) == column_set
        and (len(columns) == len(column_set) or node.get("subType") == "Coefficients"),
        f"SPV 列分组或标签不符 {title}",
    )
    # Blank beta in the intercept row and dormant coefficient columns have no OMS cell.
    for i, (row, values) in enumerate(zip(rows, table["values"], strict=True), 1):
        present = []
        for j, (col, value) in enumerate(zip(columns, values, strict=True), 1):
            cell = expected.get((row, col))
            if cell is not None:
                present.append(col)
            if cell is not None and "number" in cell.attrib:
                code = table["numeric_formats"][i - 1][j - 1] or ""
                _require(
                    code.startswith("PCT") == (cell.get("format") == "pct"),
                    f"SPV 百分比格式不一致 {title} 第 {i} 行第 {j} 列",
                )
                _require(
                    code.partition(".")[2] == cell.get("decimals", "0"),
                    f"SPV 数值精度不一致 {title} 第 {i} 行第 {j} 列",
                )
            _require(_matches(cell, value), f"SPV 与 OXML 不一致 {title} 第 {i} 行第 {j} 列")
        _require(present == order.get(row, []), f"SPV 列顺序不符 {title}")
    return len(expected)


def compare_tables(xml, spv, procedure):
    command = _only(oxml._read(xml), "command")
    procedure = procedure.casefold()
    _require(command.get("command").casefold() == procedure, "OXML 过程不符")
    nodes = [
        (t, parent)
        for t, parent in oxml._parts(command)
        if t.tag == "pivotTable" and t.get("subType") != "Notes"
    ]
    inventory = inspect_spv(spv)
    items = []
    heading = None
    for item in inventory["items"]:
        if item["kind"] == "head":
            heading = item["label"] if item["depth"] == 2 and item["visible"] else None
        elif item["kind"] == "pivot":
            items.append((item, heading))
    _require(
        not inventory["counts"]["warnings"] and len(nodes) == len(items) > 0,
        "SPV 存在警告或表格数量不一致",
    )
    cells = 0
    for (node, parent), (pivot, heading) in zip(nodes, items, strict=True):
        nested = parent is not command
        _require(
            pivot["format"] == "lightTable"
            and pivot["depth"] == 2 + int(nested)
            and (not nested or (parent.tag == "heading" and heading == _label(parent)))
            and pivot["visible"]
            and pivot["procedure"].casefold() == procedure
            and pivot["label"] == _label(node)
            and pivot["subtype"] == node.get("subType"),
            f"SPV 过程、表名或可见性不符 {_label(node)}",
        )
        cells += _compare_table(node, read_table(spv, pivot["references"]["dataPath"]))
    return {"tables": len(nodes), "cells": cells}


def verify_analysis(args):
    from .crosstabs import verify_crosstabs
    from .stat_checks import verify_descriptives, verify_regression

    sources = [p for p in (args.file, args.sav, args.spv) if p is not None]
    hashes = [digest(p) for p in sources]
    if args.action == "descriptives":
        report = verify_descriptives(args.file, args.sav, args.variables)
    elif args.action == "crosstabs":
        report = verify_crosstabs(args.file, args.sav, args.row, args.column)
    else:
        report = verify_regression(args.file, args.sav, args.dependent, args.predictor)
    report["spv_tables_verified"] = args.spv is not None
    if args.spv:
        report["spv_checked"] = compare_tables(args.file, args.spv, args.action)
        report["unverified"].remove("spv")
        report["unverified"].append("spv_formatting_and_annotations")
    _require(hashes == [digest(p) for p in sources], "核验期间输入文件已改变")
    return report
