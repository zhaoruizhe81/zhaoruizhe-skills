"""Pure table operations shared by the CLI and SPSS 27's Python 3.8 plug-in."""

import hashlib
import json
import math
import re

ROLES = ("input", "target", "both", "none", "partition", "split")
ALIGN = ("left", "right", "center")
# Finite SAV sentinel values exposed as infinities by ReadStat.
LOWEST, HIGHEST = -1.7976931348623155e308, 1.7976931348623157e308
FORMATS = {
    "A": 1,
    "COMMA": 3,
    "DOLLAR": 4,
    "F": 5,
    "N": 16,
    "E": 17,
    "DATE": 20,
    "TIME": 21,
    "DATETIME": 22,
    "ADATE": 23,
    "JDATE": 24,
    "DTIME": 25,
    "WKDAY": 26,
    "MONTH": 27,
    "MOYR": 28,
    "QYR": 29,
    "WKYR": 30,
    "PCT": 31,
    "DOT": 32,
    "EDATE": 38,
    "SDATE": 39,
    "MTIME": 85,
    "YMDHMS": 86,
}
FIELDS = (
    "name",
    "type",
    "width",
    "decimals",
    "format",
    "label",
    "values",
    "missing",
    "columns",
    "align",
    "measure",
    "role",
)


def raw(value):
    if isinstance(value, str):
        return value.rstrip(" ")
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None
    return float(value)


def unpack(fmt):
    match = re.fullmatch(r"([A-Z]+)([0-9]+)(?:\.([0-9]+))?", fmt or "")
    if not match:
        raise ValueError("无法解析变量格式 %r" % fmt)
    return match[1], int(match[2]), int(match[3] or 0)


def _fmt(prefix, width, decimals):
    return prefix + str(width) + ("." + str(decimals) if decimals else "")


def _int(value, upper, lower=1):
    if type(value) is not int or not lower <= value <= upper:
        raise ValueError("需要 %d 到 %d 的整数" % (lower, upper))
    return value


def _keys(obj, *keys):
    if not isinstance(obj, dict) or set(obj) != set(keys):
        raise ValueError("参数应为 %s" % ", ".join(keys))


def _text(value, width):
    if (
        not isinstance(value, str)
        or re.search(r"[\x00-\x1f\ud800-\udfff]", value)
        or len(value.encode("utf-8")) > width
    ):
        raise ValueError("文本含控制字符或超过 %d 字节" % width)
    return value.rstrip(" ")


def _code(var, value):
    if var["type"] == "string":
        return _text(value, var["width"])
    if (
        type(value) not in (int, float)
        or (type(value) is int and abs(value) > 2**53)
        or not math.isfinite(value)
    ):
        raise ValueError("需要可精确表示的有限数值")
    return float(value)


def _cell(var, value):
    if var["type"] == "numeric":
        if value is None:
            return None
        if unpack(var["format"])[0] in (
            "DATE",
            "DATETIME",
            "ADATE",
            "EDATE",
            "SDATE",
            "JDATE",
            "WKDAY",
            "MONTH",
            "MOYR",
            "QYR",
            "WKYR",
            "YMDHMS",
        ):
            raise ValueError("日期变量不接受直接写入数字")
    return _code(var, value)


def _convert(var, value):
    if var["type"] == "string":
        text = "" if value is None else str(int(value)) if float(value).is_integer() else str(value)
        return _text(text, var["width"])
    if value == "":
        return None
    number = _code(var, float(value))
    if _convert(dict(type="string", width=32767), number) != value:
        raise ValueError("转换将丢失原字符串表示")
    return number


def _labels(var, items):
    if not isinstance(items, list):
        raise ValueError("values 应为值标签数组")
    result = {}
    for item in items:
        _keys(item, "value", "label")
        key = _code(var, item["value"])
        label = _text(item["label"], 120)
        if key in result or not label:
            raise ValueError("值标签重复或为空")
        result[key] = label
    return [dict(value=k, label=v) for k, v in sorted(result.items())]


