"""Read and write native SPSS 27 charts, following the GRAPH and GGRAPH layouts."""

import math
import re
import struct
from datetime import datetime
from pathlib import Path
from random import randrange
from xml.etree.ElementTree import Element, SubElement, tostring
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

from .errors import AppError
from .spv import _MAX_MEMBER, _MAX_MEMBERS, _MAX_NODES, _MAX_TOTAL, _MAX_XML, _XML, _check, inspect_spv

_VIEWER = "http://xml.spss.com/spss/viewer"
_VIZ = "http://www.ibm.com/software/analytics/spss/xml/visualization"
_XSI = "http://www.w3.org/2001/XMLSchema-instance"
_VERSION = "27000100"
_DEFAULT_COLOR = "#167D89"
_HEADER = struct.Struct("<HHIIII68s")
_COLUMN = struct.Struct("<288s")
_MAX_ROWS = 100_000
_MULTI = {"grouped_bar", "stacked_bar", "multi_line"}
_LEGEND = _MULTI | {"pie"}
_HEADINGS = {
    "bar": "条形图",
    "line": "折线图",
    "scatter": "散点图",
    "grouped_bar": "分组条形图",
    "stacked_bar": "堆积条形图",
    "multi_line": "多重折线图",
    "pie": "饼图",
    "histogram": "直方图",
}
_MARKS = {"bar": "interval", "line": "line", "scatter": "point"}
_ELEMENTS = {
    "bar": "element_bar_1",
    "line": "element_simpleline_1",
    "scatter": "element_scatter_1",
    "grouped_bar": "element_clusteredbar_1",
    "stacked_bar": "element_bar_1",
    "multi_line": "element_simpleline_1",
    "pie": "element_element_1",
    "histogram": "element_histogram_1",
}


def _read_chart(path, index):
    items = inspect_spv(path)["items"]
    _check(
        type(index) is int and 0 <= index < len(items) and items[index]["kind"] == "chart",
        "请指定原生图表的输出项索引",
    )
    refs = items[index]["references"]
    _check("dataPath" in refs, "图表没有独立数据源")
    try:
        with ZipFile(path) as archive:
            with archive.open(refs["dataPath"]) as stream:
                raw = stream.read(_MAX_MEMBER + 1)
            with archive.open(refs["path"]) as stream:
                xml = stream.read(_MAX_XML + 1)
    except (BadZipFile, KeyError, OSError, EOFError, RuntimeError, ValueError) as exc:
        raise AppError(5, "读取图表成员失败") from exc
    _check(_HEADER.size <= len(raw) <= _MAX_MEMBER and len(xml) <= _MAX_XML, "图表数据长度异常")
    return _XML().parse(refs["path"], xml), raw


def _columns(raw, source_id):
    magic, sources, size, n, columns, offset, source = _HEADER.unpack_from(raw)
    _check(
        (magic, sources, offset) == (0xB000, 1, _HEADER.size)
        and columns in (2, 3)
        and source.split(b"\0")[0] == source_id.encode(),
        "仅支持单数据源、双列或三列图表",
    )
    _check(
        0 < n <= _MAX_ROWS and size == len(raw) == offset + columns * (_COLUMN.size + n * 8),
        "图表行数或长度异常",
    )
    data = {}
    for _ in range(columns):
        key = _COLUMN.unpack_from(raw, offset)[0].split(b"\0")[0]
        _check(key and key not in data, "图表数据列为空或重复")
        offset += _COLUMN.size
        data[key] = struct.unpack_from(f"<{n}d", raw, offset)
        offset += 8 * n
    return data


def _embedded_counts(source):
    """FREQUENCIES embeds two integer columns in OMS instead of a binary VDP member."""
    _check(
        2 < len(source) <= _MAX_ROWS + 2
        and source[0].tag == "names"
        and source[1].tag == "types"
        and source[1].text == "string;string"
        and all(not len(child) for child in source),
        "OXML 频数图内嵌数据结构异常",
    )
    names = (source[0].text or "").split(";")
    _check(len(names) == 2 and set(names) == {"V4", "$COUNT"}, "OXML 频数图内嵌列异常")
    data = {name.encode(): [] for name in names}
    for row in source[2:]:
        values = (row.text or "").split(";")
        _check(
            row.tag == "row"
            and len(values) == 2
            and all(re.fullmatch(r"[0-9]{1,16}", v) for v in values),
            "OXML 频数图内嵌数据行异常",
        )
        for column, value in zip(data.values(), values, strict=True):
            column.append(int(value))
    return data


def _chart_fields(root, raw):
    source_tag = "embeddedSource" if raw is None else "userSource"
    sources = [node for node in root if node.tag in ("userSource", "embeddedSource")]
    _check(
        len(sources) == 1 and sources[0].tag == source_tag and sources[0].get("id"), "图表数据源异常"
    )
    source_id = sources[0].get("id")
    data = _embedded_counts(sources[0]) if raw is None else _columns(raw, source_id)
    variables = root.findall("sourceVariable")
    fields = {v.get("id"): v for v in variables}
    _check(
        len(variables) == len(fields)
        and all(v.get("source") == source_id and v.get("id") for v in variables)
        and {v.get("sourceName", "").encode() for v in variables} == data.keys(),
        "图表变量引用异常",
    )
    graphs = root.findall("graph")
    _check(len(graphs) == 1, "仅支持单图层图表")
    marks = [e for e in graphs[0] if e.tag not in ("location", "coordinates", "facetLayout")]
    _check(len(marks) == 1 and len(graphs[0].findall("coordinates")) == 1, "仅支持单个图形元素和坐标系")
    return fields, marks[0], graphs[0].findall("coordinates/dimension"), data


def _caption(parent):
    labels = parent.findall("label")
    _check(
        len(labels) == 1
        and len(labels[0]) == 1
        and labels[0][0].tag == "text"
        and not len(labels[0][0])
        and (labels[0][0].text or "").strip(),
        "图表缺少唯一的轴、标题或图例文字",
    )
    return labels[0][0].text


