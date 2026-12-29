# 从规划到原生工程

在仓库根目录用 Python 3.10 或更新版本执行 `python3 -m pip install -e .`。安装后的命令叫 `pkt-compose`。有依赖但未安装本项目时，用 `PYTHONPATH=scripts python3 -m pkt_compose` 代替命令名。下列输出路径供首次运行使用，复跑另选空目录或新文件名。

`.pka` 活动可包含多份网络。用 `pkt-compose pka inspect 题目.pka` 读取摘要，`pkt-compose pka requirements 题目.pka -o out/目标.json` 提取带出处的题面要求。用 [PKA 定位流程](pka.md#定位作答网络)复核当前网络，再用 `pka plan` 生成 `pka patch` 所需的规划。评分与重开见 [PKA 原生复验](pka-score.md)。下文的规划与返修流程用于 `.pkt`。

## 从一份局域网规划开始

```bash
pkt-compose selfcheck
pkt-compose models 2811 --target 8.2.0
pkt-compose modules 2811 --slot 0
pkt-compose ports 2811 --module 0:WIC-2T
pkt-compose lint examples/basic-lan/plan.json
pkt-compose expand examples/basic-lan/plan.json -o out/lan-expanded.json
pkt-compose build examples/basic-lan/plan.json -o out/lan
pkt-compose verify examples/basic-lan/plan.json out/lan/basic-lan.pkt
pkt-compose diff out/lan/expanded.json out/lan/basic-lan.pkt
pkt-compose render out/lan/basic-lan.pkt -o out/lan.svg
```

每次执行返回一份 JSON，成功时 `status=PASS`。`--help` 显示参数。退出码 1 表示核对失败或用例不符，2 表示输入或执行错误，3 表示仍有未知的通信结果且没有已证实的不符。`diff` 看 `identical` 和 `changes`，布局检查读 `diagnostics`，没有预期的单次推演或矩阵看各行 `status`。离线结果不会把 `delivery_ready` 设为真。

`build` 在同级临时目录生成原生 `.pkt`，从磁盘重新解码并运行严格检查，成功后才发布。`expanded.json` 可再构建，`addresses.csv` 给出地址及取址方式，`configs/` 包含各台设备的运行配置、启动配置或终端参数，`verification.json` 包含目标、文件哈希、检查结果和差异。重复构建比较业务内容与接线，设备内部标识和二进制哈希可能变化。规划和配置可能含实验口令。

## 规划格式

以 [basic-lan](../examples/basic-lan/plan.json) 为最小完整样例。`lint` 执行与生成相同的展开与约束检查，重复 JSON 键、未知字段和冲突均报错。

| 字段 | 约定 |
|---|---|
| `schema`、`id`、`target` | 整数 `1`、工程 ID、目标版本 `8.2.0` 或 `9.0.1`。ID 用 1–63 个 ASCII 字母、数字、下划线、点、短横线。首字符用字母、数字或下划线，末尾避开点。各类 ID 独立判重，引用区分大小写。 |
| `design` | 可选的[站点、部门和人数](design.md)。先分配地址、VLAN 和接口，再展开为设备和链路。`decisions` 记录推导依据。 |
| `devices[]` | 每台写 `id`、`model`。`name` 默认为 ID，逻辑名须唯一。`modules` 是 `slot`、`model` 对象数组，槽号从 0 开始。`ports`、`kind` 由模板给出。`power` 默认真。 |
| 终端和服务 | `ip` 用静态 IPv4 CIDR 或 `dhcp`。`gateway`、`dns` 随静态地址指定。`ipv6`、`gateway6`、`services`、`wireless` 见[服务字段](services.md)。 |
| IOS 设备 | 用 `interfaces`、路由、ACL、NAT 等[结构化字段](design.md)或完整 `ios` 逐行数组。另加命令用 `extra_ios`。`startup` 默认复制运行配置，也可单独声明。 |
| `links[]` | `id`、`a` 和 `b` 组成一条链路，端点写 `设备ID:完整接口名`。例如 `SW1:FastEthernet0/3`。自动选择 `straight`、`cross` 或 `serial`。串口 `dce` 指定设备 ID，默认取 a 侧，`clock` 默认 64000。`down` 可模拟断线。 |
| `flows[]` | 每项有 `id`、`src`、`dst`、`protocol` 和 `expect`。源为设备 ID，目标为设备 ID 或 IP。预期写 `allow` 或 `deny`，可选 `family` 和 `port`。协议为 `icmp`、`icmp6`、`tcp`、`udp`、`http`、`dns` 或 `ftp`。由题目确定预期，独立于 ACL 与模拟结果。 |
| `layout`、`notes` | `layered`、`star`、`sites` 或 `vlan`。设备用 `x`、`y` 成对指定位置，`locked` 用于重排时锁定。注释逐条写 `x`、`y`、`text`。见[布局与出图](layout.md)。 |

`models` 区分本机模板 `template`、历史原生参照 `sample`、模板往返 `roundtrip` 和对应目标实测 `tested_in_pt`。`build` 字段标明是否接入生成器。原生参照可能来自其他版本，单台模板往返也不证明每种模块或命令都能在实机运行。`modules` 列出模板及支持安装的型号，指定机型后核对已占用槽位。某些 1841 模板的槽 0 已有 HWIC-2T。

WRT 的 `LAN` 和 `Internet` 分别记入地址表。静态地址与其他接口一起检查重复。一个规划内各 OSPF 进程的显式 `router_id` 须唯一，分别检查运行和启动配置。进程号可以跨设备复用。

预期拒绝的流量还可用 `expect_code` 指定必须命中的原因。园区隔离要求 `acl`，未映射端口要求 `nat-miss`，关闭的服务器要求 `service`，丢弃路由用 `null-route`。推演只接收流量参数，完成后才比对原因。断线、缺路由、接口关闭均不算隔离成功。

## 返修、推演和实测

```bash
pkt-compose inspect out/lan/basic-lan.pkt
pkt-compose import out/lan/basic-lan.pkt -o out/lan-import.json
pkt-compose layout out/lan-import.json --style star -o out/lan-star.json
pkt-compose patch out/lan/basic-lan.pkt out/lan-star.json --dry-run
pkt-compose patch out/lan/basic-lan.pkt out/lan-star.json -o out/lan-star.pkt
pkt-compose diff out/lan-star.json out/lan-star.pkt
pkt-compose simulate out/lan/basic-lan.pkt --flows examples/basic-lan/plan.json
pkt-compose diagnose examples/wan/plan.json --flow ospf-ping --down ppp
pkt-compose matrix examples/wan/plan.json --family 6 --protocol icmp6
```

带 `source` 的导入规划绑定原稿，走 [patch](native.md) 另存。它保留不认识的内容，`flows` 为空。独立原稿用 `--flows` 指定需求，以导入显示的设备 ID 为准。模拟断线用规划中的链路 ID，原稿导入后的链路 ID 为 `L1`、`L2` 等。上例局域网无租约时退出 3，PPP 断线与预期相反时退出 1。详见[故障诊断](simulation.md)。

上机前执行 `python3 scripts/pkt_guard.py gate out/lan/basic-lan.pkt --target 8.2.0`。在目标 PT 看六个端点和 `ipconfig`，按[实测说明](../examples/basic-lan/README.md)复测。仅当该次实测确为 `.100/24`、网关 `.1` 时可运行下例。`out/lan-saved.pkt` 代表从 PT 取回的独立回存副本。

```bash
pkt-compose verify examples/basic-lan/plan.json out/lan-saved.pkt --resaved
pkt-compose simulate out/lan-saved.pkt --flows examples/basic-lan/plan.json --lease Client=192.168.47.100/24,192.168.47.1
```

默认 `verify` 按规划逐项对照。`--resaved` 处理 PT 自动加的配电设备、2 像素内坐标漂移、运行配置缺省项和独立命令的输出顺序、VLAN 表以及 FTP 账号重排。查看 `normalized` 与 `differences`。启动配置、策略顺序、已启用 FTP 的账号权限仍要对照。租约和无线关联需要另取运行证据。

## 版本记录

2026-12-26，用 `packet-tracer-pkt-format 0.4.1` 的模板和两个目标版本标记生成下表工程。8.2.0 指 Windows PT 8.2.0.0162。9.0.1.0858 本轮仅做生成、回读与离线推演。更改版本字段不保证任意工程跨版可用。

| 示例 | 已核实的范围 |
|---|---|
| [basic-lan](../examples/basic-lan/plan.json) | 8.2.0 首开、保存退出重开、断电恢复，六端变绿，三轮 DHCP 及两目标 ping 均通过。 |
| [serial](../examples/serial/plan.json) | 8.2.0 WIC-1ENET、WIC-2T 与 1841。回存重开后四端绿色，原生注释保留。PC 到网关 4/4，串口从 Router1 到 Router5 为 5/5。 |
| [campus](../examples/campus/plan.json) | 8.2.0 三部门取址、跨 VLAN、同目标 HTTP 允许和隔离、ACL 命中。测试后优化了画布坐标。 |
| [wan](../examples/wan/plan.json) | 8.2.0 PPP、OSPF FULL、双栈、PAT 和网页映射的允许与未映射对照。 |
| [services](../examples/services/plan.json) | 9.0.1 离线。另建 8.2.0 副本实测 DHCP、DNS、HTTP、FTP 登录与列目录、ICMPv6，回存检出并限制默认账号。 |
| [wireless](../examples/wireless/plan.json) | 9.0.1 离线。另建 8.2.0 副本实测开放 SSID、无线 DHCP、两台关联及一台错 SSID 对照。 |
| [ios-routing](../examples/ios-routing/plan.json) | 9.0.1 三层交换、DHCP 中继、RIP 与 EIGRP 有生成回读及离线故障测试，尚缺原生运行证据。 |

本地实测档案在 `out/compose/实机验收.md` 和 `out/p5/验收.md`，未随源码分发时按样例重新采证。自动控制 Windows、保存重开及跨轮核对见[实机流程](live.md)，多实例生成和 ZIP 复核见[批量与交付](delivery.md)。
