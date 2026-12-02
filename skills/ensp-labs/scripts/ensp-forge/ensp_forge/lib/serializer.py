"""`.topo` XML 序列化器。

只做一件事：把内存里的拓扑写成 eNSP 能打开的 XML。不含任何规划语义。

格式要点（每条都对应过一次白屏或丢线）：

- 子节点顺序固定 `devices → lines → shapes → txttips`，空元素自闭合
- `edit_left = cx + 27`、`edit_top = cy + 54` 是派生值，写成常数会让工程损坏
- 连线锚点必须落在图标的真实包围盒上：横向 `cx-16.2` 到 `cx+70.2`，
  纵向中心是 `cy+27` 而非 `cy+43`。锚点漂出图标后 eNSP 会整块丢弃
  `<lines>`，表现同样是"白屏无报错"
- `srcIndex`/`tarIndex` 是扁平索引，由 `models.index_of` 换算
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from xml.sax.saxutils import escape, quoteattr

from .models import get_spec

# 图标包围盒相对 (cx, cy) 的偏移，取自 eNSP 原生样例全部线锚点统计
ICON_LEFT = -16.2
ICON_RIGHT = 70.2
ICON_CENTER_Y = 27.0

EDIT_LEFT_OFFSET = 27
EDIT_TOP_OFFSET = 54


def stable_dev_id(namespace: str, name: str) -> str:
    """规划名 + 设备名 → 确定性的设备 UUID。

    eNSP 用这个 UUID 当目录名存每台设备的 vrpcfg.zip / flash.efz。
    每次生成用随机 uuid4 会让重新生成一次就丢光全部已保存配置，
    所以 build() 一律走这里；直接构造 TopoDevice 不传 id 才退回随机。"""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"ensp-forge/{namespace}/{name}")).upper()


@dataclass(frozen=True)
class RenderOptions:
    """影响字节输出的开关。两种写法都在各自作者机器上跑通过，
    装好 eNSP 后先试默认值，打不开再逐项切换。"""

    version: str = "1.2.00.390"
    newline: str = "\r\n"
    include_system_mac: bool = False   # dsh-ensp 实测原生文件多数不含
    include_poe: bool = False          # 无线/云设备才需要
    bootmode: int = 0                  # 0=已配置, 1=首次启动


@dataclass
class TopoDevice:
    name: str
    model: str
    x: float
    y: float
    dev_id: str = ""
    com_port: int = 0
    settings: str = ""
    system_mac: str = ""
    bootmode: int | None = None

    def __post_init__(self) -> None:
        if not self.dev_id:
            self.dev_id = str(uuid.uuid4()).upper()

    @property
    def spec(self):
        return get_spec(self.model)


@dataclass
class TopoLink:
    src: str            # 设备名
    src_port: str       # VRP 接口名
    dst: str
    dst_port: str
    media: str = "Copper"   # Copper | Serial | Fiber


@dataclass
class Topo:
    devices: list[TopoDevice] = field(default_factory=list)
    links: list[TopoLink] = field(default_factory=list)
    title: str = ""

    def by_name(self, name: str) -> TopoDevice:
        for d in self.devices:
            if d.name == name:
                return d
        raise KeyError(f"拓扑中没有设备 {name!r}")


def _attrs(pairs: list[tuple[str, object]], nl: str) -> str:
    return " ".join(f"{k}={quoteattr(str(v))}" for k, v in pairs)


def _render_device(d: TopoDevice, opt: RenderOptions) -> str:
    spec = d.spec
    boot = opt.bootmode if d.bootmode is None else d.bootmode

    head: list[tuple[str, object]] = [("id", d.dev_id), ("name", d.name)]
    if opt.include_poe:
        head.append(("poe", 0))
    head.append(("model", d.model))
    head.append(("settings", d.settings))
    if opt.include_system_mac:
        head.append(("system_mac", d.system_mac))
    head.append(("com_port", d.com_port))
    head.append(("bootmode", boot))
    head.append(("cx", f"{d.x:.6f}"))
    head.append(("cy", f"{d.y:.6f}"))
    head.append(("edit_left", int(d.x + EDIT_LEFT_OFFSET)))
    head.append(("edit_top", int(d.y + EDIT_TOP_OFFSET)))

    lines = [f"        <dev {_attrs(head, opt.newline)}>"]
    lines.append('            <slot number="slot17" isMainBoard="1">')
    for g in spec.groups:
        lines.append(
            f'                <interface sztype="{g.sztype}" '
            f'interfacename="{g.name}" count="{g.count}" />'
        )
    if spec.model == "Cloud":
        lines.extend(_cloud_interface_maps(spec))
    lines.append("            </slot>")
    lines.append("        </dev>")
    return opt.newline.join(lines)


def _cloud_interface_maps(spec) -> list[str]:
    """Cloud 需要 N*(N-1) 条 interfaceMap 才能在所有端口间转发。"""
    n = sum(g.count for g in spec.groups if g.name == "Ethernet")
    if n < 2:
        return []
    out = []
    for src in range(1, n + 1):
        for dst in range(1, n + 1):
            if src == dst:
                continue
            out.append(
                f'                <interfaceMap sztype="Ethernet" interfacename="Ethernet" '
                f'displayNo="{src}" remoteDisplayNo="{dst}" adapterUid="" isOpen="0" '
                f'udpPort="0" peerIPAdd="0.0.0.0" peerIP="0" peerPort="0" />'
            )
    return out


def _render_link(link: TopoLink, topo: Topo, opt: RenderOptions) -> str:
    from .models import index_of

    src = topo.by_name(link.src)
    dst = topo.by_name(link.dst)

    si = index_of(src.model, link.src_port)
    if si is None:
        raise ValueError(f"{src.name}({src.model}) 上没有接口 {link.src_port}")
    di = index_of(dst.model, link.dst_port)
    if di is None:
        raise ValueError(f"{dst.name}({dst.model}) 上没有接口 {link.dst_port}")

    # 锚点贴在对方面向的那一侧，纵向取图标真实中心
    sx, sy = src.x + ICON_RIGHT, src.y + ICON_CENTER_Y
    tx, ty = dst.x + ICON_LEFT, dst.y + ICON_CENTER_Y

    pair = (
        f'            <interfacePair lineName="{link.media}" '
        f'srcIndex="{si}" srcBoundRectIsMoved="0" '
        f'srcBoundRect_X="{sx:.6f}" srcBoundRect_Y="{sy:.6f}" '
        f'srcOffset_X="0.000000" srcOffset_Y="0.000000" '
        f'tarIndex="{di}" tarBoundRectIsMoved="0" '
        f'tarBoundRect_X="{tx:.6f}" tarBoundRect_Y="{ty:.6f}" '
        f'tarOffset_X="0.000000" tarOffset_Y="0.000000" />'
    )
    return (
        f'        <line srcDeviceID="{src.dev_id}" destDeviceID="{dst.dev_id}">'
        f"{opt.newline}{pair}{opt.newline}        </line>"
    )


def render(topo: Topo, opt: RenderOptions | None = None) -> str:
    """生成完整 .topo 文本（含 XML 声明）。"""
    opt = opt or RenderOptions()
    nl = opt.newline

    parts = [
        f'<?xml version="1.0" encoding="UNICODE" ?>{nl}',
        f'<topo version="{opt.version}">{nl}',
        f"    <devices>{nl}",
        *(f"{_render_device(d, opt)}{nl}" for d in topo.devices),
        f"    </devices>{nl}",
        f"    <lines>{nl}",
        *(f"{_render_link(ln, topo, opt)}{nl}" for ln in topo.links),
        f"    </lines>{nl}",
        f"    <shapes />{nl}",
        f"    <txttips />{nl}",
        "</topo>",
    ]
    return "".join(parts)


def save(topo: Topo, path: str, opt: RenderOptions | None = None) -> str:
    """写盘。UTF-8 无 BOM —— XML 声明里那个 `UNICODE` 是 eNSP 的历史遗留，
    实际编码是 UTF-8，按声明去解码会失败。"""
    text = render(topo, opt)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
    return path
