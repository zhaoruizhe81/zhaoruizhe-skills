import json
import math
import re


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def keys(obj, names, path, optional=()):
    require(type(obj) is dict, f"{path} 应为对象")
    missing = set(names.split()) - obj.keys()
    extra = obj.keys() - set(names.split()) - set(optional)
    require(not missing, f"{path} 缺少字段 {sorted(missing)}")
    require(not extra, f"{path} 未知字段 {sorted(extra)}")


def identifier(value, path):
    require(
        type(value) is str
        and re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,23}", value)
        and not re.fullmatch(r"(?i)con|prn|aux|nul|com[1-9]|lpt[1-9]", value),
        f"{path} 需以英文字母开头，限 24 位字母、数字、下划线，避开 Windows 保留名",
    )


def integer(value, low, high, path):
    require(
        type(value) is int and low <= value <= high, f"{path} 应为 {low}–{high} 的整数"
    )


def validate(m):
    if isinstance(m, dict) and m.get("version") == 2 and "template" not in m:
        from graph import plan

        plan(m)
        return m
    keys(
        m,
        "version template project prefix nodes packet_bits interval_source scenarios statistics delivery",
        "$",
        ["assertions"],
    )
    integer(m["version"], 1, 1, "version")
    require(
        m["template"] == "packet-switching-star",
        "template 仅支持 packet-switching-star",
    )
    for k in ("project", "prefix"):
        identifier(m[k], k)
    require(m["prefix"].lower() not in ("pksw", "pksw2"), "prefix 避免与教程名称混用")
    integer(m["nodes"], 2, 16, "nodes")
    integer(m["packet_bits"], 32, 65536, "packet_bits")
    require(
        m["interval_source"] in ("subnet_user_id", "promoted"),
        "interval_source 需明确指定 subnet_user_id 或 promoted",
    )
    require(
        type(m["scenarios"]) is list and 1 <= len(m["scenarios"]) <= 8,
        "scenarios 需要 1–8 个场景",
    )
    seen = {}
    for i, s in enumerate(m["scenarios"]):
        path = f"scenarios[{i}]"
        keys(s, "name iat_s duration_s seed", path)
        identifier(s["name"], path + ".name")
        require(s["name"].lower() not in seen, path + ".name 场景名重复")
        seen[s["name"].lower()] = s
        integer(s["duration_s"], 20, 86400, path + ".duration_s")
        integer(s["iat_s"], 1, s["duration_s"] - 1, path + ".iat_s")
        integer(s["seed"], 1, 2147483646, path + ".seed")
        require(
            m["nodes"] * s["duration_s"] / s["iat_s"] <= 75000,
            path + " 预计发包量超出单次上限",
        )
    stats = m["statistics"]
    keys(stats, "link_node", "statistics", ["compare_load"])
    integer(stats["link_node"], 0, m["nodes"] - 1, "statistics.link_node")
    if "compare_load" in stats:
        pair = stats["compare_load"]
        require(
            type(pair) is list
            and len(pair) == 2
            and all(x in [s["name"] for s in seen.values()] for x in pair),
            "statistics.compare_load 需要两个已定义的场景名",
        )
        a, b = (seen[x.lower()] for x in pair)
        require(
            a["iat_s"] > b["iat_s"]
            and a["duration_s"] == b["duration_s"]
            and a["seed"] == b["seed"],
            "statistics.compare_load 按轻载、重载排列，时长和种子须相同",
        )
    keys(m["delivery"], "csv compiled graphs", "delivery")
    for k, v in m["delivery"].items():
        require(type(v) is bool, "delivery." + k + " 应为布尔值")
    rules = m.get("assertions", [])
    require(
        isinstance(rules, list) and len(rules) <= 100,
        "assertions 应为至多 100 条规则的数组",
    )
    names = [s["name"] for s in m["scenarios"]]
    for i, rule in enumerate(rules):
        k = f"assertions[{i}]"
        keys(
            rule, "metric operator", k, ["direction", "scenario", "reference", "value"]
        )
        require(
            rule["metric"]
            in ("received_packets", "link_utilization", "ete_delay", "events"),
            k + ".metric 无效",
        )
        require(
            rule["operator"] in (">", ">=", "<", "<=", "==", "!="), k + ".operator 无效"
        )
        if rule["metric"] == "link_utilization":
            require(
                rule.get("direction") in ("upstream", "downstream"),
                k + ".direction 应为 upstream 或 downstream",
            )
        else:
            require("direction" not in rule, k + ".direction 仅适用于链路")
        if "scenario" in rule:
            require(rule["scenario"] in names, k + ".scenario 未定义")
        require(
            ("value" in rule) != ("reference" in rule),
            k + " 必须且只能指定 value 或 reference 之一",
        )
        if "reference" in rule:
            require(
                "scenario" in rule
                and rule["reference"] in names
                and rule["reference"] != rule["scenario"],
                k + ".reference 需要指定两个不同场景",
            )
        else:
            v = rule["value"]
            require(
                type(v) in (int, float) and abs(v) < 1e100 and math.isfinite(v),
                k + ".value 应为有限数值",
            )
    return m


def unique(pairs):
    obj = dict(pairs)
    require(len(pairs) == len(obj), "JSON 有重复字段")
    return obj


def read(path, catalog_path=None):
    m = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if catalog_path:
        from catalog import bind

        bind(m, catalog_path)
    return validate(m)


def source_names(m):
    p = m["project"]
    if m.get("version") == 2:
        from graph import plan

        g = plan(m)
        return [
            m["prefix"] + "_format.pk.m",
            m["prefix"] + "_link.lk.m",
            *(name + ".pr.m" for name in g["processes"]),
            *(name + ".nd.m" for name in g["models"]),
            *(
                name + (".nd.d" if d["kind"] == "node" else ".lk.d")
                for name, d in g["derived"].items()
            ),
            f"{p}.project/{p}.prj",
            *(
                f"{p}.project/{p}-{s['id']}.{ext}"
                for s in m["scenarios"]
                for ext in ("nt.m", "seq")
            ),
        ]
    names = [
        m["prefix"] + "_" + suffix
        for suffix in (
            "format.pk.m",
            "link.lk.m",
            "hub.nd.m",
            "node.nd.m",
            "hub_proc.pr.m",
            "node_proc.pr.m",
        )
    ]
    names.append(f"{p}.project/{p}.prj")
    for s in m["scenarios"]:
        names.extend(
            f"{p}.project/{p}-{s['name']}.{ext}" for ext in ("nt.m", "pb.m", "seq")
        )
    return names


def sources(m, root):
    files = {}
    for name in source_names(m):
        p = root / name
        require(
            p.is_file()
            and 0 < p.stat().st_size <= 4 * 1024**2
            and p.resolve().is_relative_to(root.resolve()),
            "缺少或无效的模型文件 " + name,
        )
        files[name] = p
    return files
