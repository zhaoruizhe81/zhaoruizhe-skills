# Windows Packet Tracer 跨机验收

本轮在 PT 8.2.0 验证了启动、打开、保存、重新加载、DHCP 和 ping。9.0.1 的历史坐标只作参考。本轮该版本启动时报告 `PacketTracer DLL Verification Failed`，未进入工程。不同版本的窗口布局和工程支持范围有差异，每次先核对版本和窗口。

## 0. 通道速查

| 要做什么 | 命令 | 在哪跑 | 成功标志 |
|---|---|---|---|
| 传文件（双端 SHA256） | `scripts/xfer.sh push --versioned FILE [ASCII名]` / `scripts/xfer.sh pull NAME... LOCAL` | Mac shell | `PUSH-OK` / `PULL-OK` |
| 同步 Windows 脚本 | `scripts/xfer.sh sync-ps1` | Mac shell | `SYNC-OK`，输出脚本数与路径 |
| 启动 PT | `& C:\Users\Public\ptctl\pt_launch.ps1 -Preferred 9.0.1` | MCP PowerShell | `EXE`、`PID`、`HWND`、`TITLE` 且退出 0 |
| 打开 .pkt | `& C:\Users\Public\ptctl\pt_open.ps1 -Path C:\Users\Public\x.pkt` | MCP PowerShell | `LOADED title=Cisco Packet Tracer - C:\Users\Public\x.pkt` |
| 置前窗口 | `& C:\Users\Public\ptctl\pt_fg.ps1 -Like 'Cisco Packet Tracer -*'` | MCP PowerShell | `FOREGROUND=True` |
| 保存 | `& C:\Users\Public\ptctl\pt_save.ps1 -Path C:\Users\Public\x.pkt` | MCP PowerShell | `CHANGED=True` |
| 算哈希 | `scripts/xfer.sh run pt_hash.ps1 -Path C:/Users/Public/x.pkt` | ssh 即可 | `SHA256=…` |
| 侦察窗口控件 | `& C:\Users\Public\ptctl\pt_uia.ps1 -Like 'Cisco Packet Tracer -*' -Depth 4` | MCP PowerShell | `DEPTH\|TYPE\|NAME\|…` 行 |

默认 SSH 别名 `xhkt`，目录 `C:/Users/Public`。在 Mac 上设置 `PT_HOST` 和 `PT_REMOTE_DIR` 可切换到专用目录，后续 Windows 命令也用同一路径。远端使用 MSYS bash。操作示例中用 `x.pkt` 代表 `PUSH-OK` 返回的实际文件名。

```bash
export PT_REMOTE_DIR=C:/Users/Public/ptcheck
scripts/xfer.sh sync-ps1
scripts/xfer.sh push --versioned out/lab.pkt lab.pkt
```

`--versioned` 在扩展名前插入 12 位 SHA256 前缀。两端均在临时位置接收，校验完整 SHA256 后发布，已有不同内容的同名文件会报错。批量回传的目标必须是已有目录。使用字母、数字、下划线开头的简单 ASCII 文件名。再次保存过的远端文件需重新计算哈希，文件名中的前缀只说明上传时的内容。

GUI 命令经 `tools.windows.PowerShell` 在交互桌面执行。建议每次用独立进程并传回退出码，例如 `powershell.exe -NoProfile -File C:/Users/Public/ptctl/pt_launch.ps1 -Preferred 8.2.0; exit $LASTEXITCODE`。SSH 的 `run` 只接受 `pt_hash.ps1` 和 `pt_kill.ps1`。

备用接收器 `python3 scripts/recv_server.py` 默认监听 `127.0.0.1:8778`，保存到 `out/recv`。先设置环境变量 `PT_RECV_TOKEN`，至少 16 个不含空格的可打印 ASCII 字符。客户端发 `PUT /up?name=shot.png`，带 `Authorization: Bearer <令牌>` 和 `Content-Length`。默认单文件上限 32 MiB，成功为 201，重名为 409。跨机优先用 SSH，避免明文传递令牌。

## 1. 单实例

