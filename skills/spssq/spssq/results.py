"""Capture Viewer evidence or check standard FREQUENCIES tables against SAV counts."""

import json
import re
from decimal import Decimal
from pathlib import Path

from .errors import AppError

_FREQ = {"frequencies", "频率", "频数"}
_TABLE = _FREQ | {"frequency table", "frequency tables", "频率表", "频数表"}
_VALID = {"valid", "有效"}
_MISSING = {"missing", "缺失", "缺失值"}
_TOTAL = {"total", "合计", "总计"}
_ALERT = {"warning", "warnings", "error", "errors", "警告", "错误"}
_SUMMARY = {"statistics", "统计", "统计量"}
_NOTES = {"notes", "注释", "备注"}
_SYSTEM = {"system", "系统", "系统缺失"}
_TEMPORAL = re.compile(
    r"(?:[AEJS]?DATE|DATETIME|[DM]?TIME|YMDHMS|WKDAY|MONTH|MOYR|QYR|WKYR)(?=\d|$)", re.I
)
_NUMBER_LABEL = re.compile(r"[+-]?(?:[0-9]+(?:[.,][0-9]*)?|[.,][0-9]+)(?:[eE][+-]?[0-9]+)?")
_HEADERS = [
    {"frequency", "频率", "频数"},
    {"percent", "百分比"},
    {"validpercent", "有效百分比"},
    {"cumulativepercent", "累计百分比", "累积百分比"},
]


def _require(ok, message):
    if not ok:
        raise AppError(5, message)


def snapshot(items: list) -> dict:
    """Detach every Viewer item for independent review, without interpreting results."""
    _require(isinstance(items, list), "查看器输出应为列表")
    try:
        captured = json.loads(json.dumps(items, ensure_ascii=False, allow_nan=False))
    except (TypeError, ValueError, RecursionError) as exc:
        raise AppError(5, f"查看器输出无法保存为 JSON：{exc}") from exc
    _require(captured == items, "JSON 转换会改变查看器原始输出")
    return {"validated": False, "items": captured}


def _text(value):
    return " ".join((value or "").split()).casefold()


def _aliases(metadata):
    aliases = {}
    for variable in metadata["variables"]:
        name, label = _text(variable["name"]), _text(variable.get("label"))
        for key in [name, label, f"{label} [{name}]", f"[{name}] {label}"]:
            if key.strip():
                aliases.setdefault(key, set()).add(name)
    return aliases


def _table_name(item, aliases):
    matches = []
    for field in ("title", "label"):
        key = _text(item.get(field))
        if key in aliases:
            matches.append(aliases[key])
        else:
            _require(not key or key in _TABLE, f"未知频数表 {field} {key!r}")
    names = set.intersection(*matches) if matches else set()
    _require(
        len(names) == 1,
        f"表 {item['index']} 的变量不明确：{item.get('title')!r} / {item.get('label')!r}",
    )
    return names.pop()


def _number(raw, percent=False):
    text = raw.strip().replace(",", ".")
    if percent:
        text = text.removesuffix("%").rstrip()
    _require(re.fullmatch(r"(?:\d+|\d*\.\d+)", text), f"无法识别数值 {raw!r}")
    value = Decimal(text)
    if percent:
        return value
    _require(value == int(value), f"频数应为整数，实际为 {raw!r}")
    return int(value)


def _percent(raw, count, base):
    value = _number(raw, percent=True)
    # Half a unit in the last displayed digit. Cross-multiply to avoid float drift.
    unit = Decimal(1).scaleb(value.as_tuple().exponent)
    _require(
        base > 0 and value <= 100 and abs(value * base - count * 100) * 2 <= unit * base,
        f"百分比 {raw!r} 与 {count}/{base} 不符",
    )
    return float(value)


