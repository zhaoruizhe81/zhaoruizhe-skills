---
name: packet-tracer-labs
description: 读取、改写、生成并验证 Cisco Packet Tracer 的 .pkt 实验拓扑文件，不需要手工在图形界面拖设备。用于这些场景：要做网络实验的 pkt（交换机/路由器/PC/服务器拓扑）、要改已有 pkt 的设备名或配置或 IP、要把实验拓扑交付给学生或客户、pkt 里的端口起不来或 ping 不通、要把 pkt 转成拓扑图、要批量生成同类实验文件。
---

# Packet Tracer 实验文件工程

`.pkt` 是加密容器 + 未公开 XML。容器早被逆向，正确做法不是"打开 PT 手点"，
而是**把 pkt 当结构化数据改，再回 PT 验收**。

本技能提供三层：`pkt_surgery.py`（改）、`pkt_lint.py`（读回与自检）、
验收链（结构 → 加载 → 语义 → 运行时）。

## 0. 先选路线

| 情况 | 路线 |
|---|---|
| 目标版本 6.x / 7.x，或已有同类实验文件 | **手术式修改**（推荐）：拿原生 pkt 当底稿，只改差异 |
| 目标版本 8.x / 9.x，且能接受库默认模板 | **从零生成**：`Lab()` + `add_device()` |
| 只调版式、位置、配色 | `move()` 改坐标 |

版式差异是硬约束：库内置模板来自 9.0.1，直接生成的文件在 6.2 里可能打不开（缺 `UUID_STR` 等）。
**能手术就不要从零建。**

## 1. 环境

```bash
python3 -m venv .venv && .venv/bin/pip install packet-tracer-pkt-format
```

CLI 与库：

```bash
pkt info lab.pkt                    # 版本、加密、XML 大小
pkt unpack lab.pkt -o out/lab       # XML + configs/ + topology.json/dot
pkt export lab.pkt --format graphviz -o out/lab.dot
```

`tools/` 里那 27 个脚本（审计、验收、评分）**不在 pip 包里**，要用得 clone 仓库：

```bash
git clone --depth 1 https://github.com/aacanadaa/packet-tracer-pkt-format /tmp/pktlib
```

## 2. 第一步永远是看清楚现状

```bash
python3 scripts/pkt_lint.py check  source.pkt      # 结构有没有硬伤
python3 scripts/pkt_lint.py dump   source.pkt      # 设备/端口/配置/链路的完整 IR
python3 scripts/pkt_lint.py configs source.pkt -o out/cfgs   # 每台设备的 running-config
```

`check` 会直接告诉你这份文件拿去 PT 会不会翻车：

```
FAIL  lab.pkt
  7 devices, 5 cables, 1 errors, 2 warnings
  [E] dangling-endpoint     cable#0  endpoint 'save-ref-id:999' matches no device
  [W] no-interface-block    R1 GigabitEthernet0/0
      cable terminates on a port the running-config never configures
  [W] speed-duplex-preset   R1  'duplex full' forces the port down/down
```

退出码 0 = 干净，1 = 有 E（或 `--strict` 下有任何 W）。可以当 build gate 用。

## 3. 手术式修改（主路线）

```python
import sys; sys.path.insert(0, "scripts")
import pkt_surgery as P

c   = P.load("source.pkt")          # 底稿：同版本的某个原生 pkt
xml = c.xml                          # bytes

P.devices(xml)                      # index / name / model / save_ref_id
links = P.dump_links(xml)           # 现有链路整体导出，保留 mem 地址

xml = P.delete_device(xml, "Router0")                 # 删设备（自动清理物理 NODE）
xml = P.rename_device(xml, "Switch0", "SW1")          # 改名（同步 PHYSICAL + 物理节点）
xml = P.set_running_config(xml, "SW1", [...])         # 整份 RUNNINGCONFIG，含 sync_startup
xml = P.set_port_ip(xml, "PC1", "172.16.0.2", "255.255.0.0", "172.16.0.254")
xml = P.set_links(xml, edited_links)                  # 改完设备再重排链路
xml = P.move(xml, {"SW1": (960, 412), "PC1": (560, 417)})

P.save(xml, "out/实验六.pkt", c)
```

执行顺序很重要：**删/改设备 → 重排 LINKS → 调坐标 → 保存**。
链路的 `FROM`/`TO` 是设备引用，删过设备就必须重建，否则线会连到别的设备上。

`set_running_config` 收纯命令行列表，不带提示符，`!` 分隔符自己写：

```python
["!", "hostname SW1", "!", "enable secret 123", "!",
 "interface Vlan1", " ip address 172.16.0.1 255.255.0.0", "!",
 "ip default-gateway 172.16.0.254", "!",
 "line vty 0 4", " password cisco123", " login", "!", "end"]
```

**不要**预置 `duplex full` / `speed 100`——PT 里会让该端口直接 `down/down`（`pkt_lint` 会报 `speed-duplex-preset`）。

## 4. 从零生成（8.x / 9.x）

