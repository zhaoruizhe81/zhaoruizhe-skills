---
name: packet-compose
description: 用 pkt-compose 生成、返修和验收 Cisco Packet Tracer 的 .pkt 工程，或处理 .pka 活动的题面、作答网络定位、配置另存、持久化与原生评分复验。支持批量生成、网络设计、配置 IOS 与服务、拓扑出图、离线推演、Windows 实机验收、保存重开、断电复测和 ZIP 交付复核。涉及 PT 作业、Check Results、设备与模块、DHCP、路由、ACL、NAT、无线、红三角、ping 不通或重启丢配置时使用。已有 .pkt 先运行 gate，.pka 用 pka inspect。
---

# Packet Tracer Compose

遇到 `.pka` 活动，先运行 `pkt-compose pka inspect 题目.pka` 和 `pkt-compose pka requirements 题目.pka -o out/题面.md`。要作答时，用 PT 副本上的一次地址变更[确定作答网络](references/pka.md#定位作答网络)，按可见题面另存新文件。原稿、其他网络和活动定义均保留。核对运行与启动配置，再从 [Check Results 实测记录](references/pka-score.md)分别报告完成度、检查项、原生分值及额外 ping。`0/0` 没有可计算的分数百分比。

新建工程先把需求写成 [JSON 规划](references/compose.md)，把预期写进 `flows`。已有 `.pkt` 从 `gate` 和 `import` 开始，保留原稿。用 `verify` 从磁盘回读，用 `simulate` 推演，再到目标版本的 PT 实测。每次报告分清离线结论、首次实测、保存重开与断电复测。

## 0. 三条事实（每条都付出过代价）

1. **10BASE-T 扩展卡口没有 auto-MDIX。** WIC-1ENET 这类 TYPE 为 `eCopperEthernet` 的口，
   用直通线接 PC、Server 或另一块同类卡时，接口 state up、line protocol 永远 down，画布上该端红三角。
   `shutdown`/`no shutdown`、等更久、重新拖线、重插卡都不管用；改成交叉线立刻就通。
   PT 把这些卡建模成真正的 10BASE-T（MDI），PC 网卡也是 MDI，同类口之间必须交叉。
   板载 FastEthernet/Gigabit 口和交换机口是自适应的，直通交叉都行。官方示例
   `Linksys_Access_Restriction.pkt` 里 WIC-1ENET 接服务器用的就是交叉线。
   `gate` 报 `mdix-straight`，`pkt_surgery.py autofix` 负责改。
2. **串口线在画布上永远画成红色折线，这不是状态。** 判链路只看两端端口上的三角：
   绿 = up，橙 = 协商或 STP 收敛中，红 = down。把红折线当故障，会花一整晚去修一条一直正常的链路。
   `pkt_guard.py lines` 按这个规则判截图。
3. **`gate` 通过只说明文件没有已知硬伤，不说明能用。** lint 读的是 XML；接口起不起、DHCP 拿不拿得到、
   认证过不过，只有 PT 实机和 ping 能证明。一个三条线全死的文件照样可以 `gate` 全绿（真事）。
   交付前必须走完：打开 → 三角全绿 → ping 通。

## 1. 环境

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install .
pkt-compose selfcheck
```

- 从本目录执行，Python ≥ 3.10，依赖见 `pyproject.toml`。开发时用 `python3 -m pip install -e .`。命令名 `pkt-compose` 避开依赖包自带的 `pkt`。
- 新建支持 `8.2.0`、`9.0.1` 两个目标标记，共用 pkt_core 的模板。8.2.0 实测范围见[版本记录](references/compose.md)，9.0.1 本轮仅离线。其他版本从对应版本原稿导入。修改版本号不保证跨版兼容。
- 改脚本后运行 `python3 scripts/test_guard.py`。附加检查官方样本用 `--samples DIR`，目录顶层必须有 `.pkt`。

## 2. 选路线

| 情况 | 路线 |
|---|---|
| 新建局域网、园区或广域网 | `lint` → `expand` → `build` → `verify`。先看 `examples/` 下对应的规划 |
| 已有 `.pkt` 原稿 | `inspect` → `import` → 修改导入的 JSON → `patch --dry-run` → 另存 → `diff` |
| 已有 `.pka` 活动 | `pka inspect` → `pka requirements` → `pka locate` → `pka plan` → `pka patch` → `pka audit`。实测后按需 `pka persist`，用 `pka score --reopen` 复核两轮实机记录 |
| 调位置或生成拓扑图 | `layout --check` 检查，`layout --style` 重排，`render` 输出 SVG 或 PNG |
| 推演与故障定位 | `simulate` 对照需求，`matrix` 检查方向，`diagnose` 查看首个失败点。`UNKNOWN` 按提示补测 |
| 模板和批量生成 | `pkt-compose templates examples` → `pkt-compose batch examples/batch/spec.json -o out/batch`。逐实例实测 |
| 独立验收与交付 | `doctor` → `accept` 列出用例 → `run` → `diff` 复判 → `package` → `package --check` |

```bash
pkt-compose lint examples/basic-lan/plan.json
pkt-compose build examples/basic-lan/plan.json -o out/demo
pkt-compose verify examples/basic-lan/plan.json out/demo/basic-lan.pkt
pkt-compose render out/demo/basic-lan.pkt -o out/demo.svg
pkt-compose simulate out/demo/basic-lan.pkt --flows examples/basic-lan/plan.json
```

最后一条命令在未提供实测 DHCP 租约时退出 3。到 PT 查看 `ipconfig`，再按[推演说明](references/simulation.md)补 `--lease`。已有输出默认受保护，复跑请选新目录。

按任务直接执行[新建、返修或独立验收](references/live.md#三条执行路径)。返修保留两份 JSON，一份带原稿身份供 `patch` 使用，另一份独立描述目标地址和应测通信供 `verify` 与 `run` 对照。

## 3. 先看清现状

```bash
python3 scripts/pkt_guard.py gate   source.pkt --target 9.0.1   # 结构 + 起不来 + 持久化
python3 scripts/pkt_guard.py ports  source.pkt                   # 每台设备真实存在的接口名
python3 scripts/pkt_lint.py  configs source.pkt -o out/cfgs      # 每台设备的 running-config
python3 scripts/pkt_lint.py  dump    source.pkt > out/dump.json  # 全量 IR
```

`gate` 失败时的样子（真实事故文件）：

```
FAIL  build/out/lab_raw.pkt
  11 devices, 9 cables, 3 errors, 4 warnings
  [I] serial-red-line   Router5 Serial0/0/0
      a serial cable is drawn as a red zigzag line … the colour of the cable is not a status.
  [E] mdix-straight     Router2 Ethernet0/0/0
      'WIC-1ENET' is 10BASE-T with no auto-MDIX; a straight-through cable to PC4 FastEthernet0
      leaves this end 'up' with line protocol down for good … Use eCrossOver: … GEO_VIEW_COLOR #f7990d.
  [W] startup-empty     Router2
      26 running-config lines but STARTUPCONFIG is empty: … one Power Cycle / reload wipes the device.
  version: 9.0.1.0858, target 9.0.1
  FIX: scripts/pkt_surgery.py autofix <src> <dst> fixes mdix-straight and startup-empty. It sets POWER/FULLDUPLEX only on router ports.
```

`gate` 的退出码 0 表示通过，1 表示需排查。`[E]` 为错误，`[W]` 为警告，二者都会阻止严格检查通过。`[I]` 是提示。

## 4. 设计门：端口名和线型先想清楚

接口名不写在文件里，PT 从槽位推导。写错一个名字不是废一条线，是整个文件 `Incompatible File`，
而且 PT 不说错在哪。动手前对照 `ports` 的输出：

| 口的位置 | 推导规则 | 例子 |
|---|---|---|
| 板载口 / NM 模块 | `<前缀><槽>/<n>`，NM 槽从 1 数 | 2811 板载 `FastEthernet0/0`；NM-4A/S → `Serial1/0`（官方示例里就是这么引用的）；NM-2E2W 的以太口按同一规则应为 `Ethernet1/0`（没实测过） |
| WIC / HWIC 卡 | `<前缀>0/<卡槽>/<n>`，卡槽从 0 数 | 2811 slot0 的 WIC-1ENET → `Ethernet0/0/0`；WIC-2T → `Serial0/0/0`、`Serial0/0/1` |
| ISR4331 这类板载三口卡 | `<前缀>0/0/<n>` | `GigabitEthernet0/0/0` 到 `0/0/2` |
| 交换机 | 口号从 1 数 | 2950-24 的 `FastEthernet0/1` 到 `0/24` |
| WRT300N 无线路由器 | 固定名字，带空格 | `Internet`、`Ethernet 1`、`Ethernet 2`（这三个实测过；其余口在设备窗口里核对后再引用） |

- 1841 的 slot0 被模板自带的双串口卡占着，再装的卡进 slot1（`Ethernet0/1/0`）。
  引用 `Ethernet0/0/0` 就会把文件弄坏。
- pkt_core 的 `install_module` 装进第一个空的卡槽；`add_device(install=…)` 走的是同一条路。
- 库里有模板的扩展卡不多：`WIC-1ENET`、`WIC-2T`、`HWIC-2T`、`HWIC-8A`、`HWIC-AP-AG-B`、`NIM-2T`、`NM-4A/S`、`NM-2E2W`，
  外加 `PT-ROUTER-NM-1CFE` / `1FFE` / `1S` 这几块 PT 自创卡。NM-1E、WIC-1T、HWIC-4ESW 之类没有模板，从零生成装不上；
  要用就改用板载口，或拿带这些卡的原生文件做手术。
- 线型：见事实 1。拿不准就把两端接法记下来，交给 `gate` 判。

## 5. 构建

### 手术式修改

```python
from pathlib import Path
import sys
sys.path.insert(0, "scripts")
import pkt_surgery as P

Path("out").mkdir(exist_ok=True)
c   = P.load("source.pkt")
xml = c.xml
P.devices(xml); P.dump_links(xml)                        # 先看索引、设备、链路

xml = P.rename_device(xml, "Switch0", "SW1")             # 同步改物理视图节点
lines = next(d["config"] for d in P.parse_devices(xml) if d["name"] == "SW1")
lines = ["hostname SW1" if s.startswith("hostname ") else s for s in lines]
xml = P.set_running_config(xml, "SW1", lines)
xml = P.set_port_ip(xml, "PC1", "172.16.0.2", "255.255.0.0", "172.16.0.254")
xml = P.move(xml, {"SW1": (960, 412)})
P.save(xml, "out/lab.pkt", c)
```

先删改设备，再核对引用、重排链路、调坐标并另存。编辑 `dump_links()` 返回的链路时保留 `_index`，以便沿用对应的原生字段。
配置行直接传原文（如 `description R&D uplink`），脚本处理 XML 转义。`set_running_config()` 默认同步已有启动标签，缺失时调用 `sync_startup()` 补齐。`autofix` 会补齐只有空行、注释或退出命令的启动配置，保留有内容的注释。确需覆盖有效命令才用 `sync-startup --overwrite`。
所有写命令都可加 `--dry-run` 预演并省略输出路径。正式写入会原子替换指定目标，输出请选择新文件名，避开 `.pkt` 原稿和 `http-page --file` 指定的网页。
不要预置 `duplex full` / `speed 100`，PT 里会让端口直接 down/down。

### 需要直接使用 pkt_core 时

普通串口实验直接运行 `pkt-compose build examples/serial/plan.json -o out/serial`。下面的底层示例用于研究模板与编辑器，若直接使用模板还需检查模块遗留的 IPv4、IPv6 和物理端口字段。

```python
from pathlib import Path
from pkt_core import Lab

Path("out").mkdir(exist_ok=True)
lab = Lab()
lab.prune_seed_devices()
# 这两个 2811 模板自带旧地址。本例都不用机身上的两个百兆口。
unused = ["interface FastEthernet0/0", " no ip address", " shutdown",
          "interface FastEthernet0/1", " no ip address", " shutdown"]
r2 = lab.add_device("2811", "Router2", 600, 300, install="WIC-1ENET", ios_config=[
    "hostname Router2", *unused,
    "interface Ethernet0/0/0", " ip address 192.168.80.1 255.255.255.0", " no shutdown"])
pc = lab.add_device("PC-PT", "PC4", 850, 300, pc_ip=("192.168.80.2", "255.255.255.0", "192.168.80.1"))
r5 = lab.add_device("2811", "Router5", 300, 300, install="WIC-2T", ios_config=[
    "hostname Router5", *unused,
    "interface Serial0/0/0", " ip address 10.0.0.1 255.255.255.252", " no shutdown"])
r1 = lab.add_device("1841", "Router1", 450, 300, ios_config=[
    "hostname Router1", "interface Serial0/0/0", " ip address 10.0.0.2 255.255.255.252", " no shutdown"])
lab.link(r2, "Ethernet0/0/0", pc, "FastEthernet0", kind="copper")
lab.link(r5, "Serial0/0/0", r1, "Serial0/0/0", kind="serial", dce=r5, clock=64000)      # DCE 端写入 clock rate
lab.save("out/lab_raw.pkt")
```

示例包含两条独立链路，分别验证 PC 到网关、串口对端互通。`link()` 会为串口 DCE 端写入时钟，接口 IP 和 `no shutdown` 需自行写入 `ios_config`。横向摆放 PC，避免竖直走线时设备名遮挡端口三角。
生成完必须补三件事，`autofix` 一次做完：

```bash
python3 scripts/pkt_surgery.py autofix out/lab_raw.pkt out/lab.pkt
python3 scripts/pkt_guard.py gate out/lab.pkt --target 9.0.1
```

| autofix 做的事 | 为什么 |
|---|---|
| `fix_mdix`：10BASE-T 卡口接主机的直通线改成交叉线 | 事实 1 |
| `normalize_ports`：路由器端口的 `POWER`、`FULLDUPLEX` 置 true | pkt_core 的 1841 模板这两个值是 false。探针里这样的 Fa0/0 接 PC 时路由器端不亮，同接法的 2811（值为 true）是亮的；没有做单变量确认，但置 true 与 PT 自己保存的文件一致 |
| `sync_startup`：running-config 抄进 STARTUPCONFIG | `ios_config=` 只写 running-config，startup 为空时 Power Cycle 或 reload 会清光配置 |

家庭 / NAT 类实验还会用到三个函数（都在 `pkt_surgery.py`，命令行子命令同名）：

| 函数 | 做什么 | 为什么 |
|---|---|---|
| `set_dhcp_client(xml, names=None)`（`dhcp-client`） | 默认只选 PC 和 Laptop。Server 必须点名，路由器、交换机和 WRT 等会被拦截 | 选中端口清除静态地址、掩码、网关和 DNS 并启用 DHCP。`names=[]` 保持原样 |
| `set_wrt300n(xml, name, wan_ip=…, gateway=…, lan_ip=…, pool_start=…, pool_end=…)`（`wrt300n`） | 一次写全无线路由器的 Internet 静态地址、LAN 地址、DHCP 池和开关 | WRT300N 没有 running-config，这些是十来个设备级标签，手写容易漏 |
| `set_http_page(xml, name, page_html)`（`http-page`） | 改服务器 `index.html` 的内容 | 首页有本实验自己的文字，浏览器截图才能说明访问的是这台服务器 |

```bash
python3 scripts/pkt_surgery.py dhcp-client source.pkt --only Client --dry-run
python3 scripts/pkt_surgery.py dhcp-client source.pkt out/lab.pkt --only Client
python3 scripts/pkt_guard.py gate out/lab.pkt --target 8.2.0 --json
```

在 Windows PT 8.2.0 上，示例 Client 从静态改成 DHCP 后自动获得 `192.168.47.100`，到网关和静态 Peer 均为 4 发 4 收。目标版本按实际实验选择。

## 6. 实机打开、端口状态与 ping

优先在 Windows 解锁的交互桌面用下列命令。已实测英文 PT 8.2.0.0162。保留已有工程，遇到已有 PT 进程或弹框时先检查 `doctor` 的记录。macOS 用 `run --host` 发送任务，在 Windows MCP 交互会话执行返回的 `windows` 命令，结束后原命令附加 `--collect`。离线准备和发送均退出 3。具体示例见[跨机流程](references/live.md#从-macos-调度)。

```bash
pkt-compose doctor --target 8.2.0
pkt-compose accept examples/basic-lan/plan.json
pkt-compose run examples/basic-lan/plan.json out/demo/basic-lan.pkt -o out/lan-run --cycle
pkt-compose diff examples/basic-lan/plan.json out/lan-run
```

`run` 在独立副本上按轮次采集，自动读取本次终端命令、提示符、逐包回复和计数。输入是 PT 原生回存件时用 `run --resaved`，收取时保留相同的 `--cycle`、`--resaved` 选项。PC 需 4/4，IOS 需 5/5。验证隔离还需同源正常路径、同目标正常路径和 ACL 拒绝计数增量。HTTP 等未支持的需求保留 `UNKNOWN`。需要人工定位时可单独操作以下脚本。

```bash
scripts/xfer.sh sync-ps1
scripts/xfer.sh push --versioned out/lab.pkt lab.pkt
```

经 Windows MCP 检查当前窗口。没有实例时执行 `pt_launch.ps1 -Preferred 9.0.1`，再用 `pt_open.ps1 -Path` 打开 `PUSH-OK` 输出的实际路径（含哈希后缀）。同路径已打开、未保存或残留弹框时暂停核对，保留用户工程。调用形式见 `references/pt-gui-automation.md`。

| 层 | 判定 | 不通过时 |
|---|---|---|
| L1 打开 | `pt_open.ps1` 返回 `LOADED title=…`；出现 `Incompatible File` 即失败 | 回 `gate` 查 `no-such-port`，二分删线定位 |
| L2 端口 | 等待收敛，`python3 scripts/pkt_guard.py lines shot.png --require` 为 PASS，已知可见端点数时加 `--min-triangles N` | WAIT 时等 30 秒重拍，FAIL 时核对原图坐标、端点数与截取范围 |
| L3 连通 | 用 `show ip interface brief` 核对接线口 `up/up`，按实验要求验证 `ping` 和 DHCP 地址 | 看对端状态、网关、路由，操作见 `references/pt-gui-automation.md` |

2950 的 STP 收敛可能需要约 50 秒。刚开机或模拟断电后先等设备启动，60 秒后重拍。仍有红色端口时核对接线、接口状态和配置。

## 7. 交付门

`.pka` 单独交付已复验的原格式文件。确认离线预检通过，并在新进程打开同一文件的逐字节副本。记录原生结果时先检查评分，再执行附加通信，以免后者触发学习并改变初始状态。`.pkt` 的打包命令如下。

```bash
pkt-compose package examples/basic-lan/plan.json out/lan-run -o out/lan.zip
pkt-compose package examples/basic-lan/plan.json out/lan-run --check out/lan.zip
```

只在 `delivery_ready=true` 时交付。解压后用目标版本直接打开 `saved.pkt`，按报告检查地址和通信。外部规划、采集包和原始回显留在内部目录，勿随 ZIP 分发。另行检查工程与截图是否含敏感信息。手工整理的目录也可执行以下辅助检查，它仅核对材料完整性。

```bash
python3 scripts/pkt_guard.py evidence deliver/ --min-shots 4 --target 9.0.1 --topology topology.png --min-triangles 6 --json
```

一份交付通常三样：`.pkt` 本体、IP/网关汇总文档、PT 实测截图（拓扑全绿、终端 IP 配置、关键 ping、认证或 NAT 的 `show run`）。
`evidence` 要求顶层 `.pkt` 通过 `gate`，汇总文档有至少 3 个不同的合法 IPv4，截图均能解码且至少有一张可判定的拓扑。示例的 6 是三条双端可见链路的最低三角数，按图调整。可重复 `--topology` 指定拓扑图，其余截图仍要解码。省略时自动检测，红色或橙色端口也参与判定。`--forbid` 可列出须排除的人名或学号。ping 和 DHCP 的数值须另行读图核对。
文件名用描述性中文（`实验六_家庭局域网NAT与PPP认证.pkt`），不要带别人的信息。

## 8. 时间盒：什么时候换路线

- **持续红灯需要排查。** 60 秒后重拍仍有红三角时，核对端口状态、协商和对端供电。串口线身的红色与端口状态无关。
- **先分清是 PT 的行为还是自己的文件。** 打开一个官方示例（PT 安装目录 `saves/` 下找同类拓扑）看同一现象在不在：
  在，是 PT 行为；不在，是文件问题，继续二分。
- **二分一次只改一个变量。** 多个假设放进同一个探针文件：几台互不相干的路由器各接一种接法，一张截图出全部结论。
- **同一个修法三轮没进展就换路线**：先换线型，再换板载口，最后才换设备型号。换型号会偏离客户拓扑，先问过再说。
- **修文件在 Mac 上用脚本做**，然后 push 重开。不要在 GUI 里手工修交付稿再另存：GUI 里做的改动 lint 看不见，也复现不了。
- **改引擎没戏的事别硬碰**：Script Module 的 `addModule` 参数签名不明，Physical 标签里脚本拖不动模块。都试过了。

## 9. 故障对照表

| 现象 | 原因 | 处理 |
|---|---|---|
| 扩展卡上的以太口 state up、line protocol down，该端红三角 | 10BASE-T 无 auto-MDIX，接了直通线 | `gate` 报 `mdix-straight`；`autofix` 或 `fix-mdix` |
| 串口线是红的 | PT 对串口线的固定画法 | 看两端三角和 `show interfaces`，不用修 |
| 整个文件 `Incompatible File` | 线引用了不存在的接口名，或版本不符 | `gate` 报 `no-such-port`；`ports` 核对名字；版本走手术路线 |
| 某口 down/down，同设备其它口正常 | 预置了 `duplex full` + `speed 100` | `speed-duplex-preset`；删掉 |
| 接了线不 up | running-config 没有对应 `interface` 块 | `no-interface-block`；补配置 |
| 链路 up 但不转发 | 一端 trunk 一端异 VLAN access，或同口 routed + trunk | `trunk-facing-access` / `routed-and-trunk` / `vlan-mismatch` |
| reload 或 Power Cycle 后配置没了 | STARTUPCONFIG 为空 | `startup-empty`；`sync-startup` |
| 设备开机是关的 | 整机 `<POWER>` 为 false | 按实验设计核实整机电源，`normalize-ports` 只调端口 |
| 终端有 IP 但不通 | 网关两处不一致或不在网段 | `gateway-*` 系列；`set_port_ip()` 两处一起写 |
| 图上没有连线 | FROM/TO 与 `SAVE_REF_ID` 对不上 | `dump_links()` 取原值再改 |
| 打开后设备端口是橙点（50 秒内） | STP 收敛 | 等，不要动 |
| 按键、点击时灵时不灵 | 多实例、弹框或焦点变化 | 核对 PID、窗口句柄和工程路径，正常关闭自己的多余测试窗口 |

## 参考索引

| 文件 | 什么时候读 |
|---|---|
| [工程入口](references/compose.md) | 规划字段、设备能力、七份样例、回读差异及版本证据 |
| [PKA 活动](references/pka.md) | 题面提取、目标状态、保存时点、待确认项、完整节点索引与原格式往返 |
| [PKA 作答编辑](references/pka-edit.md)和[离线预检](references/pka-audit.md) | 按题面修改作答设备、保存已学习的 Sticky 地址，分别检查运行和启动状态 |
| [PKA 原生评分](references/pka-score.md) | 采集检查项、可见连通性测试、完成度与反馈，独立重开并核对同一文件 |
| [返修](references/native.md) | 提取原生字段、预览补丁、保留未知结构和稳定身份 |
| [布局](references/layout.md) | 分层、星形、按站点或 VLAN 分区、锁定坐标和图片导出 |
| [网络设计](references/design.md) | 部门、子网、接口分配和 IOS 协议配置 |
| [服务和无线](references/services.md) | Server、WRT、无线网卡、FTP 账号及 IPv6 |
| [离线推演](references/simulation.md) | 双向路径、策略、动态路由、未知项和故障注入 |
| [实机流程](references/live.md) | 新建或返修后的自动验收、独立复查、Windows 与 macOS 调度 |
| [回显判定](references/acceptance.md) | 终端原文、租约、丢包、对照路径与 ACL 计数 |
| [批量和交付](references/delivery.md) | 模板参数、安全筛选、清单和解压复验 |
| [官方 IPC 探测](references/pt-ipc.md) | 可选的本机 ExApp 注册、原始统计与版本限制 |
| `references/pt-gui-automation.md` | 要上 Windows 的 PT 打开、截图、进 CLI；所有坐标、坑、没走通的路 |
| `references/verification.md` | 想知道 `gate` / `lines` / `evidence` 各查什么、阈值怎么来的、怎么加规则 |
| `references/xml-structure.md` | 要直接改 XML：DEVICE 块、save-ref-id、LINKS 的 6.x 与 9.x 差异 |
| `references/opensource.md` | 想用作者仓库的 `tools/`，或比较其它开源方案 |

`scripts/`：

| 文件 | 作用 |
|---|---|
| `pkt_compose/` | `pkt-compose` 入口、规划、生成与回读、返修、布局、服务、推演、实测和打包 |
| `pkt_compose/pka.py` | 解析活动并复核容器和完整 XML 载荷 |
| `pkt_compose/pka_requirements.py` | 读取说明页，按设备和操作顺序归并目标，输出 JSON 或 Markdown |
| `pkt_compose/pka_binding.py`、`pka_edit.py`、`pka_persist.py` | 定位作答网络，预演和另存，核对实机学习记录并保存 |
| `pkt_compose/pka_audit.py`、`pka_score.py`、`win/pt_activity.ps1` | 诊断运行与启动差异，采集并核对 PT 的原生结果 |
| `pkt_guard.py` | `gate`（文件检查）、`lines`（端口三角）、`evidence`（交付证据）、`ports`（真实接口名） |
| `pkt_lint.py` | `check` 规则本体、`dump`、`configs`；加规则改这里 |
| `pkt_topology.py` | 校验 XML 结构、解析设备、线缆、模块与端口 |
| `pkt_edit.py` | 定位和替换 XML 原始字节片段、保留链路模板 |
| `pkt_image.py` | 截图解码、状态三角检测、全图坐标与标注 |
| `pkt_surgery.py` | 手术式改写；`autofix` / `fix-mdix` / `normalize-ports` / `sync-startup`；家用实验：`dhcp-client` / `wrt300n` / `http-page` |
| `test_guard.py` | 收集 `test_*.py`，现场生成夹具，验证检出、修复和正常样本 |
| `xfer.sh` | 和 Windows 机传文件（双端 SHA256）、同步脚本、跑非 GUI 脚本 |
| `win/*.ps1` | Windows 端由 `pt_doctor` 检查桌面，`pt_accept` 组织轮次，`pt_capture` 采集回显与截图。打开与保存分别调用 `pt_open` 和 `pt_save` |
| `recv_server.py` | 没有 ssh 时的兜底文件接收服务 |
