"""Read IBM OMS output and verify standard FREQUENCIES tables and optional count charts."""

import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree as ET

from . import data, results
from .errors import AppError
from .oxml_cells import check_cell, check_visible
from .workflow import digest

_OMS = "{http://www.ibm.com/software/analytics/spss/xml/oms}"
_VIZ_NS = "{http://www.ibm.com/software/analytics/spss/xml/visualization}"
_VIZ = _VIZ_NS + "visualization"
_MAX_BYTES = 32 * 1024 * 1024
_MAX_DEPTH = 64
_MAX_NODES = 150_000


def _require(ok, message):
    if not ok:
        raise AppError(5, f"OXML {message}")


class _Builder:
    """Keep VizML separate from the OMS tree, and only retain it for --bar-data."""

    def __init__(self, charts=None):
        self.tree = ET.TreeBuilder()
        self.charts = charts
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
            if self.charts is not None:
                _require(tag.startswith(_VIZ_NS), "图表命名空间异常")
                self.nodes += 1
                _require(self.nodes <= _MAX_NODES, "节点数量超限")
                if not self.skipped:
                    _require(self.charts[-1] is None, "一张图含多份 VizML")
                    self.viz = ET.TreeBuilder()
                self.viz.start(tag[len(_VIZ_NS) :], attrs)
            self.skipped += 1
            return
        self.nodes += 1
        _require(self.nodes <= _MAX_NODES, "节点数量超限")
        _require(tag.startswith(_OMS), "命名空间不是 IBM OMS")
        local = tag[len(_OMS) :]
        if local == "chart" and self.charts is not None:
            self.charts.append(None)
        self.stack.append(local)
        self.tree.start(local, attrs)

    def data(self, text):
        if not self.skipped:
            self.tree.data(text)
        elif self.charts is not None:
            self.viz.data(text)

    def end(self, tag):
        if self.skipped:
            self.skipped -= 1
            if self.charts is not None:
                self.viz.end(tag[len(_VIZ_NS) :])
                if not self.skipped:
                    self.charts[-1] = self.viz.close()
        else:
            self.tree.end(self.stack.pop())

    def close(self):
        return self.tree.close()


def _read(path, *, charts=None):
    parser = ET.XMLParser(target=_Builder(charts))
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


def _cell(category, fraction=None, *, percent=False):
    _require(category.tag == "category", "应为单元格类别")
    cell = _only(category, "cell")
    check_cell(cell, "pct" if percent else "number")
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


def _summary(table, aliases, names):
    variables = _only(table, "dimension")
    _require(variables.get("axis") in {"layer", "column"} and len(variables), "统计摘要缺少变量维度")
    headers, labels, columns = [], [], []
    _require(
        [v.get("varName", "").casefold() for v in variables] == names, "统计摘要变量顺序与语法不符"
    )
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


def _check_code(name, category, count, expected):
    code = _number(category)
    _require(
        expected is not None and code == Decimal(str(expected["code"])) and count == expected["count"],
        f"{name} 类别编码 {code}、顺序或频数与 SAV 不符",
    )
    label = _label(category)
    try:
        matches = (
            label == expected["label"]
            if expected.get("literal")
            else len(label) <= 64 and results._numeric_label(label) == code
        )
    except InvalidOperation as exc:
        raise AppError(5, "OXML 类别编码异常") from exc
    _require(matches and category.get("label", label) == label, f"{name} 类别编码 {code} 与显示值不符")
    return expected["code"]


