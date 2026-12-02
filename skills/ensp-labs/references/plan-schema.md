# 规划 JSON（plan）字段手册

规划是唯一数据源：`.topo`、cfg、规划表、drawio、验收用例全部从它派生。字段严格模式——写了表里没有的键直接报错（`SpecError`），先 `forge validate` 再往下走。

```bash
cd scripts/ensp-forge
python3 -m ensp_forge.cli validate plan.json        # 退出码 2 解析失败 / 3 校验错误
python3 -m ensp_forge.cli build plan.json -o out/lab
```

示例：`examples/a1_chain_restaurant.json`（29 台、4 站点、7 VLAN，生成器 `examples/gen_a1.py` 展示如何用代码拼 JSON）。

## 1. 根结构

```json
{
  "name": "A1_连锁餐饮企业园区网",       // 必填，用于文件名与 README
  "scenario": "A1",                      // 可选
  "description": "……",
  "vlans":  [ VlanSpec, … ],
  "sites":  [ SiteSpec, … ],
  "devices":[ DeviceSpec, … ],
  "links":  [ LinkSpec, … ]
}
```

## 2. 字段表

### VlanSpec
| 字段 | 类型 | 说明 |
|---|---|---|
| `id` | int 1-4094，必填 | VLAN 号 |
| `name` | str，必填 | |
| `dept` / `purpose` | str | 规划表用 |
| `isolated` | bool | 仅规划表标注（生成器**不**下发端口隔离，别在报告里声称有） |
| `transit` | bool | 三层互联 VLAN。标了它 `_internal_nets` 才会跳过，NAT ACL 才能汇总成一条 |

### SiteSpec
| 字段 | 说明 |
|---|---|
| `code` | 必填，如 `HQ` / `BR1`，设备用 `site` 引用 |
| `name` | 展示名 |
| `vlans` | `{"10": "192.168.10.0/24", …}` 站点内 VLAN → 网段 |
| `gateway_host` | 默认 254，网关主机位 |
| `ipv6_prefix` | 如 `2001:db8:1::/48`；第 4 段 = VLAN 号十六进制（10→a，20→14，99→63） |

### DeviceSpec
| 字段 | 说明 |
|---|---|
| `name` / `model` | 必填。model 查 `forge models`；决定端口名、是否 console、设备 id |
| `role` / `site` | 角色说明、所属站点 code |
| `pos` | `[x, y]` 画布坐标，.topo/.drawio/拓扑图同源 |
| `vlans` | 本机要 `vlan batch` 的 VLAN 列表 |
| `ports[]` | `PortSpec`：`port` 必填；`type` access（需 `vlan`）/ trunk（需 `allow[]`，可 `pvid`）/ routed（需 `ip`）/ hybrid / unused；`desc` |
| `svis[]` | `SviSpec`：`vlan` + `ip`（`a.b.c.d/nn`）或 `site`（自动取站点网段的网关地址）；`dhcp`、`dhcp_exclude[]`、`ipv6` |
| `subinterfaces[]` | `SubIfSpec`：`port` + `vlan` + `ip|site`，生成 `dot1q termination vid` + `arp broadcast enable`；`dhcp`、`ipv6`、`option43` |
| `loopback` | `{ip}` |
| `ospf` | `{process, router_id, areas:[{area:"0.0.0.0", networks:[…]}], default_route_advertise}` |
| `routes[]` | `{dest, next_hop | interface, preference}` 静态路由 |
| `acls[]` | `{number 2000-3999, rules:["rule 5 permit source …"]}`，2000-2999 basic，否则 advanced |
| `acl_applies[]` | `{acl, interface, direction:"inbound"}` |
| `nat[]` | `{interface, kind:"easy-ip" | "outbound", acl}`。easy-ip 自动生成 ACL 2000 `permit 192.168.0.0/16` 一条（transit 标对才会汇总） |
| `dhcp_enable` / `telnet` / `ipv6` | bool，总开关。Telnet 生成 vty 0-4 密码 `Huawei@123` level 15 |
| `wlan` | `WlanSpec`：`ssid`、`vlan`、`security`（wpa2-psk）、`password`、`ap_group`（默认 default）、`auth_mode`（no-auth）、`capwap_source_vlan`、`aps[]`（不写 = 同站点全部 AP） |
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
核心三层交换机（SVI + DHCP + Trunk + ACL）：
```json
{"name": "HQ-Core", "model": "S5700", "site": "HQ", "vlans": [10,20,30,40,50,99,100],
 "dhcp_enable": true, "ipv6": true, "telnet": true,
 "ports": [
   {"port": "GigabitEthernet0/0/1", "type": "trunk", "allow": [10,20,30,40,50,99], "pvid": 99, "desc": "to HQ-Acc1"},
   {"port": "GigabitEthernet0/0/24", "type": "access", "vlan": 100, "desc": "to HQ-AR1"}],
 "svis": [
   {"vlan": 10, "site": "HQ", "dhcp": true}, {"vlan": 20, "site": "HQ", "dhcp": true},
   {"vlan": 99, "site": "HQ"}, {"vlan": 100, "ip": "10.1.0.2/30"}],
 "ospf": {"process": 1, "router_id": "1.1.1.1", "areas": [{"area": "0.0.0.0", "networks": ["10.1.0.0/30", "192.168.10.0/24"]}]},
 "acls": [{"number": 3000, "rules": [
   "rule 5 deny ip source 192.168.30.0 0.0.0.255 destination 192.168.10.0 0.0.0.255",
   "rule 10 deny ip source 192.168.30.0 0.0.0.255 destination 192.168.40.0 0.0.0.255",
   "rule 100 permit ip"]}],
 "acl_applies": [{"acl": 3000, "interface": "Vlanif30", "direction": "inbound"}]}
```
分店路由器（单臂 + DHCP + NAT + OSPF + Option 43）：
```json
{"name": "BR1-AR1", "model": "AR2220", "site": "BR1", "dhcp_enable": true, "ipv6": true, "telnet": true,
 "ports": [{"port": "GigabitEthernet0/0/1", "type": "routed", "ip": "200.1.2.11/24", "desc": "to ISP"}],
 "subinterfaces": [
   {"port": "GigabitEthernet0/0/0", "vlan": 10, "site": "BR1", "dhcp": true},
   {"port": "GigabitEthernet0/0/0", "vlan": 50, "site": "BR1", "dhcp": true, "option43": "192.168.50.254"},
   {"port": "GigabitEthernet0/0/0", "vlan": 99, "site": "BR1"}],
 "nat": [{"interface": "GigabitEthernet0/0/1", "kind": "easy-ip"}],
 "ospf": {"process": 1, "router_id": "3.3.3.3", "areas": [{"area": "0.0.0.0", "networks": ["200.1.2.0/24", "192.168.110.0/24"]}]}},
```
AC（WLAN）：
```json
{"name": "HQ-AC", "model": "AC6005", "site": "HQ", "vlans": [50, 99], "dhcp_enable": true,
 "ports": [{"port": "GigabitEthernet0/0/1", "type": "trunk", "allow": [50, 99], "pvid": 99, "desc": "to HQ-Acc2"}],
 "svis": [{"vlan": 50, "site": "HQ", "dhcp": true}, {"vlan": 99, "ip": "192.168.99.5/24"}],
 "ospf": {"process": 1, "router_id": "7.7.7.7", "areas": [{"area": "0.0.0.0", "networks": ["192.168.50.0/24", "192.168.99.0/24"]}]},
 "wlan": {"ssid": "KFC-WiFi", "vlan": 50, "security": "wpa2-psk", "password": "Kfc@2026", "ap_group": "kfc"}}
```
AC 自己给 AP 发地址时，`_wlan` 看到它有 VLAN 50 的 SVI 就会生成 `capwap source interface vlanif 50`；分店 AP 跨三层靠分店 AR 子接口的 `option43`。

