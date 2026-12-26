"""把规划文件画成拓扑图 PNG（matplotlib，不依赖 drawio）。

布局直接用规划里的 pos（和 .topo / .drawio 同一套坐标），所以三张图长一样。
图标按机型类别画：路由器（圆+交叉箭头）、交换机（矩形+双向箭头）、AC、AP、
PC、服务器。链路标注两端端口，接入链路标 VLAN，三层互联标网段。

用法：python3 -m ensp_forge.compiler.topo_png <plan.json> <out.png>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle, Wedge  # noqa: E402
from matplotlib.colors import to_rgba  # noqa: E402

from ..lib.models import get_spec  # noqa: E402
from ..spec.model import Planning  # noqa: E402

FONT_CANDIDATES = ["Source Han Sans CN", "Microsoft YaHei", "SimHei", "Heiti SC", "PingFang SC", "Noto Sans CJK SC"]

SITE_COLORS = {
    "HQ": ("#FFF7E6", "#F0B27A"),
    "BR1": ("#EAF7EE", "#7DCEA0"),
    "BR2": ("#EAF2FB", "#7FB3D5"),
    "BR3": ("#F5EAF8", "#C39BD3"),
    "": ("#F4F4F4", "#B3B3B3"),        # 公网
}
CATEGORY_FILL = {
    "router": "#FDEBD0",
    "switch": "#D6EAF8",
    "ac": "#E8DAEF",
    "ap": "#FADBD8",
    "terminal": "#EAFAF1",
    "server": "#F2F3F4",
}


def _setup_font() -> None:
    from matplotlib import font_manager

    names = {f.name for f in font_manager.fontManager.ttflist}
    for n in FONT_CANDIDATES:
        if n in names:
            plt.rcParams["font.family"] = n
            break
    plt.rcParams["axes.unicode_minus"] = False


def _short_port(port: str) -> str:
    return (port.replace("GigabitEthernet", "GE").replace("Ethernet", "Eth")
            .replace("FastEthernet", "FE").replace("GigabitEthernet", "GE"))


def _router(ax, x, y, s: float, fill: str) -> None:
    ax.add_patch(Circle((x, y), s * 0.5, fc=fill, ec="#1F618D", lw=1.8, zorder=5))
    d = s * 0.33
    for dx, dy in ((1, 1), (1, -1)):
        ax.add_patch(FancyArrowPatch((x - dx * d, y - dy * d), (x + dx * d, y + dy * d),
                                     arrowstyle="<|-|>", mutation_scale=10, lw=1.4,
                                     color="#1F618D", zorder=6))


def _switch(ax, x, y, s: float, fill: str, l3: bool) -> None:
    w, h = s * 1.15, s * 0.55
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=2",
                                fc=fill, ec="#1F618D", lw=1.8, zorder=5))
    if l3:  # 四向箭头 = 三层交换机
        for dy in (0.16, -0.16):
            ax.add_patch(FancyArrowPatch((x - w * 0.35, y + dy * s), (x + w * 0.35, y + dy * s),
                                         arrowstyle="<|-|>", mutation_scale=9, lw=1.2, color="#1F618D", zorder=6))
    else:
        ax.add_patch(FancyArrowPatch((x - w * 0.35, y + 0.12 * s), (x + w * 0.35, y + 0.12 * s),
                                     arrowstyle="->", mutation_scale=9, lw=1.2, color="#1F618D", zorder=6))
        ax.add_patch(FancyArrowPatch((x + w * 0.35, y - 0.12 * s), (x - w * 0.35, y - 0.12 * s),
                                     arrowstyle="->", mutation_scale=9, lw=1.2, color="#1F618D", zorder=6))


def _pc(ax, x, y, s: float, fill: str) -> None:
    w, h = s * 0.9, s * 0.62
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h * 0.15), w, h, boxstyle="round,pad=0.02,rounding_size=1.5",
                                fc=fill, ec="#1F618D", lw=1.5, zorder=5))
    ax.add_patch(Rectangle((x - s * 0.06, y - h * 0.45), s * 0.12, s * 0.3, fc="#1F618D", zorder=5))
    ax.add_patch(Rectangle((x - s * 0.22, y - h * 0.5), s * 0.44, s * 0.06, fc="#1F618D", zorder=5))


def _server(ax, x, y, s: float, fill: str) -> None:
    w, h = s * 0.7, s * 0.95
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=1.5",
                                fc=fill, ec="#566573", lw=1.6, zorder=5))
    for i in range(3):
        ax.add_patch(Rectangle((x - w * 0.32, y + h * 0.22 - i * h * 0.2), w * 0.64, h * 0.08,
                               fc="#566573", zorder=6))


def _ap(ax, x, y, s: float, fill: str) -> None:
    ax.add_patch(Circle((x, y), s * 0.22, fc=fill, ec="#C0392B", lw=1.6, zorder=5))
    for r in (0.34, 0.46):
        ax.add_patch(Wedge((x, y), s * r, 35, 145, width=s * 0.06, fc="#C0392B", ec="none", zorder=5))


def _ac(ax, x, y, s: float, fill: str) -> None:
    w, h = s * 1.0, s * 0.6
    ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=3",
                                fc=fill, ec="#6C3483", lw=1.8, zorder=5))
    ax.text(x, y, "AC", ha="center", va="center", fontsize=9, fontweight="bold", color="#6C3483", zorder=6)


def _draw_device(ax, d, X, Y, s: float) -> None:
    spec = get_spec(d.model)
    cat = spec.category
    fill = CATEGORY_FILL.get(cat, "#EEEEEE")
    if cat == "router":
        _router(ax, X, Y, s, fill)
    elif cat == "switch":
        _switch(ax, X, Y, s, fill, l3=bool(d.svis))
    elif cat == "ac":
        _ac(ax, X, Y, s, fill)
    elif cat == "ap":
        _ap(ax, X, Y, s, fill)
    elif d.model == "Server":
        _server(ax, X, Y, s, fill)
    else:
        _pc(ax, X, Y, s, fill)
    ax.text(X, Y - s * 0.72, d.name, ha="center", va="top", fontsize=8.5, fontweight="bold", zorder=7)
    if d.model not in ("PC", "Server"):
        ax.text(X, Y - s * 0.72 - 11, d.model, ha="center", va="top", fontsize=7, color="#666", zorder=7)


def _port_map(d) -> dict[str, object]:
    return {p.port: p for p in d.ports}


def render(p: Planning, out: Path, *, dpi: int = 170, title: str | None = None) -> Path:
    _setup_font()
    devs = {d.name: d for d in p.devices}
    xs = [d.pos[0] for d in p.devices]
    ys = [d.pos[1] for d in p.devices]
    pad = 120
    x0, x1 = min(xs) - pad, max(xs) + pad
    # 顶部 pad 给公网框，底部多留 60 给图例（否则图例压在站点色块上）
    y0, y1 = min(ys) - pad + 20, max(ys) + pad + 80
    W, H = 19.0, 11.6
    fig = plt.figure(figsize=(W, H), dpi=dpi)
    # 顶部 7% 留给标题 + 副标题，底部留图例
    ax = fig.add_axes([0, 0.045, 1, 0.90])
    ax.set_xlim(x0, x1)
    # 规划里的 y 向下增长（屏幕坐标），画布翻过来
    ax.set_ylim(y1, y0)
    ax.axis("off")

    # 站点底色：填充半透明、边框不透明。相邻站点的 x 范围若有交叠，
    # 以两者交叠段的中点为界，避免一个分店的色块压到另一个分店的设备上。
    # 公网与总店在 ISP 下方的交叠是几何事实（HQ-AC 与 WAN-SW 几乎同列），
    # 两边都半透明、边框都保留即可。
    boxes: list[tuple] = []
    for site in list(p.sites) + [None]:
        code = site.code if site else ""
        members = [d for d in p.devices if (d.site or "") == code]
        if not members:
            continue
        mx = [d.pos[0] for d in members]
        my = [d.pos[1] for d in members]
        boxes.append([site, code, min(mx) - 85, max(mx) + 85, min(my) - 60,
                      max(my) + (50 if site is None else 85)])
    named = sorted((b for b in boxes if b[1]), key=lambda b: b[2])
    for i in range(len(named) - 1):
        cur, nxt = named[i], named[i + 1]
        if cur[3] > nxt[2]:
            mid = (cur[3] + nxt[2]) / 2
            cur[3] = nxt[2] = mid
    for site, code, bx0, bx1, by0, by1 in sorted(boxes, key=lambda b: 0 if b[1] == "" else 1):
        fc, ec = SITE_COLORS.get(code, SITE_COLORS[""])
        ax.add_patch(FancyBboxPatch((bx0, by0), bx1 - bx0, by1 - by0,
                                    boxstyle="round,pad=0,rounding_size=14",
                                    fc=to_rgba(fc, 0.55), ec=ec, lw=1.5, ls="--",
                                    zorder=1.0 if site is None else 1.5))
        label = site.name if site else "公网 / 运营商"
        # 标签放左下角：左上角会被 WAN-SW → 分店 AR 的斜线及其端口标签压住
        ax.text(bx0 + 10, by1 - 8, label, ha="left", va="bottom", fontsize=11, fontweight="bold",
                color=ec if code else "#7F8C8D", zorder=2)

    # 链路
    for lk in p.links:
        a, b = devs[lk.a], devs[lk.b]
        pa, pb = _port_map(a).get(lk.a_port), _port_map(b).get(lk.b_port)
        xa, ya = a.pos
        xb, yb = b.pos
        trunk = (pa and pa.type == "trunk") or (pb and pb.type == "trunk")
        routed = (pa and pa.type == "routed") or (pb and pb.type == "routed")
        color = "#566573" if (trunk or routed) else "#85929E"
        lw = 2.0 if (trunk or routed) else 1.3
        ax.plot([xa, xb], [ya, yb], color=color, lw=lw, zorder=3, solid_capstyle="round")
        # 端口标签：沿链路方向偏移，离本端 24%。只有「短且水平」的链路
        # 两端标签会迎面相遇，才把一端挪到线下；竖直链路的下端标签挪到线下
        # 会压在设备名上，所以不动
        L = ((xb - xa) ** 2 + (yb - ya) ** 2) ** 0.5
        short = L < 180 and abs(yb - ya) < 1e-6
        for i, (x, y, port, other) in enumerate(((xa, ya, lk.a_port, (xb, yb)), (xb, yb, lk.b_port, (xa, ya)))):
            if port in ("", None):
                continue
            dx, dy = other[0] - x, other[1] - y
            dist = (dx * dx + dy * dy) ** 0.5 or 1
            ox, oy = x + dx * 0.24, y + dy * 0.24
            below = short and i == 1
            ax.text(ox, oy - 6 if not below else oy + 6, _short_port(port), ha="center",
                    va="top" if below else "bottom", fontsize=6.3,
                    color="#34495E", zorder=8,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
        # 中点标注：接入链路标 VLAN，三层互联标网段
        mx, my = (xa + xb) / 2, (ya + yb) / 2
        note = ""
        for pt in (pa, pb):
            if pt and pt.type == "access" and pt.vlan:
                note = f"VLAN {pt.vlan}"
            elif pt and pt.type == "routed" and pt.ip:
                note = pt.ip
        if trunk:
            allow = (pa.allow if pa and pa.allow else (pb.allow if pb else []))
            note = "Trunk " + " ".join(str(v) for v in allow) if allow else "Trunk"
        if note:
            # 端口标签在线的上方，中点标注挪到线的下侧（沿法线方向），
            # 竖直链路则放到右侧，避免两者叠在一起
            dx, dy = xb - xa, yb - ya
            dist = (dx * dx + dy * dy) ** 0.5 or 1
            nx, ny = -dy / dist, dx / dist
            if ny > 0 or (abs(ny) < 1e-6 and nx < 0):
                nx, ny = -nx, -ny
            vertical = abs(dx) < 1e-6
            off = 10 if vertical else 16
            ha = "left" if vertical else "center"
            ax.text(mx + nx * off, my + ny * off, note, ha=ha, va="center", fontsize=6.3,
                    color="#7B241C" if note.startswith("VLAN") else "#1A5276",
                    zorder=8, bbox=dict(boxstyle="round,pad=0.2", fc="white", ec="#D5D8DC", lw=0.5, alpha=0.95))

    # 设备
    s = 34.0
    for d in p.devices:
        _draw_device(ax, d, d.pos[0], d.pos[1], s)

    # 标题：用 figure 坐标，不受 axes 裁剪
    fig.text(0.5, 0.985, title or f"{p.name} — 网络拓扑图", ha="center", va="top",
             fontsize=17, fontweight="bold")
    sub = (f"{len(p.devices)} 台设备 / {len(p.links)} 条链路 / "
           f"{len(p.vlans)} 个 VLAN / 单区域 OSPF / 出口 NAT / DHCP / ACL / AC+AP / IPv6 双栈 / Telnet")
    fig.text(0.5, 0.955, sub, ha="center", va="top", fontsize=9.5, color="#555")

    # 图例：放在最底部，站点色块下沿（max y + 85）再往下 35 个单位
    lx, ly = x0 + 95, y1 - 35
    items = [("router", "路由器"), ("switch", "交换机"), ("ac", "无线控制器"), ("ap", "无线 AP"), ("pc", "PC 终端"), ("server", "服务器")]
    for i, (kind, label) in enumerate(items):
        x = lx + i * 150
        if kind == "router":
            _router(ax, x, ly, 26, CATEGORY_FILL[kind])
        elif kind == "switch":
            _switch(ax, x, ly, 26, CATEGORY_FILL[kind], l3=False)
        elif kind == "ac":
            _ac(ax, x, ly, 24, CATEGORY_FILL[kind])
        elif kind == "ap":
            _ap(ax, x, ly, 26, CATEGORY_FILL[kind])
        elif kind == "server":
            _server(ax, x, ly, 24, CATEGORY_FILL[kind])
        else:
            _pc(ax, x, ly, 26, CATEGORY_FILL["terminal"])
        ax.text(x + 24, ly, label, fontsize=8.5, va="center", ha="left")
    ax.text(lx + 6 * 150, ly, "粗线 = Trunk / 三层互联    细线 = 接入（标 VLAN）", fontsize=8.5, va="center", ha="left", color="#555")

    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)
    return out


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    if len(argv) < 2:
        print(__doc__)
        return 2
    p = Planning.parse(json.loads(Path(argv[0]).read_text(encoding="utf-8")))
    out = render(p, Path(argv[1]))
    print(f"-> {out} ({out.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