def _missing(var, items):
    if not isinstance(items, list) or len(items) > 3:
        raise ValueError("missing 应为至多三个缺失值的数组")
    result = []
    for item in items:
        if not isinstance(item, dict):
            item = dict(lo=item, hi=item)
        _keys(item, "lo", "hi")
        lo, hi = item["lo"], item["hi"]
        if var["type"] == "numeric":
            lo = LOWEST if lo == "LO" else lo
            hi = HIGHEST if hi == "HI" else hi
        lo, hi = _code(var, lo), _code(var, hi)
        if isinstance(lo, str) and (lo != hi or len(lo.encode("utf-8")) > 8):
            raise ValueError("字符串缺失值只支持至多 8 字节的离散值")
        if lo > hi or any(a["lo"] <= hi and a["hi"] >= lo for a in result):
            raise ValueError("缺失值范围无效或重叠")
        result.append(dict(lo=lo, hi=hi))
    ranges = sum(a["lo"] != a["hi"] for a in result)
    if ranges > 1 or len(result) + ranges > 3:
        raise ValueError("缺失范围只可附加一个离散值")
    return sorted(result, key=lambda a: (a["lo"] == a["hi"], a["lo"]))


def _set_format(var, prefix, width, decimals):
    string = var["type"] == "string"
    if prefix not in FORMATS or string != (prefix == "A"):
        raise ValueError("格式不支持或与类型不兼容")
    _int(width, 32767 if string else 40)
    _int(decimals, 0 if string else min(16, width - 1), 0)
    minimum = {
        "DATE": 9,
        "ADATE": 8,
        "EDATE": 8,
        "JDATE": 5,
        "SDATE": 8,
        "QYR": 6,
        "MOYR": 6,
        "WKYR": 8,
        "WKDAY": 2,
        "MONTH": 3,
        "TIME": 5,
        "MTIME": 5,
        "DTIME": 8,
        "DATETIME": 17,
        "YMDHMS": 16,
    }
    if width < minimum.get(prefix, 1):
        raise ValueError("日期或时间显示宽度不足")
    if prefix in ("YMDHMS", "DATETIME") and decimals > 5:
        raise ValueError("日期时间最多支持五位小数")
    if prefix == "E" and (decimals < 3 or width < decimals + 7):
        raise ValueError("E 格式至少三位小数，宽度至少为小数位数加七")
    if (
        (20 <= FORMATS[prefix] <= 30 or FORMATS[prefix] >= 38)
        and prefix not in ("TIME", "MTIME", "DTIME", "DATETIME", "YMDHMS")
        and decimals
    ):
        raise ValueError("日期格式不支持小数位")
    var.update(format=_fmt(prefix, width, decimals), width=width, decimals=decimals)


def _property(var, field, value, column):
    if field == "name":
        if _text(value, 64) != value:
            raise ValueError("变量名末尾有空格")
        var[field] = value
    elif field == "label":
        var[field] = _text(value, 256)
    elif field == "columns":
        var[field] = _int(value, 32767)
    elif field == "values":
        var[field] = _labels(var, value)
    elif field == "missing":
        var[field] = _missing(var, value)
    elif field in ("role", "measure", "align", "type"):
        allowed = {
            "role": ROLES,
            "measure": ("nominal", "ordinal", "scale"),
            "align": ALIGN,
            "type": ("string", "numeric"),
        }[field]
        if not isinstance(value, str) or value.lower() not in allowed:
            raise ValueError("%s 应为 %s" % (field, allowed))
        value = value.lower()
        if field == "measure" and var["type"] == "string" and value == "scale":
            raise ValueError("字符串变量不支持 scale")
        if field == "type" and value != var[field]:
            if var["values"] or var["missing"]:
                raise ValueError("转换类型前需显式清空值标签和缺失定义")
            var[field] = value
            if value == "string":
                _set_format(var, "A", max(8, var["width"]), 0)
                if var["measure"] == "scale":
                    var["measure"] = "nominal"
            else:
                _set_format(var, "F", 8, 2)
            column[:] = [_convert(var, v) for v in column]
        var[field] = value
    elif field in ("format", "width", "decimals"):
        if field == "format":
            _set_format(var, *unpack(_text(value, 32).upper()))
        else:
            prefix, width, decimals = unpack(var["format"])
            _set_format(
                var,
                prefix,
                value if field == "width" else width,
                value if field == "decimals" else decimals,
            )
        if var["type"] == "string":
            for v in column:
                _code(var, v)
            _labels(var, var["values"])
            _missing(var, var["missing"])
    else:
        raise ValueError("未知变量属性")


