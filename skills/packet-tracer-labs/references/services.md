# Server、无线与终端 IPv6

[服务样例](../examples/services/plan.json)用一台正常服务器和一台关停服务的服务器做对照。[无线样例](../examples/wireless/plan.json)用两台固定地址 PC 对照正确和错误 SSID，另用 Laptop 检查动态取址。两份规划默认选择 9.0.1。

## 版本与证据

本地依赖为 `packet-tracer-pkt-format 0.4.1`。两个版本均已生成 `.pkt`，解码检查 XML，并用 `verify` 和 `native.read_packet` 比对配置。2026-12-26 另用 8.2.0 目标规划在 Windows 实测。9.0.1 仅验证了离线生成和回读。不同版本使用同一套模板，兼容性结论限于表中组合。

| 设备与项目 | Windows PT 8.2.0.0162 | 9.0.1.0858 | 字段依据和剩余验证范围 |
| --- | --- | --- | --- |
| Server-PT 的 DNS | `www.lab.test` 解析到 `192.168.61.10` | 离线通过 | `A-REC` 来自 `Meraki-MX65W` 模板。关闭 DNS、TTL 到期仅有配置检查 |
| Server-PT 的 HTTP | 用域名读到 `Lab 61`，关闭对照超时 | 离线通过 | 服务器模板中两份首页同步修改，种子工程有一份 |
| Server-PT 的 DHCP | Client 取得 `.100/24`，网关 `.1`，DNS `.10` | 离线通过 | 生成时将模板的重复 `FastEthernet0` 绑定合并为一条 |
| Server-PT 的 FTP | `reader` 登录并列目录，关闭对照超时 | 离线通过 | 回存时核对账号及权限。实际上传、下载与权限拒绝待测 |
| Linksys-WRT300N | LAN 上 Mobile 取到 `192.168.71.100/24`，网关 `.1` | 离线通过 | 开放无线与 DHCP 池参照 `wireless.pppoe.pkt`。本例 WAN 未接上游 |
| PC-PT 与 Laptop-PT 无线 | 同 SSID 的 PC 和 Laptop 均能访问 Wired，异 SSID 的 PC 未关联，0/4 | 离线通过 | `Linksys-WMP300N` 和 `PT-LAPTOP-NM-1W`，未覆盖加密模式 |
| 终端静态 IPv6 | PC 到 Server 同网段 4/4，WAN 两台 PC 跨网段 4/4 | 离线通过 | Laptop 的静态 IPv6 仅做字段回读 |

原生参照片来自本次工作区的 `out/pt-check/samples/`。`dhcp_apipa.pkt` 为 6.1.0，`wireless.pppoe.pkt` 为 7.1.0，`hr-wireless-ap.pkt` 为 7.2.0。`out/pt-check/results/resaved.pkt` 为 8.2.0.0162，PC 有独立的 `BLUETOOTH_PORT/PORT` 和空的 `IPV6_ADDRESSES`。测试用合成的辅助口覆盖原层级及 `MODULE/PORT` 层级，无需分发这些样本。

## 编写规划

`services.validate(device, target)` 规范化展开副本。`services.apply(lab, ref, device, target)` 按 `Lab.add_device` 返回的引用配置新设备，随后由构建器在最终网卡上设置 IPv4。`services.read(engine)` 只读取原生 `ENGINE`，返回适用的 `services`、`wireless`、`ipv6`、`gateway6`。无法唯一确定的配置抛出带字段位置的 `ValueError`，导入时查看 `warnings` 和 `source.devices`。原稿返修保留原生未识别字段，勿用 `apply` 重建原稿。

### Server-PT

`services` 中每一项均用布尔值 `enabled` 控制。省略的四项服务按关闭展开，移除对应的模板首页内容、账号、记录或地址池。关闭服务时仍可显式保留其配置。HTTPS、TFTP、邮件、AAA 等其他原生服务不由这四项控制。

| 规划字段 | 约束和缺省值 | 原生位置，均从 `ENGINE` 起算 |
| --- | --- | --- |
| `http.page` | 首页文本，换行统一为 LF，传入原始 HTML。省略时首页为空 | `HTTP_SERVER/ENABLED` 及各 `FILE_MANAGER` 中 `http:` 目录下 `index.html` 的 `FILE_CONTENT/TEXT` |
| `dns.records[]` | 每项有 `name`、`ip`，可选整数 `ttl`，默认 86400 秒。仅支持 IPv4 A 记录，主机名忽略大小写判重 | `DNS_SERVER/ENABLED` 与 `NAMESERVER-DATABASE/RESOURCE-RECORD` 下的 `TYPE`、`NAME`、`TTL`、`IPADDRESS` |
| `dhcp.pools[]` | 每项有唯一 `name`、网段 `network`、含两端的 `start` 与 `end`，可选 `gateway`、`dns`。启用时服务器需有固定 IPv4，至少一个池 | `DHCP_SERVERS/ASSOCIATED_PORTS/ASSOCIATED_PORT/DHCP_SERVER` 的 `ENABLED` 和 `POOLS/POOL` |
| `ftp.accounts[]` | 每项有 `username`、`password` 和可选 `permissions`。启用时至少一个账号。权限用 `RWDNL` 中不重复的字符，默认 `RL` | `FTP_SERVER/ENABLED` 和 `USER_ACCOUNT_MNGR/ACCOUNT` 内的 `USERNAME`、`PASSWORD`、`PERMISSIONS` |

