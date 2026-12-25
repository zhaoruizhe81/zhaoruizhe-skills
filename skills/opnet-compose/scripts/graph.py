"""Compile version 2 graphs to an explicit, inspectable object plan."""

import re

from attributes import (
    BUILTINS,
    declaration,
    parameters,
    read_declaration,
    references,
    values,
)
from layout import arrange
from manifest import identifier, integer, keys, require


def named(items, path, low=0, high=64):
    require(
        type(items) is list and low <= len(items) <= high,
        f"{path} 应为 {low}–{high} 项数组",
    )
    result = {}
    for item in items:
        require(type(item) is dict and "id" in item, path + " 缺少 id")
        name = item["id"]
        identifier(name, path + ".id")
        require(name.lower() not in {k.lower() for k in result}, path + " 重复 " + name)
        if "at" in item:
            a = item["at"]
            require(
                type(a) is list
                and len(a) == 2
                and all(type(v) in (int, float) and abs(v) <= 10000 for v in a),
                name + ".at 坐标无效",
            )
        result[name] = item
    return result


def code(value, label):
    require(
        isinstance(value, str)
        and value.isascii()
        and len(value) <= 12000
        and all(c in "\t\n" or 32 <= ord(c) < 127 for c in value),
        label + " 需使用 ASCII Proto-C",
    )
    return value.splitlines()


