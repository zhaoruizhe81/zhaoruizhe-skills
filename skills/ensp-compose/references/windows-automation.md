# Windows 侧自动化：eNSP GUI、截图、文件桥、抓包

eNSP 在 Windows 上运行，Mac 通过同一局域网访问。下发和验收使用 Windows 的局域网 IP，截图上传和文件桥使用从 Windows 可访问的 Mac 局域网 IP。Mac 通过 `windows` MCP（`tools.windows.*`）操作桌面，通过 telnet 连接控制台（Windows 防火墙放行 2000-2020），通过 HTTP 文件桥传文件。

## 1. 限制与规矩

- `tools.windows.PowerShell` 单次 **30 秒硬超时**，命令里 `Start-Sleep` 总和别超 25 秒；长任务用 `Start-Process -PassThru` 放后台再轮询。每次调用都是新进程，`Add-Type` 要重新加。
- `execute` 里没有 `setTimeout`，延时用 PowerShell `Start-Sleep`。
- 单台启停可右键设备并核对菜单，菜单不弹时走 Menu → Tools。批量操作可用 Ctrl+A 全选 → Ctrl+Alt+A 启动 / Ctrl+Alt+C 停止。
- eNSP 窗口不在前台时 Ctrl+S 无效。`scripts/win/ensp_keys.ps1` 封装了前台化（user32 `SetForegroundWindow` + `ShowWindow(3)` + `Shell.Application.MinimizeAll`）+ SendKeys。
- 工程**打开状态下**不要覆盖 `.topo`；eNSP 没有「关闭工程」，用 Menu → File → Exit（弹保存选 Yes）。

## AR 卡在 `##` 或 `ST_Booting` 超时 10060

`selfcheck` 在本机离线运行。设备启动后用 `forge doctor Lab.topo --host "$WIN_HOST" --wait 180` 验证真实 VRP。单台可用 `--port` 代替拓扑，端口取自当前工程 `com_port`。同一端口避免同时下发、验收或手工输入。Tiny Core 停在 `box login:` 时，VRP 仍可能已在 eNSP 串口就绪。

1. 同环境用未接线、未导入配置的同型号设备做对照。空白机也超时，先查启动链路。只有预置机失败时，比较拓扑参数、UUID 与启动包。
2. Windows 运行 `pwsh -File scripts/win/ar_boot.ps1`，默认只读。多张活动 VirtualBox Host-Only 网卡时用 `-InterfaceIndex` 指定一张。脚本要求该卡有一个首选 IPv4 /24 地址。`history` 是当天的历史报错，需按本次启动时间核对。区分对外的 console 端口与 Windows 到虚拟机的 TCP 56789。
3. 以 Host-Only 地址 `192.168.56.1` 为例，正常可看到 `eNSP_VBoxServer` 从该地址直连虚拟机。一次 AR2240 失败时，进程源地址为 `198.18.0.1`，`verge-mihomo` 另从 `192.168.56.1` 连接同一来宾。两条均为 `Established`，44 字节控制帧仍重传。单凭路由表、`Find-NetRoute` 或 TCP 已连接均不足以判定就绪。
4. 若已确认 TUN 接管，核对运行配置 `tun.route-exclude-address` 是否包含实际 Host-Only 网段。保留原排除项，复测源地址和 VRP。若虚拟网卡有零 MAC 的 `Unreachable` 条目，可在管理员 PowerShell 运行 `pwsh -File scripts/win/ar_boot.ps1 -RetrySeconds 40`，看到启动提示后立即启动该 AR。此模式在指定时段内尝试清理所选适配器同网段所有此类失效邻居，不改代理、路由或永久邻居。`retry_candidates` 仅列候选，仍须重新运行 `doctor`。
5. 已恢复直连但仍卡住，查看来宾屏幕和 `VBox.log`。若出现 `Kernel panic`，另记异常位置与虚拟化后端，区分控制通道超时与来宾崩溃。