同一服务器内的池网段须互不重叠，起止地址避开网络地址、广播地址、服务器、池网关和池 DNS。`MAX_USERS` 等于末址减首址再加一。租约由 PT 运行时分配。规划、展开文件、设备配置和原生回读均可含明文 FTP 口令，样例使用专用实验账号。

**8.2.0 的 FTP 账号需要回存复查。** 只声明 `reader` 时，PT 保存后额外生成了拥有 `RWDNL` 的 `cisco` 账号。`verify --resaved` 将此列为差异。样例显式将 `cisco` 限制为 `L`，保留 `reader` 的 `RL`，实测回存后只改变了账号顺序。工具会在 `decisions` 提醒风险，不会向用户规划自动添加账号。FTP 关闭且规划中没有账号时，PT 自带的缺省账号单独列入 `normalized`。

### 无线与静态 IPv6

- `Linksys-WRT300N` 的 `wireless` 需要 `ssid` 和 `lan`，例如 `192.168.71.1/24`。`wan` 默认 `dhcp`，填写静态 CIDR 时需提供同网段 `gateway`，WAN 与 LAN 须分网。`dns` 为路由器自身使用的 DNS。`dhcp` 默认关闭，启用时填 `enabled`、`start`、`end`，可选 `dns`。生成会清除模板遗留的 WEP、端口转发、访问策略和 DMZ 目标。
- PC 与 Laptop 填 `"wireless":{"ssid":"Room71"}`。SSID 长度为 1 至 32 个 UTF-8 字节。自动替换原有网卡，保留新设备的 MAC 和 BIA，端口变为 `Wireless0`。无线端无需 `modules` 或 `links`。`WIRELESS_CLIENT/WIRELESS_COMMON`、`CURRENT_PROFILE` 和匹配的 `PROFILES` 一同写入。WRT 使用 `WIRELESS_SERVER/WIRELESS_COMMON`。认证与加密值均为 `0`。仅支持开放网络，其他认证、PPPoE 和多网卡选择需人工核对。
- 终端 `ipv6` 使用单个静态 CIDR。可选的 `gateway6` 使用同前缀单播地址或链路本地地址。端口 `IPV6_ADDRESSES/IPV6_ADDRESS` 写 `ADDRESS`、`PREFIX`、`TYPE=0`，关闭自动配置和 DHCPv6，从网卡 MAC 生成链路本地地址，同时写 `GATEWAYV6` 和 `IPV6_PORT_GATEWAY`。`eBluetooth` 辅助口不参加主网卡选择。动态 IPv6、多个 IPv6 和其他地址类型需在 PT 核实。

## 定向复查

从仓库根目录执行。测试为两个版本分别构建，检查原生字段，并注入首页冲突、服务开关变化、地址池计数错误、无线配置冲突、网关不一致等故障。

```bash
python3 -B -m pytest -q -p no:cacheprovider scripts/test_services.py
PYTHONPATH=scripts python3 -B -m pkt_compose lint examples/services/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose lint examples/wireless/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/services/plan.json
PYTHONPATH=scripts python3 -B -m pkt_compose simulate examples/wireless/plan.json
```

未补租约时，服务样例的 `lease-ping` 为 `UNKNOWN`，其余 8 项符合规划。无线样例的 3 项均因缺少关联证据为 `UNKNOWN`。两条推演命令都返回 3。静态放行仅表示可转发，DNS 应答、网页内容和 FTP 权限仍需应用层验证。

1. 服务样例中核对 `Client` 获得 `192.168.61.100` 至 `.119` 的地址，网关 `.1`、DNS `.10`。在 `Probe` 解析 `www.lab.test`，访问首页确认 `Lab 61`，使用样例账号验证 FTP 列目录、读取和写入限制。对 `Closed` 先确认 ping 通，再检查 DNS、HTTP、FTP 均已关闭。
2. 核对 `Probe` 与 `Server` 的 IPv6 地址、前缀和网关，分别 ping `2001:db8:61::10` 与 `2001:db8:61::1`。样例覆盖同网段通信，另需跨网段目标验证默认路由。
3. 无线样例中让 `Mobile` 与 `Desk` 关联 `Room71`，核对 `Mobile` 的租约在 `192.168.71.100` 至 `.119`，两者均应能访问 `Wired`。`Other` 使用错误的 `Room72`，同时记录未关联状态和 `Desk` 访问同一目标的结果。WAN 未接上游，另需实机补验 WAN 取址与静态出口。
4. 按目标版本分别留存首次打开、保存重开和模拟断电恢复后的记录。缺少实际租约、关联状态或应用层结果时保持待验。
