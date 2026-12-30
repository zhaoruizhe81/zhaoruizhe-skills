"""Check a single unweighted COUNT ROW COLUMN TOTAL table against paired SAV cases."""

import re
from collections import Counter
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import data, oxml, results
from .errors import AppError
from .oxml import _label, _number, _only, _require
from .oxml_cells import check_cell, check_visible
from .results import _text
from .stat_checks import _sample


def _tables(path, total, row, column):
    root = oxml._read(path)
    command = _only(root, "command")
    _require(command.get("command").casefold() == "crosstabs", "需要单个 CROSSTABS 过程")
    _require(
        all(command.get(key) == "label" for key in ("displayTableVariables", "displayTableValues")),
        "仅支持默认变量和值标签显示方式",
    )
    for node in root.iter():
        _require(not oxml._alert(node), "发现警告或错误")
        _require(not (node.tail or "").strip() and not (node.text or "").strip(), "有意外的文本内容")
        check_visible(node)
    _require(
        all(node.tag == "pivotTable" for node in command)
        and [node.get("subType") for node in command]
        == ["Notes", "Case Processing Summary", "Crosstabulation"],
        "交叉表输出表类型、数量或顺序异常",
    )
    notes, summary, table = command
    oxml._notes(notes, total)
    entries = list(_only(notes, "dimension", "row").iter("category"))

    def entry(en, zh, *, numeric=False):
        matches = [node for node in entries if _text(_label(node)) in {en, zh}]
        _require(len(matches) == 1, f"备注缺少或重复 {zh}")
        cell = _only(matches[0], "cell")
        _require(not len(cell), "备注单元格含额外内容")
        if numeric:
            check_cell(cell, "number")
        return _number(cell) if numeric else _text(_label(cell))

    entry("filter", "过滤器")
    entry("weight", "权重")
    entry("split file", "拆分文件")
    entry("n of rows in working data file", "工作数据文件中的行数")
    dimensions = ("dimensions requested", "请求的维")
    _require(entry(*dimensions) == "2" and entry(*dimensions, numeric=True) == 2, "仅支持二维交叉表")
    _require(
        entry("definition of missing", "对缺失的定义")
        in {"user-defined missing values are treated as missing.", "将用户定义的缺失值视为缺失。"},
        "缺失值定义异常",
    )
    _require(
        entry("cases used", "使用的个案数")
        in {
            "statistics for each table are based on all the cases with valid data in the specified range(s) "
            "for all variables in each table.",
            "每个表的统计都基于每个表中所有符合以下条件的个案：对于所有变量，都具有指定范围内的有效数据。",
        },
        "个案排除规则异常",
    )
    syntax = re.sub(r"\s*([/=])\s*", r"\1", entry("syntax", "语法"))
    _require(
        syntax == f"crosstabs/tables={row} by {column}/cells=count row column total.".casefold(),
        "仅支持指定变量的标准二维 CROSSTABS /CELLS=COUNT ROW COLUMN TOTAL",
    )
    return summary, table


def _category(node, labels):
    _require(
        node.tag == "category"
        and "number" not in node.attrib
        and "varName" not in node.attrib
        and _text(_label(node)) in labels,
        f"交叉表类别或顺序异常：{node.get('text')!r}",
    )


def _check_cell(category, count, base=None):
    cell = _only(category, "cell")
    if base is None:
        _require("format" not in cell.attrib and cell.get("decimals", "0") == "0", "交叉表计数格式异常")
        _require(oxml._cell(category) == str(count), "交叉表计数与 SAV 不符")
    else:
        _require(
            cell.get("decimals") == "1" and _label(cell).endswith("%"),
            "交叉表百分比格式异常",
        )
        shown = oxml._cell(category, (count, base), percent=True)
        results._percent(shown, count, base)


def _summary(table, pair, valid, total):
    _require(_text(_label(table)) in {"case processing summary", "个案处理摘要"}, "个案摘要标题异常")
    rows = _only(table, "dimension", "row")
    _require(_text(_label(rows)) in {"crosstabulation", "交叉表"}, "个案摘要行标题异常")
    case = _only(rows, "category")
    _require(_label(case) == pair, "个案摘要变量或顺序不符")
    cases = _only(case, "dimension", "column")
    _require(len(cases) == 3 and _text(_label(cases)) in {"cases", "个案"}, "个案摘要分组异常")
    groups = [(results._VALID, valid), (results._MISSING, total - valid), (results._TOTAL, total)]
    for group, (labels, count) in zip(cases, groups, strict=True):
        _category(group, labels)
        stats = _only(group, "dimension", "column")
        _require(len(stats) == 2 and _text(_label(stats)) in results._SUMMARY, "个案摘要统计列异常")
        _category(stats[0], {"n"})
        _category(stats[1], {"percent", "百分比"})
        _check_cell(stats[0], count)
        _check_cell(stats[1], count, total)


