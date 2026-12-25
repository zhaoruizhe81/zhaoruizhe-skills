"""Read native EMA tables and compare the star template without OPNET."""

import json
import math
from hashlib import sha256

from manifest import require, source_names, sources, unique

TABLES = [
    "project",
    "network",
    "hub",
    "node",
    "hub_proc",
    "node_proc",
    "packet",
    "link",
    "probes",
    "sequences",
]


def load(folder, m, models=None):
    def parse(name):
        path = folder / (name + ".json")
        require(
            path.is_file() and path.stat().st_size <= 16 * 1024**2,
            f"缺失或过大的快照 {name}",
        )
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)

    index = parse("index")
    names = ("graph",) if m["version"] == 2 else TABLES
    require(
        isinstance(index, dict)
        and index.get("version") == m["version"]
        and isinstance(index.get("tables"), dict)
        and set(index["tables"]) == set(names),
        "快照版本或表清单无效",
    )
    require(
        isinstance(index.get("models"), dict)
        and set(index["models"]) == set(source_names(m)),
        "快照源文件清单不符",
    )
    if models:
        for name, path in sources(m, models).items():
            require(
                sha256(path.read_bytes()).hexdigest() == index["models"][name],
                "快照与原生工程不符 " + name,
            )
    tables = {}
    for name in names:
        rows = parse(name)
        require(
            index["tables"][name]
            == sha256((folder / (name + ".json")).read_bytes()).hexdigest(),
            "快照摘要不符 " + name,
        )
        require(
            isinstance(rows, list)
            and len(rows) <= 4096
            and all(
                isinstance(r, dict)
                and isinstance(r.get("kind"), str)
                and isinstance(r.get("model_name"), str)
                for r in rows
            ),
            "快照结构错误 " + name,
        )
        tables[name] = rows
    return tables


def subset(rows, kind):
    return [r for r in rows if r["kind"] == kind]


def overlaps(rows):
    for i, a in enumerate(rows):
        for b in rows[:i]:
            if "x" not in a or "x" not in b:
                continue
            dx, dy = abs(a["x"] - b["x"]), abs(a["y"] - b["y"])
            w, h = (2.6, 1.4) if a["kind"] == "node" else (105, 48)
            if dx < w and dy < h:
                yield a["name"], b["name"]


def crossings(nodes, links):
    points = {n["name"]: (n["x"], n["y"]) for n in nodes if "x" in n and "y" in n}

    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    segments = []
    for link in links:
        a, b = (points.get(link.get("site " + key)) for key in "ab")
        if a is None or b is None:
            continue
        for c, d, name in segments:
            if side(a, b, c) * side(a, b, d) < 0 and side(c, d, a) * side(c, d, b) < 0:
                yield link["name"], name
        segments.append((a, b, link["name"]))


