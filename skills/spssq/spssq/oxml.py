"""Read IBM OMS output and verify standard FREQUENCIES tables independently of VizML."""

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

from . import data, results
from .errors import AppError
from .workflow import digest

_OMS = "{http://www.ibm.com/software/analytics/spss/xml/oms}"
_VIZ = "{http://www.ibm.com/software/analytics/spss/xml/visualization}visualization"
_MAX_BYTES = 32 * 1024 * 1024
_MAX_DEPTH = 64
_MAX_NODES = 150_000


def _require(ok, message):
    if not ok:
        raise AppError(5, f"OXML {message}")


class _Builder:
    """Keep only OMS nodes. Still enforce well-formedness and depth within charts."""

    def __init__(self):
        self.tree = ET.TreeBuilder()
        self.stack = []
        self.nodes = 0
        self.skipped = 0

    def doctype(self, name, pubid, system):
        raise AppError(5, "OXML 禁止 DTD 和实体声明")

    def start_ns(self, prefix, uri):
        _require(len(uri or "") <= 512, "命名空间超限")

    def start(self, tag, attrs):
        _require(len(self.stack) + self.skipped < _MAX_DEPTH, "嵌套过深")
        _require(len(attrs) <= 64 and len(tag) <= 1024, "属性或标签超限")
        if self.skipped or (tag == _VIZ and self.stack[-1:] == ["chart"]):
            _require(not tag.startswith(_OMS), "VizML 中出现 OMS 输出项")
            self.skipped += 1
            return
        self.nodes += 1
        _require(self.nodes <= _MAX_NODES, "节点数量超限")
        _require(tag.startswith(_OMS), "命名空间不是 IBM OMS")
        local = tag[len(_OMS) :]
        self.stack.append(local)
        self.tree.start(local, attrs)

    def data(self, text):
        if not self.skipped:
            self.tree.data(text)

    def end(self, tag):
        if self.skipped:
            self.skipped -= 1
        else:
            self.tree.end(self.stack.pop())

    def close(self):
        return self.tree.close()


def _read(path):
    parser = ET.XMLParser(target=_Builder())
    try:
        size = 0
        with path.open("rb") as stream:
            while chunk := stream.read(65536):
                size += len(chunk)
                _require(size <= _MAX_BYTES, "文件大小超限")
                parser.feed(chunk)
        root = parser.close()
    except (OSError, ET.ParseError, ValueError, LookupError) as exc:
        raise AppError(5, f"读取 OXML 失败：{exc}") from exc
    _require(root.tag == "outputTree" and len(root), "缺少 outputTree 或输出命令")
    for command in root:
        _require(command.tag == "command" and command.get("command", "").strip(), "命令结构异常")
    return root


def _node(node):
    record = {"tag": node.tag, "attrs": node.attrib}
    if len(node):
        record["children"] = [_node(child) for child in node]
    if node.text and node.text.strip():
        record["content"] = node.text
    return record


def _alert(node):
    if node.tag in {"category", "cell", "group", "dimension"}:
        return False
    return any(
        results._text(value) in results._ALERT
        for value in (node.tag, node.get("subType"), node.get("text"), node.get("command"))
    )


def _parts(parent):
    for node in parent:
        if node.tag in {"heading", "chartTitle"}:
            yield from _parts(node)
        else:
            yield node, parent


def _warnings(node):
    if _alert(node):
        yield _node(node)
    else:
        for child in node:
            yield from _warnings(child)


def inspect_oxml(path: Path) -> dict:
    """Expose ordered pivot trees, keeping number and text as lossless XML strings."""
    root = _read(path)
    counts = dict(commands=len(root), tables=0, notes=0, charts=0, warnings=0)
    commands = []
    for command in root:
        tables, charts, notes, blocks, other = [], [], [], [], []
        warnings = list(_warnings(command))
        for node, parent in _parts(command):
            if node.tag == "pivotTable":
                subtype = node.get("subType", "")
                table = dict(subtype=subtype, title=node.get("text"), varName=node.get("varName"))
                table["children"] = [_node(child) for child in node]
                (notes if subtype.casefold() == "notes" else tables).append(table)
            elif node.tag == "chart":
                charts.append(
                    dict(
                        title=parent.get("text") if parent.tag == "chartTitle" else None,
                        attrs=node.attrib,
                    )
                )
            elif node.tag == "textBlock":
                blocks.append(_node(node))
            elif not _alert(node):
                other.append(_node(node))
        counts["tables"] += len(tables)
        counts["charts"] += len(charts)
        counts["warnings"] += len(warnings)
        counts["notes"] += len(notes)
        commands.append(
            dict(
                command=command.get("command"),
                text=command.get("text"),
                lang=command.get("lang"),
                tables=tables,
                charts=charts,
                warnings=warnings,
                notes=notes,
                text_blocks=blocks,
                other=other,
            )
        )
    return {"validated": False, "counts": counts, "commands": commands}


