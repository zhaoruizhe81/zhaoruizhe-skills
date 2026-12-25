"""Diagnostic SVGs from native snapshot tables. Never synthesize a missing edge."""

import math
from html import escape

from snapshot import subset

INK = "#152d47"
BLUE = "#275fa6"
MUTED = "#516980"
TEAL = "#00786e"
RED = "#bd3637"


class Sheet:
    def __init__(self, title, subtitle, height):
        self.parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 {height}" width="1100" height="{height}" font-family="Arial, PingFang SC, Microsoft YaHei, sans-serif">',
            '<rect width="100%" height="100%" fill="#f6f9fc"/>',
            "<defs>"
            + "".join(
                f'<marker id="m{c[1:]}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10Z" fill="{c}"/></marker>'
                for c in (BLUE, TEAL, RED, MUTED)
            )
            + "</defs>",
        ]
        self.text(40, 50, title, 28, INK, "start", 700)
        self.text(40, 82, subtitle, 16, MUTED, "start")
        self.text(1060, 49, "OPQ   /   EMA   14.5.A", 14, TEAL, "end", 700)
        self.path("M40 104 H1060", "#cbd8e3", 1)

    def text(self, x, y, text, size=16, color=INK, anchor="middle", weight=400):
        value = escape("".join(c for c in str(text) if ord(c) >= 32))
        self.parts.append(
            f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="{size}" font-weight="{weight}" fill="{color}">{value}</text>'
        )

    def path(self, d, color=BLUE, width=2, arrow=""):
        end = f' marker-end="url(#m{color[1:]})"' if arrow else ""
        start = f' marker-start="url(#m{color[1:]})"' if arrow == "both" else ""
        self.parts.append(
            f'<path d="{d}" stroke="{color}" stroke-width="{width}" fill="none"{start}{end}/>'
        )

    def box(self, x, y, w, h, color=BLUE, fill="white", radius=9):
        self.parts.append(
            f'<rect x="{x - w / 2}" y="{y - h / 2}" width="{w}" height="{h}" rx="{radius}" fill="{fill}" stroke="{color}" stroke-width="2"/>'
        )

    def save(self, p):
        p.write_text("\n".join(self.parts + ["</svg>"]), encoding="utf-8")


def positions(rows, width, height, cy, stretch=False):
    coords = {r["name"]: (r["x"], r["y"]) for r in rows if "x" in r and "y" in r}
    if not coords:
        return {}
    xs, ys = zip(*coords.values())
    mx, my = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    sx, sy = width / max(1, max(xs) - min(xs)), height / max(1, max(ys) - min(ys))
    if not stretch:
        sx = sy = min(sx, sy)
    return {
        k: (550 + (x - mx) * sx, cy + (y - my) * sy) for k, (x, y) in coords.items()
    }


def topology(net, rows, errors):
    nodes = subset(rows, "node")
    links = subset(rows, "link")
    page = Sheet(
        net,
        "top.pksw2    /    双向链路    ·    "
        + str(len(nodes))
        + " 个节点    ·    "
        + str(len(links))
        + " 条链路",
        940,
    )
    points = positions(nodes, 875, 708, 520)
    for link in links:
        a, b = [points.get(link.get("site " + k)) for k in "ab"]
        if a and b:
            dx, dy = b[0] - a[0], b[1] - a[1]
            scale = max(1, abs(dx) / 56, abs(dy) / 26)
            page.path(
                f"M{a[0] + dx / scale} {a[1] + dy / scale} L{b[0] - dx / scale} {b[1] - dy / scale}",
                RED if link["name"] in errors else BLUE,
                2,
                "both",
            )
    for name, (x, y) in points.items():
        color = RED if name in errors else TEAL if name == "hub" else BLUE
        page.box(x, y, 108, 48, color, color if name == "hub" else "white")
        page.text(x, y + 6, name, 17, "white" if name == "hub" else INK, weight=700)
    return page