```python
from pkt_core import Lab
lab = Lab(); lab.prune_seed_devices()
sw = lab.add_device("2950-24", "SW1", 500, 300, ios_config=["hostname SW1", ...])
pc = lab.add_device("PC-PT", "PC1", 300, 300, pc_ip=("192.168.1.2", "255.255.255.0", "192.168.1.1"))
lab.link(sw, "FastEthernet0/1", pc, "FastEthernet0", kind="copper")
lab.save("out/lab.pkt")
```

已知问题：`link()` **只画线不配接口**，一次构建能造出 87 个端口没一个能 up。
生成完必须补 `interface` 块，或用 `tools/lab_api.py` 的 `ios_config=` 一次配好。

## 5. 四条加载硬 gate（缺一条 PT 就打不开）

1. 设备 `<SAVE_REF_ID>` 全局唯一（9.x 的链路靠它解析设备）；
2. 每个端口的 `MACADDRESS` / `BIA` 唯一（克隆模板会重复）；
3. 有合法 `<PHYSICALWORKSPACE>` 场景放置；
4. 链路 `<FROM>`/`<TO>` 能匹配到设备，`<PORT>` 是该设备真实存在的接口。

第 4 条最致命：**一条坏端口名不是废一根线，是整份文件打不开**，
PT 只报 `Incompatible File`，不报哪台设备。定位用二分删线，不要猜。

## 6. 验收：四层，能过就别加码

| 层 | 手段 | 频率 |
|---|---|---|
| L0 结构 | `pkt_lint.py check` | 每次 save 后 |
| L1 加载 | PT 打开，标题不出现 `Incompatible File` | 每次交付前 |
| L2 语义 | `pkt_lint.py configs` + diff / `dump` 前后对比 | 改配置后 |
| L3 运行时 | 端口全 `up/up`、ping 通、截图 | 交付验收 |

L1 的判定**只认窗口标题**，不要用截图 OCR（弹框可能晚于截图）。
L3 的坐标、粘贴方式、截图要求见 `references/pt-gui-automation.md`。

## 7. 故障对照表

| 现象 | 原因 | 处理 |
|---|---|---|
| 某端口 `down/down`，同交换机其他口正常 | 配置里预置了 `duplex full` + `speed 100` | `no speed` / `no duplex`，并从预置配置里删掉 |
| 整个文件打不开 / 报 `Incompatible File` | 版本不匹配（9.0.1 模板生成 6.x），或某个端口名不存在 | 换同版本底稿；用 `pt_bisect` 二分删线定位坏端口 |
| 端口接了线但完全不 up | running-config 里没有对应 `interface` 块 | `pkt_lint` 的 `no-interface-block`；补配置或用 `rlink()` |
| 链路 up 但不转发 | 一端 trunk、另一端异 VLAN access；或同口 routed+trunk | `trunk-facing-access` / `routed-and-trunk` |
| `pkt export` 的图上没有连线 | FROM/TO 与 `SAVE_REF_ID` 对不上，或 mem 地址是编的 | 用 `dump_links()` 取原值再改 |
| 打开后 PT 报结构错误 / 物理视图异常 | 删设备时漏删物理工作区 NODE 叶节点 | 用 `delete_device()`，它同时清理 |
| 设备开机是关的 | `<POWER>` 非 true | 改 XML 或改模板 |
| 终端有 IP 但不通 | `<PORT_GATEWAY>` 与 `<GATEWAY>` 两处不一致，或网关不在网段 | `set_port_ip()` 同时写两处；`pkt_lint` 会验网段 |
| 配置写了但打开是空的 | 只改 `RUNNINGCONFIG`，`STARTUPCONFIG` 没同步 | `set_running_config(..., sync_startup=True)` |

## 8. 交付

一份实验通常交三样：`.pkt` 本体、规范示意图（白底矢量，标端口）、PT 实测截图
（链路全绿、标题栏带文件名）。出图方式见 `references/pt-gui-automation.md` 第 7 节。

## 参考索引

| 文件 | 内容 |
|---|---|
| `references/xml-structure.md` | 容器层、DEVICE 块、`save-ref-id`、LINKS（含 6.x vs 9.x 差异）、物理工作区 |
| `references/verification.md` | 四层验收、门禁链、库的 `audit_links`/`audit_ios_commands`/`pt_accept`/`pt_runtime_verify` |
| `references/opensource.md` | 四个开源项目的能力边界、`tools/` 27 个脚本清单、选型建议 |
| `references/pt-gui-automation.md` | PT GUI 自动化：坐标、粘贴、密码、截图 |

`scripts/`：

| 文件 | 作用 |
|---|---|
| `pkt_surgery.py` | 手术式改写（设备/配置/IP/链路/坐标），bytes 正则实现，零额外依赖 |
| `pkt_lint.py` | `check` 结构自检、`dump` 结构化 IR、`configs` 读回 running-config |
| `recv_server.py` | 接收文件的小服务（跨机传输用） |
