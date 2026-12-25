import math
import re
from statistics import fmean

from manifest import require


def evaluate(m, summary, traces=None):
    checks = []
    if m.get("version") == 2:
        auto = not m.get("node_models") and not m.get("library")
        for i, s in enumerate(m["scenarios"]):
            name = s["id"]
            if auto:
                n = summary[name]["received"]
                target = 2 * len(m["links"])
                checks.append(
                    {
                        "index": i,
                        "scenario": name,
                        "key": "received",
                        "actual": n,
                        "operator": "==",
                        "expected": target,
                        "passed": n == target,
                    }
                )
            if "expect" in s:
                n = sum(s["expect"] in line for line in traces[name])
                checks.append(
                    {
                        "index": i,
                        "scenario": name,
                        "key": "output " + s["expect"],
                        "actual": n,
                        "operator": ">=",
                        "expected": 1,
                        "passed": n >= 1,
                    }
                )
        return checks
    for i, r in enumerate(m.get("assertions", [])):
        key = {
            "events": "events",
            "received_packets": "received",
            "ete_delay": "delay_s",
            "link_utilization": "up_pct"
            if r.get("direction") == "upstream"
            else "down_pct",
        }[r["metric"]]
        for name in [r["scenario"]] if "scenario" in r else summary:
            a = summary[name][key]
            b = summary[r["reference"]][key] if "reference" in r else r["value"]
            eq = math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)
            ok = {
                ">": a > b and not eq,
                "<": a < b and not eq,
                ">=": a > b or eq,
                "<=": a < b or eq,
                "==": eq,
                "!=": not eq,
            }[r["operator"]]
            checks.append(
                {
                    "index": i,
                    "scenario": name,
                    "key": key,
                    "actual": a,
                    "operator": r["operator"],
                    "expected": b,
                    "reference": r.get("reference"),
                    "passed": ok,
                }
            )
    return checks


def enforce(checks):
    errors = [
        f"assertions[{c['index']}] {c['scenario']}.{c['key']} 实测 {c['actual']}，要求 {c['operator']} {c['expected']}"
        for c in checks
        if not c["passed"]
    ]
    require(not errors, "\n".join(errors))


def vectors(text, net, node, duration):
    link = f"pksw2.node_{node} <-> hub [0].point-to-point.utilization "
    wanted = {"ETE Delay": "delay_s", link + "-->": "up_pct", link + "<--": "down_pct"}
    data = {}
    for section in text.split("Hierarchical name\t")[1:]:
        rows = section.splitlines()
        key = wanted.get(rows[0]) if rows else None
        if not key:
            continue
        label = f"{net} {key}"
        require(
            key not in data and "Sim time\tValue" in rows, label + " 重复或缺少数据头"
        )
        start = rows.index("Sim time\tValue")
        require(f"File\t{net}-DES-1" in rows[:start], label + " 向量来自其他场景")
        obj = (
            "(global)"
            if key == "delay_s"
            else f"node_{node} <-> hub [0] of pksw2 {rows[0][-3:]}"
        )
        stat = "ETE Delay" if key == "delay_s" else "point-to-point.utilization"
        require(
            "Object\t" + obj in rows[:start] and "Statistic\t" + stat in rows[:start],
            label + " 对象或指标不符",
        )
        points = []
        for row in rows[start + 1 :]:
            try:
                t, v = row.split("\t", 1)
                t = float(t)
                if v != "Vector end":
                    v = float(v)
            except ValueError as exc:
                raise ValueError(label + " 非法样本 " + row[:60]) from exc
            if v == "Vector end":
                require(t == duration, label + " 截止时刻不符")
                break
            require(
                0 <= t <= duration
                and (not points or points[-1][0] <= t)
                and math.isfinite(v)
                and 0 <= v <= (duration if key == "delay_s" else 100.000001),
                label + " 样本越界",
            )
            points.append((t, v))
        else:
            raise ValueError(label + " 向量截断")
        require(
            f"Number of values\t{len(points) + 1}" in rows[:start],
            label + " 样本数不符",
        )
        require(points and any(v > 0 for t, v in points), label + " 无有效流量")
        if key != "delay_s":
            require(points[0][0] == 0, label + " 缺少起始采样")
            require(time_average(points, duration) > 0, label + " 时间平均利用率为零")
        data[key] = points
    require(
        set(data) == set(wanted.values()),
        f"{net} 缺少统计 {sorted(set(wanted.values()) - data.keys())}",
    )
    return data


def time_average(points, duration):
    total = 0.0
    for i, (t, v) in enumerate(points):
        end = duration if i + 1 == len(points) else points[i + 1][0]
        total += (end - t) * v
    return total / duration