def modules(title, rows, errors):
    units = [r for r in rows if r["kind"] != "stream"]
    streams = subset(rows, "stream")
    n = len(subset(rows, "rx"))
    height = 310 + max(245, (n - 1) * 84)
    page = Sheet(
        title,
        f"{n} 个接收机    /    {len(subset(rows, 'tx'))} 个发射机    /    {len(streams)} 条包流",
        height,
    )
    points = positions(units, 828, height - 310, (height + 100) / 2, True)
    for r in streams:
        a, b = points.get(r.get("src module")), points.get(r.get("dest module"))
        if not a or not b:
            continue
        c = (
            RED
            if r["name"] in errors
            else TEAL
            if r["dest module"].startswith("xmt")
            else BLUE
        )
        dx, dy = b[0] - a[0], b[1] - a[1]
        scale = max(1, abs(dx) / 72, abs(dy) / 26)
        start = f"M{a[0] + dx / scale} {a[1] + dy / scale}"
        end = f"L{b[0] - dx / scale} {b[1] - dy / scale}"
        x, y = (
            (a[0] + dx * 0.36, a[1])
            if r["src module"].startswith("rcv")
            else (b[0] - dx * 0.36, b[1])
        )
        if n > 1 and dx > 0:
            if r["src module"].startswith("rcv"):
                start = f"M{a[0] + 72} {a[1]} H{a[0] + 213}"
            else:
                end = f"L{b[0] - 213} {b[1]} H{b[0] - 72}"
        page.path(start + " " + end, c, 2, "end")
        if abs(dx) < 2:
            x += 88
            y = (a[1] + b[1]) / 2
        page.box(x, y, 94, 23, "#f6f9fc", "#f6f9fc", 3)
        page.text(
            x,
            y + 5,
            f"{r['name']} · {max(r['src stream'], r['dest stream'])}",
            14,
            c,
            weight=600,
        )
    for name, (x, y) in points.items():
        central = name in ("proc", "hub")
        missing = (
            name.startswith("rcv") and not any(r["src module"] == name for r in streams)
        ) or (
            name.startswith("xmt")
            and not any(r["dest module"] == name for r in streams)
        )
        c = (
            RED
            if name in errors or missing
            else INK
            if central
            else TEAL
            if name.startswith("xmt")
            else BLUE
        )
        if missing:
            page.text(
                x + (148 if name.startswith("rcv") else -148),
                y + 5,
                "缺少包流",
                15,
                RED,
                weight=700,
            )
        page.box(x, y, 140, 48, c, c if central else "white")
        page.text(x, y + 6, name, 17, "white" if central else c, weight=700)
    page.text(
        40,
        height - 27,
        "箭头表示包流方向，包流名后的数字为处理器端口。",
        15,
        MUTED,
        "start",
    )
    return page


def panel_points(items, width, height, dx, dy):
    """Keep projected x order, expanding crowded rows downwards for label clearance."""
    pts = positions(items, width, height, height / 2, True)
    placed = {}
    for name, (x, y) in sorted(pts.items(), key=lambda item: item[1][::-1]):
        for a, b in placed.values():
            if abs(a - x) < dx:
                y = max(y, b + dy)
        placed[name] = x, y
    return placed, max([height, *(p[1] for p in placed.values())])