def _frequency(table, aliases, references, variables, strings):
    name = _variable(table, aliases)
    dimension = _only(table, "dimension", "row")
    _require(name in references and _variable(dimension, aliases) == name, "频数表变量不符")
    ref = references[name]
    valid, total = ref["valid"], ref["valid"] + ref["missing"]
    numeric = variables[name]["type"] == "numeric"
    # AVALUE orders observed codes, including user missing codes within their own group.
    valid_codes = iter(ref["categories"])
    missing_codes = iter(ref.get("missing_categories", ()))
    headers, labels, cells, codes = [], [], [], []
    cumulative = missing = 0
    for status, category in _categories(dimension):
        label = _label(category)
        if "varName" in category.attrib:
            _require(category.get("varName").casefold() == name, "类别变量不符")
        columns = _only(category, "dimension", "column")
        keys = [_label(col) for col in columns]
        if not headers:
            headers = keys
        _require(2 <= len(keys) <= 4 and keys == headers[: len(keys)], "频数表列名或顺序不一致")
        count = _cell(columns[0])
        n = results._number(count)
        valid_row = len(keys) == 4 and results._text(status) in results._VALID
        missing_row = results._text(status) in results._MISSING and missing < ref["missing"]
        code = None
        if numeric and valid_row:
            code = _check_code(name, category, n, next(valid_codes, None))
        elif numeric and missing_row and "number" in category.attrib:
            code = _check_code(name, category, n, next(missing_codes, None))
        else:
            _require("number" not in category.attrib, f"{name} 出现意外类别编码")
            if name in strings and (valid_row or missing_row):
                code = strings[name].get(label if label.strip() else "")
                _require(
                    code is not None and category.get("string", code) == code,
                    f"{name} 字符串类别编码与 SAV 不符",
                )
        codes.append(code)
        if missing_row:
            missing += n
        if len(keys) == 4:
            cumulative += n
        bases = [(n, total), (n, valid), (cumulative, valid)]
        row = [count] + [_cell(col, bases[i]) for i, col in enumerate(columns[1:])]
        # OMS omits trailing cells on subtotal and missing rows.
        cells.append(row + [""] * (len(headers) - len(row)))
        labels.append([status, label])
    if numeric:
        _require(
            next(valid_codes, None) is None and next(missing_codes, None) is None,
            f"{name} 缺少 SAV 有效或用户缺失类别编码",
        )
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
    return dict(column_labels=[headers], row_labels=labels, cells=cells, row_codes=codes)


def _notes(table, rows):
    for node in table.iter():
        _require(
            node is table or node.tag in {"dimension", "group", "category", "cell"}, "备注中有其他输出"
        )
        if node.tag != "cell":
            check_visible(node)
        if node.tag != "category":
            continue
        key = results._text(_label(node))
        if key in {
            "filter",
            "weight",
            "split file",
            "过滤器",
            "权重",
            "拆分文件",
            "syntax",
            "语法",
            "definition of missing",
            "对缺失的定义",
            "cases used",
            "使用的个案数",
        }:
            cell = _only(node, "cell")
            check_cell(cell, "text")
            _require(not len(cell), "备注单元格包含额外内容")
        if key in {"filter", "weight", "split file", "过滤器", "权重", "拆分文件"}:
            _require(
                results._text(_label(_only(node, "cell"))) in {"<none>", "<无>"}, f"存在 {key} 设置"
            )
        elif key in {"n of rows in working data file", "工作数据文件中的行数"}:
            _require(results._number(_cell(node)) == rows, "备注行数与 SAV 不符")


def check_source_syntax(xml, syntax):
    """Check one standard command against the exact submitted statement, not arbitrary SPS."""
    command = _only(_read(xml), "command")
    notes = [node for node in command if node.tag == "pivotTable" and node.get("subType") == "Notes"]
    _require(len(notes) == 1, "单过程来源缺少唯一备注")
    categories = [
        c for c in notes[0].iter("category") if results._text(_label(c)) in {"syntax", "语法"}
    ]
    _require(len(categories) == 1, "来源备注缺少唯一语法行")
    cell = _only(categories[0], "cell")
    check_cell(cell, "text")

    # Preserve quoted text. Ignore line wrapping only outside literals.
    def tokens(value):
        return re.findall(r""""(?:[^"]|"")*"|'(?:[^']|'')*'|[^\s'\"]+|['\"]""", value)

    try:
        actual = syntax.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError) as exc:
        raise AppError(5, f"读取 SPS 失败 {exc}") from exc
    _require(tokens(actual) and tokens(actual) == tokens(_label(cell)), "SPS 与过程备注语法不一致")