def _rows(item):
    cells, labels = item["cells"], item["row_labels"]
    _require(cells and len(cells) == len(labels), "频数表行标签与数据不匹配")
    width = len(cells[0])
    headers = item["column_labels"][-1]
    _require(
        2 <= width <= 4
        and len(headers) == width
        and all(_text(h).replace(" ", "") in _HEADERS[i] for i, h in enumerate(headers)),
        f"无法识别频数表列：{headers!r}",
    )
    group = None
    for position, (keys, row) in enumerate(zip(labels, cells, strict=True)):
        _require(
            1 <= len(keys) <= 3 and len(row) == width and all(isinstance(v, str) for v in keys + row),
            "频数表结构不完整",
        )
        # SPSS 27 repeats the variable title before the two row dimensions.
        if len(keys) == 3:
            _require(
                _text(keys[0]) in {_text(item.get("title")), _text(item.get("label"))},
                f"行标签变量与表标题不符：{keys!r}",
            )
            keys = keys[1:]
        outer, label = _text(keys[0]), keys[-1]
        if not label.strip():
            label = ""
        _require(len(keys) == 2 or outer in _TOTAL, "缺少类别维度")
        if (
            not outer
            and _text(label) in _TOTAL
            and position == len(cells) - 1
            and (width < 3 or not _text(row[2]))
        ):
            group = "total"
        elif outer in _TOTAL and (len(keys) == 1 or not label):
            group, label = "total", keys[0].strip()
        elif outer in _VALID:
            group = "valid"
        elif outer in _MISSING:
            group = "missing"
        elif outer or not group:
            raise AppError(5, f"未知行标签 {keys!r}")
        count = _number(row[0])
        _require(count > 0, f"{label} 的频数应为正整数")
        yield group, label, count, row


def _numeric_label(label):
    text = label.strip().replace(",", ".")
    return Decimal(text) if _NUMBER_LABEL.fullmatch(text) else None


def _check_categories(actual, expected):
    literal, numeric = {}, {}
    for category in expected:
        label = str(category["label"])
        number = None if category.get("literal") else _numeric_label(label)
        target, key = (literal, label) if number is None else (numeric, number)
        _require(key not in target, f"SAV 类别 {label!r} 不唯一")
        target[key] = category["count"]
    if numeric:
        for label in literal:
            _require(_numeric_label(label) not in numeric, f"类别 {label!r} 与数值显示冲突")
    for label, count in actual:
        wanted = literal.pop(label) if label in literal else numeric.pop(_numeric_label(label), None)
        _require(wanted == count, f"类别 {label!r} 或对应频数与 SAV 不符")
    _require(not literal and not numeric, "缺少 SAV 类别")


def _parse_table(item, reference, rows):
    categories = []
    missing_rows = []
    valid = missing = 0
    subtotals = set()
    total = None
    for group, label, count, row in _rows(item):
        _require(total is None, "总计后仍有数据")
        percent = _percent(row[1], count, rows)
        vp = (row[2] or "").strip() if len(row) >= 3 else ""
        cumulative = (row[3] or "").strip() if len(row) == 4 else ""
        # A category called Total has a cumulative percentage. A missing category
        # called Total is data until all missing cases have been accounted for.
        subtotal = (
            _text(label) in _TOTAL
            and not cumulative
            and (group != "missing" or missing == reference["missing"])
        )
        if group == "valid" and not vp and subtotal and not missing:
            group = "total"
        if group == "total":
            _require(subtotal and not vp and not cumulative, "总计行无效")
            total = count
            continue
        _require(group not in subtotals, f"{group} 合计后仍有数据")
        if group == "valid":
            _require(not missing and vp, "有效行顺序或有效百分比异常")
        else:
            _require(not vp and not cumulative, "缺失行不应含有效百分比或累计百分比")
        if subtotal:
            _require(
                count == (valid if group == "valid" else missing) and not cumulative,
                f"{group} 合计与明细不符",
            )
            if vp:
                _percent(vp, count, valid)
            subtotals.add(group)
        elif group == "missing":
            missing += count
            missing_rows.append((label, count))
        else:
            valid += count
            _require(cumulative, f"类别 {label!r} 缺少累积百分比")
            _percent(cumulative, valid, reference["valid"])
            categories.append(
                {
                    "label": label,
                    "count": count,
                    "percent": percent,
                    "valid_percent": _percent(vp, count, reference["valid"]),
                }
            )
    # With no missing cases SPSS can end with the Valid/Total row alone.
    if total is None and not missing and "valid" in subtotals:
        total = valid
    _require(total == rows == valid + missing, "总计行缺失或与明细、SAV 行数不符")
    _require(
        (valid, missing) == (reference["valid"], reference["missing"]),
        f"有效数 {valid}、缺失数 {missing} 与 SAV 不符",
    )
    counts = {c["label"]: c["count"] for c in categories}
    _require(
        len(counts) == len(categories) and sorted(counts.values()) == reference["counts"],
        "类别重复或各类别频数与 SAV 不符",
    )
    if "categories" in reference:
        _check_categories(counts.items(), reference["categories"])
        codes = reference.get("missing_categories", [])
        system = missing - sum(c["count"] for c in codes)
        if system:
            matches = [(k, n) for k, n in missing_rows if _text(k) in _SYSTEM]
            _require(len(matches) == 1 and matches[0][1] == system, "系统缺失类别或频数与 SAV 不符")
            missing_rows.remove(matches[0])
        _check_categories(missing_rows, codes)
    return {
        "index": item["index"],
        "valid": valid,
        "missing": missing,
        "categories": categories,
        "raw": {k: item[k] for k in ("row_labels", "column_labels", "cells")},
    }


