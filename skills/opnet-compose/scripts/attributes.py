"""Attribute types shared by the offline planner, catalog and native compiler."""

import math
import re

from manifest import integer, keys, require

TYPES = (
    "integer",
    "double",
    "boolean",
    "string",
    "datafile",
    "compound",
    "list",
    "toggle_double",
    "color",
)
# Writable fields documented by the 14.5 EMA tables 1-22, 1-23, 1-25, 1-41/42.
BUILTINS = {
    "subnet": {
        "user id": 0,
        "priority": 0,
        "threshold": 1,
        "map": 3,
        "icon name": 3,
        "attribute promotion": 2,
    },
    "node": {
        "user id": 0,
        "priority": 0,
        "altitude": 1,
        "threshold": 1,
        "condition": 2,
        "icon name": 3,
    },
    "link": {"user id": 0, "delay": 1, "ber": 1, "cost": 1, "condition": 2},
    "processor": {"priority": 0, "super priority": 2, "icon name": 3},
    "queue": {"priority": 0, "super priority": 2, "icon name": 3},
}
UNITS = {
    "s": ("time", 1),
    "sec": ("time", 1),
    "secs": ("time", 1),
    "seconds": ("time", 1),
    "ms": ("time", 0.001),
    "us": ("time", 0.000001),
    "bits": ("size", 1),
    "bytes": ("size", 8),
    "kbit": ("size", 1000),
}
SOURCE = {
    "Start Time": (1, "secs"),
    "Stop Time": (1, "secs"),
    "Packet Size": (3, "bits"),
    "Packet Interarrival Time": (3, "seconds"),
    "Packet Format": (3, ""),
}


def schema(chain):
    result = {}
    for meta in reversed(chain):
        for item in [*meta.get("definitions", []), *meta.get("interfaces", [])]:
            name = item["name"]
            p = item.get("properties")
            if p is None and name in result:
                continue
            entry = {"owner": meta["name"], "properties": p}
            if p:
                entry["type"] = (
                    TYPES[p["code"]] if 0 <= p["code"] < len(TYPES) else "unknown"
                )
                entry["restricted"] = bool(p["flags"] & 32)
                entry["exclusive_low"] = bool(p["flags"] & 2)
                entry["exclusive_high"] = bool(p["flags"] & 8)
                if "default_symbol" in p:
                    for pair in p["symbols"]:
                        if pair["symbol"] == p["default_symbol"]:
                            entry["resolved_default"] = pair["value"]
            result[name] = entry
    return result


def valid_name(k):
    require(
        isinstance(k, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9 _()/-]{0,95}", k),
        "属性名非法 " + str(k),
    )


def references(m):
    """Resolve name-valued references before type checking. Never serialize EMA object IDs."""
    from copy import deepcopy

    result = deepcopy(m)
    prefix = str(m.get("prefix")) + "_"
    refs = {"packet:format": prefix + "format", "link_model:link": prefix + "link"}

    def items(name):
        seq = m.get(name, [])
        return (
            [v for v in seq if type(v) is dict and isinstance(v.get("id"), str)]
            if type(seq) is list
            else []
        )

    subs = items("subnets")
    default = subs[0]["id"] if subs else "lan"
    for s in subs or [{"id": default}]:
        refs["subnet:" + s["id"]] = "top." + s["id"]
    for node in items("nodes"):
        refs["node:" + node["id"]] = f"top.{node.get('subnet', default)}.{node['id']}"
    for kind in ["processes", "node_models"]:
        for item in items(kind):
            refs[
                ("process" if kind == "processes" else "node_model") + ":" + item["id"]
            ] = prefix + item["id"]

    def resolve(v):
        if isinstance(v, list):
            return [resolve(x) for x in v]
        if not isinstance(v, dict):
            return v
        if "ref" in v and isinstance(v["ref"], str):
            keys(v, "ref", "ref", ["promote"])
            require(v["ref"] in refs, "未定义的属性引用 " + v["ref"])
            return {"value": refs[v["ref"]], "promote": v.get("promote", False)}
        return {k: resolve(x) for k, x in v.items()}

    def walk(v):
        if isinstance(v, list):
            for x in v:
                walk(x)
        if isinstance(v, dict):
            for k, x in v.items():
                if k in ("parameters", "attributes") and type(x) is dict:
                    v[k] = {a: resolve(b) for a, b in x.items()}
                else:
                    walk(x)

    walk(result)
    return result