先枚举窗口，核实主窗口、PID、工程路径和遮挡对话框。`--progress-bar-server` 子进程可能与主进程同时存在。`pt_launch` 只启动指定版本，已有进程、版本不唯一或出现启动错误框都会停下。`ERR=STARTUP-DIALOG` 会给出窗口标题和可读取的错误文字。遇到 DLL 验证失败时保留诊断，勿关闭签名检查或更换 DLL。

```powershell
. C:/Users/Public/ptctl/pt_windows.ps1
Get-PtWindows | Format-List
```

收尾时正常关闭本次测试窗口。仅在已确认可以丢弃测试进程且正常关闭失败时，才用 `scripts/xfer.sh run pt_kill.ps1 -ProcessId <测试PID> -Force`。它只结束指定的 PT 进程。

## 2. 打开 / 保存

1. `pt_open.ps1 -Path <完整路径>` 固定唯一主窗口的 PID 和句柄。当前已是该路径时返回 `ERR=ALREADY-OPEN`（2）。新版本用新文件名，避免旧内存工程冒充本次加载。由 `pt_accept.ps1` 调度时，打开和保存子进程都继承 `-ExpectedProcessId` 与 `-ExpectedHandle`。打开时未传 `-ExpectedCurrent` 要求是空白工程，切换则传入原工程完整路径，保存确认前再次核对原工程和唯一弹框。
2. 脚本在后台调用工具栏 Open。遇到保存确认框默认保留弹框并返回 `ERR=UNSAVED`（4）。核对当前工程后取消提示，再按需要显式传 `-SaveCurrent` 或 `-DiscardCurrent`。两个开关互斥，只有确认可丢弃的测试副本才用后者。未知布局或其他弹框均停止。
3. 脚本填写原生 Open File 的 1148 控件，回读路径再按按钮 1。等待进度框消失、UIA 返回、原主窗口恢复可用、标题完整路径匹配并稳定 1.8 秒。只有 `LOADED` 且退出 0 才算本次打开成功。`Incompatible File` 需回查版本、结构和接口名。
4. `pt_save.ps1 -Path <已打开的完整路径>` 在发 Ctrl+S 前复核路径、PID、句柄和前台状态。`ERR=WRONG-PROJECT` 或 `ERR=DIALOG` 时先排查窗口。保存期间允许已知进度框，完成后两次读取必须为稳定的非空文件，且修改时间推进或哈希变化。`CHANGED=False` 返回 3。保存后回传到新路径，重新跑 `gate` 并核对启动配置。

## 3. 设备窗口与 CLI

画布是 Qt 自绘控件，UIA 树里没有设备节点，只能按坐标双击：
`tools.windows.Click({loc: [x, y], clicks: 2})`。坐标从当前截图上读，换过缩放或滚动后要重读。

**第一次打开的设备窗口不是最大化的**（约 612–1310 × 146–856）。先点标题栏的最大化按钮
`tools.windows.Click({loc: [1240, 160]})`；PT 会记住，之后的设备窗口自动最大化。
下面两张坐标表都以最大化窗口为准，会漂移，开窗后先截图确认：

| 窗口 | 标签行 | 标签 x |
|---|---|---|
| 路由器 / 交换机 | y≈54 | Physical 44 / Config 105 / CLI 151 / Attributes 205 |
| PC | y≈46 | Physical 44 / Config 105 / Desktop 161 / Programming 235 / Attributes 315 |
| WRT300N 无线路由器 | y≈46 | Physical 44 / Config 105 / GUI 152 / Attributes 205 |

| 区域 | 坐标 |
|---|---|
| 路由器 / 交换机 CLI 文本区 | (30,95)-(1890,935)；Paste (1859,956)，Copy (1775,956) |
| PC Desktop 图标（中心 y=122） | IP Configuration (210,122) / Dial-up (585,122) / Terminal (961,122) / Command Prompt (1335,122) / Web Browser (1706,122) |
| PC Desktop 子窗口的关闭 X | (1882,79)（Command Prompt 是 (1882,81)） |
| Web Browser 的 URL 栏 / Go | (900,101) / (1778,101) |
| 关闭设备窗口 | 右上 X (1895,14)，三种窗口通用 |