def analyse(m, folder):
    graph = m.get("version") == 2
    stage = "graph_read" if graph else "inspect"
    evidence = (folder / f"logs/{stage}.log").read_text(errors="replace")
    require(
        "OPQ OK " + stage in evidence
        and not re.search("OPQ ERROR|Recoverable Error|Program Abort", evidence),
        "EMA 读回未通过",
    )
    lines = evidence.splitlines()
    require(
        graph or f"OPQ wiring rcv -> {m['prefix']}_node[0] -> xmt" in lines,
        "缺少终端包流读回记录",
    )
    for i in range(0 if graph else m["nodes"]):
        require(
            f"OPQ wiring rcv{i} -> {m['prefix']}_hub[{i}] -> xmt{i}" in lines,
            f"缺少端口 {i} 的读回记录",
        )
    summary, traces = {}, {}
    for s in m["scenarios"]:
        name, duration = s["id" if graph else "name"], s["duration_s"]
        net = m["project"] + "-" + name
        require(
            graph
            or f"OPQ network {net} nodes={m['nodes']} interval={s['iat_s']} seed={s['seed']} duration={duration}"
            in lines,
            net + " 场景参数不符",
        )
        log = (folder / f"logs/run-{name}.log").read_text(errors="replace")
        events = re.search(r"Events: Total \(([\d,]+)\)", log)
        require(
            re.search(
                r"Network Simulation of:\s*" + re.escape(net) + r"(?=\s|\|)", log
            ),
            net + " 运行日志来自其他场景",
        )
        require(
            events
            and "Simulation Completed" in log
            and not re.search(
                "Program Abort|Fatal Error|Recoverable Error|Unable to load specified distribution",
                log,
            ),
            net + " 内核异常",
        )
        ov = folder / "models" / (m["project"] + ".project") / (net + "-DES-1.ov")
        require(ov.is_file() and ov.stat().st_size > 0, net + " 缺少原生结果")
        if graph:
            output = [
                line
                for line in log.replace("\a", "").splitlines()
                if line.strip() and not line.startswith("|")
            ]
            traces[name] = output
            summary[name] = {
                "events": int(events[1].replace(",", "")),
                "output_lines": len(output),
            }
            if not m.get("node_models") and not m.get("library"):
                rx = [line for line in output if re.fullmatch(r"OPQ_RX \d+ \d+", line)]
                require(len(rx) == len(set(rx)), net + " 重复接收端口")
                summary[name]["received"] = len(rx)
            continue
        data = vectors(
            (folder / f"results/{name}.csv").read_text(),
            net,
            m["statistics"]["link_node"],
            duration,
        )
        delays = data["delay_s"]
        first = 10 if m["interval_source"] == "promoted" else s["iat_s"]
        # Each delay reconstructs the generation instant independently of the event count.
        for t, v in delays:
            k = (t - v - first) / s["iat_s"]
            require(
                k >= -1e-6 and abs(k - round(k)) < 1e-6, net + " 发包时间与配置不符"
            )
        require(
            math.isclose(
                min(v for _, v in delays), 2 * m["packet_bits"] / 9600, abs_tol=1e-6
            ),
            net + " 最小时延与两跳串行传输不符",
        )
        summary[name] = {
            "events": int(events[1].replace(",", "")),
            "received": len(delays),
            "delay_s": fmean(v for _, v in delays),
            "up_pct": time_average(data["up_pct"], duration),
            "down_pct": time_average(data["down_pct"], duration),
        }
        traces[name] = data
    pair = m.get("statistics", {}).get("compare_load")
    if pair:
        a, b = (summary[n] for n in pair)
        require(
            a["received"] < b["received"] and a["up_pct"] < b["up_pct"],
            "场景负载对比不符合预期",
        )
    return summary, traces


def plot(m, traces, key):
    colors = [
        "#00766c",
        "#cb4b28",
        "#4359a5",
        "#963977",
        "#735330",
        "#627c32",
        "#90314a",
        "#273c49",
    ]
    title = {
        "delay_s": "ETE Delay · As Is (s)",
        "up_pct": "Node → Hub · time_average (%)",
        "down_pct": "Hub → Node · time_average (%)",
    }[key]
    end = max(s["duration_s"] for s in m["scenarios"])
    chart = {}
    for s in m["scenarios"]:
        name = s["name"]
        pts = traces[name][key]
        if key == "delay_s":
            chart[name] = pts
        else:
            total = 0
            curve = []
            for (t, v), (until, _) in zip(pts, pts[1:] + [(s["duration_s"], 0)]):
                total += v * (until - t)
                if until > 0:
                    curve.append((until, total / until))
            chart[name] = curve
    peak = max(v for pts in chart.values() for t, v in pts) * 1.05
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 540" font-family="sans-serif" fill="#233741">',
        '<rect width="1000" height="540" fill="white"/>',
        f'<text x="82" y="40" font-size="23">{m["project"]} / {title}</text>',
        f'<text x="82" y="68">{m["nodes"]} terminals · {m["packet_bits"]} bit · link node_{m["statistics"]["link_node"]} ↔ hub</text>',
    ]
    for i in range(6):
        y = 444 - 60 * i
        svg.extend(
            [
                f'<path d="M82 {y} H962" stroke="#dce3e3"/>',
                f'<text x="72" y="{y + 5}" text-anchor="end">{peak * i / 5:.3g}</text>',
                f'<text x="{82 + 176 * i}" y="470" text-anchor="middle">{end * i / 5:g}</text>',
            ]
        )
    for i, (name, pts) in enumerate(chart.items()):
        color = colors[i]
        xy = " ".join(
            f"{82 + 880 * t / end:.2f},{444 - 300 * v / peak:.2f}" for t, v in pts
        )
        svg.append(
            f'<text x="{82 + 223 * (i % 4)}" y="{97 + 23 * (i // 4)}" fill="{color}" font-weight="bold">{name} · {m["scenarios"][i]["iat_s"]} s</text>'
        )
        svg.append(
            f'<polyline points="{xy}" stroke="{color}" fill="none" stroke-width="1.8" opacity=".84"/>'
        )
    return "\n".join(
        svg
        + [
            '<text x="520" y="512" text-anchor="middle">Simulation time (s)</text></svg>'
        ]
    )
