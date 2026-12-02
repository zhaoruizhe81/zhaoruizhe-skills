# 验收用例与取证

## 1. 跑验收

```bash
cd scripts/ensp-forge
python3 -m ensp_forge.cli accept plan.json --topo out/lab/X.topo --host 192.168.1.142 --jobs 4 --json out/acceptance.json
```
- 退出码 0 全过，6 = 有失败。`--json` 落每条用例的设备原始输出，写测试记录直接引用。
- 结果结构：`{passed, total, all_ok, cases:[{id, status, manual, device, title, command, expect, output}]}`。
- 执行方式：按设备分组、每组一个 console 会话顺序执行，不同设备并行（同设备并发会互相读到回显）。

## 2. 用例模型（`driver/acceptance.py`）

```python
Check(name, device, command, kind="ping" | "contains" | "contains_ci" | "absent" | "gt0", expect, manual=False)
```

| kind | 判定 |
|---|---|
| `ping` | 收到 ≥1 个回包即通过（首包常因 ARP 丢）；命令必须 `ping -c 5 [-a 源] 目标` |
| `contains` | 输出含 `expect` 子串 |
| `contains_ci` | 忽略大小写（IPv6 地址、Enable 等显示大小写不稳定） |
| `absent` | 输出不含 |
| `gt0` | 正则 `expect` 的 group(1) > 0（DHCP Offer 计数） |

`derive_checks(plan)` 自动生成的覆盖（示例 76 条 = 74 自动 + 2 手工）：

| 类别 | 条数（a1） | 典型命令 |
|---|---|---|
| 跨 VLAN 路由 | 15 | 核心以各网关为源 `ping -c 5 -a 192.168.10.254 192.168.20.254` |
| 站点互通 | 3 | HQ-Core ping 分店网关 |
| NAT | 8 | 4 台出口 AR `ping 200.1.2.2` + `display nat outbound` 含接口 + `display acl 2000` 含汇总规则 |
| DHCP | 5 | `display dhcp server statistics` 的 `Dhcp Offer` > 0 |
| OSPF | 7 | `display ospf peer brief` 含 Full |
| ACL | 4 | `display acl 3000` 三条 rule + `display current-configuration \| include traffic-filter` |
| Telnet | 12 | `display telnet server status` 含 Enable |
| WLAN | 2 | `display ap all` 含 nor、`display vap all` 含 SSID |
| IPv6 | 5 | `display ipv6 interface brief` 含 `2001:DB8` |
| 配置保存 | 13 | `display saved-configuration \| include sysname` |
| 手工 | 2 | ACL 拦截效果、终端 ping 截图（GUI 做） |

自定义用例：从 `acceptance.derive_checks` 的返回列表里追加 `Check(...)`，再 `run_checks(topo_path, checks, host=, timeout=25, jobs=4)` → `AcceptanceReport(results)`，`.text()` 打印、`.to_dict()` 落盘。

## 3. 写正则前先看真实输出

eNSP 输出与真机有差异（IPv6 大写、`vlanif50` 无空格、traffic-filter 行不带接口名）。先用 console `run(cmd, check=False)` 看一眼再写 `expect`，宁可 `contains` 短子串，不要长正则。

交换机 CPU 自发的 ping（`ping -a 192.168.30.254 192.168.40.254`）不经过 Vlanif30 入方向，**不能**用它判 ACL 失效；ACL 拦截必须用终端 PC 实测。

## 4. 证据清单（交作业/答辩）

| 证据 | 怎么拿 | 放哪 |
|---|---|---|
| 76 条用例 + 原始输出 | `accept --json` | 测试记录附录 |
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