def fsm(name, rows, errors):
    states = subset(rows, "state")
    edges = subset(rows, "transition")
    pts, span = panel_points(states, 710, 145, 150, 190)
    points = {key: (x, y + 285) for key, (x, y) in pts.items()}
    table = 475 + span
    page = Sheet(
        name,
        "进程状态机    /    双圈表示初始状态    ·    绿色表示强制状态",
        table + 40 + len(edges) * 45,
    )
    loops = {}
    for i, e in enumerate(edges, 1):
        src, dst = e["src state"], e["dest state"]
        c = RED if "transition" in errors else BLUE
        if src in points and dst in points:
            x, y = points[src]
            a, b = points[dst]
            if src == dst:
                j = loops.get(src, 0)
                loops[src] = j + 1
                angle = (j - 1) * math.pi / 2

                def turn(u, v, angle=angle, x=x, y=y):
                    return f"{x + u * math.cos(angle) - v * math.sin(angle)} {y + u * math.sin(angle) + v * math.cos(angle)}"

                page.path(
                    f"M{turn(51, -18)} C{turn(157, -105)} {turn(157, 105)} {turn(51, 18)}",
                    c,
                    2,
                    "end",
                )
                lx, ly = x + 151 * math.cos(angle), y + 151 * math.sin(angle)
            else:
                d = max(1, math.hypot(a - x, b - y))
                bend = (
                    64
                    if any(
                        other["src state"] == dst and other["dest state"] == src
                        for other in edges
                    )
                    else 0
                )
                cx, cy = (
                    (x + a) / 2 - bend * (b - y) / d,
                    (y + b) / 2 + bend * (a - x) / d,
                )
                radius = 56 / max(1, math.hypot(cx - a, cy - b))
                page.path(
                    f"M{x} {y} Q{cx} {cy} {a + radius * (cx - a)} {b + radius * (cy - b)}",
                    c,
                    2,
                    "end",
                )
                lx, ly = cx, cy if bend else cy - 14
            page.text(lx, ly + 5, str(i), 16, c, weight=700)
        y = table + i * 45
        for x, value in zip(
            (45, 115, 365, 720),
            (i, f"{src} → {dst}", e["condition"] or "无条件", e["executive"] or "—"),
        ):
            text = str(value)[:32]
            page.text(
                x,
                y,
                text,
                min(17, (325 if x == 115 else 490) / max(1, len(text))),
                INK,
                "start",
            )
    for r in states:
        if r["name"] not in points:
            continue
        x, y = points[r["name"]]
        color = RED if r["name"] in errors else TEAL if r["forced"] else INK
        page.box(x, y, 106, 106, color, "white", 53)
        if r["initial"]:
            page.box(x, y, 94, 94, color, "white", 47)
        page.text(
            x,
            y + 6,
            r["name"],
            min(20, 132 / max(1, len(r["name"]))),
            color,
            weight=700,
        )
    page.path(f"M40 {table + 14} H1060", "#cbd8e3", 1)
    for x, t in zip((45, 115, 365, 720), ("序号", "状态转移", "条件", "动作")):
        page.text(x, table - 2, t, 15, MUTED, "start", 700)
    return page


def render(m, tables, report, out):
    out.mkdir(parents=True, exist_ok=False)
    issues = report["issues"]
    if m["version"] == 2:
        render_graph(m, tables["graph"], out)
    else:
        render_star(m, tables, issues, out)
    diagnostics(m, issues, out)


def graph_page(title, rows, device=False):
    types = ("rx", "tx", "queue", "processor") if device else ("node", "subnet")
    nodes = [r for r in rows if r["kind"] in types and "x" in r and "y" in r]
    edges = [r for r in rows if r["kind"] in ("stream", "statwire", "link")]
    groups = (
        [title]
        if device
        else [r["name"] for r in nodes if r["kind"] == "subnet" and r["name"] != "top"]
    )
    if not device and len(groups) > 1:
        groups.insert(0, "top")
    panels = []
    for group in groups:
        items = [r for r in nodes if device or r.get("subnet") == group]
        links = [r for r in edges if device or r.get("subnet") == group]
        span = max(160, 95 * (len({r["y"] for r in items}) - 1))
        pts, span = panel_points(items, 835, span, 182, 92)
        panels.append((group, items, links, pts, span))
    subtitle = (
        "模块连接    /    蓝色为包流，绿色为统计线"
        if device
        else "网络拓扑    /    双向链路与收发机绑定"
    )
    page = Sheet(
        title, subtitle, 160 + sum(h + 190 for *_, h in panels) + 34 * len(edges)
    )
    top = 145
    for group, items, links, projected, span in panels:
        page.text(
            42,
            top,
            f"{group}    /    {len(items)} 个对象    ·    {len(links)} 条连接",
            17,
            INK,
            "start",
            700,
        )
        pts = {key: (x, y + top + 85) for key, (x, y) in projected.items()}
        bottom = top + span + 165
        for i, r in enumerate(links):
            color = TEAL if r["kind"] == "statwire" else BLUE
            if device:
                a, b = r["src module"], r["dest module"]
                label = f"{a} : {r.get('src stream', r.get('src stat'))}   →   {b} : {r.get('dest stream', r.get('dest stat'))}"
            else:
                a, b = r["site a"], r["site b"]
                label = f"{r['transmitter a']} → {r['receiver b']}     /     {r['transmitter b']} → {r['receiver a']}"
            if a in pts and b in pts:
                x, y = pts[a]
                u, v = pts[b]
                dx = u - x
                dy = v - y
                if device and (dx or dy):
                    scale = max(abs(dx) / 83, abs(dy) / 30)
                    u -= dx / scale
                    v -= dy / scale
                path = f"M{x} {y} L{u} {v}"
                if color == TEAL:
                    path = f"M{x} {y} C{x} {y + 78} {pts[b][0]} {pts[b][1] + 78} {pts[b][0]} {pts[b][1] + 30}"
                page.path(path, color, 2, "end" if device else "")
            page.text(
                45, bottom + i * 34, r.get("model", r["name"]), 15, color, "start", 700
            )
            page.text(
                255, bottom + i * 34, label, min(15, 1230 / len(label)), MUTED, "start"
            )
        for r in items:
            x, y = pts[r["name"]]
            detail = r.get("model", r.get("process model", r["kind"]))
            page.box(
                x, y, 162, 58, TEAL if r["kind"] in ("processor", "subnet") else BLUE
            )
            for yy, t, c in [(y - 3, r["name"], INK), (y + 18, detail, MUTED)]:
                page.text(
                    x,
                    yy,
                    t,
                    min(17 if c == INK else 14, 220 / max(1, len(t))),
                    c,
                    weight=700 if c == INK else 400,
                )
        top = bottom + 34 * len(links) + 25
    return page