def _only(parent, tag, axis=None):
    _require(len(parent) == 1 and parent[0].tag == tag, f"{parent.tag} 应仅含一个 {tag}")
    child = parent[0]
    if axis:
        _require(child.get("axis") == axis, f"应为 {axis} 维度")
    return child


def _label(node):
    _require("text" in node.attrib, f"{node.tag} 缺少 text")
    return node.get("text")


def _variable(node, aliases):
    name = node.get("varName", "").casefold()
    _require(name and aliases.get(results._text(_label(node))) == {name}, "varName 与变量标签不符")
    return name


def _number(node):
    raw = node.get("number", "")
    _require(
        re.fullmatch(r"[+-]?[0-9]{1,32}(?:\.[0-9]{1,32})?(?:[Ee][+-]?[0-9]{1,3})?", raw),
        f"{node.tag} 的 number 缺失或无效",
    )
    return Decimal(raw)


def _cell(category, fraction=None):
    _require(category.tag == "category", "应为单元格类别")
    cell = _only(category, "cell")
    text, number = _label(cell), _number(cell)
    _require(not len(cell) and len(text) <= 64, "单元格结构异常")
    if fraction is None:
        _require(number == results._number(text), "频数的 number 与 text 不符")
    else:
        count, base = fraction
        # OMS stores more precision than the displayed percentage (typically 12 places).
        _require(
            base > 0
            and 0 <= number <= 100
            and abs(number * base - count * 100) <= Decimal("1e-10") * base,
            f"原始百分比与 {count}/{base} 不符",
        )
        if "decimals" in cell.attrib:
            digits = -results._number(text, percent=True).as_tuple().exponent
            _require(str(digits) == cell.get("decimals"), "百分比显示精度异常")
    return text


def _summary(table, aliases):
    variables = _only(table, "dimension")
    _require(variables.get("axis") in {"layer", "column"} and len(variables), "统计摘要缺少变量维度")
    headers, labels, columns = [], [], []
    for variable in variables:
        _require(variable.tag == "category", "统计摘要变量结构异常")
        _variable(variable, aliases)
        headers.append(_label(variable))
        group = _only(_only(variable, "dimension", "row"), "group")
        rows = [[_label(group), _label(row)] for row in group]
        _require(len(rows) == 2 and (not labels or labels == rows), "统计摘要应仅含有效和缺失行")
        labels = rows
        columns.append([_cell(row) for row in group])
    return dict(
        column_labels=[headers], row_labels=labels, cells=[list(r) for r in zip(*columns, strict=True)]
    )


def _categories(parent, status=""):
    _require(len(parent), "空的频数表维度或分组")
    for node in parent:
        if node.tag == "category":
            _require(status or results._text(_label(node)) in results._TOTAL, "类别缺少有效或缺失分组")
            yield status, node
        elif node.tag == "group" and node.get("hide") == "true":
            _require(status, "隐藏分组缺少有效或缺失状态")
            yield from _categories(node, status)
        else:
            _require(
                node.tag == "group"
                and not status
                and results._text(_label(node)) in results._VALID | results._MISSING,
                "频数表分组异常",
            )
            yield from _categories(node, _label(node))