def _axis_caption(dimension, field, *, required=False):
    axes = dimension.findall("axis")
    if not required and (not axes or (len(axes) == 1 and axes[0].find("label") is None)):
        return field.get("shortLabel")
    _check(len(axes) == 1, "图表坐标轴缺失或重复")
    return _caption(axes[0])


def _visible(node):
    if (
        node.get("visible", "true") != "true"
        or node.get("visibility", "visible") != "visible"
        or node.get("hide", "false") != "false"
    ):
        return False
    for key in ("opacity", "alpha", "transparency"):
        if key not in node.attrib:
            continue
        raw = node.get(key).strip()
        try:
            value = float(raw.removesuffix("%"))
        except ValueError:
            return False
        if not math.isfinite(value) or value < 0:
            return False
        if key == "transparency":
            if value >= (100 if raw.endswith("%") else 1):
                return False
        elif not value:
            return False
    return True


def _check_paint(node, *, interval=False):
    # color2 is the outline/background. IBM uses transparent backgrounds even
    # for opaque text. Only test foreground paint on marks and actual text.
    color = node.get("color", "").strip().casefold()
    _check(
        color not in {"transparent", "none"}
        and not re.fullmatch(r"#(?:[0-9a-f]{6}00|[0-9a-f]{3}0)", color)
        and not re.fullmatch(r"(?:rgba\([^)]*[,/]|rgb\([^)]*/)\s*0*(?:\.0+)?%?\s*\)", color)
        and not any(
            re.fullmatch(r"0*(?:\.0+)?%?", node.get(k, "1").strip())
            for k in ("fill-opacity", "fillOpacity")
        ),
        "图表柱体或文字前景色透明",
    )
    if interval:
        for key in ("width", "size"):
            _check(
                not re.fullmatch(r"0*(?:\.0+)?(?:%|px|pt)?", node.get(key, "1").strip()),
                "图表柱体宽度或大小为零",
            )


def _check_palette(palette, series_count):
    # Default palettes contain spare swatches beyond the series in this chart.
    _check(_visible(palette), "图表系列样式已隐藏")
    for cycle in palette.findall("cycle"):
        _check(_visible(cycle), "图表系列样式已隐藏")
        for style in cycle.findall("style")[:series_count]:
            _check(_visible(style), "图表系列样式已隐藏")
            _check_paint(style)


def _check_display(root):
    # IBM hides tick marks and text frames even on visible axes. Check the content styles only.
    ids = {}
    for node in root.iter():
        if key := node.get("id"):
            _check(key not in ids, "图表标识重复，无法确定引用")
            ids[key] = node

    for node in root.iter():
        if node.tag in ("style", "styleCycle", "cycle"):
            continue
        _check(_visible(node), f"图表 {node.tag} 已隐藏或可见性异常")
        foreground = node.tag in ("interval", "line", "point", "label", "text", "majorTicks")
        if foreground:
            _check_paint(node, interval=node.tag == "interval")
        for key in ("style", "tickTextStyle"):
            if key in node.attrib:
                style = ids.get(node.get(key))
                _check(
                    style is not None and style.tag == "style" and _visible(style),
                    f"图表 {node.tag} 样式缺失或已隐藏",
                )
                if foreground or key == "tickTextStyle":
                    _check_paint(style, interval=node.tag == "interval")


def _bar_domain(root, dims, *, frequency=False):
    domains = root.findall("intervalDomain")
    _check(
        len(root.find("graph/coordinates")) == 2
        and "clusterVariable" not in dims[1].attrib
        and "domain" not in dims[0].attrib
        and len(domains) == 1
        and domains[0].get("id")
        and dims[1].get("domain") == domains[0].get("id")
        and len(domains[0]) == 1
        and domains[0][0].tag == "range"
        and domains[0][0].get("exact") == "false"
        and domains[0][0].get("min") == "0"
        and domains[0][0].get("max") in (("0",) if frequency else ("0", "1")),
        "条形图的坐标轴范围或映射异常",
    )


def _series_fields(mark, fields, dimensions, data):
    kinds = {tag: kind for kind, tag in _MARKS.items()}
    _check(len(fields) == len(data) and mark.tag in kinds and len(mark) == 2, "不支持的图表结构")
    kind = kinds[mark.tag]
    axes = {}
    for axis in ("x", "y"):
        refs = mark.findall(axis)
        _check(len(refs) == 1 and refs[0].get("variable") in fields, "坐标轴映射不符")
        axes[axis] = fields[refs[0].get("variable")]
    x, y = axes["x"], axes["y"]
    _check(x is not y and y.get("categorical") == "false", "坐标轴变量类型或映射不符")
    _check(len(dimensions) == 2, "仅支持二维图表")
    return kind, axes


def _labels(field):
    # GRAPH /LINE(MULTIPLE) may repeat identical relabel entries for the legend.
    labels = {}
    for node in field.findall("format/relabel"):
        code, label = node.get("from"), node.get("to")
        _check(
            label and label.strip() and labels.setdefault(code, label) == label, "类别标签为空或冲突"
        )
    _check(labels and all(str(i) in labels for i in range(1, len(labels) + 1)), "类别标签编码异常")
    return [labels[str(i)] for i in range(1, len(labels) + 1)]


def _histogram_series(index, fields, mark, dims, data):
    by_name = {f.get("sourceName"): f for f in fields.values()}
    x, weight = by_name.get("V4"), by_name.get("$WEIGHT")
    _check(
        len(fields) == len(data) == len(dims) == 2
        and mark.tag == "interval"
        and [e.tag for e in mark] == ["binStatistic", "summaryStatistic", "x"]
        and mark.find("summaryStatistic").get("method") == "count"
        and x is not None
        and mark.find("x").get("variable") == x.get("id")
        and x.get("categorical") == "false"
        and weight is not None
        and weight.get("weight") == "true"
        and all(v == 1 for v in data[b"$WEIGHT"])
        and all(math.isfinite(v) for v in data[b"V4"]),
        "仅支持未加权的计数直方图",
    )
    return dict(
        index=index,
        kind="histogram",
        values=list(data[b"V4"]),
        x_label=_axis_caption(dims[0], x),
        y_label=_axis_caption(dims[1], weight),
    )