def _new(spec):
    if not isinstance(spec, dict) or "name" not in spec or set(spec) - set(FIELDS):
        raise ValueError("新变量需要 name 和合法属性")
    kind = spec.get("type", "numeric")
    if kind not in ("numeric", "string"):
        raise ValueError("type 应为 numeric 或 string")
    string = kind == "string"
    var = dict(
        name=spec["name"],
        type=kind,
        label="",
        values=[],
        missing=[],
        role="input",
        columns=8,
        align="left" if string else "right",
        measure="nominal",
    )
    if "format" in spec:
        if "width" in spec or "decimals" in spec:
            raise ValueError("format 与 width、decimals 不可同时指定")
        _property(var, "format", spec["format"], [])
    else:
        _set_format(
            var, "A" if string else "F", spec.get("width", 8), spec.get("decimals", 0 if string else 2)
        )
    for key in spec.keys() - {"name", "type", "width", "decimals", "format"}:
        _property(var, key, spec[key], [])
    return var


def _matrix(values, variables):
    if not isinstance(values, list) or not values:
        raise ValueError("values 需要非空二维数组")
    if not variables or any(not isinstance(row, list) or len(row) != len(variables) for row in values):
        raise ValueError("矩形宽度不符")
    return [[_cell(variables[i], x) for i, x in enumerate(row)] for row in values]


def is_write(action, params):
    return action != "read" and (action != "property" or "value" in params)


def apply(variables, columns, action, p):
    """Apply to a private column-oriented snapshot. Return the action's public value."""
    if not isinstance(p, dict):
        raise ValueError("params 应为 JSON 对象")
    rows, width = len(columns[0]), len(columns)
    if action == "property":
        write = "value" in p
        _keys(p, "variable", "field", *(["value"] if write else []))
        field, name = p["field"], p["variable"]
        if field not in FIELDS or not isinstance(name, str):
            raise ValueError("变量名或属性无效")
        indexes = [i for i, v in enumerate(variables) if v["name"].casefold() == name.casefold()]
        if len(indexes) != 1:
            raise ValueError("变量未唯一匹配")
        index = indexes[0]
        var = variables[index]
        if write:
            _property(var, field, p["value"], columns[index])
        return var[field]
    if action in ("read", "write"):
        _keys(p, "row", "column", *(["rows", "columns"] if action == "read" else ["values"]))
        r, c = _int(p["row"], rows) - 1, _int(p["column"], width) - 1
        if action == "read":
            h, w = _int(p["rows"], rows - r), _int(p["columns"], width - c)
            return [[col[i] for col in columns[c : c + w]] for i in range(r, r + h)]
        values = p["values"]
        if not isinstance(values, list) or not values or not isinstance(values[0], list):
            raise ValueError("values 需要非空二维数组")
        _int(len(values), rows - r)
        w = _int(len(values[0]), width - c)
        result = _matrix(values, variables[c : c + w])
        for j, col in enumerate(zip(*result), c):  # noqa: B905 - Python 3.8, shape checked above
            columns[j][r : r + len(result)] = col
        return result
    if action == "insert-rows":
        _keys(p, "row", "count" if "count" in p else "values")
        r = _int(p["row"], rows + 1) - 1
        if "count" in p:
            count = _int(p["count"], 1000000 // width)
            values = [["" if v["type"] == "string" else None for v in variables]] * count
        else:
            values = _matrix(p["values"], variables)
        for j, col in enumerate(zip(*values)):  # noqa: B905 - Python 3.8, shape checked above
            columns[j][r:r] = col
        return len(values)
    if action == "delete-rows":
        _keys(p, "row", "count")
        r = _int(p["row"], rows) - 1
        count = _int(p["count"], rows - r)
        for col in columns:
            del col[r : r + count]
        return count
    if action == "insert-columns":
        _keys(p, "column", "variables")
        c = _int(p["column"], width + 1) - 1
        if not isinstance(p["variables"], list) or not p["variables"]:
            raise ValueError("variables 需要非空数组")
        new = [_new(spec) for spec in p["variables"]]
        variables[c:c] = new
        columns[c:c] = [["" if v["type"] == "string" else None] * rows for v in new]
        return len(new)
    if action == "delete-columns":
        _keys(p, "column", "count")
        c = _int(p["column"], width) - 1
        count = _int(p["count"], min(width - 1, width - c))
        del variables[c : c + count], columns[c : c + count]
        return count
    raise ValueError("未知表格操作")


def fingerprint(variables, columns):
    """Compare the editable dictionary and *all* cells across interpreter versions."""
    result = {}
    for field in FIELDS:
        values = [v[field] for v in variables]
        encoded = json.dumps(values, sort_keys=True, allow_nan=False).encode()
        result[field] = hashlib.sha256(encoded).hexdigest()
    digest = hashlib.sha256()
    for column in columns:
        digest.update(json.dumps(column, allow_nan=False).encode())
    result["cells"] = digest.hexdigest()
    return result