def render_graph(m, rows, out):
    groups = {}
    for r in rows:
        groups.setdefault((r["section"], r["model_name"]), []).append(r)
    for i, s in enumerate(m["scenarios"]):
        net = m["project"] + "-" + s["id"]
        page = graph_page(net, groups.get(("network", net), []))
        page.save(out / ("network-" + s["id"] + ".svg"))
        if i == 0:
            page.save(out / "network.svg")
    for (section, name), items in groups.items():
        if section not in ("device", "process") or not name.replace("_", "").isalnum():
            continue
        page = (
            graph_page(name, items, True)
            if section == "device"
            else fsm(name, items, set())
        )
        page.save(out / (section + "-" + name + ".svg"))


def render_star(m, tables, issues, out):

    def marked(section):
        return {r["object"] for r in issues if r["section"] == section}

    for i, s in enumerate(m["scenarios"]):
        net = m["project"] + "-" + s["name"]
        rows = [r for r in tables["network"] if r["model_name"] == net]
        page = topology(net, rows, marked(net))
        page.save(out / ("network-" + s["name"] + ".svg"))
        if not i:
            page.save(out / "network.svg")
    for section in ("node", "hub", "node_proc", "hub_proc"):
        fn = fsm if section.endswith("_proc") else modules
        fn(m["prefix"] + "_" + section, tables[section], marked(section)).save(
            out / (section + ".svg")
        )
    fields = tables["packet"]
    page = Sheet(
        m["prefix"] + "_format",
        "数据包字段    /    数据包总长由进程指定，字段宽度由包格式定义。",
        220 + 95 * len(fields),
    )
    for i, f in enumerate(fields):
        y = 180 + 95 * i
        page.box(550, y, 1016, 66, TEAL, "#e2f4ef")
        page.text(70, y + 6, f["name"], 20, INK, "start", 700)
        page.text(
            1020, y + 6, f"{f['size']} bit   ·   {f['encoding']}", 18, TEAL, "end"
        )
    page.save(out / "packet.svg")


def diagnostics(m, issues, out):
    page = Sheet(
        m["project"],
        "结构检查    /    " + str(len(issues)) + " 项诊断",
        max(235, 155 + len(issues) * 74),
    )
    if not issues:
        page.text(40, 174, "L1 通过   ·   未发现结构异常", 22, TEAL, "start", 700)
    for i, item in enumerate(issues):
        y = 146 + i * 74
        page.text(
            40,
            y,
            f"{item['severity'].upper()}   /   {item['section']}   /   {item['object']}",
            17,
            RED,
            "start",
            700,
        )
        page.text(40, y + 29, item["message"][:63], 16, INK, "start")
    page.save(out / "diagnostics.svg")
