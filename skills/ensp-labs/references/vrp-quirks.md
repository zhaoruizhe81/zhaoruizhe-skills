# eNSP 精简版 VRP 的脾气：命令差异、端口名、机型表

eNSP 自带的 VRP 是裁剪版，比真机少命令、语法更死。下面全是 1.3.00.200T 实测，报错时先来这里查，别去翻真机手册。

## 1. 不存在或不一样的命令

| 想做 | 真机写法 | eNSP 里 |
|---|---|---|
| 看 VLAN | `display vlan brief` | S5700 报 `Wrong parameter`；用 `display vlan` 或 `display port vlan` |
| 看文件 | `dir` | 交换机、AC 都报 `Unrecognized command`；只能信 `display saved-configuration` |
| 看 NAT | `display nat outbound all` | 不能加 `all`（Too many parameters）；`display nat outbound` 输出 `GigabitEthernet0/0/1  2000  100.1.1.2  easyip` |
| 看 ACL 应用 | `display traffic-filter applied-record` | S5700 用 `display current-configuration interface GigabitEthernet0/0/1` 核对实际接口及方向。全局过滤看不到归属，Vlanif 下绑定可能全局生效 |
| ping | `ping 1.1.1.1 -c 3` | **选项必须在目标前**：`ping -c 5 -a 192.168.10.254 192.168.20.254`；否则 `Too many parameters` |
| AC 保存 | `save flash:/vrpcfg.zip` | 只接受无参 `save`；`save <file>` 报 Unrecognized |
| AC 重定向 | `cmd 2>/dev/null` | 不支持（Too many parameters） |
| IPv6 路由 | OSPFv3 | 精简版不通告，IPv6 只做本地链路（SVI/子接口地址 + 静态 PC 地址） |
| 交换机物理口配 IP | `interface Vlanif` | S5700 物理口不能直接配 IP，必须 SVI；端口先 `portswitch`（幂等，重复报错由 BENIGN 吞掉） |
| Telnet 密码 | `set authentication password cipher` | AC6005 的 VTY 不支持标准密码命令 → AC 不配 Telnet，其它 AR/S 都行 |
| 关分页 | `screen-length 0 temporary` | 用户视图可用；驱动会自动按空格翻 `---- More ----`，不依赖它 |

## 2. 常见输出格式（写验收正则用）

- `display ospf peer brief`：表列 `Area Id / Interface / Neighbor id / State`，State 取值 `Full` / `2-Way` / `ExStart`。广播网（200.1.2.0/24 上 ISP + 3 台分店 AR）会选 DR/BDR，两个 DROTHER 之间停在 `2-Way` 是**正常**的。
- `display dhcp server statistics`：` Dhcp Discover  : 6` / ` Dhcp Request : 6` / ` Dhcp Release : 1` / ` Dhcp Offer : 6` / ` Dhcp Ack : 6`。
- `display acl 3000`：`Advanced ACL 3000, 3 rules` + 各 rule；`display acl 2000`：`Basic ACL 2000, 1 rules` + `rule 5 permit source 192.168.0.0 0.0.255.255`。
- `display telnet server status`：`TELNET IPV4 server :Enable`。
- `display ap all`：表列 `ID MAC Name Group IP Type State STA Uptime`，State `nor` = 正常，`fault` = 划组后 reset 中。
- `display vap all`：`AP ID AP name RfID WID BSSID Status Auth type STA SSID`，`ON` + `WPA2-PSK` + SSID。
- `display capwap configuration`：`Source interface : vlanif50`（VRP 把 `vlanif 50` 规范化成无空格）。
- `display ipv6 interface brief`：地址**大写**十六进制 `2001:DB8:1:A::1`，验收用 `contains_ci`。
- `display saved-configuration | include sysname` → `sysname HQ-Core`；空输出 = flash 没配置。

## 3. 端口命名

| 机型 | 端口 | 备注 |
|---|---|---|
| S5700 | `GigabitEthernet0/0/1` … `0/24` | 三层交换机，SVI 做网关 |
| S3700 | `Ethernet0/0/1` … `0/22`，另有 `GigabitEthernet0/0/1-2` | 二层接入 |
| AR2220 | `GigabitEthernet0/0/0` + `GigabitEthernet0/0/1-2`，`Ethernet0/0/0-7` | 两组 slot，.topo 里要分两行 |
| AR2240 | `GigabitEthernet0/0/0-2` | 实测三口 |
| AR1220 | `GigabitEthernet0/0/0-1` + `Ethernet0/0/0-7` | |
| Router | `GigabitEthernet0/0/0-2` | |
| USG5500 / USG6000V | 文件里存 `GE`，CLI 是 `GigabitEthernet1/0/x`（9 口） | 防火墙 |
| AC6005 | `GigabitEthernet0/0/1-8` | 从 1 开始编号 |
| AC6605 | 24 口 | 未核对 |
| AP6050 | `GigabitEthernet0/0/1-2` | 不下发配置 |
| PC / Server | 文件里存 `GE`，CLI `Ethernet0/0/1` | 无 console（`com_port=0`） |

查表：`forge models [--category router]`、`forge ports AR2220`；代码里 `get_spec(model)` / `ports_of` / `port_of(model, idx)` / `index_of(model, port)` / `check_port`。43 个机型里未核对的多是 AP/无线与老款，用前先 `forge ports` 确认。

## 4. 提示符与视图

- 用户视图 `<HQ-AR1>`，系统视图 `[HQ-AR1]`，子视图 `[HQ-AR1-GigabitEthernet0/0/0.50]`、`[HQ-AR1-ospf-1]`、`[HQ-AC-wlan-sec-prof-kfc]`，版本头 `[V200R003C00]` / `[V200R007C10SPC300]`。
- 判视图不能靠「有没有连字符」（设备名自带连字符），`ConsoleSession.view` 用 `~` 前缀与 `SUB_VIEW_HINTS` 判断。
- `PROMPT_ANY` 允许 `/`（接口视图），用负向前瞻排除 `[Y/N]` `[y/n]` `[n]` 这类短提问。**不要再把斜杠排除掉**，否则接口视图每条命令等满超时（46 条 11 分钟 → 修后 39 秒）。
- Y/N 追问：`run()` 自动答 `y`；`ap-group` 切换会先回一句 `Please choose 'YES' or 'NO' first` 再生效，属正常。

## 5. 耗时基线（修复后）

| 设备 | 条数 | 耗时 |
|---|---|---|
| S3700 交换机 | 46 | 约 35 秒 |
| AR（含子接口） | 119 | 约 90 秒 |
| AC6005 | 47 | 约 30 秒 |
| 单台 AR 启动到可下发 | — | 约 2 分钟 |

11 台 VM 占约 8GB 内存；16GB 机器上 eNSP_Client 崩过一次，崩溃重启后设备可能回到出厂（AC 就这样丢过配置）。关键配置后立即 `save` + Ctrl+S。