[Clash Verge 维护者](https://github.com/clash-verge-rev/clash-verge-rev/issues/7421#issuecomment-4902543060)说明，相关版本由 TUN 开关旁的齿轮管理排除地址，订阅覆写可能被 GUI 覆盖。另见 [Mihomo TUN 文档](https://wiki.metacubex.one/config/inbound/tun/#route-exclude-address)、[ensp-mcp 的控制通道说明](https://github.com/yaoyaoming485-creator/ensp-mcp#readme) 和 [ensp-vbox-shim 排错记录的根因 F](https://github.com/LBXaaa/ensp-vbox-shim/blob/main/docs/troubleshooting-error40.md)（原文仅复现 USG6000V 10054）。

## S3700 有转发但控制台无提示符

在 A1 保存副本上曾遇到两台 S3700 持续 `NO_PROMPT`。PC 仍可跨网段通信，eNSP 也在监听控制台端口。先按当前拓扑核实设备和端口，退出占用该端口的手工会话，等同一设备的采集任务结束后运行 `forge doctor --port 端口号`。仅有监听或绿色链路不足以确认 VRP 就绪。

若持续无响应，在独立测试副本上保留失败报告，确认没有待保存的改动，再取消全选，右键逐台停止并启动故障交换机。该操作会短暂中断下游通信。待 `doctor` 返回预期设备名和 VRP 版本后，重新收敛、复查无线和终端，再做完整验收。不要复用重启前的报告续验。

## STA 保存与重开

需要验证通信时优先用[隐藏窗口 STA 命令](operations.md#sta-无线验收)。在经典版 1.2.00.510 的 StaQA 上，连接后 Ctrl+S 保存的原生工程只有拓扑和 AC 启动包。STA 的 `settings` 保留 `-simsta_mac`、`-simsta_check 0`，IP、掩码、网关均为 `0.0.0.0`。没有发现该 STA 的 SSID、BSSID、租约或独立配置文件。AC 启动包仍含 WLAN 配置，需按含凭据文件保管。

重开副本后，在 AP 为 `nor`、两个 VAP 为 `ON` 时，`display station all` 仍为 0，STA 扫描看见两个同名网络但均未连接，`ipconfig` 为 `0.0.0.0`。指定 BSSID 后恢复关联。判断重开行为时先记录这些状态，再执行 `connect`，避免主动关联掩盖现场结果。此结论限该版和该工程。

## A1 无线终端截图

下列屏幕布局限制只适用于 `sta.ps1` 和 `forge evidence` 截图。用 `forge sta connect` 按 BSSID 关联后，截图直接用 `-Connected`。

使用 1920×1080 主屏、100% 缩放、单个最大化 eNSP 和默认 A1 画布。等 5 台 AP 均为 `nor` 且 VAP 已开启，在本机给进程环境变量 `ENSP_STA_PSK` 设置无线口令，避免写进命令历史。运行期间保持前台，输出文件须为新路径。

```powershell
$EvidenceDir = Join-Path ([IO.Path]::GetTempPath()) 'ensp\cap'
New-Item -ItemType Directory -Force -Path $EvidenceDir | Out-Null
./sta.ps1 -Out (Join-Path $EvidenceDir 'sta-first.png')
./sta.ps1 -Connected -Out (Join-Path $EvidenceDir 'sta-retest.png')
```

首次运行双击 HQ-STA，选择 VAP 列表第 1 行并输入口令。可用 `-X -Y -Row` 调整终端位置和行号。已关联时用 `-Connected` 跳过口令。脚本先 ping 网关预热，再显示 ipconfig、ping 外网并截图。默认 `-Gateway 192.168.50.254 -Target 200.1.2.2`。长任务用后台 PowerShell 运行。截图成功只代表已取证，需核对地址和丢包率，再运行 `forge accept` 检查 AC 上的终端和回程。若地址仍为 0.0.0.0，检查 DHCP 和业务 VLAN，等待收敛后重试。

## 2. 一轮操作的脚本

先把 `scripts/win/` 中需要的脚本传到 Windows 的纯英文路径，并在该目录运行以下命令。通过 MCP 发起非交互调用时，在每次命令内给用到的变量赋实际值，替换 `Read-Host`。

```powershell
# 状态：pid / VM 数 / console 监听端口 / 空闲内存
powershell -ExecutionPolicy Bypass -File status.ps1
# 启动全部设备 → 等 3 分钟 → 状态
powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action start
# 保存工程（前台 Ctrl+S，等 6 秒，打印 .topo 时间）
$ProjectTopo = Read-Host 'Path to the open .topo'
powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action save -Project $ProjectTopo
# 截 PC 对话框（默认 568,245 787×540）并上传到 Mac 文件桥
$MacIp = Read-Host 'Mac LAN IP'
$BridgePort = 18890
$MacBridge = "${MacIp}:$BridgePort"
powershell -ExecutionPolicy Bypass -File shot_upload.ps1 -Name pc_ping.png -Mac $MacBridge
```

截图默认写入 Windows 临时目录 `[IO.Path]::GetTempPath()` 下的 `ensp\cap`，可以用 `-Dir` 指定输出目录。`status.ps1` 自动查找 VirtualBox，必要时通过 `-VBox` 传入实际的 `VBoxManage.exe` 路径。

## 3. 文件桥（`scripts/bridge.py`）

mac：`python3 scripts/bridge.py 18890`（后台，目录 `inbox/` `outbox/` 建在脚本所在处）。
仅在可信网络临时开启，默认监听所有接口，无身份验证，用完关闭。路径只接收一个文件名，特殊字符做 URL 编码。上传带 Content-Length，接收完整后才替换同名文件。
在同一 Windows PowerShell 会话中复用上节的 `$ProjectTopo` 和 `$MacBridge`。若在新会话中运行，先重新设置这两个变量。以下例子从 Mac 的 `outbox/` 下载 `a1pack_patched.topo`，应按实际文件名修改 `$PatchedName`。

```powershell
$BridgeUrl = "http://$MacBridge"
$ProjectDir = Split-Path -Parent $ProjectTopo
$TopoName = [uri]::EscapeDataString((Split-Path -Leaf $ProjectTopo))
Invoke-WebRequest -Method POST -InFile $ProjectTopo -Uri "$BridgeUrl/upload?name=$TopoName"
$PatchedName = 'a1pack_patched.topo'
$DownloadName = [uri]::EscapeDataString($PatchedName)
Invoke-WebRequest -Uri "$BridgeUrl/files/$DownloadName" -OutFile (Join-Path $ProjectDir $PatchedName)
```

返回的 `Content` 是 `byte[]`，别 `.Trim()`。整目录打包时，可以用 `Compress-Archive -Path $ProjectDir -DestinationPath "${ProjectDir}.zip"`，再按上面的方式上传 ZIP。

## 4. eNSP GUI 坐标（1920×1080，窗口最大化）

| 元素 | 坐标 |
|---|---|
| Menu | (1767, 11) |
| Menu → File | (1769, 39)：New Topo / Open topo Ctrl+O / Save Ctrl+S / Save As Ctrl+Alt+S / Recent ▸ / Exit (1587, 269) |
| Menu → Tools | (1772, 113)：Start Device (1596, 141) / Stop Device (1603, 166) / Capture Data / Options |
| **PC 对话框** | 固定 (568,245)-(1355,785)，与图标位置无关；Basic Config 页签 (626,299)，Command 页签 (707,299)，终端区 (960,600)，Static 单选 (631,440)，DHCP 单选 (724,440)，Apply (1271,743)，关闭 X (1327,257) |
| **Server 对话框** | (593,258)-(1328,770)：Local Address (853,468)，Mask (1144,466)，Gateway (853,507)，Save (1174,723)，关闭 X (1304,269) |

- 打开设备：`Click({loc:[x, y-5], clicks:2})` 等 2 秒。
- 输入：`Type({loc:[960,600], text:"ipconfig"})`（**必须传 loc**，`\r` 不会回车），再 `Shortcut({shortcut:"enter"})`。
- 分段 IP 框：`Type({loc:[810,468], text:"200.1.2.2", clear:true})` 可整体填入。
- 续租触发：Basic Config 切 Static → Apply → 切 DHCP → Apply（Apply 会重新 DISCOVER）。
- 截图落盘用 `shot_upload.ps1`；全屏 `tools.windows.Screenshot` 只能看不能存。

## 5. 抓包

eNSP 设备 VM 通过 VirtualBox host-only 网络通信，每台 VM 的各个 GE 口监听 UDP 端口（10000 起），**UDP 载荷就是裸以太网帧**。先用 `-List` 查看本机接口，抓包时必须通过 `-Iface` 显式传入 eNSP 使用的 VirtualBox host-only 接口编号。如果 `-List` 只显示「以太网 2」这类本地化别名，用 `Get-NetAdapter` 查找 `InterfaceDescription` 匹配 `*VirtualBox*Host-Only*` 的网卡，将其 `InterfaceGuid` 与 `-List` 中 `NPF_{GUID}` 的 GUID 对照，取匹配行的编号。

```powershell
powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -List
$CaptureIface = [int](Read-Host 'VirtualBox host-only interface number from -List')
$CaptureDir = Join-Path ([IO.Path]::GetTempPath()) 'ensp\cap'
$CapturePath = Join-Path $CaptureDir 'all_raw.pcap'
powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -Iface $CaptureIface -Seconds 50 -Out $CapturePath
```

默认后台抓包，省略 `-Out` 时写入同一临时目录下的 `raw.pcap`。脚本自动查找 tshark，必要时在列出接口和启动抓包两条命令中都用 `-Tshark` 指定实际的 `tshark.exe` 路径。

- BPF 只匹配外层。抓 UDP 再解封装。工具识别任一端端口在 10000–10009 的隧道，支持 pcap 与 pcapng，按接口时间分辨率换算到微秒。
- 解封装：`python3 scripts/ensp-forge/tools/unwrap_pcap.py raw.pcap outdir project.topo` → `dhcp.pcap / ospf.pcap / icmp.pcap / other.pcap`，按 (秒, 帧字节) 去重（每帧两端各抓一次），打印隧道端口表（VM ip:port → 设备名，靠 .topo 的 MAC 对照）。输出帧带 802.1Q 标签，自己解析先剥 4 字节。
- 总部 PC 与交换机之间的流量在 eNSP 内部转发，Host-Only 网卡只看得到经过虚拟机的报文。抓 PC 的 DORA 可选分店 PC 经分店 AR 的流量，在 Wireshark 里过滤 `dhcp` 看 Discover、Offer、Request、Ack。
- 验证 NAT 时，让一台 PC 单独 ping 外网服务器。按时间、目标、序号和载荷比对出口两侧的 `icmp` 请求和应答。标识符应在同一侧的请求与应答间对应，跨出口时可能被改写。A1 实测首包从 `192.168.30.253` 转为 `100.1.1.2`，标识符从 `0x7d91` 变为 `0x0f28`，应答回到内网时恢复。
- VM 映射以本次 `VBoxManage list runningvms` 和 `unwrap_pcap.py` 的端口表为准。A1 一次实测使用 `192.168.56.0/24`，末段对应 .2 HQ-AR1 / .3 HQ-AC / .4 HQ-AP1 / .5 HQ-AP2 / .6 BR1-AR1 / .7 BR1-AP / .8 BR2-AR1 / .9 BR2-AP / .10 BR3-AR1 / .11 BR3-AP / .12 ISP。
- Wireshark 截图：打开解封装后的抓包文件，设置对应显示过滤器，最大化窗口后截图上传。

## 6. 终端取证清单（PC Command 页）

| 目的 | 命令 | 期望 |
|---|---|---|
| DHCP + 双栈 | `ipconfig` | IPv4 192.168.x.253 / 网关 .254；IPv6 2001:db8:n:vvvv::100/64 |
| 跨 VLAN | `ping 192.168.20.253` | 首发 ARP 超时，其后通 |
| 跨站 + NAT | `ping 192.168.110.253` / `ping 200.1.2.2` | 通，ttl 减 2-3 |
| ACL 拦 | 办公 PC `ping 192.168.10.253` | Request timeout 100% loss |
| ACL 放 | 同一台 `ping 192.168.20.253` | 通（两张截图同一屏更有说服力） |
| IPv6 | `ping 2001:db8:1:14::1` | 通 |

## 7. mac 这边的工具

`tools.windows.PowerShell({command, timeout})` / `Click({loc, clicks})` / `Type({loc, text, clear})` / `Shortcut({shortcut:"ctrl+s"})` / `Screenshot({})` / `App({mode:"launch_executable"|"switch", …})` / `Wait({duration})`；全部只能通过 `execute` 调 `tools.windows.*`。eNSP 前台化也可在 PowerShell 里临时 `Add-Type` user32 复刻 `ensp_keys.ps1` 的做法。