PC Desktop 里点开的工具（IP Configuration、Command Prompt、Web Browser）是占满整个
Desktop 区域的子窗口，看不到别的图标。要换工具，先点子窗口自己的 X 回到图标页。
Web Browser 在 URL 栏 `tools.windows.Type({text: "http://192.168.82.10\n", loc: [900,101]})`
即可，不用点 Go。

WRT300N 的 GUI 标签默认停在 Setup → Basic Setup，Internet Setup 和 Router IP / DHCP
一屏全可见，不用再点。

CLI 输入：`tools.windows.Type({text: "en\n123\nshow run\n", loc: [960,500]})`，`\n` 即回车，
多行命令可以一次灌入（`conf t` 到 `end` 整段都行）。

- 新设备或配置为空的设备，CLI 标签会先问是否进初始配置对话框，答 `no`。
- 设备刚启动 / 刚 `reload` 完，先 Type 一个 `\n` 并截图确认提示符，再发命令。
  否则第一条命令会被 `Press RETURN to get started!` 吃掉，后面那行密码被当成主机名去做 DNS 解析，卡一分钟。
- 解析卡住时用 `tools.windows.Shortcut({shortcut: "ctrl+shift+6"})` 中断。
- `--More--` 翻页 Type 一个空格，退出 Type `q`。`show run` 每页约 44 行，接口段在第 3 页
  左右（先按两次空格再截图）；一台路由器的 `show run` 约 5 页，`show start` 约 2 页。
  想一屏截全，翻到接口段或末页再拍。
- 关闭设备窗口再打开，会话回到用户模式，要重新 `enable`。
- 某条命令回显缺字符、报 `Invalid input` 时不要重打：改用缩写（`show run`、`show ip int brie`），
  或把整条命令放进剪贴板后点窗口的 Paste 按钮再回车。
- 串口时钟只在 `show controllers serial 0/0/0` 里显示（`DCE V.35, clock rate 64000`），
  `show interfaces` 不显示它。
- 关完设备窗口，鼠标正停在主窗口右上角的关闭按钮上，再点一下就关掉 PT。
  关窗后顺手 `tools.windows.Move({loc: [960, 300]})`。

时序参考（实时模式）：2950 的 STP 橙点约 50 秒转绿；路由器 IOS 启动到 CLI 可用约 1 分钟；
跨 NAT 加三台路由器时首轮 ping 可能 4 发只收 1 个（75% loss），这是 ARP，验收以第二轮为准；
`reload` 约 1-2 分钟模拟时间。

收尾时按第 1 节再次执行 `Get-PtWindows`，确认只剩预期的主窗口。

## 4. 截图与线色判定

`tools.windows.Screenshot({save_path: "C:\\Users\\Public\\NNN_name.png"})`，文件名不能重复
（重名报 Err 17；已确认过的图要换交付名，在 Windows 上 `Copy-Item`，哈希不变）。
局部截图用 `region: [左, 上, 右, 下]`，例如 `[610, 160, 1310, 800]` 得到 700×640 的图。存到 `PT_REMOTE_DIR` 对应目录，用 `scripts/xfer.sh pull` 一次拉回。

**回显给你的截图是缩小过的**。在缩放图上读数字会读错（把 869 读成 868、把 8 packets 读成
3 packets，都是真实发生过的）。报告里要引用的 IP、百分比、字节数，先拉回 Mac 用 PIL
裁剪放大 2 倍再读。

线色不要用眼睛判，交给脚本：

```bash
python3 scripts/pkt_guard.py lines shot.png --require
python3 scripts/pkt_guard.py lines shot.png --min-triangles 6 --debug marked.png --json
```

三条双端可见的链路应有 6 个三角，按实际画面调整阈值。绿表示 up，橙表示等待收敛（3），红表示 down（1）。多图中失败优先。默认 `NONE` 返回 0，验收加 `--require` 或 `--min-triangles`。`--box` 和调试框使用原图坐标。串口红折线本身不表示故障。