def _frequency_notes(notes, names, charts):
    def entry(en, zh):
        matches = [n for n in notes.iter("category") if results._text(_label(n)) in (en, zh)]
        _require(len(matches) == 1, f"备注缺少或重复 {en}")
        return results._text(_label(_only(matches[0], "cell")))

    entry("filter", "过滤器")
    entry("weight", "权重")
    entry("split file", "拆分文件")
    entry("n of rows in working data file", "工作数据文件中的行数")
    _require(
        entry("definition of missing", "对缺失的定义").replace("user-defined", "user defined")
        in {"user defined missing values are treated as missing.", "将用户定义的缺失值视为缺失。"},
        "不支持的频数缺失值处理",
    )
    _require(
        entry("cases used", "使用的个案数")
        in {"statistics are based on all cases with valid data.", "统计基于所有具有有效数据的个案。"},
        "不支持的频数个案排除规则",
    )
    syntax = re.sub(r"\s*([/=])\s*", r"\1", entry("syntax", "语法"))
    _require(syntax.startswith("frequencies ") and syntax.endswith("."), "频数语法缺失或命令不符")
    variables, *options = syntax[len("frequencies ") : -1].split("/")
    _require(variables.removeprefix("variables=").split() == names, "频数语法变量或顺序不符")
    allowed = {"order=analysis", "format=avalue", "missing=exclude", "barchart freq", "barchart"}
    _require(
        set(options) <= allowed and len({v.split()[0] for v in options}) == len(options),
        "频数语法含重复或不支持的选项",
    )
    bar = any(v.startswith("barchart") for v in options)
    _require(charts == (len(names) if bar else 0), "图表数量与频数语法不符")


def _string_codes(sav, variables, references):
    # data.expected preserves string display labels, which can differ from the
    # actual stored strings. Only observed values can identify a labelled code.
    names = [variables[k]["name"] for k in references if variables[k]["type"] == "string"]
    if not names:
        return {}
    columns, meta = data._read_sav(sav, usecols=names, user_missing=True)
    codes = {}
    for name in names:
        labels = meta.variable_value_labels.get(name, {})
        observed = {}
        for value in set(columns[name]):
            if not data._present(value):
                continue
            label = labels.get(value, value)
            label = label if label.strip() else ""
            _require(label not in observed, f"{name} 字符串类别编码对应的显示值不唯一")
            observed[label] = value
        codes[name.casefold()] = observed
    return codes


def _compare_spv(path, tables, chart_count):
    from .light_table import read_table
    from .spv import inspect_spv

    inv = inspect_spv(path)
    charts = [i for i in inv["items"] if i["kind"] == "chart"]
    _require(
        len(charts) == chart_count
        and all(i["visible"] and i["procedure"].casefold() == "frequencies" for i in charts),
        "SPV 图表数量、可见性或过程与频数语法不符",
    )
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
        _require(
            "row" in axes
            and len(axes) == len(table["dimensions"])
            and not any(d.get("labels_hidden") for d in axes.values()),
            f"SPV 维度重复、缺失或类别标签已隐藏 {title}",
        )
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
            # Codes follow the displayed leaf order, including holes for totals and SYSMIS.
            name = node.get("varName").casefold()
            codes = axes["row"].get("codes", [None] * len(table["rows"]))
            _require(len(codes) == len(item["row_codes"]), f"SPV {name} 类别编码行数不符")
            for i, (source, code) in enumerate(zip(codes, item["row_codes"], strict=True), 1):
                _require(
                    source is None
                    if code is None
                    else source is not None
                    and source["variable"].casefold() == name
                    and source["value"] == code,
                    f"SPV {name} 第 {i} 行类别编码或变量与 OXML、SAV 不符",
                )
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
    return charts


