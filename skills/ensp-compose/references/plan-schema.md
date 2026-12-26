# 规划 JSON（plan）字段手册

`.topo`、cfg、规划表、drawio 和验收用例都从规划派生。`forge lint` 和 `forge build` 共用基础及跨设备检查。`ospf.areas` 的元素须为对象，未知字段和错误的网络列表类型会报告到 `devices[i].ospf.areas[j]`。

```bash
cd scripts/ensp-forge
python3 -m ensp_forge.cli lint plan.json --json    # 退出码 2 解析失败 / 3 校验错误
python3 -m ensp_forge.cli build plan.json -o out/lab
```

示例 `examples/a1_chain_restaurant.json` 含 30 台设备、4 站点、7 VLAN。生成器见 `examples/gen_a1.py`。

## 1. 根结构

```json
{
  "name": "A1_连锁餐饮企业园区网",       // 必填，用于文件名与 README
  "scenario": "A1",                      // 可选
  "static_exit": false,                  // 小型静态路由教学场景可设 true
  "description": "……",
  "vlans":  [ VlanSpec, … ],
  "sites":  [ SiteSpec, … ],
  "devices":[ DeviceSpec, … ],
  "links":  [ LinkSpec, … ],
  "flows":  [ FlowSpec, … ]             // 可选，预期通信结果
}
```

## 2. 字段表

### FlowSpec

```json
{
  "flows": [
    {"source":"LabAC","destination":"10.81.10.21","protocol":"icmp","family":4,"expect":"allow"},
    {"source":"BlockedRouter","destination":"10.81.10.21","protocol":"icmp","family":4,"expect":"deny","control":"LabAC"}
  ]
}
```

`source` 和可选的 `control` 是两个不同的规划设备名。上例的 `BlockedRouter` 需换为实际经过隔离策略的设备。`destination` 为单播 IP，`family` 为数字 4 或 6。`protocol` 取 `icmp`、`tcp`、`udp`，`expect` 取 `allow` 或 `deny`。TCP 和 UDP 可填 `source_port`、`destination_port`，均为 1 至 65535 的整数。条件供推演和验收使用，不生成 ACL。

[离线推演](simulation.md)遇到依赖未填端口的规则时标为待验。控制台设备的 ICMP 使用设备选定的源地址。Windows 同机加 `--endpoints` 时，内置 PC 可作 ICMP 的 `source` 或 `control`，IPv6 需在该 PC 上声明静态 `terminal.ipv6`。在线判定阻断需要同轮从 `control` 到同一目标的可达证据和源设备完整的丢包统计。TCP、UDP 另行取证。示例见 [PC 双栈与 ACL](../scripts/ensp-forge/examples/pc_smoke.json) 和 [控制台发包](../scripts/ensp-forge/examples/compose_smoke.json)。

### VlanSpec
| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | int 1-4094，必填 | VLAN 号 |
| `name` | str，必填 | |
| `dept` / `purpose` | str | 规划表用 |
| `isolated` | bool | 仅规划表标注（生成器**不**下发端口隔离，别在报告里声称有） |
| `transit` | bool | 三层互联 VLAN，自动 NAT ACL 排除该网段，仅合并能精确覆盖的相邻业务段 |

### SiteSpec
| 字段 | 说明 |
|---|---|
| `code` | 必填，如 `HQ` / `BR1`，设备用 `site` 引用 |
| `name` | 展示名 |
| `vlans` | `{"10": "192.168.10.0/24", …}` 站点内 VLAN → 网段。除默认 VLAN 1 外须在顶层声明。`transit` 互联段在规划表中不列终端网关 |
| `gateway_host` | 默认 254，网关主机位 |
| `ipv6_prefix` | 如 `2001:db8:1::/48`；第 4 段 = VLAN 号十六进制（10→a，20→14，99→63） |