## 5. 坑清单

| 现象 | 原因 | 做法 |
|---|---|---|
| 按键/点击像丢了一半 | 多实例，或焦点在别的窗口 | 用 `Get-PtWindows` 确认目标，唯一匹配后用 `pt_fg.ps1` |
| `Type` 报 `CONTROL_PREEMPTED: ai` | windows MCP 的控制权租约，空闲 10 秒失效（`tools.windows.ControlStatus({})` 可查）；报错时文字往往已经进去一半 | 先截图看命令行残留，`tools.windows.Shortcut({shortcut: "ctrl+u"})` 清行，再整条重发 |
| 启动时带了 .pkt 参数却开了空工程 | PT 9 会丢启动参数 | 启动不带参数，用 `pt_open.ps1` |
| ssh 里跑 GUI 脚本没反应 | ssh 会话是 session 0，不在交互桌面 | GUI 类一律走 MCP PowerShell |
| 一次调用后再调用全部挂死 | MCP PowerShell 30 秒硬超时；被启动的 GUI 程序继承了输出管道 | `pt_launch.ps1` 已把输出重定向到日志；等待拆成 ≤22 秒多次调用 |
| UIA Invoke 暂未返回 | 模态框等待确认 | 用 `pt_open.ps1`，或在独立进程运行 `pt_invoke.ps1`。遇到 `PENDING` 先检查窗口，避免重复操作 |
| 对话框按钮在 UIA 树里找不到 | 模态框期间主窗口子树折叠，按钮不暴露 | 原生窗口枚举 + 控件消息 + 真实鼠标点击（pt_open 的做法） |
| SendKeys 打的字母变成拼音 | 中文输入法 | 文本走剪贴板或 `WM_SETTEXT` |
| 文件对话框里的「桌面」找不到文件 | OneDrive 可能已将桌面重定向到 `%USERPROFILE%/Desktop` 以外的位置 | 统一放 `C:/Users/Public/` |
| 路径里带中文传不过去 | xfer.sh 的 ASCII 名字守卫 | `xfer.sh push 中文.pkt lab6.pkt` |
| 远端命令报错 | `xhkt` 的登录 shell 是 MSYS bash，不是 cmd | bash 语法 + 正斜杠路径 |
| 同一台设备端口时红时绿 | 截图早于 STP 收敛或接口协商 | `pkt_guard.py lines` 报 WAIT 就等 30 秒重拍 |
| 设备窗口打不开 | 前一个设备窗口挡住了图标 | 先关掉前一个窗口，或最小化后再双击 |

## 6. 没走通的路

- Script Module 的 IPC `addModule`：试过 6 种参数签名，全部 `Invalid arguments`，正确签名未知。
  `removeModule("slot0")` 倒是能拔卡，拔了装不回去，只能重开文件。
- Physical 标签里拖拽模块：脚本拖拽无响应。
- `pt_keys.ps1 -Keys '^o'`：对主窗口无效，打开文件一律用 `pt_open.ps1`。
- 设备启动配置为空时点 Power Cycle Devices：会清空运行配置。先把 startup 补上
  （`pkt_surgery.py sync-startup` 或 `autofix`），再谈重启。

## 7. 一次交付通常要拍的图

拓扑全景（线全绿，`pkt_guard.py lines` PASS）、终端 IP 配置（DHCP 获取结果或静态地址）、
关键 ping（拍到 0% loss 的那一轮）、认证相关的 `show run` 片段、设备管理界面
（无线路由器 GUI 等）、浏览器打开服务器页面。
拍完 `xfer.sh pull` 回 Mac。

完整交付包用 `python3 scripts/pkt_guard.py evidence deliver/ --topology topology.png --min-triangles 6 --json`。顶层需有 `.pkt` 和含至少三个不同 IPv4 的汇总文档。所有截图都要能解码，至少一张拓扑可判定。可重复指定 `--topology`，避免将 CLI 图标当作端口。ping 和 DHCP 数值仍须逐图核对。
