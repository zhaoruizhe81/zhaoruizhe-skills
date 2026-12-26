# 验收用例与取证

## 1. 跑验收

```bash
cd scripts/ensp-forge
printf 'Windows eNSP IP: '
read -r WIN_HOST
python3 -m ensp_forge.cli accept plan.json --topo out/lab/X.topo --host "$WIN_HOST" --jobs 4 --json out/acceptance.json
```
- 至少有一条自动项、全部通过且没有待补证的自动阻断项才返回 0，否则返回 6。缺设备、无控制台或映射重复会记录失败。`MANUAL` 单列，需另附证据。
- `--json` 仅接受新文件名，连接设备前检查路径。完整写入临时文件后通过同一文件系统的硬链接发布，目标已占用或文件系统不支持时终止。复测换新文件名。
- 报告包含 `project_id`、`resume_id`、通过数、`all_ok`、`uncovered` 和 `cases`。`project_id` 绑定规划内容、拓扑原文、UUID 目录中的启动文件和 PC 验收模式，完整复制到新目录仍可复判。`resume_id` 还绑定主机和可选保存归档。`uncovered` 列出静态路由、二层端口和未能匹配唯一服务 AC、本地 AP 或业务网段的 STA。各用例的 `output` 记录回显或失败原因。
- VRP 回显须匹配原命令并以 `<设备名>` 结束。实时验收、续验和离线复判共用判据。`ping` 核对 `-a` 源地址、目标、逐包序号、字节数、超时和收发统计。业务源或对照源不得以本机地址验证通信。PC 还会按本次 `ipconfig` 检查实际租约、IPv6 及映射地址。
- 独立复判用 `forge diff plan.json --topo out/lab/X.topo --runtime out/acceptance.json --require-runtime`。要求 `scope=full`、布尔值 `endpoints`、匹配的工程指纹、完整的用例清单和一致的统计。即使多项共用一张表，每个自动项也须保留自己的成功记录和非空回显。缺证、范围不符或复判失败时退出 8。表格快照矛盾时报告 `conflict`。旧报告可用普通 `diff` 回顾，交付时重新验收。`uncollected` 中的人工项与未覆盖项目另附证据。
- [flows](plan-schema.md#flowspec) 中 `deny` 收到应答即失败。自动阻断项只有在 5 发 0 收、100% 丢包且同轮对照源可达同一目标时才通过。仅超时或缺少对照时转 `MANUAL` 且 `all_ok=false`。TCP、UDP 和默认模式的 PC 源测试另取证。
- [Windows 同机 `--endpoints`](operations.md#内置-pc-命令与验收) 校验拓扑 MAC、设置页模式和 `ipconfig`。静态地址核对前缀和网关。DHCP 比对地址池、网关及排除范围，允许合法租约变动，池归属不明确时不通过。已声明的静态 IPv6 地址及显式网关也须匹配。源地址未通过时跳过发包并报告失败。
- `pc_ip` 和 PC 的 `flow`、`control` 保留本次 `PC>` 文本，离线复判要求地址证据和测试记录唯一。允许项至少收到一次有效应答。部分丢包仍须按交付要求检查。单条放行和阻断测试只覆盖对应目标，截图与整张 ACL 的效果继续单列。
- 执行方式：按设备分组、每组一个 console 会话顺序执行，不同设备并行（同设备并发会互相读到回显）。

## 2. 用例模型（`driver/acceptance.py`）

```python
Check('检查出口连通性', 'HQ-AR1', 'ping -c 5 200.1.2.2', kind='ping')
```

| kind | 判定 |
|---|---|
| `ping` | VRP 命令写作 `ping -c 5 [-a 源] 目标`。核对设备提示符、目标、逐条应答、5 发统计和丢包率。有应答即判可达。阻断需同目标 5 发 0 收且同轮对照可达 |
| `contains` | 输出含 `expect` 子串 |
| `contains_ci` | 忽略大小写（IPv6 地址、Enable 等显示大小写不稳定） |
| `absent` | 输出不含 |
| `gt0` | 正则 `expect` 的 group(1) > 0（DHCP Offer 计数） |

`derive_checks(plan)` 从 A1 示例推导出 361 条用例，含 358 条自动和 3 条手工。早期报告未单独采集 39 条 IPv4 检查和 24 条 DHCP 接口检查，部分接口可从已有配置回显复判。同一设备同轮复用相同的有效 `display` 回显，逐项判定。每次 ping 独立执行。连续两次控制台通信失败后，该设备剩余项目标为失败并注明未执行，恢复连接后重新验收。

| 类别 | 条数（a1） | 典型命令 |
|---|---|---|
| 本机网关 | 15 | 核心以各网关为源 `ping -c 5 -a 192.168.10.254 192.168.20.254`，跨 VLAN 转发另用 PC 验证 |
| IPv4 地址 | 39 | `display ip interface brief` 要求每个目标接口唯一匹配、地址与前缀一致，物理和协议状态均为 up，兼容 `up(s)`、`up(l)` |
| 站点互通 | 3 | HQ-Core ping 分店网关 |
| NAT | 200 | 4 台出口各查外网服务器、出口绑定、24 条内部目的豁免和 24 条业务源规则。实际转换需抓包 |
| DHCP | 29 | 5 台设备的 Offer 与 ACK 须大于零。另查 24 个 SVI 或子接口的 `dhcp select interface`、排除地址和 Option 43。S5700 会合并相邻的排除地址，按实际覆盖范围核对，少排或多排一个地址均失败。实际租约另查终端或 DHCP 抓包 |
| OSPF | 7 | 要求唯一匹配的进程头、各区域接口上的完整邻居集合和状态。未指定 Router ID 时校验实际 ID 有效、无重复、数量相符，设备身份需另核。广播网允许 DROTHER 间 2-Way，至少与两台邻居 Full，只有一个邻居时须 Full |
| ACL | 4 | `display acl 3000` 按生效顺序核对整组规则，报告第一处冲突，包括额外的优先放行规则。另查 GE0/0/2 内的绑定方向与编号 |
| Telnet | 12 | `display telnet server status` 核对 IPv4 服务启用状态，登录另测 |
| WLAN | 3 | 5 台 AP6050 的编号、名称、组和 MAC 对应且均 `nor`。每台的射频 0、1 在 WID 1 各有唯一一条 `ON` 记录，10 个 BSSID 互异，SSID 和认证方式匹配。按本地 AP 核对 STA 的射频、频段、WLAN、MAC、VLAN、SSID 及三张表的终端数。按业务接口检查地址，排除网关、静态占用和 DHCP 排除范围，再核对 AC 的反向 ping |
| IPv6 ACL | 4 | HQ-AR1 上检查 ACL 3001 表头、条数、全部规则编号、顺序和内容，以及 GE0/0/0.30 入方向绑定。额外的提前放行也会失败。转发另从办公终端验证 |
| IPv6 | 29 | 5 份 `display ipv6 interface brief` 按接口核对地址，另查 24 个接口的配置和前缀长度 |
| 配置保存 | 13 | `display saved-configuration \| include sysname` 核对完整设备名 |
| 手工 | 3 | IPv4 与 IPv6 ACL 拦截效果、终端 ping 截图 |

自定义用例可在 `derive_checks(plan)` 返回列表中追加 `Check(...)`。调用 `report = run_checks(topo_path, checks, host=host, timeout=25, jobs=4)`，用 `report.text()` 查看结果，用 `report.to_dict()` 导出数据。

## 3. 写正则前先看真实输出

先用 console `run(cmd, check=False)` 留存实际输出。写匹配条件时要排除回显、表头、相似设备名和其它接口的配置。给正确与错误输出各写一条回归测试。

交换机自身发出的 ping 不经过终端接入口。用同一台源 PC 测试绑定前后的同一目标，再测一个应放行的地址。S5700 的 `traffic-filter` 要绑定物理口，在 Vlanif 视图下发可能意外全局生效。

## 4. 证据清单（交作业/答辩）

| 证据 | 怎么拿 | 放哪 |
|---|---|---|
| 用例状态和原始输出 | `accept --json` | 测试记录附录 |
| PC 截图：双栈 ipconfig、跨 VLAN、跨站 NAT（ttl）、ACL 拦/放同屏、IPv6 ping、重开工程后再 ipconfig | GUI Command 页 + `shot_upload.ps1` | 测试记录「终端测试」 |
| Wireshark 三张：DHCP DORA、OSPF Hello、NAT 地址转换 | `tshark_capture.ps1` + `unwrap_pcap.py` + wireshark.exe 截图 | 测试记录「抓包分析」 |
| `display ap all` / `vap all` 全量输出 | console 抓到文本 | WLAN 小节 |
| 工程目录（打开即已配置） | 最后一次 Ctrl+S 后 `Compress-Archive` | 交付物 |

## 5. 交付物映射

| 交付物 | 来源 |
|---|---|
| 需求分析书 / 设计报告 | 规划事实（plan）+ 验收结果 + 踩坑表；docx skill |
| 拓扑图 | `python3 -m ensp_forge.compiler.topo_png plan.json out.png`（matplotlib + 中文字体）；drawio 由 build 附带 |
| IP-VLAN 规划表 | build 产出的 xlsx |
| eNSP 工程文件 | 工程目录 zip + README（打开方式、Telnet 密码 `Huawei@123`、WiFi 密码、设备清单、AC zip 注意事项） |
| 测试记录与抓包 | acceptance.json + 截图 + pcap + 本文第 4 节 |
| 答辩 PPT | pptx skill；拓扑图、截图、用例分布、踩坑表 |

docx 交付前用 WPS 另存并附 PDF——docx-js 产出的文件在部分旧 WPS 上报「试图打开文件时遇到错误」，静态检查查不出，WPS 原生序列化最稳。