def check(m, tables):
    if m["version"] == 2:
        from graph import check_graph

        try:
            g = check_graph(m, tables["graph"])
        except ValueError as exc:
            return {
                "level": "L1",
                "passed": False,
                "issues": [
                    {
                        "section": "graph",
                        "object": "graph",
                        "severity": "error",
                        "message": str(exc),
                    }
                ],
            }
        return {"level": "L1", "passed": True, "issues": [], "layout": g["layout"]}
    prefix = m["prefix"] + "_"
    fmt = prefix + "format"
    n = m["nodes"]
    promoted = m["interval_source"] == "promoted"
    scenes = m["scenarios"]
    nets = [m["project"] + "-" + s["name"] for s in scenes]
    issues = []

    def issue(section, obj, message, severity="error"):
        issues.append(
            {
                "severity": severity,
                "section": section,
                "object": obj,
                "message": message,
            }
        )

    def expect(section, row, values):
        for k, v in values.items():
            if row.get(k) != v:
                issue(
                    section,
                    row.get("name", row["kind"]),
                    f"{k} 实际 {row.get(k)!r}，预期 {v!r}",
                )

    def group(section, rows, kind, want):
        pending = dict(want)
        for r in subset(rows, kind):
            name = r.get("name")
            if name not in pending:
                issue(section, name, "重复或多余的 " + kind)
            else:
                expect(section, r, pending.pop(name))
        for name in pending:
            issue(section, name, "缺少 " + kind)

    def layout(section, rows):
        for r in rows:
            if not all(
                type(r.get(key)) in (float, int)
                and abs(r[key]) < 1e9
                and math.isfinite(r[key])
                for key in ("x", "y")
            ):
                issue(section, r["name"], "坐标缺失或无效")
        for a, b in overlaps(rows):
            issue(section, a, f"与 {b} 的图标或标签可能重叠", "warning")

    for name, rows in tables.items():
        if name in ("network", "probes", "sequences"):
            expected = set(nets)
        elif name == "project":
            expected = {m["project"]}
        else:
            expected = {prefix + ("format" if name == "packet" else name)}
        if {r["model_name"] for r in rows} != expected:
            issue(name, name, "模型引用或场景集合不符")
    if [r.get("name") for r in tables["project"]] != [s["name"] for s in scenes]:
        issue("project", m["project"], "场景顺序或名称不符")
    group(
        "packet", tables["packet"], "field", {"dest_address": {"size": 32, "type": 0}}
    )
    if [
        r.get("value") for r in tables["link"] if r.get("name") == "packet formats"
    ] != [fmt]:
        issue("link", "packet formats", "链路格式赋值不符")
    for role in ("hub", "node"):
        hub = role == "hub"
        rows = tables[role]
        proc = "hub" if hub else "proc"
        processors = {proc: {"process model": prefix + role + "_proc"}}
        ports = {"rx": {}, "tx": {}}
        streams = {}
        for i in range(n if hub else 1):
            suffix = str(i) if hub else ""
            rx, tx = "rcv" + suffix, "xmt" + suffix
            ports["rx"][rx] = ports["tx"][tx] = {
                "packet formats": fmt,
                "channels": 1,
                "rate": 9600,
            }
            streams[2 * i] = (rx, 0, proc, i)
            streams[2 * i + 1] = (proc, i, tx, 0)
        if promoted and not hub:
            processors["src"] = {
                "process model": "simple_source",
                "promoted": 1,
                "Packet Format": fmt,
                "Packet Size": f"constant ({m['packet_bits']})",
            }
            streams[2] = ("src", 0, proc, 1)
        for kind, want in ports.items():
            group(role, rows, kind, want)
        group(role, rows, "processor", processors)
        keys = ["src module", "src stream", "dest module", "dest stream"]
        group(
            role,
            rows,
            "stream",
            {f"strm_{i}": dict(zip(keys, v)) for i, v in streams.items()},
        )
        layout(role, [r for r in rows if r["kind"] != "stream"])

        section = role + "_proc"
        proc_rows = tables[section]
        states = subset(proc_rows, "state")
        layout(section, states)
        want = {"idle": {"initial": int(hub), "forced": 0}}
        if not hub:
            want["init"] = {"initial": 1, "forced": 1}
        group(section, proc_rows, "state", want)
        transitions = [
            (
                r.get("src state"),
                r.get("dest state"),
                r.get("condition"),
                r.get("executive", "").replace(" ", ""),
            )
            for r in subset(proc_rows, "transition")
        ]
        expected = [("idle", "idle", "default", "")]
        if hub:
            expected.append(("idle", "idle", "PK_ARRVL", "route_pk()"))
        else:
            expected.extend(
                [
                    ("init", "idle", "", ""),
                    ("idle", "idle", "SRC_ARRVL", "xmt()"),
                    ("idle", "idle", "RCV_ARRVL", "rcv()"),
                ]
            )
        if len(transitions) != len(expected) or any(
            edge not in transitions for edge in expected
        ):
            issue(section, "transition", "状态转移、条件或动作不符")
        code = "".join(
            line for r in proc_rows for line in r.get("function block", [])
        ).replace(" ", "")
        if hub:
            if "op_pk_send(pkptr,dest_address);" not in code:
                issue(section, "route_pk", "目的地址转发语句不符")
        else:
            init = [
                line.replace(" ", "")
                for r in states
                if r.get("name") == "init"
                for line in r.get("Enter Execs", [])
            ]
            if f'address_dist=op_dist_load("uniform_int",0,{n - 1});' not in init:
                issue(section, "init", f"目的地址范围应为 0–{n - 1}")
            source = (
                "pk=op_pk_get(1);" if promoted else f'pk=op_pk_create_fmt("{fmt}");'
            )
            if (
                source not in code
                or f"op_pk_total_size_set(pk,{m['packet_bits']});" not in code
            ):
                issue(section, "xmt", "包长或数据源不符")

    for s, net in zip(scenes, nets):
        rows = [r for r in tables["network"] if r["model_name"] == net]
        sub = {"subnet": "top"}
        if not promoted:
            sub["user id"] = s["iat_s"]
        group(net, rows, "subnet", {"top": {"subnet": None}, "pksw2": sub})
        nodes = {"hub": {"model": prefix + "hub", "subnet": "pksw2"}}
        links = {}
        for i in range(n):
            node = f"node_{i}"
            nodes[node] = {"model": prefix + "node", "subnet": "pksw2"}
            links[node + " <-> hub"] = {
                "model": prefix + "link",
                "subnet": "pksw2",
                "packet formats": fmt,
                "rate": 9600,
                "site a": node,
                "site b": "hub",
                "transmitter a": node + ".xmt",
                "receiver a": node + ".rcv",
                "transmitter b": f"hub.xmt{i}",
                "receiver b": f"hub.rcv{i}",
            }
        group(net, rows, "node", nodes)
        group(net, rows, "link", links)
        layout(net, subset(rows, "node"))
        for a, b in crossings(subset(rows, "node"), subset(rows, "link")):
            issue(net, a, "与 " + b + " 交叉", "warning")
        probe_link = f"node_{m['statistics']['link_node']} <-> hub"
        probes = [r for r in tables["probes"] if r["model_name"] == net]
        if (
            [r.get("network") for r in subset(probes, "target")] != [net]
            or [r.get("statistic") for r in subset(probes, "global")] != ["ETE Delay"]
            or [r.get("statistic") for r in subset(probes, "link")]
            != ["utilization -->", "utilization <--"]
        ):
            issue(net, "probes", "探针网络、数量或指标不符")
        for r in subset(probes, "link"):
            expect(net, r, {"link": probe_link, "subnet": "top.pksw2"})
        args = (
            [
                {
                    "name": "*.*.src.Packet Interarrival Time",
                    "value": f"constant ({s['iat_s']})",
                }
            ]
            if promoted
            else []
        )
        group(
            net,
            [r for r in tables["sequences"] if r["model_name"] == net],
            "run",
            {
                s["name"]: {
                    "network": net,
                    "probe file": net,
                    "vector file": net + "-DES-1",
                    "seed": s["seed"],
                    "duration": s["duration_s"],
                    "arguments": args,
                }
            },
        )
    return {
        "level": "L1",
        "passed": not any(i["severity"] == "error" for i in issues),
        "issues": issues,
    }


def verify(m, folder):
    tables = load(folder / "snapshots", m, folder / "models")
    report = check(m, tables)
    require(report["passed"], "快照结构异常 " + str(report["issues"][:3]))
    return tables, report
