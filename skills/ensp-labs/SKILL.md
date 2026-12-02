---
name: ensp-labs
description: 用代码驱动华为 eNSP 完成园区网/校园网/企业网仿真作业与实验：把网络规划（VLAN、IP、OSPF、NAT、ACL、DHCP、WLAN、IPv6、Telnet）写成一份 JSON，自动生成 .topo 工程、VRP 配置、规划表、拓扑图，再经 console 批量下发、自动验收、抓包截图取证，不手点 eNSP 界面。触发词：eNSP、ensp 作业、华为模拟器、ensp 工程、.topo、VRP 配置、VLAN 划分、Trunk、OSPF、NAT、ACL、DHCP、AC+AP、CAPWAP、IPv6 双栈、企业园区网、网络课程设计、网络工程师实验、ensp-forge。
---

# eNSP 实验自动化（ensp-labs）

**心法**：规划只写一次（JSON），其余全部派生；eNSP 只负责「跑」和「截图」，不负责「配」。手点 GUI 配几十台设备是负杠杆——同一份规划要同时喂给拓扑、配置、规划表、报告四样东西，手做必然对不上。

## 0. 先选路线

| 你手里有什么 | 路线 | 第一步 |
|---|---|---|
| 只有题目/需求，从零做 | A 全自动 | 写 `plan.json` → `validate` → `build` → eNSP 启动 → `provision` → `accept` |
| 已有别人给的或改过的 `.topo` | B 原地补配置 | `read_topo` 取端口映射 → 手写 delta 下发，或 build 后只 `patch` 终端 settings |
| 设备已在线，只要交文档/截图 | C 取证 | `accept --json` → PC 命令行截图 → tshark 抓包 |
| 配置下了但不通 | D 排错 | console 跑 `display` 看现状 → 对照第 5 节故障表，一次只改一个变量 |

## 1. 环境

- Windows + eNSP 1.3.00.200T + VirtualBox 7.2.8（需 ensp-vbox-shim 兼容包）+ Wireshark（tshark 免管理员）。**eNSP 工程路径必须纯英文**。
- eNSP 在 Windows、脚本在 mac 时：console 端口 2000+ 对 mac 开放（Windows 防火墙放行 2000-2020），文件经 `scripts/bridge.py` 摆渡。
- 工具链 `scripts/ensp-forge/`：Python ≥3.10，依赖仅 openpyxl；拓扑图 PNG 另需 matplotlib + 中文字体。开工先 `python3 scripts/selfcheck.py`。
- eNSP 内置的是裁剪版 VRP，命令比真机少，细节见 `references/vrp-quirks.md`。

## 2. 标准流水线（路线 A）

```bash
cd scripts/ensp-forge
# 1 规划：字段见 references/plan-schema.md，照 examples/a1_chain_restaurant.json 改
python3 -m ensp_forge.cli validate plan.json                 # 退出码 3 = 规划错误
python3 -m ensp_forge.cli build plan.json -o out/lab         # .topo + configs/ + 规划表.xlsx + 拓扑图.drawio + README
python3 -m ensp_forge.compiler.topo_png plan.json out/lab/topology.png
python3 -m ensp_forge.cli models && python3 -m ensp_forge.cli ports S5700   # 查机型与端口名
# 2 out/lab 整目录传到 Windows（bridge），eNSP 打开 .topo → Ctrl+A → Ctrl+Alt+A 启动，等 2-3 分钟
# 3 下发：--host 是 Windows IP；console 端口映射来自 .topo 的 com_port
python3 -m ensp_forge.cli provision out/lab/X.topo --host 192.168.1.142 --jobs 4   # 退出码 5 = 有设备失败
# 4 核对 + 验收：accept 含「配置保存」用例，防设备刚启动的假成功
python3 -m ensp_forge.cli accept plan.json --topo out/lab/X.topo --host 192.168.1.142 --json out/acceptance.json
# 5 eNSP 前台 Ctrl+S（scripts/win/ensp_keys.ps1 -Action save），整个工程目录打包即交付
# 6 终端截图 + Wireshark 抓包，见 references/windows-automation.md
```

## 3. 硬规则（违反任何一条都会返工）

1. 规划先过 `validate`。字段是严格模式，未知字段直接报错——这是保护，不是麻烦。
2. 改规划只改 JSON 再 `build`；手改的 cfg 下次 build 就没了。
3. 下发后必核对 `display saved-configuration | include sysname`。设备启动后 1 分钟内下发会「假成功」：`saved=True` 但 flash 是空的。
4. 关键配置落地立即 `save` + eNSP 前台 Ctrl+S。16GB 机器跑 11 台 VM 很挤，eNSP_Client 崩过，重启后配置可能丢。
5. 同一设备不要并发两条 telnet：eNSP console 是广播模式，两条会互相读到对方回显。
6. 配置载体：AR/AC/AP → `<UUID>/vrpcfg.zip`；交换机 → `<UUID>/flash.efz`（私有格式不可手编）；PC → `.topo` 的 `settings` 字符串；Server → `<UUID>/PC.xml`。交付工程 = 整个工程目录。
7. 已配置的工程要补终端参数用 `forge patch`（只改 settings，UUID 与其余字节原样）。**绝不用重新 build 的 `.topo` 覆盖已配置工程**，UUID 一变已保存配置就对不上。
8. AP 不下发配置（由 AC 通过 CAPWAP 下发）；AC6005 不配 Telnet；交换机物理口先 `portswitch`；S5700 物理口不能直接配 IP。