def _axis(parent, axis, var, values, labels):
    dimension = _only(parent, "dimension", axis)
    _require(len(dimension) == 2 and dimension[0].tag == "group", "交叉表缺少分组或总计")
    group, total = dimension
    name = var["name"].casefold()
    for node in (dimension, group):
        _require(
            node.get("variable") == "true"
            and node.get("varName", "").casefold() == name
            and _label(node) == (var["label"] or var["name"]),
            f"交叉表维度与 {name} 不符",
        )
    _category(total, results._TOTAL)
    _require(len(group) == len(values), f"{name} 类别数量与 SAV 不符")
    for category, value in zip(group, values, strict=True):
        code = Decimal(str(value))
        _require(
            category.tag == "category"
            and category.get("varName", "").casefold() == name
            and _number(category) == code,
            f"{name} 类别编码或顺序与 SAV 不符",
        )
        label = _label(category)
        try:
            match = (
                label == labels[value]
                if value in labels
                else len(label) <= 64 and results._numeric_label(label) == code
            )
        except InvalidOperation as exc:
            raise AppError(5, f"OXML {name} 类别显示值异常") from exc
        _require(match and label.strip(), f"{name} 类别标签与 SAV 不符")
    # The marginal total is outside the variable group and may share a label
    # with a real category. Only leaves within the group must be unique.
    _require(len({_label(c) for c in group}) == len(group), f"{name} 类别标签重复")
    return [*group, total]


def verify_crosstabs(path: Path, sav: Path, row: str, column: str) -> dict:
    """Return ordered detail matrices, with marginal counts reported separately."""
    metadata, sample = _sample(sav, [row, column])
    variables = {v["name"].casefold(): v for v in metadata["variables"]}
    row_var, col_var = variables[row.casefold()], variables[column.casefold()]
    row_name, col_name = (v["label"] or v["name"] for v in (row_var, col_var))
    if _text(row_name) == _text(col_name):
        raise AppError(2, "交叉表行列变量显示名称重复")
    total = metadata["rows"]
    summary, table = _tables(path, total, row, column)
    pairs = Counter(
        (r, c)
        for r, c in zip(sample[row], sample[column], strict=True)
        if data._present(r) and data._present(c)
    )
    valid = pairs.total()
    if not valid:
        raise AppError(2, "交叉表没有完整有效个案")
    pair = f"{row_name} * {col_name}"
    _summary(summary, pair, valid, total)
    _require(_label(table) in {f"{pair} 交叉表", f"{pair} Crosstabulation"}, "交叉表标题或变量顺序不符")

    # Missing cases have been excluded, so None uniquely denotes a marginal total.
    row_n, col_n = Counter(), Counter()
    for (r, c), n in pairs.items():
        row_n[r] += n
        col_n[c] += n
    rows, cols = sorted(row_n), sorted(col_n)
    row_n[None] = col_n[None] = valid
    row_labels, col_labels = ({i["value"]: i["label"] for i in v["values"]} for v in (row_var, col_var))
    row_nodes = _axis(table, "row", row_var, rows, row_labels)
    headers = [
        {"count", "计数"},
        {f"% within {_text(row_name)}", f"占 {_text(row_name)} 的百分比"},
        {f"% within {_text(col_name)}", f"占 {_text(col_name)} 的百分比"},
        {"% of total", "占总计的百分比"},
    ]
    column_headers = None
    for r, node in zip([*rows, None], row_nodes, strict=True):
        stats = _only(node, "dimension", "row")
        _require(len(stats) == 4 and _text(_label(stats)) in results._SUMMARY, "交叉表统计行异常")
        for i, (stat, names) in enumerate(zip(stats, headers, strict=True)):
            _category(stat, names)
            cells = _axis(stat, "column", col_var, cols, col_labels)
            labels = [_label(cell) for cell in cells]
            _require(column_headers is None or labels == column_headers, "交叉表各统计行的列标签不一致")
            column_headers = labels
            for c, cell in zip([*cols, None], cells, strict=True):
                n = col_n[c] if r is None else row_n[r] if c is None else pairs[r, c]
                _check_cell(cell, n, (None, row_n[r], col_n[c], valid)[i])

    return dict(
        validated=True,
        procedure="crosstabs",
        row=row_var["name"],
        column=col_var["name"],
        total=total,
        valid=valid,
        missing=total - valid,
        valid_percent=100 * valid / total,
        missing_percent=100 * (total - valid) / total,
        row_values=rows,
        column_values=cols,
        row_labels=[_label(node) for node in row_nodes[:-1]],
        column_labels=column_headers[:-1],
        row_totals=[row_n[r] for r in rows],
        column_totals=[col_n[c] for c in cols],
        counts=[[pairs[r, c] for c in cols] for r in rows],
        row_percent=[[100 * pairs[r, c] / row_n[r] for c in cols] for r in rows],
        column_percent=[[100 * pairs[r, c] / col_n[c] for c in cols] for r in rows],
        total_percent=[[100 * pairs[r, c] / valid for c in cols] for r in rows],
        unverified=["sav_filter", "sav_split", "source_identity", "spv", "rendering"],
    )