def _compare_bars(path, parsed, aliases, charts, embedded):
    from .spv_chart import read_bars, read_embedded_bars

    _require(len(charts) == len(embedded) == len(parsed), "频数条形图数量与变量数不符")
    for (name, match), item, viz in zip(parsed.items(), charts, embedded, strict=True):
        _require(viz is not None, f"{name} 频数图缺少内嵌 VizML")
        viewer = read_bars(path, item["index"], frequency=True)
        oms = read_embedded_bars(viz)
        _require(
            all(viewer[k] == oms[k] for k in ("x_label", "y_label", "title", "x_source", "y_source")),
            f"SPV 与 OMS 的 {name} 条形图标题或坐标轴不一致",
        )
        variable = {name.casefold()}
        _require(
            all(
                aliases.get(results._text(viewer[k])) == variable
                for k in ("x_label", "x_source", "title")
            ),
            f"条形图横轴、标题或变量顺序与 {name} 不符",
        )
        unit = results._text(viewer["y_label"])
        measure, _, suffix = results._text(viewer["y_source"]).partition(" ")
        _require(
            measure == unit
            and unit in results._HEADERS[0]
            and (not suffix or aliases.get(suffix) == variable),
            f"条形图纵轴与 {name} 的频数不符",
        )
        categories = match["categories"]
        _require(
            viewer["labels"] == oms["labels"] == [c["label"] for c in categories]
            and viewer["values"] == oms["values"] == [c["count"] for c in categories],
            f"SPV、OMS 条形图类别或柱高与 {name} 频数表不符",
        )


def verify_frequencies(
    path: Path, sav: Path, names: list[str], spv: Path | None = None, bar_data=False
) -> dict:
    """Return results.parse output. Indices are OMS item ordinals, not Viewer IDs."""
    sources = [path, sav] + ([spv] if spv is not None else [])
    before = [digest(source) for source in sources]
    embedded = [] if bar_data else None
    root = _read(path, charts=embedded)
    command = _only(root, "command")
    _require(command.get("command").casefold() == "frequencies", "仅支持 FREQUENCIES")
    for node in root.iter():
        if node.tag != "cell":
            check_visible(node, allow_hidden=True)
        if node.tag in {"outputTree", "command", "heading", "chartTitle", "chart", "pivotTable"}:
            _require(
                node.get("visibility", "visible") == "visible"
                and node.get("visible", "true") == "true",
                f"{node.tag} 已隐藏或可见性异常",
            )
        _require(
            not (node.tail or "").strip() and (node.tag == "line" or not (node.text or "").strip()),
            "有意外的文本内容",
        )
        _require(not _alert(node), "发现警告或错误")
        if node.tag == "heading":
            _require(len(node) and results._text(_label(node)) in results._TABLE, "不支持的标题")
        elif node.tag == "chartTitle":
            _require(len(node) and all(c.tag == "chart" for c in node), "图表标题结构异常")
    expected = data.expected(sav, names, raw_codes=True)
    metadata = data.describe(sav)
    variables = {v["name"].casefold(): v for v in metadata["variables"]}
    references = {name.casefold(): ref for name, ref in expected.items()}
    strings = _string_codes(sav, variables, references) if spv is not None else {}
    aliases = results._aliases(metadata)
    items = [{"kind": "root", "index": 0}]
    tables = []
    seen = set()
    charts = sum(1 for _ in command.iter("chart"))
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
            _frequency_notes(node, list(references), charts)
        elif subtype in {"statistics", "frequencies"}:
            matrix = (
                _summary(node, aliases, list(references))
                if subtype == "statistics"
                else _frequency(node, aliases, references, variables, strings)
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
    _require("notes" in seen and "statistics" in seen, "缺少过程备注或统计摘要")
    _require(
        [t.get("varName", "").casefold() for t, _ in tables[1:]] == list(references),
        "频数表顺序与变量列表不符",
    )
    parsed = results.parse(items, expected, metadata)
    _require(not bar_data or spv is not None, "核对图表需要 SPV")
    if spv is not None:
        viewer_charts = _compare_spv(spv, tables, charts)
        if bar_data:
            _compare_bars(spv, parsed, aliases, viewer_charts, embedded)
    _require(before == [digest(source) for source in sources], "核对期间输入文件已改变")
    return parsed
