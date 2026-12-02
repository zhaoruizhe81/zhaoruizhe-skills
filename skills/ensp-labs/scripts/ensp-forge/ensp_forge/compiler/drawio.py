"""拓扑图（.drawio）。

用 draw.io 原生 XML 生成，双击就能在 app.diagrams.net 或 VSCode 插件里打开继续编辑 ——
作业允许提交 Visio/draw.io 源文件，这比 eNSP 截图更耐改。

坐标直接复用规划里的 `pos`，和 .topo 保持同一套布局，
所以原理图和仿真工程的设备相对位置完全一致，答辩时两张图可以对着讲。
"""

from __future__ import annotations

from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

from ..spec.model import Planning

# 角色 → (填充色, 描边色, 形状)
STYLES = {
    "router":   ("#FFE6CC", "#D79B00", "rounded=0"),
    "switch":   ("#DAE8FC", "#6C8EBF", "rounded=0"),
    "ac":       ("#E1D5E7", "#9673A6", "rounded=0"),
    "ap":       ("#E1D5E7", "#9673A6", "ellipse"),
    "firewall": ("#F8CECC", "#B85450", "rounded=0"),
    "server":   ("#D5E8D4", "#82B366", "rounded=1"),
    "pc":       ("#F5F5F5", "#666666", "rounded=0"),
    "infra":    ("#F5F5F5", "#999999", "ellipse"),
}

ROLE_ALIAS = {
    "Server": "server", "PC": "pc", "Laptop": "pc", "Client": "pc",
    "MCS": "server", "Cloud": "infra", "HUB": "switch",
}


def write(p: Planning, path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(p), encoding="utf-8")
    return out


def render(p: Planning) -> str:
    cells: list[str] = ['        <mxCell id="0" />', '        <mxCell id="1" parent="0" />']
    ids: dict[str, str] = {}

    for i, d in enumerate(p.devices):
        cid = f"dev{i + 1}"
        ids[d.name] = cid
        kind = _kind(d.model, d.role)
        fill, stroke, shape = STYLES[kind]
        style = (
            f"{shape};whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke};"
            f"strokeWidth=2;fontSize=12;fontStyle=1;verticalAlign=middle;"
        )
        label = f"{d.name}<br><font style='font-size:9px;color:#666'>{d.model}</font>"
        cells.append(
            f'        <mxCell id="{cid}" value={quoteattr(label)} style={quoteattr(style)} '
            f'vertex="1" parent="1">'
            f'<mxGeometry x="{d.pos[0]}" y="{d.pos[1]}" width="120" height="52" as="geometry" />'
            f"</mxCell>"
        )

    for i, ln in enumerate(p.links):
        if ln.a not in ids or ln.b not in ids:
            continue
        style = ("endArrow=none;html=1;strokeWidth=2;strokeColor=#555555;"
                 "rounded=0;edgeStyle=none;")
        cells.append(
            f'        <mxCell id="lnk{i + 1}" value="" style={quoteattr(style)} '
            f'edge="1" parent="1" source="{ids[ln.a]}" target="{ids[ln.b]}">'
            f'<mxGeometry relative="1" as="geometry" />'
            f"</mxCell>"
        )

    cells.extend(_legend(p))
    body = "\n".join(cells)

    return f"""<mxfile host="app.diagrams.net" agent="ensp-forge" version="24.0.0">
  <diagram id="topology" name="网络拓扑">
    <mxGraphModel dx="1600" dy="1000" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="1654" pageHeight="1169" math="0" shadow="0">
      <root>
{body}
      </root>
    </mxGraphModel>
  </diagram>
</mxfile>
"""


def _legend(p: Planning) -> list[str]:
    """图例和标题 —— 作业明确要求「图例完整」。"""
    cells = [
        f'        <mxCell id="title" value={quoteattr(p.name)} style='
        f'{quoteattr("text;html=1;fontSize=22;fontStyle=1;align=left;verticalAlign=middle;")} '
        f'vertex="1" parent="1"><mxGeometry x="40" y="20" width="700" height="40" as="geometry" /></mxCell>',
        f'        <mxCell id="subtitle" value={quoteattr(f"场景 {p.scenario} ｜ {len(p.devices)} 台设备 ｜ {len(p.vlans)} 个 VLAN")} '
        f'style={quoteattr("text;html=1;fontSize=12;align=left;fontColor=#666666;")} '
        f'vertex="1" parent="1"><mxGeometry x="40" y="58" width="700" height="26" as="geometry" /></mxCell>',
    ]

    items = [("router", "路由器"), ("switch", "交换机"), ("server", "服务器"),
             ("pc", "终端 PC")]
    base_x, base_y = 40, 880
    cells.append(
        f'        <mxCell id="lgbox" value="图例" style='
        f'{quoteattr("rounded=0;whiteSpace=wrap;html=1;fillColor=#FFFFFF;strokeColor=#999999;align=left;verticalAlign=top;fontStyle=1;spacing=8;")} '
        f'vertex="1" parent="1"><mxGeometry x="{base_x}" y="{base_y}" width="260" height="{40 + len(items) * 36}" as="geometry" /></mxCell>'
    )
    for i, (kind, text) in enumerate(items):
        fill, stroke, shape = STYLES[kind]
        y = base_y + 36 + i * 36
        cells.append(
            f'        <mxCell id="lgs{i}" value="" style='
            f'{quoteattr(f"{shape};fillColor={fill};strokeColor={stroke};strokeWidth=2;")} '
            f'vertex="1" parent="1"><mxGeometry x="{base_x + 16}" y="{y}" width="42" height="22" as="geometry" /></mxCell>'
        )
        cells.append(
            f'        <mxCell id="lgt{i}" value={quoteattr(text)} style='
            f'{quoteattr("text;html=1;fontSize=12;align=left;verticalAlign=middle;")} '
            f'vertex="1" parent="1"><mxGeometry x="{base_x + 68}" y="{y}" width="160" height="22" as="geometry" /></mxCell>'
        )
    return cells


def _kind(model: str, role: str) -> str:
    if model in ROLE_ALIAS:
        return ROLE_ALIAS[model]
    if model.startswith("AR") or model in ("Router", "NE40E"):
        return "router"
    if model.startswith("S") or model.startswith("CE"):
        return "switch"
    if model.startswith("USG"):
        return "firewall"
    if model.startswith("AC"):
        return "ac"
    if model.startswith("AP"):
        return "ap"
    return "pc"