def _frequency(table, aliases, references, variables):
    name = _variable(table, aliases)
    dimension = _only(table, "dimension", "row")
    _require(name in references and _variable(dimension, aliases) == name, "频数表变量不符")
    ref = references[name]
    valid, total = ref["valid"], ref["valid"] + ref["missing"]
    variable = variables[name]
    values = (
        {Decimal(str(v["value"])): v["label"] for v in variable["values"]}
        if variable["type"] == "numeric"
        else {}
    )
    headers, labels, cells = [], [], []
    cumulative = 0
    for status, category in _categories(dimension):
        label = _label(category)
        if "varName" in category.attrib:
            _require(category.get("varName").casefold() == name, "类别变量不符")
        columns = _only(category, "dimension", "column")
        if "number" in category.attrib or (variable["type"] == "numeric" and len(columns) == 4):
            code = _number(category)
            try:
                matches = (
                    values[code] == label if code in values else results._numeric_label(label) == code
                )
            except InvalidOperation as exc:
                raise AppError(5, "OXML 类别编码异常") from exc
            _require(variable["type"] == "numeric" and matches, "类别编码与显示值不符")
        keys = [_label(col) for col in columns]
        if not headers:
            headers = keys
        _require(2 <= len(keys) <= 4 and keys == headers[: len(keys)], "频数表列名或顺序不一致")
        count = _cell(columns[0])
        n = results._number(count)
        if len(keys) == 4:
            cumulative += n
        bases = [(n, total), (n, valid), (cumulative, valid)]
        row = [count] + [_cell(col, bases[i]) for i, col in enumerate(columns[1:])]
        # OMS omits trailing cells on subtotal and missing rows.
        cells.append(row + [""] * (len(headers) - len(row)))
        labels.append([status, label])
    if valid and ref["missing"]:
        subtotals = [
            i
            for i, ((status, label), row) in enumerate(zip(labels, cells, strict=True))
            if results._text(status) in results._VALID
            and results._text(label) in results._TOTAL
            and len(row) == 4
            and row[2]
            and not row[3]
        ]
        _require(len(subtotals) == 1, "缺少有效个案合计或出现重复合计")
    return dict(column_labels=[headers], row_labels=labels, cells=cells)


def _notes(table, rows):
    for node in table.iter():
        _require(
            node is table or node.tag in {"dimension", "group", "category", "cell"}, "备注中有其他输出"
        )
        if node.tag != "category":
            continue
        key = results._text(_label(node))
        if key in {"filter", "weight", "split file", "过滤器", "权重", "拆分文件"}:
            _require(
                results._text(_label(_only(node, "cell"))) in {"<none>", "<无>"}, f"存在 {key} 设置"
            )
        elif key in {"n of rows in working data file", "工作数据文件中的行数"}:
            _require(results._number(_cell(node)) == rows, "备注行数与 SAV 不符")


def _compare_spv(path, tables):
    from .light_table import read_table
    from .spv import inspect_spv

    inv = inspect_spv(path)
    pivots = [item for item in inv["items"] if item["kind"] == "pivot"]
    _require(not inv["counts"]["warnings"] and len(pivots) == len(tables), "SPV 存在警告或表格数量不符")
    for pivot, (node, item) in zip(pivots, tables, strict=True):
        _require(
            pivot["format"] == "lightTable"
            and pivot["visible"]
            and pivot["procedure"].casefold() == "frequencies",
            "SPV 表格类型、可见性或过程异常",
        )
        table = read_table(path, pivot["references"]["dataPath"])
        title = item["title"]
        _require(
            table["title"] == title == pivot["label"]
            and table["subtype"].casefold() == item["subtype"] == pivot["subtype"].casefold(),
            f"SPV 表格标题或类型不符 {title}",
        )
        columns = table["columns"]
        axes = {d["axis"]: d for d in table["dimensions"]}
        if columns == [None] and "layer" in axes:
            columns = axes["layer"]["labels"]
        _require(
            columns == item["column_labels"][0]
            and table["rows"] == [r[-1] for r in item["row_labels"]],
            f"SPV 行列标签不符 {title}",
        )
        groups = [""] * len(table["rows"])
        for group in axes["row"]["groups"]:
            for i in range(group["start"], group["stop"]):
                groups[i] = group["label"]
        _require(groups == [r[0] for r in item["row_labels"]], f"SPV 行分组不符 {title}")
        if item["subtype"] == "statistics":
            raw = [[results._number(n) for n in row] for row in item["cells"]]
        else:
            raw = []
            for _, category in _categories(node[0]):
                row = [_number(col[0]) for col in category[0]]
                raw.append(row + [None] * (len(columns) - len(row)))
        for r, (actual, expected) in enumerate(zip(table["values"], raw, strict=True), 1):
            for c, (value, target) in enumerate(zip(actual, expected, strict=True), 1):
                match = (
                    value is target
                    if value is None or target is None
                    else type(value) in (int, float)
                    and abs(Decimal(str(value)) - target)
                    <= (Decimal("1e-10") if c > 1 and item["subtype"] == "frequencies" else 0)
                )
                _require(match, f"SPV 与 OXML 原始数值不一致 {title} 第 {r} 行第 {c} 列")
                if target is not None:
                    code = table["numeric_formats"][r - 1][c - 1] or ""
                    shown = item["cells"][r - 1][c - 1]
                    digits = -results._number(shown, percent=True).as_tuple().exponent
                    _require(
                        re.fullmatch(r"F[1-9]\d*\." + str(digits), code),
                        f"SPV 与 OXML 数值格式不一致 {title} 第 {r} 行第 {c} 列",
                    )