## 4. 设计模式（按题型套）

| 场景 | 做法 | 要点 |
|---|---|---|
| 单园区 | S5700 做核心（SVI 网关 + `dhcp select interface`），S3700 接入，AR2220 出口 NAT | 接入上联 Trunk，两端 pvid 都 99（管理） |
| 多分支互联 | 出口 AR 之间走 ISP（AR2220）+ WAN 交换机，全网单区域 OSPF area 0，HQ-AR `default_route_advertise` | ISP 也跑 OSPF 是课程题常见简化，答辩要主动说 |
| 分店网关 | 分店只有一台 AR：物理口 `GE0/0/0` 不配 IP，子接口 `GE0/0/0.<vid>` dot1q | 分店交换机上联 Trunk 全带标签、不带 pvid；交换机默认路由指 AR 子接口 `.254` |
| 出口 NAT | `nat: [{interface, kind: "easy-ip"}]`，ACL 2000 一条 `192.168.0.0/16` | 分店互访源地址也会被改写，ping 不受影响，报告里说明 |
| ACL | 高级 ACL 挂在网关 SVI inbound（如 Vlanif30） | 只保护挂载方向的流量；跨站流量不经过它 |
| WLAN | AC6005 接接入交换机 Trunk（allow 业务 VLAN + 管理 VLAN，pvid 管理）；AP 接 access 业务 VLAN；AC 的业务 VLAN SVI 开 DHCP 给 AP 发地址 | AP 管理与业务同一 VLAN 是简化做法 |
| IPv6 双栈 | 设备 `ipv6: true`，SVI/子接口配 `2001:db8:<站点>::/48`，第 4 段 VLAN 十六进制，网关 `::1/64`，PC 静态 `::100/64` | eNSP 精简 VRP 不通告 OSPFv3，IPv6 只做本地链路 |
| Telnet | 设备 `telnet: true`（AC6005 除外） | 密码 `Huawei@123`，level 15 |

## 5. 校验器帮你拦什么

`spec/validate.py`：设备名唯一、VLAN 已定义、端口属于机型（`check_port`）、SVI 的 VLAN 在 `vlans` 里、NAT 接口存在、Server 必须 `dhcp=false` 且有 `ip`、链路两端设备与端口存在、`pos` 不重叠、必做项（DHCP ≥2 网段、有 OSPF / NAT / ACL / Trunk / SVI）。校验通过只说明规划自洽，**不说明 eNSP 跑得通**——那要靠 `accept` 和终端实测。

## 6. 12 个设计坑（都是实际踩出来的）

| # | 现象 | 根因 | 正确做法 |
|---|---|---|---|
| 1 | NAT ACL 生成 25 条 | 互联 VLAN 混进 `_internal_nets`，跨度太大算不出 /16 | 互联 VLAN 标 `transit: true` |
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