def fsm(p):
    label = p["id"]
    keys(
        p,
        "id states transitions",
        label,
        ["header", "functions", "variables", "termination", "parameters"],
    )
    states = named(p["states"], label + ".states", 1, 32)
    initial = []
    variables = []
    for var in named(p.get("variables", []), label + ".variables").values():
        keys(var, "id type", label + ".variables")
        require(
            var["type"]
            in (
                "int",
                "double",
                "Objid",
                "Packet *",
                "Stathandle",
                "Boolean",
                "char *",
                "Distribution *",
            ),
            label + " 状态变量类型无效",
        )
        variables.extend([var["type"] + "\t\\" + var["id"] + ";", ""])
    rows = [
        {
            "kind": "code",
            "header block": code(p.get("header", ""), label),
            "function block": code(p.get("functions", ""), label),
            "state vars": variables,
            "termination block": code(p.get("termination", ""), label),
        }
    ]
    for i, (k, s) in enumerate(states.items()):
        keys(s, "id", label + "." + k, ["at", "initial", "forced", "enter", "exit"])
        for flag in ("initial", "forced"):
            require(type(s.get(flag, False)) is bool, label + "." + flag)
        if s.get("initial"):
            initial.append(k)
        x, y = s.get("at", [100 + 220 * (i % 4), 140 + 200 * (i // 4)])
        rows.append(
            {
                "kind": "state",
                "name": k,
                "initial": int(bool(s.get("initial"))),
                "forced": int(bool(s.get("forced"))),
                "x": x,
                "y": y,
                "Enter Execs": code(s.get("enter", ""), label),
                "Exit Execs": code(s.get("exit", ""), label),
            }
        )
    require(len(initial) == 1, label + " 必须有一个初始状态")
    trans = p["transitions"]
    require(type(trans) is list and 1 <= len(trans) <= 128, label + " 转移数量无效")
    adj = {k: [] for k in states}
    for i, tr in enumerate(trans):
        keys(tr, "from to", label + ".transitions", ["condition", "action"])
        a, b = tr["from"], tr["to"]
        require(a in list(states) and b in list(states), label + " 未定义状态")
        cond = tr.get("condition", "")
        act = tr.get("action", "")
        for val in (cond, act):
            code(val, label)
            require("\n" not in val and len(val) < 240, label + " 请将长逻辑提取为函数")
        require(cond not in [v for _, v in adj[a]], label + " 重复转移条件 " + a)
        adj[a].append((b, cond))
        rows.append(
            {
                "kind": "transition",
                "name": f"tr_{i}",
                "src state": a,
                "dest state": b,
                "condition": cond,
                "executive": act,
            }
        )
    seen = set(initial)
    for _ in states:
        seen.update([b for a in seen for b, _ in adj[a]])
    require(len(seen) == len(states), label + " 存在不可达状态")
    for a, outs in adj.items():
        require(
            outs and (len(outs) == 1 or all(c for _, c in outs)),
            label + " 缺少转移或无条件分支冲突 " + a,
        )
        visited = set()
        v = a
        while (
            states[v].get("forced")
            and len(adj[v]) == 1
            and adj[v][0][1] in ("", "default")
        ):
            require(v not in visited, label + " 强制状态零时循环")
            visited.add(v)
            v = adj[v][0][0]
    return rows


def peer(degree, fmt, bits):
    process = {
        "id": f"peer{degree}",
        "states": [
            {
                "id": "idle",
                "initial": True,
                "enter": f'''if (op_intrpt_type() == OPC_INTRPT_BEGSIM) {{
 int i;
 for (i=0; i<{degree}; i++) {{
  Packet *pk=op_pk_create_fmt("{fmt}");
  op_pk_total_size_set(pk,{bits});
  op_pk_send(pk,i);
 }}
}} else if (op_intrpt_type() == OPC_INTRPT_STRM) {{
 Packet *pk=op_pk_get(op_intrpt_strm());
 op_pk_destroy(pk);
 printf("OPQ_RX %d %d\\n",op_id_self(),op_intrpt_strm());
}}''',
            }
        ],
        "transitions": [{"from": "idle", "to": "idle", "condition": "default"}],
    }
    modules = [
        {
            "id": "cpu",
            "type": "processor",
            "process": process["id"],
            "begin": True,
            "at": [350, 80 + 45 * (degree - 1)],
        }
    ]
    streams = []
    for i in range(degree):
        for kind, x in [("rx", 80), ("tx", 620)]:
            modules.append({"id": kind + str(i), "type": kind, "at": [x, 80 + 90 * i]})
        streams.extend([[f"rx{i}:0", f"cpu:{i}"], [f"cpu:{i}", f"tx{i}:0"]])
    return process, {"id": f"unit{degree}", "modules": modules, "streams": streams}


def node_model(d, processes, prefix, fmt, rate, bits):
    name = d["id"]
    keys(d, "id modules streams", name, ["statwires"])
    modules = named(d["modules"], name + ".modules", 1, 96)
    rows = []
    ports = {"rx": [], "tx": []}
    promotions = {}
    for i, (k, u) in enumerate(modules.items()):
        kind = u.get("type")
        require(kind in ("processor", "queue", "rx", "tx"), k + " 未知模块")
        opts = {
            "processor": ["process", "begin", "end", "attributes", "bound"],
            "queue": ["process", "capacity", "attributes", "bound"],
            "tx": [],
            "rx": [],
        }
        keys(u, "id type", k, ["at", *opts[kind]])
        x, y = u.get("at", [80 + (i % 4) * 210, 80 + (i // 4) * 100])
        r = {"kind": kind, "name": k, "x": x, "y": y}
        if kind in ports:
            ports[kind].append(k)
            r.update({"rate": rate, "channels": 1, "packet formats": fmt})
        else:
            process = u.get("process", "pc_fifo" if kind == "queue" else "sink")
            identifier(process, k + ".process")
            require(
                process in processes
                or process
                in (
                    "simple_source",
                    "sink",
                    "pc_fifo",
                    "pf_fifo",
                    "acb_fifo",
                    "acp_fifo",
                ),
                k + " 进程未定义 " + process,
            )
            r["process model"] = prefix + process if process in processes else process
            if kind == "queue":
                integer(u.get("capacity", 128), 1, 1000000, k + ".capacity")
                r["capacity"] = u.get("capacity", 128)
            else:
                for flag in ("begin", "end"):
                    require(type(u.get(flag, False)) is bool, k + "." + flag)
                    r[flag] = int(u.get(flag, False))
            attrs = u.get("attributes", {})
            require(type(attrs) is dict, k + ".attributes")
            defaults = parameters(processes.get(process, {}))
            if process == "simple_source":
                defaults = {
                    "Packet Format": fmt,
                    "Packet Size": f"constant ({bits})",
                    "Packet Interarrival Time": "constant (5)",
                }
            for attr, value, promote in values(
                kind, {**defaults, **attrs}, process, defaults, u.get("bound")
            ):
                promotions[k, attr] = (value, promote)
        rows.append(r)
    used = set()

    def endpoint(value, direction):
        require(
            isinstance(value, str) and re.fullmatch(r"[A-Za-z]\w*:[0-9]{1,3}", value),
            "端口格式应为 module:index",
        )
        key, p = value.split(":")
        p = int(p)
        require(
            key in modules and (key, p, direction) not in used,
            "端口未定义或重复 " + value,
        )
        t = modules[key]["type"]
        require(
            t != ("tx" if direction == "out" else "rx") and (t not in ports or p == 0),
            value + " 模块方向或索引错误",
        )
        used.add((key, p, direction))
        return key, p

    require(type(d["streams"]) is list and len(d["streams"]) <= 256, "streams 数量无效")
    for i, edge in enumerate(d["streams"]):
        require(type(edge) is list and len(edge) == 2, "每条包流需要两个端点")
        a, u = endpoint(edge[0], "out")
        b, v = endpoint(edge[1], "in")
        rows.append(
            {
                "kind": "stream",
                "name": f"strm_{i}",
                "src module": a,
                "src stream": u,
                "dest module": b,
                "dest stream": v,
            }
        )
    for k, u in modules.items():
        for direction in ("in", "out"):
            nums = sorted(p for mod, p, side in used if mod == k and direction == side)
            require(nums == list(range(len(nums))), k + " 包流端口需从 0 连续编号")
        if u["type"] in ports:
            require(any(a == k for a, _, _ in used), k + " 收发机缺少包流")
    require(len(ports["rx"]) == len(ports["tx"]), name + " 双向接口需要成对的收发机")
    wires = d.get("statwires", [])
    require(type(wires) is list and len(wires) <= 64, "statwires 数量无效")
    for i, w in enumerate(wires):
        keys(w, "from statistic to index", "statwire")
        require(
            w["from"] in list(modules)
            and w["to"] in list(modules)
            and modules[w["to"]]["type"] in ("processor", "queue"),
            "统计线端点无效",
        )
        integer(w["index"], 0, 255, "statwire.index")
        code(w["statistic"], "statistic")
        require(0 < len(w["statistic"]) < 128, "统计名称长度无效")
        rows.append(
            {
                "kind": "statwire",
                "name": f"stat_{i}",
                "src module": w["from"],
                "dest module": w["to"],
                "src stat": w["statistic"],
                "dest stat": w["index"],
            }
        )
    centers = {r["name"]: [r["x"], r["y"]] for r in rows if "x" in r}
    for edge in rows:
        if edge["kind"] not in ("stream", "statwire"):
            continue
        a, b = (centers[edge[k]] for k in ("src module", "dest module"))
        path = [a, b]
        if a == b:
            x, y = a
            path = [a, [x - 50, y + 65], [x + 50, y + 65], b]
        elif edge["kind"] == "statwire":
            path = [a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 55], b]
        edge["path"] = path
    for (module, attr), (value, promote) in promotions.items():
        rows.append(
            {
                "kind": "attribute",
                "name": attr,
                "module": module,
                "value": value,
                "promote": promote,
            }
        )
    return rows, ports


def plan(m):
    m = references(m)
    keys(
        m,
        "version project prefix nodes links scenarios",
        "graph",
        [
            "layout",
            "processes",
            "node_models",
            "subnets",
            "packet_bits",
            "rate",
            "library",
        ],
    )
    integer(m["version"], 2, 2, "version")
    identifier(m["project"], "project")
    identifier(m["prefix"], "prefix")
    prefix = m["prefix"] + "_"
    fmt = prefix + "format"
    bits = m.get("packet_bits", 512)
    rate = m.get("rate", 9600)
    integer(bits, 32, 65536, "packet_bits")
    integer(rate, 1, 1000000000, "rate")
    mode = m.get("layout", "auto")
    require(mode in ("auto", "layered", "grid", "radial", "ring"), "layout 不支持")
    scenes = named(m["scenarios"], "scenarios", 1, 8)
    for s in scenes.values():
        keys(s, "id seed duration_s", "scenario", ["arguments", "expect"])
        integer(s["seed"], 1, 2147483646, "seed")
        integer(s["duration_s"], 1, 86400, "duration")
        require(type(s.get("arguments", {})) is dict, "arguments 无效")
        if "expect" in s:
            require(
                isinstance(s["expect"], str)
                and re.fullmatch("[a-zA-Z0-9 _=.:-]{1,100}", s["expect"]),
                "expect 应为日志片段",
            )
    nodes = named(m["nodes"], "nodes", 1, 64)
    subs = named(m.get("subnets", [{"id": "lan"}]), "subnets", 1, 16)
    names = [k.lower() for k in [*nodes, *subs, "top"]]
    require(len(names) == len(set(names)), "子网名冲突")
    for sub in subs.values():
        keys(sub, "id", "subnet", ["at", "attributes"])
    sites = {k: v.get("subnet", next(iter(subs))) for k, v in nodes.items()}
    degrees = dict.fromkeys(nodes, 0)
    pairs = set()
    links = m["links"]
    require(type(links) is list and len(links) <= 128, "links 数量无效")
    for l in links:
        keys(
            l,
            "from to",
            "link",
            ["model", "from_port", "to_port", "attributes", "bound", "parent"],
        )
        a, b = l["from"], l["to"]
        require(a in list(nodes) and b in list(nodes) and a != b, "链路端点无效")
        require(frozenset((a, b)) not in pairs, "重复链路")
        pairs.add(frozenset((a, b)))
        degrees[a] += 1
        degrees[b] += 1
    ps = named(m.get("processes", []), "processes", 0, 32)
    ms = named(m.get("node_models", []), "node_models", 0, 32)
    require(
        not set(ps)
        & {"simple_source", "sink", "pc_fifo", "acb_fifo", "acp_fifo", "pf_fifo"},
        "进程名与内置进程冲突",
    )
    model_ids = {}
    library = m.get("library", {})
    require(type(library) is dict, "library 无效")
    for k, v in nodes.items():
        keys(v, "id", k, ["subnet", "at", "model", "attributes", "bound", "parent"])
        require(sites[k] in list(subs), "节点所属子网不存在 " + k)
        if "model" in v:
            identifier(v["model"], "model")
            model_ids[k] = v["model"]
        else:
            d = degrees[k]
            require(0 < d <= 32, "自动节点需连接 1–32 条链路")
            proc, nd = peer(d, fmt, bits)
            require(proc["id"] not in ps or ps[proc["id"]] == proc, "自动进程重名")
            require(nd["id"] not in ms or ms[nd["id"]] == nd, "自动节点模型重名")
            ps[proc["id"]] = proc
            ms[nd["id"]] = nd
            model_ids[k] = nd["id"]
    for names in (ps, ms):
        require(len(names) == len({k.lower() for k in names}), "自动模型名大小写冲突")
    processes = {prefix + k: fsm(v) for k, v in ps.items()}
    for k, p in ps.items():
        for attr, value in parameters(p).items():
            processes[prefix + k].append(
                {"kind": "parameter", "name": attr, "value": value}
            )
    models = {}
    ports = {}
    available = {}
    for k, nd in ms.items():
        models[prefix + k], ports[k] = node_model(nd, ps, prefix, fmt, rate, bits)
        for r in models[prefix + k]:
            if r["kind"] == "attribute" and r["promote"]:
                path = "*.*." + r["module"] + "." + r["name"]
                require(
                    available.setdefault(path, type(r["value"])) == type(r["value"]),
                    path + " 提升类型冲突",
                )
    for k, info in library.items():
        identifier(k, "library")
        require(k.lower() not in {n.lower() for n in [*ms, *models]}, "库型号冲突")
        keys(info, "rx tx", "library")
        for side in ("rx", "tx"):
            arr = info[side]
            require(type(arr) is list and len(arr) <= 256, "库端口无效")
            for port in arr:
                require(
                    isinstance(port, str) and re.fullmatch(r"[A-Za-z0-9_]{1,64}", port),
                    "库端口名无效",
                )
            require(len(set(arr)) == len(arr), "库端口重复")
        require(len(info["rx"]) == len(info["tx"]), "库端口不成对")
        ports[k] = info
    for key, mid in model_ids.items():
        require(
            mid in ports and len(ports[mid]["rx"]) >= degrees[key],
            key + " 节点型号未定义或端口不足",
        )
    for s in scenes.values():
        require(
            set(s.get("arguments", {})) == set(available),
            "每个场景必须明确指定全部提升参数 " + str(sorted(available)),
        )
        for k, v in s.get("arguments", {}).items():
            require(
                k in available
                and isinstance(v, str)
                and re.fullmatch("[A-Za-z0-9_ .(),+-]{1,120}", v),
                "场景覆盖值未提升或非法 " + k,
            )
            if available[k] is int:
                require(
                    re.fullmatch(r"[+-]?[0-9]+", v) and abs(int(v)) <= 2147483647,
                    k + " 覆盖值应为整数",
                )
            elif available[k] is float:
                require(
                    re.fullmatch(
                        r"[+-]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", v
                    )
                    and abs(float(v)) < 1e100,
                    k + " 覆盖值应为有限数值",
                )
    positions = {}
    metrics = {}
    network = []
    top_edges = [
        (sites[l["from"]], sites[l["to"]])
        for l in links
        if sites[l["from"]] != sites[l["to"]]
    ]
    top, metrics["top"] = arrange(list(subs.values()), top_edges, mode)
    require(not metrics["top"]["overlaps"], "顶层子网布局重叠，调整 at 坐标")
    for sub in subs:
        members = [v for k, v in nodes.items() if sites[k] == sub]
        require(members, "空子网 " + sub)
        edges = [
            (e["from"], e["to"])
            for e in links
            if sites[e["from"]] == sites[e["to"]] == sub
        ]
        pts, metrics[sub] = arrange(members, edges, mode)
        positions.update(pts)
        require(metrics[sub]["overlaps"] == 0, sub + " 布局重叠，调整 at 坐标")
        x, y = top[sub]
        network.append({"kind": "subnet", "name": sub, "subnet": "top", "x": x, "y": y})
    for k, mid in model_ids.items():
        x, y = positions[k]
        network.append(
            {
                "kind": "node",
                "name": k,
                "model": mid if mid in library else prefix + mid,
                "subnet": sites[k],
                "x": x,
                "y": y,
            }
        )
    occupied = {k: set() for k in nodes}
    for explicit in (True, False):
        for i, l in enumerate(links):
            for side in ("from", "to"):
                if (side + "_port" in l) != explicit:
                    continue
                k = l[side]
                pool = ports[model_ids[k]]
                limit = len(pool["rx"])
                port = l.get(
                    side + "_port",
                    next((j for j in range(limit) if j not in occupied[k]), -1),
                )
                integer(port, 0, limit - 1, k + ".port")
                require(port not in occupied[k], k + " 端口重复")
                occupied[k].add(port)
                positions[i, side] = port
    for i, l in enumerate(links):
        a, b = l["from"], l["to"]
        local = sites[a] == sites[b]
        linkmodel = l.get("model", prefix + "link")
        require(
            linkmodel == prefix + "link"
            or (
                isinstance(linkmodel, str)
                and re.fullmatch("[A-Za-z0-9_]{1,48}", linkmodel)
            ),
            "链路型号无效",
        )
        row = {
            "kind": "link",
            "name": a + " <-> " + b,
            "model": linkmodel,
            "subnet": sites[a] if local else "top",
            "site a": a,
            "site b": b,
        }
        if linkmodel == prefix + "link":
            row.update({"packet formats": fmt, "rate": rate})
        if not local:
            row.update({"site a": sites[a], "site b": sites[b]})
        for key, side in [("from", "a"), ("to", "b")]:
            k = l[key]
            pool = ports[model_ids[k]]
            port = positions[i, key]
            for attr, kind in [("transmitter", "tx"), ("receiver", "rx")]:
                row[attr + " " + side] = (
                    ("" if local else sites[k] + ".") + k + "." + pool[kind][port]
                )
        network.append(row)
    network_attributes = []
    derived = {}
    for row, obj in zip(network, [*subs.values(), *nodes.values(), *links]):
        assignments = {}
        for attr, value, promote in values(
            row["kind"], obj.get("attributes", {}), bound=obj.get("bound")
        ):
            if attr not in BUILTINS[row["kind"]]:
                require(
                    obj.get("model") in library
                    if row["kind"] == "node"
                    else obj.get("model") and obj["model"] != prefix + "link",
                    "派生属性需要安装库型号",
                )
                assignments[attr] = value
                continue
            network_attributes.append(
                {
                    "kind": "attribute",
                    "module": row["name"],
                    "name": attr,
                    "value": value,
                    "promote": promote,
                }
            )
        if assignments:
            child = prefix + "derived_" + str(len(derived))
            require(
                child not in library and child not in models and child != row["model"],
                "派生模型重名 " + child,
            )
            require(
                isinstance(obj.get("parent"), str)
                and re.fullmatch("[A-Za-z0-9_]{1,96}", obj["parent"]),
                "派生模型缺少父型号，请使用 --catalog",
            )
            derived[child] = {
                "source": row["model"],
                "parent": obj["parent"],
                "kind": row["kind"],
                "assignments": assignments,
            }
            row["model"] = child
    return {
        "derived": derived,
        "network_attributes": network_attributes,
        "processes": processes,
        "models": models,
        "network": network,
        "layout": metrics,
        "scenarios": list(scenes.values()),
        "auto": not m.get("node_models") and not library,
    }


def check_graph(m, rows):
    g = plan(m)

    def key(r):
        return tuple(
            r.get(k) for k in ("section", "model_name", "kind", "module", "name")
        )

    actual = {key(r): r for r in rows}
    require(len(actual) == len(rows), "重复快照对象")

    def match(section, name, records):
        for r in records:
            k = key(dict(r, model_name=name, section=section))
            value = actual.pop(k, None)
            require(value is not None, "缺少原生对象 " + str(k))
            for field, expected in r.items():
                got = value.get(field)
                if (
                    r["kind"] == "parameter"
                    and field == "value"
                    and isinstance(expected, list)
                ):
                    expected = declaration(expected)
                    got = read_declaration(got)
                # Promoted values resolve at run time. Each linked sequence argument is checked below.
                if r["kind"] == "attribute" and r["promote"] and field == "value":
                    continue
                if (
                    isinstance(expected, float)
                    and isinstance(got, (int, float))
                    and type(got) is not bool
                    and abs(got - expected) < (1e-5 if field in ("x", "y") else 1e-12)
                ):
                    continue
                require(
                    got == expected,
                    f"{k} {field}: {str(got)[:160]} != {str(expected)[:160]}",
                )

    match(
        "packet",
        m["prefix"] + "_format",
        [{"kind": "field", "name": "dest_address", "size": 32}],
    )
    match(
        "link",
        m["prefix"] + "_link",
        [
            {
                "kind": "assignment",
                "name": "packet formats",
                "value": m["prefix"] + "_format",
            }
        ],
    )
    for k, v in g["processes"].items():
        match("process", k, v)
    for k, v in g["models"].items():
        match("device", k, v)
    for name, info in g["derived"].items():
        match(
            "derived",
            name,
            [
                {
                    "kind": info["kind"],
                    "parent model": info["parent"],
                    "assignments": info["assignments"],
                }
            ],
        )
    for s in m["scenarios"]:
        net = m["project"] + "-" + s["id"]
        match(
            "network",
            net,
            [
                {"kind": "subnet", "name": "top"},
                *g["network"],
                *g["network_attributes"],
            ],
        )
        match(
            "sequences",
            net,
            [
                {
                    "kind": "run",
                    "name": s["id"],
                    "network": net,
                    "vector file": net + "-DES-1",
                    "seed": s["seed"],
                    "duration": s["duration_s"],
                    "arguments": [
                        {"name": k, "value": v}
                        for k, v in s.get("arguments", {}).items()
                    ],
                }
            ],
        )
    extra = [k for k in actual if k[0] != "link"]
    require(not extra, "多余原生对象 " + str(extra[:4]))
    return g
