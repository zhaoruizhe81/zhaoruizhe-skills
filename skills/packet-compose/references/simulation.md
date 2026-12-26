# 离线通信推演与首个故障定位

`simulate` 检查一次请求及其应答。`diagnose` 使用相同的推演结果，先看失败行的 `direction`、`device`、`port`、`evidence` 和 `fix`。`matrix` 逐对检查指定地址族的终端，每个方向分别发起会话。工程交付仍需按 [实机验收流程](verification.md) 检查端口、业务和保存重开后的行为。

## 从仓库根目录复跑

使用装好项目依赖的 Python 环境。以下命令只读规划或原生工程，`--lease` 和 `--down` 仅影响本次推演。

```bash
python3 -B scripts/test_simulation.py
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/basic-lan/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/campus/plan.json --flow probe-web-deny
PYTHONPATH=scripts python3 -B -m pkt_compose diagnose examples/wan/plan.json --flow ospf-ping --down ppp
PYTHONPATH=scripts python3 -B -m pkt_compose matrix examples/wan/plan.json --protocol icmp6 --family 6
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/wan/plan.json --src EastPC --dst 192.0.2.3 --protocol tcp --port 8080
```

`basic-lan` 中 Client 选用 DHCP，缺少独立租约时两个用例都为 `UNKNOWN`。在 PT 读取同一工程、同轮次的 `ipconfig`，再用 `--lease ID=地址/前缀长度,网关` 复算。可重复传入多台终端。地址池上下界和排除段只描述可分配范围，不确定实际分配结果。

原生 `.pkt` 自身没有通信预期。用 `--src` 和 `--dst` 指定一条流，或用 `--flows` 载入独立用例，引用回读后的设备 ID。下面的值来自本地留存的 8.2.0 验收记录，仅适用于这份测试副本和对应回存稿。

```bash
PYTHONPATH=scripts python3 -B -m pkt_compose simulate out/pt-check/pt82/lab82.pkt --flows examples/basic-lan/plan.json --lease Client=192.168.47.100/24,192.168.47.1
PYTHONPATH=scripts python3 -B -m pkt_compose simulate out/pt-check/results/post-cycle.pkt --flows examples/basic-lan/plan.json --lease Client=192.168.47.100/24,192.168.47.1
PYTHONPATH=scripts python3 -B -m pkt_compose simulate out/pt-check/results/example-final.pkt --src PC4 --dst 192.168.80.1
PYTHONPATH=scripts python3 -B -m pkt_compose simulate out/pt-check/results/serial-saved.pkt --src Router5 --dst 10.0.0.2
```

命令行的总状态表示用例比对结果。退出码 `0` 表示已得出结论，且有预期的用例均符合预期。`1` 表示至少一项不符。`2` 表示输入或执行错误。`3` 表示尚有未知项且未发现确定的不符。无预期的单条流或矩阵需逐行查看 `rows[].status`，即使命令行成功也可能有 `DENY`。

## 接口与证据

在 `PYTHONPATH=scripts` 下可直接调用。规划先用 `plan.expand`，原生工程直接用 `native.read_packet`。实测租约放入展开字典的 DHCP 终端，保留 `ip="dhcp"`，额外赋值 `lease` 和 `gateway`。不要将租约写入构建用的原始规划。

```python
from pkt_compose import native, plan, simulation

network = plan.expand(plan.read_json('examples/basic-lan/plan.json'))
pending = simulation.simulate(network, network['flows'][0])
snapshot = native.read_packet('out/pt-check/pt82/lab82.pkt')
client = next(d for d in snapshot['devices'] if d['id'] == 'Client')
client.update(lease='192.168.47.100/24', gateway='192.168.47.1')
result = simulation.simulate(snapshot, {'src': 'Client', 'dst': 'Peer', 'protocol': 'icmp'})
pairs = simulation.matrix(snapshot, protocol='icmp', family=4)
```

`simulate(plan, flow)` 返回一个可序列化字典。`matrix(plan, protocol='icmp', family=4)` 返回同结构的数组，按设备输入顺序遍历有该族地址字段的终端，包含待验 DHCP，排除自身、交换机和路由器。测试网关可直接给出目的 IP。多地址设备作为目标时优先指定具体 IP，路由器作为源时按实际出口选取地址。