## 4. 验收分层

| 层 | 看什么 | 工具 | 产出 |
|---|---|---|---|
| L1 配置在 | saved-configuration 含 sysname；`display vlan` / `display ip interface brief` | `accept` | acceptance.json |
| L2 协议通 | OSPF Full、DHCP Offer>0、NAT 绑定、AP nor、IPv6 地址 | `accept --json` | 示例 76 条用例 |
| L3 终端通 | PC 命令行 ipconfig / ping（跨 VLAN、跨站、NAT 后 ttl、ACL 拦/放同图） | GUI + `shot_upload.ps1` | png |
| L4 抓包 | DHCP DORA、OSPF Hello、NAT 地址转换 | `tshark_capture.ps1` + `unwrap_pcap.py` | pcap + Wireshark 截图 |

## 5. 故障对照（细节在 references/）

| 现象 | 原因 | 处理 |
|---|---|---|
| PC 全是 0.0.0.0 | `.topo` 没 settings 或 `-simpc_dhcp_state 0` | plan 给 PC `terminal: {dhcp: true}`，已有工程用 patch 回写 |
| 下发极慢，每条等满超时 | 提示符正则把接口视图的 `/` 排除了 | 已修（PROMPT_ANY 允许斜杠）；自写脚本别再排除 |
| `saved=True` 但 saved-configuration 空 | 设备刚启动假成功 | 等 1 分钟重发，再核对 |
| AP 拿到 IP 但 `display ap all` 为空 | AC 缺 `ap auth-mode no-auth` + `capwap source interface vlanif N` | 补两条，约 45 秒入线 |
| AP nor 但没有 SSID | no-auth 的 AP 落在 default 组，没绑 VAP | `ap-id N / ap-name X / ap-group kfc` |
| 分店 AP 不上线 | 广播 CAPWAP 到不了 AC | 分店 AR 子接口 `dhcp server option 43 sub-option 3 ascii <AC IP>`，重启 AP |
| AC `save` 一直 System is busy | AP 在线时 AC6005 不让 save，Ctrl+S 会写空配置 | `tools/capture_vrpcfg.py` 抓 current 打包，Ctrl+S 之后覆盖 |
| 某台 console 无回显 | VM 卡住 | GUI 选中单台 Stop → Start，AR 约 2 分钟才起 |
| NAT ACL 25 条而不是 1 条 | transit VLAN 混进内网集合 | 该 VLAN 标 `transit: true` |
| 管理 VLAN 不通 | Trunk 两端 pvid 不对称（99 对 1） | 两端 pvid 对称；连 AR 物理口的上联不带 pvid |
| IPv6 网段 `:63:` 看不懂 | 第 4 段是 VLAN 号的十六进制 | 规划表写明 99 → 63 |
| ping 报 Too many parameters | 选项放在目标后面 | `ping -c 5 -a <源> <目标>` |
| tshark 抓不到 PC 的 DHCP | PC 与交换机在 eNSP_Client 内模拟，不走 VBox 隧道 | 抓分店 PC 经 AR 的流量，或 eNSP 右键「数据抓包」 |
| 分店 PC 上不了网 | 交换机默认路由指向不存在的 `.1` | 指向 AR 子接口的真实地址（`.254`） |

## 6. 交付

作业七件套按题目裁剪：需求分析书 docx / 拓扑图 png（`topo_png`）/ IP-VLAN 规划表 xlsx（build 产出）/ eNSP 工程目录（`.topo` + UUID 目录 + README：打开方式、密码、设备清单）/ 测试记录（acceptance.json + 截图 + pcap）/ 设计报告 / 答辩 PPT。文档用 docx、pptx skill 生成；**交付前用 WPS 另存一遍 docx**（docx-js 原版在部分旧 WPS 上报「试图打开文件时遇到错误」）并附 PDF 兜底。

## 参考索引

| 文件 | 何时读 |
|---|---|
| `references/plan-schema.md` | 写或改规划 JSON、选设计模式、避开 12 个设计坑 |
| `references/topo-format.md` | 手改 `.topo`、写 settings、patch、理解保存产物与 UUID |
| `references/vrp-quirks.md` | 命令报错、端口名、机型差异、display 替代写法 |
| `references/provisioning.md` | 写下发脚本、delta、假成功、AP/AC、单设备重启 |
| `references/windows-automation.md` | GUI 坐标、快捷键、截图、文件桥、tshark、VM 映射 |
| `references/acceptance-evidence.md` | 写自定义用例、取证清单、交付物映射 |

scripts：`selfcheck.py` 自检 / `bridge.py <port>` mac 文件桥 / `win/ensp_keys.ps1` 前台 + 热键 / `win/shot_upload.ps1` 截图上传 / `win/tshark_capture.ps1` 抓包 / `win/status.ps1` 状态 / `ensp-forge/` 工具链（CLI 说明见其 README.md，`forge --help`）。