def _check_summary(item, aliases, requested, expected):
    _require(_text(item.get("title")) in _SUMMARY, "统计摘要标题异常")
    label = _text(item.get("label"))
    _require(not label or label in _SUMMARY | _TABLE, f"未知统计摘要标签 {label!r}")
    for field in ("column_labels", "row_labels", "cells"):
        matrix = item[field]
        _require(
            isinstance(matrix, list)
            and all(
                isinstance(row, list) and row and all(isinstance(v, str) for v in row) for row in matrix
            ),
            f"统计摘要 {field} 结构不完整",
        )
    if not item["column_labels"]:
        _require(len(requested) == 1, "统计摘要缺少多变量列名")
        columns = list(requested.values())
    else:
        columns = []
        for header in item["column_labels"][-1]:
            names = aliases.get(_text(header), set())
            _require(len(names) == 1 and names <= requested.keys(), f"统计摘要变量不明确 {header!r}")
            columns.append(requested[next(iter(names))])
    _require(columns == list(requested.values()), "统计摘要变量重复、缺失或顺序不符")
    fields = []
    for keys, row in zip(item["row_labels"], item["cells"], strict=True):
        _require(
            len(keys) <= 3
            and (len(keys) < 3 or _text(keys[0]) in _SUMMARY)
            and (len(keys) < 2 or _text(keys[-2]) in {"", "n", "个案数"}),
            f"统计摘要行维度异常 {keys!r}",
        )
        label = _text(keys[-1])
        _require(label in _VALID | _MISSING, f"未知统计摘要行 {keys!r}")
        field = "valid" if label in _VALID else "missing"
        _require(field not in fields, f"统计摘要 {field} 行重复")
        fields.append(field)
        for name, raw in zip(columns, row, strict=True):
            _require(_number(raw) == expected[name][field], f"{name} 统计摘要 {field} 与 SAV 不符")
    _require(fields == ["valid", "missing"], "统计摘要有效或缺失个案数缺失或顺序异常")


def _check_auxiliary(item, kind, subtype):
    _require(kind in {"root", "head", "title", "note", "log"}, f"意外的输出项类型 {kind!r}")
    _require(not subtype or (kind == "note" and subtype in _NOTES), f"未知输出子类型 {subtype!r}")
    label = _text(item.get("label"))
    allowed = {"head": _FREQ, "title": {"标题", "title"}, "note": _NOTES, "log": {"log", "日志"}}
    if kind in allowed:
        _require(not label or label in allowed[kind], f"意外的输出项标签 {label!r}")
    if kind == "title" and "title_text" in item:
        _require(_text(item["title_text"]) in _FREQ, "频率过程标题正文不符")
    _require(not _text(item.get("text")), "发现额外文本或日志，无法确认仅含本题输出")


