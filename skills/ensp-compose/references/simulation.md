# `forge simulate` 路径推演与 `forge matrix` 终端矩阵

在 `scripts/ensp-forge/` 运行。可以读取规划，也可以只读完整的 eNSP 工程。两种方式均在本地计算稳定状态下的去程、回程和策略命中，无需启动 eNSP。未安装 `forge` 时用 `python3 -m ensp_forge.cli`。

## 选一种查询

```sh
forge simulate examples/compose_smoke.json --json
forge simulate examples/switch_smoke.json --from LabA --to LabB --expect deny --control LabSW
forge simulate examples/a1_chain_restaurant.json --from BR1-PC-Cashier --to BR2-PC-Cashier --expect allow
forge simulate examples/a1_chain_restaurant.json --from BR1-PC-Cashier --to Web-Server --protocol tcp --destination-port 443 --expect allow
forge simulate examples/a1_chain_restaurant.json --from HQ-PC-Office --to HQ-PC-Cashier --family 6 --expect deny --control HQ-PC-Kitchen
```

第一条按 [flows](plan-schema.md) 的原顺序批量核对，目的填单播 IP。临时查询同时给 `--from` 和 `--to`，仅推演这一条。源填终端或三层设备名，目的填终端名或单播 IP。若目的设备有多个三层接口，用具体 IP 指明。按名称查 DHCP 终端可避免把某次租约写死。

默认查询 IPv4。IPv6 字面地址会自动选择 IPv6，用终端名查 IPv6 时加 `--family 6`。模拟 ping 时加 `--protocol icmp`，TCP 和 UDP 可加 `--source-port`、`--destination-port`。未指定协议且需要按协议区分的规则标为待验。省略 `--expect` 时可查看推演结果，批量验收应显式声明预期。对照设备访问同一目标，协议和端口保持一致。

## 核对实际交付的工程

```sh
forge build examples/compose_smoke.json --offline -o out/compose
forge verify examples/compose_smoke.json --topo out/compose/ComposeQA.topo --strict
forge simulate --topo out/compose/ComposeQA.topo --from LabAC --to LabServer --expect allow
forge simulate examples/compose_smoke.json --topo out/compose/ComposeQA.topo --json
```

`input=plan` 先执行规划校验。`input=topo` 依据 `.topo` 的端口、连线和终端参数，按 UUID 读取 `vrpcfg.zip`、`flash.efz` 和 Server 的 `PC.xml`。两者并给时仅批量推演读取规划中的 `flows`，设备及策略以磁盘为准。缺少启动文件、命令或机型超出可解析范围时报告错误，不从规划补齐。`verify --strict` 在文件比对外独立解析同一套 VRP 子集，错误列在 `source=semantic`。它不执行设备固件。

工程缺少站点标签时，从 Vlanif 与子接口推断内网段，排除 NAT 出口直连网段。仅靠物理口划分的业务网段需复核 NAT 豁免。Server 原生默认 IPv6 地址也参与推演。A1 规划未填 Server IPv6，工程中的 `2000::2/64` 使 10 个方向由待验变为路径异常，排查时要区分两种输入。

## 批量查看所有终端

```sh
forge matrix examples/switch_smoke.json --json
forge matrix --topo out/compose/ComposeQA.topo --family 4 --json
```

按终端有序对逐一计算 ICMP 请求和应答。默认分别检查 IPv4 和 IPv6，可用 `--family 4` 或 `--family 6` 选择。JSON 的 `terminals` 为终端名，`summary` 为计数，`matrix` 逐行给出源、目的、地址族、状态、原因和失败位置。看 `failure.direction` 可区分请求与应答被拦。

`allow` 表示往返可达，`deny` 表示命中拒绝，`abnormal` 表示路径中断或内网误转换，`pending` 表示条件不足。矩阵不判断隔离是否符合题意，阻断验收仍用 `simulate --expect deny --control 对照源`。空矩阵、有异常、待验或地址冲突时退出 9。ComposeQA 的两台终端分属独立网络，IPv4 矩阵会列出两个异常方向，其各自与本地设备的两条 `flows` 可以同时通过。

## 解读路径报告

`--json` 将结果写到标准输出，`evidence` 固定为 `simulation`。先看 `issues` 和 `summary`，再定位具体流量。