| 字段 | 含义 |
| --- | --- |
| `status` | `ALLOW` 表示当前模型下请求和应答均可转发。`DENY` 表示找到确定阻断点。`UNKNOWN` 表示结论依赖缺失状态或未建模行为。 |
| `id`, `src`, `dst`, `protocol`, `family`, `dst_port` | 用例 ID、输入端点、协议、地址族和请求的目的端口。未指定 ID 时为空字符串。 |
| `trace` | 按顺序列出 `direction`、`stage`、`device`、`port`、`evidence`。`forward` 为请求，`return` 为应答，`port` 是设备接口名。 |
| `code`, `reason`, `device`, `port`, `evidence`, `fix` | 首个阻断或未知点、方向、接口、命中命令或状态及复核建议。成功时 `code=reachable`，`fix` 为空。 |

推演使用 `ios` 运行配置、端口表、终端地址、供电和连接状态。原生回读还核对 `source.devices[id]` 下的 `vlan_table`、`unconfirmed_ports`、端口电源、链路本地地址和网关冲突。`startup`、`interfaces`、部门设计、布局 `vlan`、`expect` 和既有测试结果均不参与转发决策。命令行在推演结束后单独比对预期。

## 支持范围与复核方法

| 层次 | 可判断的条件 | 需要补验的情形 |
| --- | --- | --- |
| 有线连接 | 检查供电、端口存在、`shutdown`、断线、`down`、10BASE-T 扩展口直通线故障、串口 DCE 时钟及 PPP/HDLC 封装。路径经过 `unconfirmed_ports` 中仅见于接线的端口时返回 `UNKNOWN`，代码为 `unconfirmed-port`。 | 核对设备型号、插槽和硬件端口名。缺少时钟证据、PPP 认证、无线关联或多网卡地址归属时核对 `show interfaces`、`show controllers serial` 和终端状态。 |
| 二层 | 逐段追踪 access VLAN、trunk 允许列表、native VLAN、dot1Q 子接口和 SVI。交换机提供 `vlan_table` 时按编号核对实际经过的 VLAN，缺项或已停用返回 `DENY`。默认 VLAN 1 可省略表项，显式停用仍生效。 | 无原生表时沿用 IOS 判断。无关 VLAN 缺项不影响当前流。多条可行路径或未知 STP 状态需检查 `show spanning-tree`、`show vlan brief` 和 `show interfaces trunk`。 |
| 三层 | IPv4/IPv6 直连、网关、最长前缀、管理距离、静态递归下一跳、串口出接口、Null0、转发循环、独立回程 | 多个等价出口、仅指定以太网出口且依赖代理 ARP、未知链路本地邻居需核对 `show ip route`、`show ipv6 route` 和邻居表。按工程内有线封闭拓扑判断，不模拟互联网。 |
| IPv4 动态路由 | 按接口地址和 `network` 匹配，检查双向二层、被动接口、单区域 OSPF、RIPv2、同 AS EIGRP，传播直连前缀。OSPF 进程号可不同。相邻进程显式配置相同 `router-id` 时不建立邻接，仅依赖该邻接的路径返回 `DENY`，代码为 `ospf-router-id`。 | 模型假定已稳定，RIP 最多 15 跳，OSPF 使用显式 cost 或以太网 1、串口 64。自动选取的路由器 ID 需查 `show ip ospf`。EIGRP 多出口度量、邻接上的 ACL、多区域、重分发、认证及汇总需查实机路由表和邻居。 |
| ACL | IPv4 编号及命名标准、扩展列表，IPv6 `traffic-filter`，按序号或附加顺序首条匹配、隐式拒绝，按实际入口 `in` 和转发出口 `out` 分别检查。支持 `host`、通配掩码、前缀、`any`、常用协议、端口比较、ICMP 请求与应答、TCP `established`。 | 命中条件依赖未指定的 TCP/UDP 端口、临时端口、未知规则或缺失列表时保留 `UNKNOWN`。需核对 `show access-lists` 和绑定方向。 |
| IPv4 NAT | `ip nat inside source static` 一对一和 TCP/UDP 端口映射，`list … interface … overload`。外到内先检查入站 ACL，再做目的转换和路由。内到外先路由，再做源转换和出站 ACL。应答按本次会话逆向还原。 | 不沿用其他用例的转换项。地址池、既有会话、端口耗尽、PAT 实际临时端口和复杂转换需核对 `show ip nat translations`。 |
| 协议与服务 | `icmp`、`icmp6`、`tcp`、`udp`，HTTP 默认 TCP 80、DNS 默认 UDP 53、FTP 控制连接默认 TCP 21。`flow.port` 可指定映射前端口。显式关闭的服务返回 `DENY`。 | 无服务字段时只判断报文路径。网页内容、DNS 应答记录、FTP 凭据与数据通道、丢包率和延迟需要实测。 |