def parse(items: list, expected: dict, metadata: dict, *, document=None) -> dict:
    """Only pass items from this run's dedicated, initially empty Viewer."""
    context = "输出"
    try:
        aliases = _aliases(metadata)
        requested = {_text(name): name for name in expected}
        for variable in metadata["variables"]:
            fmt = (variable.get("format") or "").strip()
            if _text(variable["name"]) in requested and _TEMPORAL.match(fmt):
                raise AppError(
                    5, f"{variable['name']} 的日期或时间格式 {fmt} 暂不支持自动核验，请核对原始输出"
                )
        results = {}
        previous = -1
        auxiliary = set()
        has_summary = False
        for item in items:
            index, kind = item["index"], _text(item["kind"])
            context = f"输出项 {index}"
            _require(
                type(index) is int
                and index > previous
                and (previous >= 0 or index == 0)
                and (index == 0) == (kind == "root"),
                "输出索引异常",
            )
            previous = index
            subtype = _text(item.get("subtype"))
            procedure = _text(item.get("procedure"))
            _require(kind not in _ALERT and subtype not in _ALERT, "发现警告或错误")
            _require(procedure in _FREQ or (kind != "pivot" and not procedure), "过程并非 FREQUENCIES")
            if kind in {"root", "head", "pivot"}:
                _require(item.get("visible", True) is True, "本次统计表或上级标题已隐藏")
            if kind != "pivot":
                _require(
                    not has_summary and not results and kind not in auxiliary, "重复或多余的输出项"
                )
                if kind == "text" and document:
                    # The Viewer adds this caption when switching active datasets.
                    _require(
                        procedure in _FREQ
                        and not subtype
                        and _text(item.get("label")) in {"活动数据集", "active dataset"}
                        and item.get("text", "").strip()
                        == f"[{document['dataset']}] {document['path']}",
                        "活动数据集说明与工作副本不符",
                    )
                else:
                    _check_auxiliary(item, kind, subtype)
                auxiliary.add(kind)
                continue
            if subtype in _SUMMARY:
                _require(not has_summary and not results, "统计摘要重复或顺序异常")
                _check_summary(item, aliases, requested, expected)
                has_summary = True
                continue
            _require(subtype in _TABLE, f"未知透视表类型 {subtype!r}")
            key = _table_name(item, aliases)
            _require(key in requested, f"存在非本题变量 {key}")
            name = requested[key]
            context += f"（{name}）"
            _require(name not in results, "频数表重复")
            results[name] = _parse_table(item, expected[name], metadata["rows"])
        context = "频数表"
        _require(has_summary or (document is None and auxiliary == {"root"}), "缺少本次过程的统计摘要")
        _require(
            results and list(results) == list(expected),
            f"频数表变量缺失或顺序不符，预期 {list(expected)}，实际 {list(results)}",
        )
        return results
    except (AppError, LookupError, ValueError, TypeError, AttributeError, ArithmeticError) as exc:
        raise AppError(5, f"{context} 校验失败：{exc}") from exc


ROWS_PER_PAGE = 21
REPORT_FOOTER = "数据来自 IBM SPSS Statistics 查看器，按原表显示精度排版。"


def _join(*parts):
    return " ".join(" ".join(parts).split())


def report_label(keys):
    """Keep blank categories and significant whitespace visible after PDF extraction."""
    label = keys[-1]
    if len(keys) == 1 or _text(keys[-2]) in _TOTAL:
        return label
    if label and label == _join(label) and not label.startswith('"'):
        return label
    # Quote literal strings starting with a quote too, so e.g. '' and '""' stay distinct.
    quoted = json.dumps(label, ensure_ascii=False)
    return re.sub(r"\s", lambda m: f"\\u{ord(m[0]):04x}", quoted)


def needs_label_encoding(results):
    return any(
        report_label(keys) != keys[-1]
        for result in results.values()
        for keys in result["raw"]["row_labels"]
    )


def _pdf_rows(raw):
    labels, values = [], []
    for keys, cells in zip(raw["row_labels"], raw["cells"], strict=True):
        labels.append(_join(*keys[-2:-1], report_label(keys)))
        values.append(_join(*cells))
    _require(values, "缺少原始表格")
    rows = [_join(k, v) for k, v in zip(labels, values, strict=True)]
    # Some native exports place the entire label column before the numeric rows.
    return rows, [label for label in labels if label] + values


