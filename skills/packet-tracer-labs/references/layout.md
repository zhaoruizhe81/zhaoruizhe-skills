# 逻辑布局和拓扑预览

`layout` 重排逻辑视图，`layout --check` 检查当前坐标，`render` 按当前坐标输出 SVG 或 PNG。在仓库根目录运行下列命令。命令行会保护已有输出文件，复跑时指定新文件名。

```bash
PYTHONPATH=scripts python3 -m pkt_compose layout examples/basic-lan/plan.json --check
PYTHONPATH=scripts python3 -m pkt_compose layout examples/basic-lan/plan.json --style star -o out/star.json
PYTHONPATH=scripts python3 -m pkt_compose render out/star.json -o out/star.png
PYTHONPATH=scripts python3 -m pkt_compose render examples/wan/plan.json -o out/wan.svg
PYTHONPATH=scripts python3 -m pkt_compose render examples/campus/plan.json -o out/campus.png
```

## 选择布局

| `layout` 值 | 排列方式 | 示例 |
| --- | --- | --- |
| `layered` | 从路由器或交换机出发，按跳数向右展开，独立连通分量分行 | [四设备 DHCP 局域网](../examples/basic-lan/plan.json) |
| `star` | 连接邻居最多的设备居中，两侧沿弧线散开，下游设备跟随上游所在侧 | [四设备 DHCP 局域网](../examples/basic-lan/plan.json) |
| `sites` | 按设备 `site` 分区，跨站网关朝向相邻站点 | [双站点串口互联](../examples/wan/plan.json) |
| `vlan` | 按设备 `vlan` 整数分区，未标记的设备组成共享区 | [三部门校园网](../examples/campus/plan.json) |

在设备上同时设置 `"locked": true`、`x` 和 `y` 可锁定设备中心。解锁后重排会重新计算该设备的位置。已有注释以左上角为锚点，保留原坐标和多行 `text`。例如 `{"x":180,"y":60,"text":"总部广域网\n时钟源 R1"}` 可作为顶层 `notes` 数组中的一项。分区依据设备字段，不从接口配置推断 VLAN 归属。设备没有分区字段时按普通分层排列。

## 看懂预览和诊断

设备名称下方显示型号，有地址的终端同时显示 IPv4、DHCP 或仅有的 IPv6。铜缆实线表示直通，虚线表示交叉，棕色折线表示串口。`DCE` 标在提供时钟的一端。`Fa`、`Gi`、`Et`、`Te`、`Se` 分别代表 FastEthernet、GigabitEthernet、Ethernet、TenGigabitEthernet 和 Serial。SVG 的 `desc` 保留各链路 ID 与完整端口名。预览只绘制规划里的接线，图例、分区底色和端口文字仅供预览使用。链路通断仍需看 PT 端口三角和实际测试结果。

查看返回的 `diagnostics` 数组。每个警告包含 `code`、`severity`、`ids` 和 `message`，`ids` 指向相关设备、链路或 `notes[i]`。几何检查会保留锁定位置，即使锁定位置冲突。

| `code` | 含义与处理 |
| --- | --- |
| `device-overlap` | 图标相交，移动或解锁其中一台设备 |
| `link-crossing` / `link-overlap` | 线段内部相交或共线重叠，尝试交换同层设备的顺序 |
| `link-through-device` | 链路经过无关设备，调整中间设备的位置 |
| `label-overlap` | 名称、型号、地址、端口文字或注释与文字、图标或线段重叠 |
| `port-obscured` | 名称或型号可能遮住 PT 端口三角，优先拉开两端的水平距离 |
| `out-of-bounds` | 图标、文字或注释超出预计的 1895 × 690 可见区域 |

可见区域按 [截图验收说明](verification.md) 中 1920 × 1080 窗口、100% 缩放时的截图裁剪尺寸估算。端口三角按 PT 8.2.0 样图估计在距设备中心约 37 像素处。检查使用直线中心线和保守字宽，密集端口、锁定位置、字体、缩放或 PT 版本变化仍可能引起遮挡。预览自动适配内容，超出可见区域的对象也会保留。PNG 单边上限 16384 像素，总面积上限 1000 万像素，以限制双倍采样的内存用量。更大跨度可导出 SVG。

PNG 依次尝试本机中日韩字体，可用 `PKT_COMPOSE_FONT` 指定含简体中文字形的字体文件。缺字库时会给出 `render.font` 错误。SVG 使用可检索文字，显示效果取决于查看端字体。

## Python 接口和定向复验

`pkt_compose.layout.arrange(plan, style)` 返回深拷贝，只更新 `layout` 和未锁定设备的 `x`、`y`。`check(plan)` 返回警告列表。`render(plan, path)` 返回 `path`、`format`、`width`、`height`、`diagnostics`。传入 `plan.expand` 展开的规划或原生导入结果，确保实际线型与端口已确定。以下命令可复查四种布局、锁定坐标、故障反例、中文多站点和两种预览格式。

```bash
python3 -m pytest -q scripts/test_layout.py
PYTHONPATH=scripts python3 -c 'from pkt_compose import layout, plan
from test_layout import two_sites
p = plan.expand(two_sites())
for ext in ("svg", "png"):
    print(layout.render(p, "out/compose/layout-review/branch-wan." + ext))'
```

2026-12-26 在 Windows PT 8.2.0.0162 上实测 [WIC-1ENET 与 WIC-2T 样例](../examples/serial/plan.json)。首次打开及保存重开后，原生注释 `LAN 192.168.80.0/24 | PPP 10.0.0.0/30` 均可见。回存件的 `PHYSICALWORKSPACE/NOTES/NOTE` 文本和坐标与规划一致。两次截图均检出四个绿色端点，串口红色折线未计为端口故障。9.0.1 尚未实机复验。