| 字段 | 读法 |
| --- | --- |
| `leases`、`conflicts` | 租约含 `simulated` 标记。`allocated` 表示已分配，`no_service` 表示没有双向可达的池，`exhausted` 表示池已用尽，`unknown` 表示路径或地址池不唯一。静态地址未排除时单列风险。 |
| `inactive`、`ospf`、`routes` | 核对未接通接口、同区域邻居对、异常提示、最佳前缀、开销和下一跳。邻居对不代表双方已到 Full。 |
| `flows[].forward`、`reverse` | 按经过顺序列出路由、连线、出入端口、线上的标签、过滤及地址转换。`tag` 为 `null` 表示无标签。去程已中断时回程为空。 |
| `outcome`、`failure` | `allow` 表示双向可达，`deny` 表示命中过滤拒绝，`unreachable` 表示路径中断，`unknown` 表示条件不足。`failure` 指出方向、设备、接口和原因。 |
| `expect`、`status`、`control`、`violations` | 先算路径，再判断 `pass`、`fail` 或 `pending`。阻断需匹配拒绝规则，且另一源能往返同一目标。路径断开、地址耗尽均不证明隔离生效。内网误转换即使双向可达也判失败。 |

退出码 0 要求至少一条查询、全部通过且无池冲突。2 表示输入或参数错误，3 表示规划校验错误，9 表示有失败、待验、冲突或空查询。无 `flows` 时仍可查看租约和路由表。需要核实的现场项目见[验收判据](acceptance-evidence.md)。

## 模型边界

- 二层按端口模拟 Access、Trunk、PVID 和允许列表。DHCPv4 在双向可达的接口池中按终端名排序，从高地址向下分配，跳过网关、排除段和已占用地址。实机租约受启动顺序及原有租约影响。多路径、多个候选池和缺少关联信息的无线终端待验。推演不执行 STP 选举或无线关联。
- 三层按最长前缀、路由优先级、开销选路。支持直连、IPv4 静态与默认路由、区域内 OSPFv2，每跳按单位开销。跨区域学习、等价首跳和未解析的递归下一跳需实测。IPv6 主要覆盖直连、网关和前缀过滤，不推导 OSPFv3、DHCPv6 或链路本地作用域。
- DHCP 检查请求和回复的 UDP 67/68 端口，包括广播与候选地址回复。OSPF 检查双方协议 89 的单播及 `224.0.0.5`、`224.0.0.6`。控制报文命中拒绝或匹配条件不确定时，相关租约或邻接按待验处理，需在目标机型抓包核实。
- 过滤 ACL 按接口、方向和首条匹配规则判定。缺少匹配所需的端口、混用自动和显式规则编号或遇到未支持的条件时标为待验。S5700 物理口的 IPv6 拒绝规则曾出现配置可见但报文通过的现象，保留命中详情并标为待验。A1 使用 AR2240 子接口验证 IPv6 隔离。
- 出口源 NAT 的 ACL `deny` 表示不转换。去程创建的映射由回程 `reverse_nat` 恢复。原入接口返回的同一会话应答以 `session_reply` 记录，非对称 NAT 路径待验。推演不模拟实际分配的转换端口、会话老化、应用监听或 TCP 握手。

## 历史现场对照

[专项测试](../scripts/ensp-forge/tests/test_simulation.py)读取开发工作区保留的回显和抓包。缺少相应文件时只跳过对应的回放。推演本身不读这些文件。

| 现场记录 | 核对结果 |
| --- | --- |
| `evidence/compose/ready.json` | 两条 ICMP 条件都与收敛后回显一致。启动初期 OSPF 2-Way 和暂时丢包由实机记录。 |
| `evidence/flight/ready.json` | A1 的 9 对 OSPF 邻居集合吻合，包括广播网段中保持 2-Way 的邻居。 |
| `evidence/flight/nat.pcap` | 跨店保留源地址 `192.168.110.253`，访问 `200.1.2.2` 时源地址转换为 `200.1.2.11`，请求和应答共 6 种地址与类型组合吻合。 |
| `evidence/a1/branches.pcap` | 用旧式仅按源匹配的 ACL 撤销豁免。跨店仍通，出现误转换。请求及应答的 4 种组合吻合，推演判失败。 |

`verify` 用于回读实际生成的文件，`accept` 用于复核 VRP 回显。实际转发、收敛时间与保存后重开另行取证。