## 故障复现与同稿对照

[定向回归](../scripts/test_simulation.py) 的四个关键用例都含正常对照，变更发生在内存副本。预期来自测试场景，保持同一用例更换 `expect` 不会改变推演结果。

| 测试函数 | 注入变化 | 可复核的定位结果 |
| --- | --- | --- |
| `test_sim_access_vlan_fault_and_expect_independence` | 将出口 access VLAN 从 10 调至 20 | `DENY`，`S` 的 `FastEthernet0/2`，`vlan`，同时列出入站 VLAN 10 和出口配置。 |
| `test_sim_return_route_and_longest_prefix` | 保留去程明细路由，删除返回 `10.1.0.2` 的路由 | `DENY`，`return`，`R2` 的 `FastEthernet0/0`，`no-route`。补回路由后双向通过。 |
| `test_sim_acl_first_match_direction_and_protocol` | 让序号 10 的 TCP 80 拒绝规则先于具体许可 | `DENY`，`R1` 的 `FastEthernet0/0`，`in ACL` 命中序号 10。同目标 TCP 443 和 UDP 80 通过。 |
| `test_sim_unknown_ios_scope` | 将未支持的 `ip policy route-map PBR` 放在实际入口 | `UNKNOWN`，`S` 的 `FastEthernet0/1`。仅闲置口有此命令时，对照流通过。 |

下表用 2026-12-21 的 [8.2.0 留存报告](../out/pt-check/验证报告.md) 和 [验收记录](../out/pt-check/pt82/验收记录.md) 做历史对照。`out/` 属于本地验收存档，未随源码分发时跳过这些原稿命令。四份原稿均经定向 `gate --target 8.2.0` 检查，零错误、零警告。表内 SHA-256 取前 12 位，便于分辨副本。

| 文件及摘要前缀 | 用例 | 本次离线 | 历史实机 |
| --- | --- | --- | --- |
| `pt82/lab82.pkt` `d9d79666f1e1` | Client 到网关、Peer | 缺租约均为 `UNKNOWN`，补入 `.100/24` 和网关 `.1` 后两项 `ALLOW` | [地址](../out/pt-check/pt82/02-client.png)和[两项 ping](../out/pt-check/pt82/04-ping-gateway.png)，均 4 发 4 收 |
| `results/post-cycle.pkt` `5ddc315423fb` | 断电恢复后 Client 到网关、Peer | 同上 | [地址](../out/pt-check/results/08-cycle-check.png)和[两项 ping](../out/pt-check/results/09-cycle-peer.png)，均 4 发 4 收 |
| `results/serial-saved.pkt` `080ec8b8f75c` | 布局调整前 Router5 到 `10.0.0.2` | `ALLOW` | [串口 up/up，5/5](../out/pt-check/results/11-serial-ping.png) |
| `results/example-final.pkt` `ddb22372fd6f` | 布局调整后 PC4 到 `192.168.80.1` | `ALLOW` | [扩展网口 4/4](../out/pt-check/results/13-ethernet-ping.png) |

上述六项与留存实测的可达性一致。缺租约时保留未知，离线结果不预测 DHCP 是否成功。

## 2026-12-26 的新工程对照

七份[样例](compose.md)从展开规划和独立 `.pkt` 推演同一批 32 条流。未补租约时有 19 条得出结论，10 条依赖 DHCP、3 条依赖无线关联，保留 `UNKNOWN`。`expect` 与可选的 `expect_code` 在推演完成后才参与判定。`deny` 须有 `acl`、`service`、`nat-miss` 或 `null-route` 的依据，指定原因时还须相符。下面两条命令都得出 `DENY`，第二条因断线而未到达 ACL，退出 1。

```bash
pkt-compose simulate examples/campus/plan.json --flow probe-web-deny
pkt-compose diagnose examples/campus/plan.json --flow probe-web-deny --down trunk-SW1
```

Windows PT 8.2.0 三轮基本局域网均取得 `.100/24`，收敛后两目标均为 4/4。园区三部门补入各自实测租约后 8 项符合预期，WAN 的 5 项与双栈 ping、NAT 表、8080 成功和 8081 超时一致。无线同 SSID 两台实测可达，错误 SSID 实测 4 发 0 收。仅有工程配置时三条无线流仍为未知。离线结果描述稳定状态，重开初期的超时、临时 APIPA 和首包丢失仍需观察实机。原始截图和回存件对应关系见本地 `out/compose/实机验收.md`。