### DeviceSpec
| 字段 | 说明 |
|---|---|
| `name` / `model` | 必填。model 查 `forge models`；决定端口名、是否 console、设备 id |
| `role` / `site` | 角色说明、所属站点 code |
| `pos` | `[x, y]` 画布坐标，.topo/.drawio/拓扑图同源 |
| `vlans` | 本机要 `vlan batch` 的 VLAN 列表 |
| `ports[]` | `port` 使用 `forge ports` 输出的规范名称，连线也遵循此规则，拒绝 `/00` 等数字别名。`type` 可选 access（需 `vlan`）、trunk（需 `allow[]`，可 `pvid`）、routed（需 `ip`）、hybrid、unused。可附 `desc` |
| `svis[]` | `SviSpec`：`vlan` + `ip`（`a.b.c.d/nn`）或 `site`（自动取站点网段的网关地址）；`dhcp`、`dhcp_exclude[]`、`ipv6` |
| `subinterfaces[]` | `SubIfSpec`：`port` + `vlan` + `ip|site`，生成 `dot1q termination vid` + `arp broadcast enable`；`dhcp`、`ipv6`、`option43` |
| `loopback` | `{ip}` |
| `ospf` | `{process, router_id, areas:[{area:"0.0.0.0", networks:[…]}], default_route_advertise}` |
| `routes[]` | `dest` 填 IPv4 网段。`next_hop` 与 `interface` 至少给一个。指定出接口时须已配置 IPv4 且可转发，所给下一跳须在该口直连网段内。仅填非直连下一跳时提示核对递归路由。黑洞路由用 `interface: "NULL0"` 并省略下一跳。可选 `preference` 为 1 到 255 的整数 |
| `acls[]` | `{number 2000-3999, rules:["rule 5 permit source …"]}`，2000-2999 basic，否则 advanced |
| `acl_applies[]` | `{acl, interface, direction:"inbound"}` |
| `nat[]` | `easy-ip` 省略 `acl` 时生成高级 ACL 3999，先排除内部目的网段，再匹配业务源网段。`outbound` 必填 `acl`。自定义 ACL 需在本设备定义并自行维护豁免规则。 |
| `ipv6_acls[]`、`ipv6_acl_applies[]` | 高级编号 3000–3999，规则使用 `rule 5 deny ipv6 source 2001:db8:1:1e:: 64 destination 2001:db8:1:a:: 64`。A1 在 AR2240 终结子接口绑定。实测 S5700 物理口可回读规则但前缀过滤未生效。 |
| `subinterfaces[].ipv6_only` | 仅配置 IPv6，排斥 IPv4、DHCP、地址排除和 Option 43。AR2240 子接口启用 `ipv6 nd ns multicast-enable`。A1 总部核心承载 IPv4，AR 父口接无标签 VLAN 100，带标签的子接口承载 IPv6。 |
| `dhcp_enable` / `ipv6` | bool，启用 DHCP 或 IPv6 |
| `telnet` | bool，省略时保留设备默认状态。S3700、S5700 显式填 `false` 时，在线脚本和离线镜像都关闭 IPv4、IPv6 Telnet，并分别核验。其他机型的 `false` 仅跳过启用配置，不保证关闭已有服务。AC6005 不支持设为 `true` |
| `wlan` | 仅用于 AC6005。填写 `ssid`、`vlan` 和 `password`（8–63 个可打印 ASCII 字符）。`security` 限 `wpa2-psk`，`auth_mode` 限 `no-auth`，`ap_group` 默认 `default`。省略 `aps[]` 时登记同站点全部 AP。业务 VLAN 须在顶层和 AC 上声明，各 AP 站点须有对应网段。`capwap_source_vlan` 默认使用业务 VLAN，AC 上须有相应的 Vlanif。 |
| `terminal` | `TerminalSpec`，仅 PC/Server：`dhcp`（默认 true）、`ip`（dhcp=false 必填，`a.b.c.d/nn`）、`gateway`、`dns`、`ipv6`、`ipv6_gateway`、`dhcpv6` |

### LinkSpec
`{"a": "HQ-AR1", "a_port": "GigabitEthernet0/0/0", "b": "HQ-Core", "b_port": "GigabitEthernet0/0/24", "media": "Copper"}`

## 3. 直接可抄的片段

PC（DHCP + 静态 IPv6）：
```json
{"name": "HQ-PC-Cashier", "model": "PC", "role": "收银机", "site": "HQ", "pos": [180, 540],
 "terminal": {"dhcp": true, "ipv6": "2001:db8:1:a::100/64", "ipv6_gateway": "2001:db8:1:a::1"}}
```
Server（必须静态）：
```json
{"name": "Web-Server", "model": "Server", "site": "WAN", "pos": [900, 120],
 "terminal": {"dhcp": false, "ip": "200.1.2.2/24", "gateway": "200.1.2.254"}}
```

多设备配置直接查[完整 A1 规划](../scripts/ensp-forge/examples/a1_chain_restaurant.json)的 `devices` 和 `links`，按设备名对应两端接口。

- `HQ-Core` 在 GE0/0/2 过滤办公网 IPv4 流量。GE0/0/24 上联 `HQ-AR1`，Trunk 的 PVID 为 100，放行 10、20、30、40、99、100。`HQ-AR1` 的 `ipv6_only` 子接口负责总部双栈网段的 IPv6 网关和过滤。
- `BR1-AR1` 的管理子接口 VLAN 99 分配 AP 地址并下发 Option 43，业务 VLAN 50 承载无线终端流量。对照 `HQ-AC` 的 CAPWAP 源和 AP 名单检查跨站注册。