def number(v, k):
    require(
        type(v) in (int, float) and abs(v) < 1e100 and math.isfinite(v),
        k + " 需要有限数值",
    )
    return float(v)


def convert(value, unit, target, k):
    if not unit or unit == target:
        return value
    require(
        isinstance(unit, str)
        and unit in UNITS
        and target in UNITS
        and UNITS[unit][0] == UNITS[target][0],
        k + " 单位不匹配 " + str(unit) + " / " + target,
    )
    return number(value, k) * UNITS[unit][1] / UNITS[target][1]


def distribution(k, d, unit, target):
    keys(d, "name args", k)
    name = d["name"]
    args = d["args"]
    require(
        name in ("constant", "exponential", "uniform", "normal")
        and type(args) is list
        and len(args) == (2 if name in ("uniform", "normal") else 1),
        k + " 分布名称或参数数量错误",
    )
    vals = [convert(number(v, k), unit, target, k) for v in args]
    require(
        (name != "uniform" or vals[0] < vals[1])
        and (name != "exponential" or vals[0] > 0)
        and (name != "normal" or vals[1] > 0),
        k + " 分布参数错误",
    )
    return name + " (" + ", ".join(format(v, ".15g") for v in vals) + ")"


def shape(value):
    if type(value) is list:
        return {k: shape(v) for k, v in value[0].items()}
    return {int: 0, float: 1, bool: 2, str: 3}[type(value)]


def declaration(value):
    # A compound declaration has one field schema. Rows belong to its module instance.
    if type(value) is list:
        return {
            "count": len(value),
            "fields": {k: declaration(v) for k, v in value[0].items()},
        }
    return value


def read_declaration(p):
    if not isinstance(p, dict) or "code" not in p:
        return p
    if p["code"] != 5:
        return p.get("default")
    return {
        "count": read_declaration(p.get("count")),
        "fields": {f["name"]: read_declaration(f["properties"]) for f in p["fields"]},
    }


def normalize(k, raw, p=None, depth=0):
    valid_name(k)
    require(depth <= 5, k + " 复合属性嵌套过深")
    d = raw if type(raw) is dict else {"value": raw}
    keys(d, "", k, ["type", "value", "unit", "distribution", "symbol", "promote"])
    require(
        sum(t in d for t in ("value", "symbol", "distribution")) == 1,
        k + " 需要唯一取值",
    )
    p = p or {}
    code = p.get("code")
    unit = d.get("unit", "")
    target = p.get("units", "")
    require(
        type(unit) is str
        and type(d.get("promote", False)) is bool
        and not (depth and d.get("promote")),
        k + " 单位或提升错误",
    )
    if "type" in d:
        require(
            d["type"] in TYPES and (code is None or TYPES.index(d["type"]) == code),
            k + " 类型冲突",
        )
        code = TYPES.index(d["type"])
    if "symbol" in d:
        symbols = {x["symbol"]: x["value"] for x in p.get("symbols", [])}
        require(
            not unit and isinstance(d["symbol"], str) and d["symbol"] in symbols,
            k + " 枚举不存在，检查 --catalog",
        )
        v = symbols[d["symbol"]]
    elif "distribution" in d:
        v = distribution(k, d["distribution"], unit, target)
    else:
        v = convert(d["value"], unit, target, k)
    if code is None:
        code = {int: 0, float: 1, bool: 2, str: 3, list: 5}.get(type(v))
    if code == 0:
        integer(v, -2147483647, 2147483647, k)
    elif code == 1:
        v = number(v, k)
    elif code == 2:
        require(type(v) is bool, k + " 需要布尔值")
    elif code == 3:
        require(
            isinstance(v, str) and re.fullmatch(r"[ -~]{0,512}", v),
            k + " 需要 ASCII 字符串",
        )
    elif code == 5:
        require(type(v) is list and 1 <= len(v) <= 64, k + " 复合数组应为 1–64 项")
        fields = {f["name"]: f["properties"] for f in p.get("fields", [])}
        if p.get("count"):
            normalize("count", len(v), p["count"], depth + 1)
        rows = []
        for row in v:
            require(
                type(row) is dict
                and 1 <= len(row) <= 32
                and (not fields or fields.keys() == row.keys()),
                k + " 复合字段不匹配",
            )
            obj = {
                name: normalize(name, x, fields.get(name), depth + 1)
                for name, x in row.items()
            }
            require(not rows or shape([rows[0]]) == shape([obj]), k + " 行结构不一致")
            rows.append(obj)
        v = rows
    else:
        raise ValueError(k + " 暂无可写类型")
    if "symbol" not in d:
        flags = p.get("flags", 0)
        if flags & 32:
            require(any(v == x["value"] for x in p.get("symbols", [])), k + " 枚举限制")
        if code in (0, 1):
            if flags & 1:
                require(
                    v > p["low"] if flags & 2 else v >= p["low"],
                    k + " 低于下限或等于排除值",
                )
            if flags & 4:
                require(
                    v < p["high"] if flags & 8 else v <= p["high"],
                    k + " 超过上限或等于排除值",
                )
    return v


