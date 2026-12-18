# Windows 侧自动化：eNSP GUI、截图、文件桥、抓包

前提：eNSP 在 Windows（本例 192.168.1.142），脚本在 mac（192.168.1.88），同一局域网。mac 通过 `windows` MCP（`tools.windows.*`）操作桌面，通过 telnet 2000+ 端口操作 console，通过 HTTP 文件桥摆文件。Windows 防火墙放行 2000-2020。

## 1. 限制与规矩

- `tools.windows.PowerShell` 单次 **30 秒硬超时**，命令里 `Start-Sleep` 总和别超 25 秒；长任务用 `Start-Process -PassThru` 放后台再轮询。每次调用都是新进程，`Add-Type` 要重新加。
- `execute` 里没有 `setTimeout`，延时用 PowerShell `Start-Sleep`。
- 右键菜单在 MCP 下不弹，**启动/停止设备只能用快捷键**：Ctrl+A 全选 → Ctrl+Alt+A 启动 / Ctrl+Alt+C 停止。单台启停走 Menu → Tools。
- eNSP 窗口不在前台时 Ctrl+S 无效。`scripts/win/ensp_keys.ps1` 封装了前台化（user32 `SetForegroundWindow` + `ShowWindow(3)` + `Shell.Application.MinimizeAll`）+ SendKeys。
- 工程**打开状态下**不要覆盖 `.topo`；eNSP 没有「关闭工程」，用 Menu → File → Exit（弹保存选 Yes）。

## A1 无线终端复测

使用 1920×1080 主屏、100% 缩放、单个最大化 eNSP 和默认 A1 画布。等 5 台 AP 均为 `nor` 且 VAP 已开启，在本机给进程环境变量 `ENSP_STA_PSK` 设置无线口令，避免写进命令历史。运行期间保持前台，输出文件须为新路径。

```powershell
./sta.ps1 -Out D:/ensp/sta-first.png
./sta.ps1 -Connected -Out D:/ensp/sta-retest.png
```

首次运行双击 HQ-STA，选择 VAP 列表第 1 行并输入口令。可用 `-X -Y -Row` 调整终端位置和行号。已关联时用 `-Connected` 跳过口令。脚本先 ping 网关预热，再显示 ipconfig、ping 外网并截图。默认 `-Gateway 192.168.50.254 -Target 200.1.2.2`。长任务用后台 PowerShell 运行。截图成功只代表已取证，需核对地址和丢包率，再运行 `forge accept` 检查 AC 上的终端和回程。若地址仍为 0.0.0.0，检查 DHCP 和业务 VLAN，等待收敛后重试。

## 2. 一轮操作的脚本

```powershell
# 状态：pid / VM 数 / console 监听端口 / 空闲内存
powershell -ExecutionPolicy Bypass -File status.ps1
# 启动全部设备 → 等 3 分钟 → 状态
powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action start
# 保存工程（前台 Ctrl+S，等 6 秒，打印 .topo 时间）
powershell -ExecutionPolicy Bypass -File ensp_keys.ps1 -Action save -Project D:\ensp\a1pack\a1pack.topo
# 截 PC 对话框（默认 568,245 787×540）并上传到 mac
powershell -ExecutionPolicy Bypass -File shot_upload.ps1 -Name pc_ping.png -Mac 192.168.1.88:18890
# 抓包 50 秒（接口 5 = VirtualBox host-only）
powershell -ExecutionPolicy Bypass -File tshark_capture.ps1 -Seconds 50 -Out D:\ensp\cap\all_raw.pcap
```
从 MCP 调用时把脚本先传到 Windows（放 `D:\ensp\tools\`），路径不含中文。

## 3. 文件桥（`scripts/bridge.py`）

mac：`python3 scripts/bridge.py 18890`（后台，目录 `inbox/` `outbox/` 建在脚本所在处）。
仅在可信网络临时开启，默认监听所有接口，无身份验证，用完关闭。路径只接收一个文件名，特殊字符做 URL 编码。上传带 Content-Length，接收完整后才替换同名文件。
Windows：
```powershell
Invoke-WebRequest -Method POST -InFile D:\ensp\a1pack\a1pack.topo 'http://192.168.1.88:18890/upload?name=a1pack.topo'   # → mac inbox/
Invoke-WebRequest 'http://192.168.1.88:18890/files/a1pack_patched.topo' -OutFile D:\ensp\a1pack\a1patched.topo          # ← mac outbox/
```
返回的 `Content` 是 `byte[]`，别 `.Trim()`。工程目录打包：`Compress-Archive -Path D:\ensp\a1pack -DestinationPath D:\ensp\a1pack.zip -Force` 再上传。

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

eNSP 设备 VM 都在 VirtualBox host-only 网（192.168.56.0/24，主机侧 .1），每台 VM 每个 GE 口监听一个 UDP 端口（10000 起），**UDP 载荷就是裸以太网帧**。tshark（`C:\Program Files\Wireshark\tshark.exe`，免管理员）在 host-only 接口上抓（接口序号用 `-List` 查，本例 5）：

```powershell
# 后台抓 50 秒，输出 pcapng
Start-Process 'C:\Program Files\Wireshark\tshark.exe' -ArgumentList '-i','5','-a','duration:50','-f','udp','-w','D:\ensp\cap\all_raw.pcap' -WindowStyle Hidden -PassThru
```
- BPF 只匹配外层。先用 `tshark -D` 核实 host-only 接口编号，抓 UDP 再解封装。工具识别任一端端口在 10000–10009 的隧道，支持 pcap 与 pcapng，按接口时间分辨率换算到微秒。
- 解封装：`python3 scripts/ensp-forge/tools/unwrap_pcap.py raw.pcap outdir project.topo` → `dhcp.pcap / ospf.pcap / icmp.pcap / other.pcap`，按 (秒, 帧字节) 去重（每帧两端各抓一次），打印隧道端口表（VM ip:port → 设备名，靠 .topo 的 MAC 对照）。输出帧带 802.1Q 标签，自己解析先剥 4 字节。
- **PC 与交换机由 eNSP_Client 内部模拟，不走隧道**：PC 的 DHCP、PC 的 ping 在 HQ 侧抓不到。要抓 PC 的 DORA 就抓**分店 PC 经分店 AR**（AR 是 VM）的流量；Wireshark 里过滤 `dhcp` 看四步（Discover → Offer → Request → Ack），NAT 看 `icmp` 同一 id/seq 在 HQ-AR1 两侧源地址 192.168.10.253 → 100.1.1.2。
- VM 映射（a1 现场，`VBoxManage list runningvms` + unwrap 对照）：.2 HQ-AR1 / .3 HQ-AC / .4 HQ-AP1 / .5 HQ-AP2 / .6 BR1-AR1 / .7 BR1-AP / .8 BR2-AR1 / .9 BR2-AP / .10 BR3-AR1 / .11 BR3-AP / .12 ISP。别的工程以 unwrap 的端口表为准。
- Wireshark 截图：`Start-Process 'C:\Program Files\Wireshark\wireshark.exe' -ArgumentList '-r',<pcap>,'-Y',<filter>`，等 10 秒，`ShowWindow(3)` 最大化后全屏截图上传；用完 `Stop-Process -Name wireshark`。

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