`capwap_source_vlan` 指定管理 VLAN 99，分店 AR 管理子接口的 `option43` 指向 192.168.99.5。集中管理时在 `wlan.aps` 显式列全总部和分店 AP，A1 使用 `["HQ-AP1", "HQ-AP2", "BR1-AP", "BR2-AP", "BR3-AP"]`。省略名单时只登记同站点 AP，分店 AP 可能显示 `nor` 却没有 VAP。`lint` 对遗漏发出提示，对名称错误、重复分配报错。

## 4. 设计模式（按题型套）

| 场景 | 做法 | 要点 |
|---|---|---|
| 单园区 | S5700 做核心（SVI 网关 + `dhcp select interface`），S3700 接入，AR2220 出口 NAT | 接入上联 Trunk，两端 pvid 都 99（管理） |
| 多分支互联 | 出口 AR 之间走 ISP（AR2220）+ WAN 交换机，全网单区域 OSPF area 0，HQ-AR `default_route_advertise` | ISP 也跑 OSPF 是课程题常见简化，答辩要主动说 |
| 分店网关 | 分店只有一台 AR：物理口 `GE0/0/0` 不配 IP，子接口 `GE0/0/0.<vid>` dot1q | 分店交换机上联 Trunk 全带标签、不带 pvid；交换机默认路由指 AR 子接口 `.254` |
| 出口 NAT | `nat: [{interface, kind: "easy-ip"}]`，A1 每台 ACL 3999 有 48 条规则 | 24 条内部目的豁免，24 条源网段转换 |
| ACL | S5700 在实际物理入口挂 inbound，A1 办公网从 HQ-Acc2 进入 HQ-Core 的 GE0/0/2 | 本版 Vlanif 下执行可能全局生效。先核对接线，多个入口分别配置 |
| WLAN | AC、AP 接 Trunk，PVID 99，允许 50 和 99。AC 的业务 VLAN 50 给 STA 发地址 | 管理 VLAN 99 给 AP 发地址，STA 不接网线 |
| IPv6 双栈 | 设备 `ipv6: true`，站点使用 `2001:db8:<站点>::/48`，第 4 段为 VLAN 十六进制，每网段网关 `::1/64`，PC 静态 `::100/64` | A1 总部通过 AR 子接口实现跨 VLAN 转发，跨站 IPv6 另行设计和验收 |
| Telnet | 设备 `telnet: true`（AC6005 除外） | 密码 `Huawei@123`，level 15 |

## 5. 校验器帮你拦什么

布尔字段填写 JSON 的 `true` 或 `false`。`acls[].rules` 每项是一行 `rule` 命令。`validate` 核对设备名、端口、VLAN、ACL、地址族、重复地址、静态网关和链路。Server 需指定静态 IP。坐标过近会提示。教学要求按 `static_exit` 区分，最终连通性仍需 `accept` 和终端实测。

## 6. 12 个设计坑（都是实际踩出来的）

| # | 现象 | 根因 | 正确做法 |
|---|---|---|---|
| 1 | NAT ACL 含非业务网段 | 互联 VLAN 混进 `_internal_nets` | 互联 VLAN 标 `transit: true` |
| 2 | PC 全 0.0.0.0 | `.topo` 没写 settings | PC 都给 `terminal`，`dhcp: true` |
| 3 | Server 没地址 | 只写了名字 | `terminal: {dhcp: false, ip, gateway}` |
| 4 | 其它站点学不到缺省路由 | 出口 AR 没通告缺省 | HQ-AR `ospf.default_route_advertise: true` |
| 5 | AP 生成空 cfg | compile 没跳过 ap 类别 | 已修；AP 永远不下发 |
| 6 | 重开后配置对不上 | UUID 随机 | 已改 uuid5（`stable_dev_id`）；已配置工程不覆盖 |
| 7 | 分店 PC 上不了网 | 交换机默认路由指向 `.1`，AR 子接口其实是 `.254` | 路由下一跳 = `gateway_host` |
| 8 | IPv6 网段 `:63:` | 第 4 段按整数位运算 | 是十六进制，文档写明 |
| 9 | 管理 VLAN 不通 | 核心 Trunk 缺 pvid 99，接入侧 untag 出来的管理帧被丢 | 两端 pvid 对称 |
| 10 | 分店 AR 子接口收不到帧 | 分店交换机上联 pvid 99，untag 帧到 AR 物理口没有 VLAN 标签被丢 | 连 AR 物理口的上联不带 pvid |
| 11 | AP 不入线 | AC 漏 `ap auth-mode no-auth` + `capwap source interface vlanif N` | `auth_mode` + AC 有该 VLAN 的 SVI 即自动生成 |
| 12 | 接口视图命令每条超时 | 提示符正则排除了 `/` | PROMPT_ANY 允许斜杠，只排除 `[Y/N]` 类提问 |