def _check_report(pages, results, question):
    page = 0
    for name, result in results.items():
        raw = result["raw"]
        rows, _ = _pdf_rows(raw)
        for start in range(0, len(rows), ROWS_PER_PAGE):
            _require(page < len(pages), f"PDF 缺少 {name} 的表格页")
            lines = pages[page]
            page += 1
            if question is None:
                question = lines[0].removeprefix("SPSS / 频数分布 ")
            expected = [
                f"SPSS / 频数分布 {question}",
                f"{name} 续表" if start else name,
                f"有效个案 {result['valid']} 缺失个案 {result['missing']}",
                _join("状态 类别", *raw["column_labels"][-1]),
                *rows[start : start + ROWS_PER_PAGE],
                f"{REPORT_FOOTER} {page}",
            ]
            _require(lines == expected, f"PDF 第 {page} 页 {name} 的标题、摘要或表格与查看器不符")
    _require(page == len(pages), "PDF 含多余页面")


def _check_native(lines, results, metadata):
    _require(not needs_label_encoding(results), "原生 PDF 无法区分空白或转义类别标签，需重排")
    aliases = _aliases(metadata)
    # The summary may repeat the variable names. Only table titles followed by
    # the full header row delimit frequency tables.
    headings = []
    for i, line in enumerate(lines[:-1]):
        names = aliases.get(_text(line), set())
        if len(names) != 1:
            continue
        for name, result in results.items():
            headers = _join(*result["raw"]["column_labels"][-1])
            if _text(name) in names and lines[i + 1] == headers:
                headings.append((i, name))
    _require([name for _, name in headings] == list(results), "PDF 变量名、列名或表格数量不符")
    prefix = lines[: headings[0][0]]
    if prefix and _text(prefix[0]) in _FREQ:
        prefix = prefix[1:]
    if prefix and _text(prefix[-1]) in _TABLE:
        prefix = prefix[:-1]
    _require(prefix and _text(prefix[0]) in _SUMMARY, "PDF 缺少统计摘要")
    _require(len(prefix) in (3, 4), "PDF 统计摘要结构不完整")
    if len(prefix) == 4:
        _require(prefix[1] == _join(*(lines[i] for i, _ in headings)), "PDF 统计摘要变量不符")
    else:
        _require(len(results) == 1, "PDF 多变量摘要缺少变量名")
    for line, field, labels in zip(prefix[-2:], ("valid", "missing"), (_VALID, _MISSING), strict=True):
        parts = line.split()
        if _text(parts[0]) in {"n", "个案数"}:
            parts = parts[1:]
        _require(
            parts
            and _text(parts[0]) in labels
            and parts[1:] == [str(r[field]) for r in results.values()],
            f"PDF 统计摘要 {field} 与查看器不符",
        )
    for pos, (start, name) in enumerate(headings):
        end = headings[pos + 1][0] if pos + 1 < len(headings) else len(lines)
        rows, column_first = _pdf_rows(results[name]["raw"])
        block = lines[start + 2 : end]
        _require(block in (rows, column_first), f"PDF {name} 的行标签或单元格与查看器不符")


def _check_text(text, results, metadata, question=None):
    _require(results, "没有待核对的结果")
    pages = [[_join(line) for line in page.splitlines() if line.strip()] for page in text.split("\f")]
    _require(all(pages), "PDF 含空白页或无可提取文字")
    if pages[0][0].startswith("SPSS / 频数分布 "):
        _check_report(pages, results, question)
    else:
        _check_native([line for page in pages for line in page], results, metadata)


def verify_pdf(path: Path, results: dict, metadata: dict, *, question=None) -> int:
    """Require positive page count and actual extractable table evidence."""
    try:
        from pypdf import PdfReader

        with path.open("rb") as stream:
            pages = PdfReader(stream).pages
            _require(len(pages) > 0, "PDF 没有页面")
            for mode in ("plain", "layout"):
                text = "\f".join(page.extract_text(extraction_mode=mode) for page in pages)
                try:
                    _check_text(text, results, metadata, question)
                    return len(pages)
                except AppError:
                    if mode == "layout":
                        raise
    except Exception as exc:
        raise AppError(5, f"PDF 校验失败 {path}：{exc}") from exc