def _compare_bars(path, parsed, aliases, count):
    from .spv import inspect_spv
    from .spv_chart import read_bars

    charts = [item for item in inspect_spv(path)["items"] if item["kind"] == "chart"]
    _require(len(charts) == count == len(parsed), "频数条形图数量与变量数不符")
    remaining = {key.casefold(): value for key, value in parsed.items()}
    for item in charts:
        bars = read_bars(path, item["index"])
        names = aliases.get(results._text(bars["x_label"] or ""), set())
        _require(
            item["visible"] and item["procedure"].casefold() == "frequencies" and len(names) == 1,
            "条形图来源或变量不明",
        )
        match = remaining.pop(next(iter(names)), None)
        _require(match is not None, "条形图变量错误或重复")
        categories = match["categories"]
        _require(
            bars["labels"] == [c["label"] for c in categories]
            and bars["values"] == [c["count"] for c in categories],
            "条形图类别或柱高与频数表不符",
        )


def verify_frequencies(
    path: Path, sav: Path, names: list[str], spv: Path | None = None, bar_data=False
) -> dict:
    """Return results.parse output. Indices are OMS item ordinals, not Viewer IDs."""
    sources = [path, sav] + ([spv] if spv is not None else [])
    before = [digest(source) for source in sources]
    root = _read(path)
    command = _only(root, "command")
    _require(command.get("command").casefold() == "frequencies", "仅支持 FREQUENCIES")
    for node in root.iter():
        _require(
            not (node.tail or "").strip() and (node.tag == "line" or not (node.text or "").strip()),
            "有意外的文本内容",
        )
        _require(not _alert(node), "发现警告或错误")
        if node.tag == "heading":
            _require(len(node) and results._text(_label(node)) in results._TABLE, "不支持的标题")
        elif node.tag == "chartTitle":
            _require(len(node) and all(c.tag == "chart" for c in node), "图表标题结构异常")
    expected = data.expected(sav, names, categories=True)
    metadata = data.describe(sav)
    variables = {v["name"].casefold(): v for v in metadata["variables"]}
    references = {name.casefold(): ref for name, ref in expected.items()}
    aliases = results._aliases(metadata)
    items = [{"kind": "root", "index": 0}]
    tables = []
    seen = set()
    for index, (node, _) in enumerate(_parts(command), 1):
        if node.tag == "chart":
            _require(not len(node), "图表中有其他输出")
            continue
        if node.tag == "textBlock":
            line = _only(node, "line")
            _require(
                len(items) == 1
                and "caption" not in seen
                and not len(line)
                and (line.text or "").strip()
                and results._text(_label(node)) in {"active dataset", "活动数据集"},
                "发现额外文本",
            )
            seen.add("caption")
            continue
        _require(node.tag == "pivotTable", f"不支持的输出项 {node.tag}")
        subtype = node.get("subType", "").casefold()
        if subtype == "notes":
            _require(len(items) == 1 and subtype not in seen, "备注重复或顺序异常")
            _notes(node, metadata["rows"])
        elif subtype in {"statistics", "frequencies"}:
            matrix = (
                _summary(node, aliases)
                if subtype == "statistics"
                else _frequency(node, aliases, references, variables)
            )
            items.append(
                dict(
                    index=index,
                    kind="pivot",
                    procedure="Frequencies",
                    subtype=subtype,
                    title=_label(node),
                    **matrix,
                )
            )
            tables.append((node, items[-1]))
        else:
            raise AppError(5, f"OXML 不支持的透视表 {subtype!r}")
        seen.add(subtype)
    _require("statistics" in seen, "缺少统计摘要")
    parsed = results.parse(items, expected, metadata)
    if spv is not None:
        _compare_spv(spv, tables)
    if bar_data:
        _require(spv is not None, "核对图表需要 SPV")
        _compare_bars(spv, parsed, aliases, sum(1 for _ in command.iter("chart")))
    _require(before == [digest(source) for source in sources], "核对期间输入文件已改变")
    return parsed