def parameters(proc):
    attrs = proc.get("parameters", {})
    require(type(attrs) is dict and len(attrs) <= 64, "parameters 需为至多 64 项的对象")
    result = {}
    for k, raw in attrs.items():
        require(
            k not in BUILTINS["processor"]
            and k
            not in (
                "name",
                "process model",
                "position",
                "subqueue",
                "begsim intrpt",
                "endsim intrpt",
            )
            and not (isinstance(raw, dict) and raw.get("promote")),
            k + " 不是可声明的进程参数",
        )
        result[k] = normalize(k, raw)
    return result


def values(kind, attrs, process=None, parameters=None, bound=None):
    require(type(attrs) is dict and len(attrs) <= 64, "attributes 应为至多 64 项的对象")
    require(type(bound) is dict or bound is None, "bound 应为属性类型表")
    if bound:
        require(
            bound.keys() <= attrs.keys()
            and all(type(c) is int and c in (0, 1, 2, 3, 5) for c in bound.values()),
            "目录绑定无效",
        )
    for k, raw in attrs.items():
        builtin = k in BUILTINS[kind]
        if builtin:
            spec = {"code": BUILTINS[kind][k], "units": "sec" if k == "delay" else ""}
        elif process == "simple_source" and k in SOURCE:
            code, unit = SOURCE[k]
            spec = {"code": code, "units": unit}
        elif parameters and k in parameters:
            default = parameters[k]
            spec = {"code": 5 if isinstance(default, list) else shape(default)}
        elif bound and k in bound:
            require(
                k
                not in (
                    "name",
                    "model",
                    "subnet",
                    "position",
                    "process model",
                    "site a",
                    "site b",
                    "packet formats",
                    "data rate",
                    "path",
                    "channel",
                    "subqueue",
                    "transmitter a",
                    "transmitter b",
                    "receiver a",
                    "receiver b",
                ),
                k + " 由拓扑控制",
            )
            spec = {"code": bound[k]}
        else:
            raise ValueError(k + " 只读、未知或未声明的属性，请核对 --catalog")
        value = normalize(k, raw, spec)
        if parameters and k in parameters:
            require(shape(value) == shape(parameters[k]), k + " 与进程声明不一致")
        if k == "ber" and kind == "link":
            require(0 <= value <= 1, "ber 应为 0–1")
        if k == "delay" and kind == "link":
            require(value >= 0, "delay 应为非负数")
        if process == "simple_source" and k in ("Start Time", "Stop Time"):
            require(value >= 0 or value == -1, k + " 时间无效")
        promote = int(isinstance(raw, dict) and raw.get("promote", False))
        require(
            not promote
            or (process and not builtin and type(value) in (str, float, int)),
            k + " 不支持提升",
        )
        yield k, value, promote