def _legend_series(root, index, fields, mark, dims, data):
    """Decode the GRAPH layouts in examples/chart-types.sps, including their legend bindings."""
    by_name = {
        f.get("sourceName"): f for f in fields.values() if f.get("creator") != "internal_variable"
    }
    _check(len(by_name) == len(data) and "V4" in by_name, "图表源列不匹配")
    category = by_name["V4"]
    children = [e.tag for e in mark]

    measure = by_name.get("$COUNT")
    style = mark.find("styleBy")
    legends = root.findall("container/legend")
    _check(len(legends) == len(root.findall(".//legend")) == 1, "图例缺失或重复")
    legend = legends[0]
    targets = legend.findall("legendTarget")
    cycles = [c for c in root.findall("styleCycle") if c.get("id") == style.get("styleCycle")]
    extensions = root.findall("extension")
    statistic = "meanOfValues" if mark.tag == "line" else "numberOfCases"
    _check(
        measure is not None
        and measure.get("categorical") == "false"
        and len(measure.findall("extension")) == 1
        and measure.find("extension").get("statistic") == statistic
        and category.get("categorical") == "true"
        and style.get("id")
        and style.get("styleCycle")
        and len(cycles) == 1
        and cycles[0].find("cycle/style") is not None
        and legend.get("id")
        and len(extensions) == 1
        and extensions[0].get("styleCycleRepository") != style.get("styleCycle")
        and extensions[0].get("legend1") == legend.get("id")
        and len(targets) == 1
        and targets[0].get("target") == style.get("id"),
        "图例或分类变量引用异常",
    )
    caption = _caption(legend)
    labels = _labels(category)
    values, codes = data[b"$COUNT"], data[b"V4"]
    _check(all(math.isfinite(v) and (mark.tag == "line" or v >= 0) for v in values), "分类数值异常")
    if root.find("graph/coordinates/polarTransform") is not None:
        _check(
            len(fields) == len(data) == 2
            and len(dims) == 1
            and mark.tag == "interval"
            and children == ["styleBy", "x"]
            and mark.get("positionModifier") == "stack"
            and mark.find("x").get("variable") == measure.get("id")
            and style.get("variable") == category.get("id")
            and caption == category.get("shortLabel")
            and any(values)
            and len(codes) == len(labels)
            and all(c == i for i, c in enumerate(codes, 1)),
            "饼图布局或类别编码异常",
        )
        _check_palette(cycles[0], len(labels))
        return dict(
            index=index,
            kind="pie",
            labels=labels,
            values=list(values),
            x_label=caption,
            y_label=measure.get("shortLabel"),
        )

    _check(len(dims) == 2, "坐标轴数量异常")
    cluster = dims[0].get("clusterVariable")
    if cluster:
        kind = "grouped_bar"
        _bar_domain(root, dims)
    else:
        kind = "multi_line" if mark.tag == "line" else "stacked_bar"
        _check(
            all("clusterVariable" not in d.attrib and "domain" not in d.attrib for d in dims),
            "系列坐标轴映射异常",
        )
    group_key = "V8" if cluster else "V7"
    group = by_name.get(group_key)
    _check(
        len(data) == 3
        and group is not None
        and group.get("categorical") == "true"
        and mark.tag == ("line" if kind == "multi_line" else "interval")
        and children == ["styleBy", "x", "y"]
        and style.get("variable") == group.get("id")
        and mark.find("x").get("variable") == (group if cluster else category).get("id")
        and mark.find("y").get("variable") == measure.get("id")
        and (not cluster or cluster == category.get("id"))
        and mark.get("positionModifier") == ("stack" if kind == "stacked_bar" else None),
        "系列图表的坐标轴或分组引用异常",
    )
    names = _labels(group)
    _check_palette(cycles[0], len(names))
    x_label = _axis_caption(dims[0], category, required=True)
    y_label = _axis_caption(dims[1], measure, required=True)
    expected_y = {measure.get("shortLabel")}
    if kind == "multi_line" and not measure.get("shortLabel") and measure.get("label"):
        # IBM GRAPH can store the dependent variable alone, with the statistic on the axis.
        expected_y = {f"{prefix} {measure.get('label')}" for prefix in ("平均值", "Mean")}
    _check(
        caption == group.get("shortLabel")
        and len(set(names)) == len(names)
        and x_label == category.get("shortLabel")
        and y_label in expected_y,
        "图例、系列名或坐标轴与分组变量不符",
    )
    # Clustered charts can also carry a duplicate V8 for internal style attributes.
    aliases = [f for f in fields.values() if f is not group and f is not category and f is not measure]
    _check(
        not aliases
        or (
            cluster
            and len(aliases) == 1
            and aliases[0].get("sourceName") == group_key
            and aliases[0].get("creator") == "internal_variable"
            and aliases[0].get("categorical") == "true"
            and aliases[0].get("shortLabel") == caption
            and _labels(aliases[0]) == names
        ),
        "分组别名异常",
    )
    size = len(names)
    _check(len(labels) * size == len(values), "图表类别与系列的组合不完整")
    series = [dict(name=name, values=[]) for name in names]
    for i, (x, g, value) in enumerate(zip(codes, data[group_key.encode()], values, strict=True)):
        _check(x == i // size + 1 and g == i % size + 1, "仅支持按类别和系列顺序排列的完整矩阵")
        series[int(g) - 1]["values"].append(value)
    return dict(
        index=index,
        kind=kind,
        labels=labels,
        x_label=x_label,
        y_label=y_label,
        legend_label=caption,
        series=series,
    )


def _numeric_values(root, axes, dimensions, data):
    names = {field.get("sourceName").encode() for field in axes.values()}
    _check(names == data.keys() - {b"$CASENUM"}, "不支持的数值图表数据列")
    domains = root.findall("intervalDomain")
    result = {}
    for (axis, field), dimension in zip(axes.items(), dimensions, strict=True):
        # GGRAPH can use implicit continuous domains and arbitrary source column names.
        if domains or "domain" in dimension.attrib:
            matches = [d for d in domains if d.get("id") == dimension.get("domain")]
            _check(
                dimension.get("domain")
                and len(matches) == 1
                and [r.get("ref") for r in matches[0].findall("variableReference")]
                == [field.get("id")],
                "数值坐标轴范围映射不符",
            )
        values = data[field.get("sourceName").encode()]
        _check(all(math.isfinite(v) for v in values), "坐标值异常")
        result[axis] = list(values)
    return result


def _frequency_layout(root, mark, dims, x, y):
    """Read the standard FREQUENCIES count layout, including the displayed axis captions."""
    extension = root.findall("extension")
    titles = root.findall("labelFrame")
    _check(
        len(extension) == len(titles) == 1
        and titles[0].get("id")
        and extension[0].get("title1") == titles[0].get("id")
        and "legend1" not in extension[0].attrib
        and root.find(".//legend") is None,
        "频数条形图标题或图例异常",
    )
    _check(
        mark.tag == "interval"
        and "positionModifier" not in mark.attrib
        and all(f.get("weight", "false") == "false" for f in (x, y))
        and len(y) == 1
        and y[0].tag == "extension"
        and y[0].get("statistic") == "numberOfCases"
        and len(x) == 1
        and x[0].tag == "format"
        and all(node.tag == "relabel" for node in x[0]),
        "仅支持未加权的单系列频数条形图",
    )
    _check("clusterVariable" not in dims[0].attrib, "频数条形图出现分组轴")
    _bar_domain(root, dims, frequency=True)
    return dict(title=_caption(titles[0]), x_source=x.get("shortLabel"), y_source=y.get("shortLabel"))


def _decode_series(root, raw, index, *, frequency=False):
    fields, mark, dimensions, data = _chart_fields(root, raw)
    _check_display(root)
    if frequency:
        _check(mark.find("styleBy") is None and b"$WEIGHT" not in data, "频数图出现分组或权重")
    if mark.find("styleBy") is not None:
        return _legend_series(root, index, fields, mark, dimensions, data)
    _check(root.find("graph/coordinates/polarTransform") is None, "缺少极坐标图的分类映射")
    if b"$WEIGHT" in data:
        return _histogram_series(index, fields, mark, dimensions, data)
    kind, axes = _series_fields(mark, fields, dimensions, data)
    result = dict(index=index, kind=kind)
    for (axis, field), dimension in zip(axes.items(), dimensions, strict=True):
        result[axis + "_label"] = _axis_caption(dimension, field, required=frequency)
    x, y = axes["x"], axes["y"]
    if frequency:
        result.update(_frequency_layout(root, mark, dimensions, x, y))
    if x.get("categorical") == "false":
        _check(kind in ("line", "scatter"), "不支持的数值图表")
        return dict(result, **_numeric_values(root, axes, dimensions, data))

    # GRAPH /LINE(SIMPLE) BY ... encodes categories even for numeric group labels.
    _check(
        kind in ("bar", "line")
        and x.get("categorical") == "true"
        and len(data) == 2
        and x.get("sourceName") == "V4"
        and y.get("sourceName") == "$COUNT",
        "不支持的分类图表数据列",
    )
    mapping = x.findall("format/relabel")
    labels = {r.get("from"): r.get("to") for r in mapping}
    codes = data[b"V4"]
    n = len(codes)
    # V4 is an ordinal into the relabel map, not the original numeric SAV value.
    _check(set(codes) == set(range(1, n + 1)), "类别编码异常")
    if frequency:
        _check(all(c == i for i, c in enumerate(codes, 1)), "频数图类别编码顺序异常")
    _check(
        len(mapping) == len(labels) == n and all(labels.get(str(int(c))) for c in codes), "类别标签异常"
    )
    values = data[b"$COUNT"]
    _check(all(math.isfinite(v) and (kind != "bar" or v >= 0) for v in values), "分类图表数值异常")
    return dict(result, labels=[labels[str(int(c))] for c in codes], values=list(values))


def read_series(path, index) -> dict:
    """Decode chart data and bindings. A series alone cannot establish its source SAV or rendering."""
    return _decode_series(*_read_chart(Path(path), index), index)


def read_embedded_bars(root):
    """Read the count data and captions from an OMS FREQUENCIES visualization."""
    return _decode_series(root, None, None, frequency=True)


def read_bars(path, index, *, frequency=False):
    """Keep the compact bars CLI output. Verification also requires both axes and their sources."""
    series = _decode_series(*_read_chart(Path(path), index), index, frequency=frequency)
    _check(series["kind"] == "bar", "仅支持单系列条形图")
    if frequency:
        return series
    return {key: series[key] for key in ("index", "x_label", "labels", "values")}


def _text(value, field):
    if (
        not isinstance(value, str)
        or not value.strip()
        or re.search(r"[\x00-\x1f\ud800-\udfff\ufffe\uffff]", value)
    ):
        raise AppError(2, f"{field} 必须是非空单行文本，且不含 XML 非法字符")
    if len(value) > _MAX_XML:
        raise AppError(2, f"{field} 超过 XML 大小上限")


def _numbers(values, field, *, nonnegative=False):
    for i, value in enumerate(values):
        if type(value) not in (int, float):
            raise AppError(2, f"{field}[{i}] 必须是数值")
        if nonnegative and value < 0:
            raise AppError(2, f"{field}[{i}] 必须是非负数")
        try:
            number = float(value)
        except OverflowError:
            number = math.inf
        if not math.isfinite(number) or number != value:
            raise AppError(2, f"{field}[{i}] 超出双精度数值范围或精度")


def validate_chart(spec):
    if not isinstance(spec, dict):
        raise AppError(2, "图表规格必须是 JSON 对象")
    kind = spec.get("kind", "bar")
    if not isinstance(kind, str) or kind not in _HEADINGS:
        raise AppError(2, f"kind 应为 {'、'.join(_HEADINGS)}")
    if kind in _MULTI:
        keys = {"labels", "series", "legend_label"}
    elif kind == "histogram":
        keys = {"values"}
    elif kind in ("bar", "pie"):
        keys = {"labels", "values"}
    else:
        keys = {"x", "y"}
    extra = spec.keys() - keys - {"kind", "title", "x_label", "y_label", "color"}
    if extra:
        raise AppError(2, f"未知图表字段 {', '.join(sorted(map(str, extra)))}")
    _text(spec.get("title"), "title")
    for key in ("x_label", "y_label", "legend_label"):
        if key in spec:
            _text(spec[key], key)
    color = spec.get("color", _DEFAULT_COLOR)
    if not isinstance(color, str) or not re.fullmatch(r"#[a-fA-F0-9]{6}", color):
        raise AppError(2, "color 必须采用 #RRGGBB 格式")
    a = "labels" if "labels" in keys else "x" if "x" in keys else "values"
    x = spec.get(a)
    if not isinstance(x, list) or not 1 <= len(x) <= _MAX_ROWS:
        raise AppError(2, f"{a} 必须是非空数组，最多支持 {_MAX_ROWS} 行")
    if kind in ("line", "multi_line") and len(x) < 2:
        raise AppError(2, "折线图至少需要两个点")
    if a == "labels":
        # Each relabel element and its three attributes consume four XML budget units.
        if len(x) * 4 >= _MAX_NODES:
            raise AppError(2, "图表类别数超过 XML 结构上限")
        length = 0
        for i, label in enumerate(x):
            _text(label, f"labels[{i}]")
            length += len(label.encode())
            if length > _MAX_XML:
                raise AppError(2, "图表标签超过 XML 大小上限")
    else:
        _numbers(x, a)
        if kind == "histogram":
            if min(x) == max(x):
                raise AppError(2, "直方图需要至少两个不同的观测值")
            return
        if kind == "line" and any(x[i] <= x[i - 1] for i in range(1, len(x))):
            raise AppError(2, "折线图的 x 必须严格递增，间隔可以不同")
    if kind in _MULTI:
        series = spec.get("series")
        if not isinstance(series, list) or len(series) < 2 or len(series) * len(x) > _MAX_ROWS:
            raise AppError(2, f"series 至少需要两个系列，系列数乘类别数最多为 {_MAX_ROWS}")
        if 4 * (len(x) + len(series) * (2 if kind == "grouped_bar" else 1)) >= _MAX_NODES:
            raise AppError(2, "系列与类别数超过 XML 结构上限")
        names = set()
        for i, item in enumerate(series):
            if not isinstance(item, dict) or item.keys() != {"name", "values"}:
                raise AppError(2, f"series[{i}] 需要 name 和 values")
            name, values = item["name"], item["values"]
            _text(name, f"series[{i}].name")
            length += len(name.encode())
            if name in names or length > _MAX_XML:
                raise AppError(2, "系列名称重复或标签总长度超限")
            names.add(name)
            if not isinstance(values, list) or len(values) != len(x):
                raise AppError(2, f"series[{i}].values 必须和 labels 等长")
            _numbers(values, f"series[{i}].values", nonnegative=kind != "multi_line")
        return
    b = "y" if a == "x" else "values"
    y = spec.get(b)
    if not isinstance(y, list) or len(y) != len(x):
        raise AppError(2, f"{a} 与 {b} 必须是等长的非空数组")
    _numbers(y, b, nonnegative=kind in ("bar", "pie"))
    if kind == "pie" and not any(y):
        raise AppError(2, "饼图至少需要一个正值")


def _chart_data(spec):
    # One source. Each numeric column has its own fixed-width descriptor followed
    # immediately by its little-endian doubles. The source name is NUL padded.
    kind = spec.get("kind", "bar")
    if kind in _MULTI:
        series = spec["series"]
        size = len(series)
        n = size * len(spec["labels"])
        columns = [
            (b"$COUNT", [s["values"][i] for i in range(len(spec["labels"])) for s in series]),
            (b"V4", [i // size + 1 for i in range(n)]),
            (b"V8" if kind == "grouped_bar" else b"V7", [i % size + 1 for i in range(n)]),
        ]
    elif kind == "histogram":
        n = len(spec["values"])
        columns = [(b"$WEIGHT", [1] * n), (b"V4", spec["values"])]
    elif kind in ("bar", "pie"):
        n = len(spec["values"])
        columns = [(b"$COUNT", spec["values"]), (b"V4", range(1, n + 1))]
    else:
        n = len(spec["x"])
        columns = [(b"$CASENUM", range(1, n + 1)), (b"V4", spec["x"]), (b"V5", spec["y"])]
    column = struct.Struct(f"<{n}d")
    size = _HEADER.size + len(columns) * (_COLUMN.size + column.size)
    parts = [_HEADER.pack(0xB000, 1, size, n, len(columns), _HEADER.size, b"source0")]
    for key, values in columns:
        parts.extend((_COLUMN.pack(key), column.pack(*values)))
    return b"".join(parts)


def _heading(title, source_id, prefix, now, kind):
    tree = f"{_VIEWER}/viewer-tree"
    root = Element(
        "heading",
        {
            "xmlns": tree,
            "xmlns:vgr": f"{_VIEWER}/viewer-graph",
            "xmlns:vtb": f"{_VIEWER}/viewer-table",
            "xmlns:xsi": _XSI,
            "xsi:schemaLocation": f"{tree} {tree}-1.2.xsd",
            "creation-date-time": now.isoformat(timespec="seconds"),
            "creator": "spssq",
            "creator-version": _VERSION,
            "lockReader": "false",
        },
    )
    SubElement(root, "label").text = "Output"
    meta = {"commandName": "Graph", "creator-version": _VERSION}
    heading = SubElement(root, "heading", meta, locale="zh-Hans-CN", olang="zh-cn")
    SubElement(heading, "label").text = _HEADINGS[kind]
    container = SubElement(heading, "container", {"text-align": "left", "visibility": "visible"})
    SubElement(container, "label").text = title
    graph = SubElement(
        container,
        "vgr:graph",
        meta,
        editor="ChartEditor",
        VDPId=str(source_id - 1),
        ViZmlSource=str(source_id),
        dataMapId="0",
        dataMapURI="",
        refMapId="0",
        refMapURI="",
    )
    SubElement(graph, "vtb:dataPath").text = prefix + "chartData.bin"
    SubElement(graph, "vtb:path").text = prefix + "chart.xml"
    # IBM 27 declares the unused image slot with ID 0 and stores no image member.
    image = SubElement(graph, "image", meta, VDPId="0")
    SubElement(image, "vtb:dataPath").text = prefix + "imageData.bin"
    return tostring(root, encoding="utf-8", xml_declaration=True)


def _styles(root, color, kind):
    styles = SubElement(
        root,
        "style",
        {
            "id": "c-o-n-t-a-i-n-er",
            "font-family": "SansSerif",
            "font-size": "8pt;6pt;",
            "pattern": "0",
            "stroke-linecap": "butt",
            "text-fit": "true",
        },
    )
    plot = "pie" if kind == "pie" else "data"
    for name in ("frame_graph_1s", f"frame_{plot}_1s", f"facetLabel_{plot}_1s"):
        SubElement(styles, "style", id=name, color="white", color2="transparent")
    if kind in _LEGEND:
        SubElement(styles, "style", id="frame_legend_1s", color="transparent", color2="transparent")
    attrs = {
        "bar": {"stroke-width": "0", "depth": "75%", "size": "75%", "width": "90%"},
        "line": {"stroke-width": "2.5pt", "depth": "75%"},
        "scatter": {"size": "6pt", "symbol": "circle"},
        "pie": {"stroke-width": "0", "stroke-linecap": "round"},
        "histogram": {"stroke-width": "0", "depth": "75%", "width": "95%"},
    }
    attrs["grouped_bar"] = dict(attrs["bar"], size="100%")
    attrs["stacked_bar"] = attrs["bar"]
    attrs["multi_line"] = attrs["line"]
    mark = SubElement(
        styles,
        "style",
        attrs[kind],
        id=_ELEMENTS[kind] + "s",
        color2=color if kind == "line" else "black",
    )
    if kind not in ("pie", "grouped_bar"):
        mark.set("color", color)
    for axis in ("axis_axisx_1", "axis_axisy_1"):
        SubElement(styles, "style", {"stroke-width": "0.5pt"}, id=axis + "s", color="#36454D")
        SubElement(styles, "style", id=f"majorTicks_{axis}markStyle", color="#A3ADB4", visible="false")
    SubElement(styles, "style", id="grid", color="#DFE6EA")
    SubElement(styles, "style", id="frame_title_1s", color="transparent", color2="transparent")
    for name, size, weight in (("title", 15, "bold"), ("axis", 11, "bold"), ("ticks", 10, "normal")):
        SubElement(styles, "style", id=name + "Frame", color="transparent", color2="transparent")
        SubElement(
            styles,
            "style",
            {"font-size": f"{size}pt;8pt;", "font-weight": weight},
            id=name + "Text",
            color="#253943",
            margin="5px",
            padding="1px",
        )
    shades = (color, "#D48C39", "#506AB3", "#903E58", "#3F8555", "#8054AC", "#BE5240", "#36454D")
    default = SubElement(root, "styleCycle", id="styleCycleDefault")
    cycle = SubElement(default, "cycle", id="cycle_default")
    if kind in _LEGEND:
        for shade in shades:
            SubElement(cycle, "style", color=shade)
    else:
        SubElement(cycle, "style", id="style_styleCycleDefault", labelInside="preferred")
    repository = SubElement(root, "styleCycle", id="styleCycleRepository")
    palette = SubElement(repository, "cycle")
    for shade in shades:
        SubElement(palette, "style", color=shade)
    SubElement(SubElement(repository, "cycle"), "style", color="white", color2="black", pattern="1")
    SubElement(SubElement(repository, "cycle"), "style", size="5pt", symbol="circle")
    SubElement(SubElement(repository, "cycle"), "style")


def _axis(coords, direction, caption, **attrs):
    dimension = SubElement(coords, "dimension", id=f"dimension_{direction}", upperMargin="5%", **attrs)
    name = f"axis_axis{direction}_1"
    axis = SubElement(
        dimension, "axis", combineAxisLabels="true", id=name, repeat="never", style=name + "s"
    )
    label = SubElement(
        axis, "label", id=f"label_axis{direction}_1", style="axisText", textFrameStyle="axisFrame"
    )
    SubElement(label, "text", id=f"text_{direction}").text = caption
    ticks = SubElement(
        axis,
        "majorTicks",
        id=f"majorTicks_{direction}",
        markStyle=f"majorTicks_{name}markStyle",
        stagger="false",
        style="ticksText",
        tickFrameStyle="ticksFrame",
    )
    if direction == "y":
        SubElement(ticks, "gridline", style="grid")


def _category_source(root, source, number, label, labels, *, alias=False):
    identifier = f"variable{number}" + ("_attributes" if alias else "")
    categories = SubElement(
        root,
        "sourceVariable",
        source,
        categorical="true",
        creator="internal_variable" if alias else "external_datasource",
        id=identifier,
        shortLabel=label,
        sourceName=f"V{number}",
    )
    mapping = SubElement(categories, "format")
    for i, label in enumerate(labels, 1):
        SubElement(mapping, "relabel", {"from": str(i)}, id=f"relabel_{identifier}_{i}", to=label)


def _categorical_source(root, source, spec, x, y, kind):
    _category_source(root, source, 4, x, spec["labels"])
    measure = SubElement(
        root,
        "sourceVariable",
        source,
        categorical="false",
        id="variable6" if kind == "bar" else "variable5",
        label="Y 轴" if kind == "bar" else y,
        shortLabel=y,
        sourceName="$COUNT",
    )
    SubElement(
        measure, "extension", statistic="meanOfValues" if kind == "multi_line" else "numberOfCases"
    )
    if kind in _MULTI:
        names = [s["name"] for s in spec["series"]]
        caption = spec.get("legend_label", "系列")
        if kind == "grouped_bar":
            # IBM declares the V8 style alias in XML only. Both fields share one data column.
            _category_source(root, source, 8, caption, names)
            _category_source(root, source, 8, caption, names, alias=True)
        else:
            _category_source(root, source, 7, caption, names)
    if kind in ("bar", "grouped_bar"):
        nonzero = (
            any(spec["values"]) if kind == "bar" else any(any(s["values"]) for s in spec["series"])
        )
        domain = SubElement(
            root, "intervalDomain", date="false", id="domain5" if kind == "bar" else "domain7"
        )
        SubElement(domain, "range", exact="false", min="0", max="0" if nonzero else "1")


def _histogram_source(root, source, x, y):
    field = SubElement(
        root,
        "sourceVariable",
        source,
        categorical="false",
        creator="external_datasource",
        id="variable4",
        shortLabel=x,
        sourceName="V4",
    )
    SubElement(
        field,
        "format",
        hiddenseparator="false",
        minimumFractionDigits="2",
        minimumIntegerDigits="0",
        useGrouping="false",
    )
    SubElement(
        root,
        "sourceVariable",
        dict(source, weight="true"),
        categorical="false",
        creator="internal_aggregate",
        id="variable5",
        label=y,
        shortLabel=y,
        sourceName="$WEIGHT",
    )


def _legend(root, caption, plot):
    container = SubElement(root, "container", id="legendContainer", style="frame_graph_1s")
    SubElement(container, "location", method="same", part="top", target=plot)
    SubElement(container, "location", method="sizeToContent", part="height")
    SubElement(container, "location", method="fixed", part="left", value="75%")
    SubElement(container, "location", method="fixed", part="right", value="99%")
    legend = SubElement(
        container,
        "legend",
        id="frame_legend_1",
        style="frame_legend_1s",
        tickFrameStyle="ticksFrame",
        tickTextStyle="ticksText",
    )
    for part in ("height", "width"):
        SubElement(legend, "location", method="sizeToContent", part=part)
    for part in ("left", "right", "top"):
        SubElement(legend, "location", method="same", part=part, target="legendContainer")
    label = SubElement(
        legend, "label", id="label_legend_1", style="axisText", textFrameStyle="axisFrame"
    )
    SubElement(label, "text", id="text_legend").text = caption
    SubElement(legend, "legendTarget", id="legendTarget_legend_1", target="styleBy1")


def _numeric_source(root, source, x, y):
    for i, label in ((4, x), (5, y)):
        field = SubElement(
            root,
            "sourceVariable",
            source,
            categorical="false",
            creator="external_datasource",
            id=f"variable{i}",
            shortLabel=label,
            sourceName=f"V{i}",
        )
        SubElement(
            field,
            "format",
            hiddenseparator="false",
            minimumFractionDigits="0",
            minimumIntegerDigits="0",
            useGrouping="false",
        )
    SubElement(
        root,
        "sourceVariable",
        source,
        categorical="false",
        creator="external_system",
        id="variable12",
        label="个案号",
        sourceName="$CASENUM",
    )
    # Both coordinates are continuous. A relabel map would space x values equally.
    for i in (4, 5):
        domain = SubElement(root, "intervalDomain", id=f"domain{i + 2}")
        SubElement(domain, "variableReference", ref=f"variable{i}")


def _coordinates(graph, kind, x, y):
    coords = SubElement(graph, "coordinates", id="coordinates_1")
    if kind == "pie":
        SubElement(coords, "dimension", id="dimension_pie", niceUpperMapping="false")
        SubElement(coords, "polarTransform", id="polarTransform_1")
    elif kind in ("line", "scatter"):
        _axis(coords, "x", x, lowerMargin="5%", domain="domain6")
        _axis(coords, "y", y, lowerMargin="5%", domain="domain7")
    else:
        axis_x = dict(lowerMargin="5%")
        axis_y = {} if kind == "histogram" else dict(unionDomain="true")
        if kind == "grouped_bar":
            axis_x.update(clusterVariable="variable4", clusterGap="15%")
            axis_y.update(domain="domain7")
        elif kind == "bar":
            axis_y.update(domain="domain5")
        elif kind == "multi_line":
            axis_y.update(lowerMargin="5%")
        _axis(coords, "x", x, **axis_x)
        _axis(coords, "y", y, **axis_y)
    SubElement(graph, "facetLayout", id="facetLayout_1", topDown="true")


def _mark(graph, kind):
    name = _ELEMENTS[kind]
    attrs = (
        {"showCollidingLabels": "false"}
        if kind == "scatter"
        else {"labelCollisionHandling": "none", "showCollidingLabels": "true"}
    )
    if kind in ("line", "multi_line"):
        attrs["breakRepresentation"] = "wings"
    if kind in ("pie", "stacked_bar"):
        attrs["positionModifier"] = "stack"
    tag = "line" if kind == "multi_line" else _MARKS.get(kind, "interval")
    mark = SubElement(graph, tag, attrs, dot="false", id=name, name=name, style=name + "s")
    if kind in _LEGEND:
        group = {"pie": "variable4", "grouped_bar": "variable8"}.get(kind, "variable7")
        SubElement(mark, "styleBy", id="styleBy1", styleCycle="styleCycleDefault", variable=group)
    if kind == "histogram":
        SubElement(mark, "binStatistic", id="binStatistic_1")
        SubElement(mark, "summaryStatistic", id="summaryStatistic_1", method="count")
    x = {"pie": "variable5", "grouped_bar": "variable8"}.get(kind, "variable4")
    SubElement(mark, "x", variable=x)
    if kind not in ("pie", "histogram"):
        SubElement(mark, "y", variable="variable6" if kind == "bar" else "variable5")


def _visualization(spec, now):
    title = spec["title"]
    kind = spec.get("kind", "bar")
    x = spec.get("x_label", "类别" if "labels" in spec else "X")
    y = spec.get("y_label", "数值" if "labels" in spec else "频率" if kind == "histogram" else "Y")
    root = Element(
        "visualization",
        {"xmlns": _VIZ, "xmlns:xsi": _XSI, "xsi:schemaLocation": f"{_VIZ} {_VIZ}/vizml-3.0.xsd"},
        creator="zh-cn",
        date=now.date().isoformat(),
        description=title,
        id="frame_graph_1",
        lang="zh-Hans-CN",
        style="frame_graph_1s",
        type=_VERSION,
        version="1.4",
    )
    for part, px in (("left", 0), ("right", 850), ("top", 0), ("bottom", 500)):
        SubElement(root, "location", method="fixed", part=part, value=f"{px}px")
    extension = SubElement(
        root, "extension", styleCycleRepository="styleCycleRepository", title1="frame_title_1"
    )
    if kind in _LEGEND:
        extension.set("legend1", "frame_legend_1")
    SubElement(root, "userSource", id="source0")
    source = {"key": "false", "source": "source0", "weight": "false"}
    if "labels" in spec:
        _categorical_source(root, source, spec, x, y, kind)
    elif kind == "histogram":
        _histogram_source(root, source, x, y)
    else:
        _numeric_source(root, source, x, y)

    plot = "pie" if kind == "pie" else "data"
    graph = SubElement(
        root, "graph", cellStyle=f"facetLabel_{plot}_1s", id=f"frame_{plot}_1", style=f"frame_{plot}_1s"
    )
    SubElement(graph, "location", method="fixed", part="left", value="1%")
    SubElement(graph, "location", method="attach", part="top", target="frame_title_1")
    SubElement(graph, "location", method="fixed", part="bottom", value="99%")
    if kind in _LEGEND:
        SubElement(graph, "location", method="attach", part="right", target="legendContainer")
    else:
        SubElement(graph, "location", method="fixed", part="right", value="99%")
    _coordinates(graph, kind, x, y)
    _mark(graph, kind)
    if kind in _LEGEND:
        _legend(root, x if kind == "pie" else spec.get("legend_label", "系列"), graph.get("id"))
    frame = SubElement(root, "labelFrame", id="frame_title_1", style="frame_title_1s")
    SubElement(frame, "location", method="fixed", part="top", value="1%")
    SubElement(frame, "location", method="sizeToContent", part="height")
    label = SubElement(
        frame, "label", id="label_title_1", style="titleText", textFrameStyle="titleFrame"
    )
    SubElement(label, "text").text = title
    _styles(root, spec.get("color", _DEFAULT_COLOR), kind)
    return tostring(root, encoding="utf-8", xml_declaration=True)


def write_member(archive, name, data):
    """Bound each member and the running total before writing more output."""
    if isinstance(data, str):
        data = data.encode()
    entries = archive.infolist()
    limit = _MAX_XML if name.endswith(".xml") else _MAX_MEMBER
    if len(data) > limit:
        raise AppError(2, f"SPV 成员 {name} 超过读取上限 {limit} 字节")
    if len(entries) >= _MAX_MEMBERS or sum(e.file_size for e in entries) + len(data) > _MAX_TOTAL:
        raise AppError(2, "SPV 成员数量或总大小超过读取上限")
    archive.writestr(name, data)


def check_output(path):
    # Reuse the reader's aggregate XML budget, compression ratio and directory checks.
    try:
        inspect_spv(path)
    except AppError as exc:
        raise AppError(2, f"生成的 SPV 超出读取限制或结构异常，{exc}") from exc


def add_chart(archive, spec, index):
    now = datetime.now()
    # IBM allocates a signed 64-bit block per graph, with low words 1 (VDP) and 2 (ViZml).
    source_id = (randrange(-(1 << 47), 0) << 16) + 2
    prefix = f"{index:011d}_{source_id}_"
    write_member(archive, prefix + "chartData.bin", _chart_data(spec))
    write_member(archive, prefix + "chart.xml", _visualization(spec, now))
    write_member(
        archive,
        f"outputViewer{index:010d}_heading.xml",
        _heading(spec["title"], source_id, prefix, now, spec.get("kind", "bar")),
    )


def write_chart(spec: dict, path: Path) -> dict:
    """Create one SPV, raising AppError for invalid input and FileExistsError on collision.

    All kinds require title and accept x_label, y_label, color (#RRGGBB).
    The default bar uses labels and nonnegative values. Line and scatter
    use paired finite binary64 x and y coordinates in the supplied order.
    Line requires at least two strictly increasing x values, with arbitrary gaps.
    Pie uses labels and nonnegative values. Grouped/stacked bars and multi_line
    use categories and named series. Histogram values are unbinned observations.
    """
    validate_chart(spec)
    path = Path(path)
    if path.suffix.lower() != ".spv":
        raise AppError(2, "输出文件扩展名应为 .spv")
    path.parent.mkdir(parents=True, exist_ok=True)
    output = path.open("xb")
    try:
        with output, ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
            add_chart(archive, spec, 0)
            write_member(archive, "META-INF/MANIFEST.MF", b"allowPivoting=true")
        check_output(path)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    kind = spec.get("kind", "bar")
    if "labels" in spec:
        count = {"categories": len(spec["labels"])}
        if kind in _MULTI:
            count["series"] = len(spec["series"])
    else:
        count = {"points": len(spec["values"] if kind == "histogram" else spec["x"])}
    return {"path": str(path), "type": kind, "title": spec["title"], **count}
