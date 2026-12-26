# Packet Tracer 本机 IPC 探测

[pt_ipc.py](../scripts/pkt_compose/pt_ipc.py) 是 P5.1 的可选实验入口。只需复制这一个文件到运行 PT 的机器，使用本机 Python 标准库。以下命令按 Windows、MinGW Python 3.14、PT 8.2.0.0162 和 `basic-lan` 测试副本编写。接口表与合成测试仅作开发依据，实机结果按方法、版本和轮次另记。

## 8.2.0.0162 采集对照

2026-12-26 在 Windows 英文版 `basic-lan` 工作副本实测。只使用回环监听和临时 On Demand 应用。测试结束后移除该应用及其私有文件，原有应用和远程访问设置未改动。

| 通道 | 本次观察 | 验收用途 |
|---|---|---|
| IPC 终端 | 读到版本、当前文件、设备 UUID、Client `ipconfig`、R1 `show ip interface brief` 和长达 3301 字符的 `show interfaces`。PC 以 `commandEnded` 完成，IOS 也可能由 `enterCommand` 直接返回 | 可用于排查，原样保留输出与结束信号。PC 正常目标收到 4/4，未用地址在等待上限内未结束，后者保留未知 |
| IPC `PingProcess` | 无回复时观测到 4 发 0 收。正常目标已收到 4 个回复，完成前最后一次发包抽样却只有 3 | 两次正常目标探测都缺可靠的最终发包数，保持 `UNKNOWN`，不从收到的数量反推发送数 |
| IPC 快进和画布 | 时间读数从 597616 变为 627644，导出的 2001 × 830 PNG 识别到 6 个绿色三角 | 能推进时间、取逻辑画布，单独不能说明端口和应用业务均已收敛 |
| UI Automation | `CCommandLine` 的 `ValuePattern` 可读取本次输入前后的缓冲区。PC 实测 4/4 和 0/4，路由器首次 4/5，重试 5/5 | [正式流程](live.md)核对前缀、命令、提示符、逐包回复和最终统计。处理 `--More--` 后仍有未完成分页的记录不算通过 |
| 剪贴板及窗口截图 | 未选择文本时 Copy 没有产生可用内容。`PrintWindow` 分别取得设备窗口和逻辑工作区，其他窗口或对话框不符时停止 | 不依赖剪贴板，不用截图推断收发数字。需手工复核时同时保留带源设备标题、命令和统计的截图以及完整文本 |

## 一次性接入

1. 使用专用测试实例。先按[实机流程](pt-gui-automation.md)核对目标 PID、已打开副本的完整路径与弹框。在 **Extensions → IPC → Options** 记下本机监听端口，并确认 **Allow Remote Applications** 已关闭。只使用已开启的本机监听，默认端口 39000。多个 PT 实例可能使用不同端口，脚本只连接指定的 `127.0.0.1` 端口。
2. 在 Windows PowerShell 中选择实际的 Python 和 PT 安装路径。私有目录的父目录须已存在，最后一级须全新，放在本机个人目录下。勿用共享目录、公共传输目录或交付目录。

```powershell
$py = 'C:\msys64\mingw64\bin\python.exe'
$homePT = 'C:\Program Files\Cisco Packet Tracer 8.2'
$private = Join-Path $env:LOCALAPPDATA 'PktComposeIPC'
& $py .\pt_ipc.py setup --pt-home $homePT --private-dir $private --pt-version 8.2
```

3. `setup` 调用安装目录 `bin` 或 `extensions` 中的 Cisco `meta.exe`。每次新建独立应用 ID 和 32 随机字节密钥。Windows 使用 Python 3.13 起支持的 `mkdir(0o700)` 限制新目录访问，POSIX 文件为 `0600`。临时 XML 在私有目录内清理。输出只列出 `PktCompose.pta`、`connection.json` 两个路径及 `registered=false`。**两份文件都含凭据**，只留在本机，勿入库、回传或截图展示内容。
4. 经确认后由操作者在 **Extensions → IPC → Configure Apps → Add** 选择 `PktCompose.pta`，核对 **PktCompose Probe** 及权限，选择 **On Demand**。从命令行启动探针，无需点 **Launch**。脚本不操作注册、不读写 PT 配置，不启停 PT，不打开、保存或关闭工程。撤销时由操作者在同一对话框移除自己的条目。

8.2.0.0162 接口表将 `getName`、`getType`、IOS `enterCommand`、`fastForwardTime` 归入 `CHANGE_NETWORK_INFO`，读取工程路径需要 `FILE`，逻辑工作区和工具栏另需 `APPLICATION`、`MISC_GUI`，查询网络和终端需要 `GET_NETWORK_INFO`。应用清单仅申请这五项。探针没有任意方法、脚本或配置命令入口。PTMP 使用挑战应答，传输内容未加密。

## 单项采集

使用 `PUSH-OK` 对应的实际完整 `.pkt` 路径。执行期间保持测试副本、终端和实例独占，勿切换工程或另发命令。每行独立运行，`--timeout` 为登录和每项操作各自的秒数上限，默认 30，最大 120。

```powershell
$project = 'C:\Users\Public\ptcheck\basic-lan.test.pkt'
$probe = @('.\pt_ipc.py', 'probe', '--private-dir', $private, '--project', $project, '--port', '39000')
& $py @probe
& $py @probe --device Client --command ipconfig
& $py @probe --device Client --command 'ping 192.168.47.1'
& $py @probe --device Client --command 'ping 192.168.47.12'
& $py @probe --device R1 --command 'show ip interface brief'
& $py @probe --image .\first-workspace.png
& $py @probe --device Client --ping-process 192.168.47.1 --interface FastEthernet0
& $py @probe --fast-forward
```

不指定动作时返回 `appWindow.getVersion()`、`getActiveFile().getSavedFilename()`、端口及设备清单。`--device` 接受精确显示名或清单内的 UUID，重名时用 UUID。每项操作前后复核工程，设备动作另核对索引对应的 UUID。路径为空、仅有 basename、工程不符或设备歧义时停止。路径检查无法识别同路径未保存修改，仍需保留本轮加载记录、文件哈希和窗口证据。

| 动作 | 接收条件与限制 |
| --- | --- |
| PC 终端 | `ipconfig`、`ipconfig /all`、`ping IPv4`。在指定 `TerminalLine` 上订阅并复核 UUID，丢弃旧事件。只拼接同一命令 `commandStarted` 和 `commandEnded` 之间的非调试追加输出。仅解析目标一致且收发损失自洽的英文四包统计。 |
| IOS | 仅接受脚本 `_SHOW` 列出的完整命令。`CiscoDevice.enterCommand` 使用 `enable` 模式，从同一请求的返回对取状态码和输出。启动中、非零状态、空结果、错误文本或残留分页标记均待核查。 |
| `--image` | `getWorkspaceImage("PNG")` 返回逻辑工作区。校验签名、块边界和 CRC 后独占新文件，输出字节数与 SHA256。另用 `pkt_guard.py lines` 和人工对照核实端点。设备窗口仍须单独截图。 |
| `--ping-process` | 仅实时模式。用 `IcmpProcess.createPingProcess` 请求 4 包，`timeout` 和 `waitTime` 试用原始值 1000、1000，接口默认 `FastEthernet0`。先订阅专属 `donePing` 再 `start`，运行中采样 `getSentCount`。`donePing` 两个参数是接收数与总延迟。未观测到实发 4 时保留 `last_sent_sample` 和 `received`，`sent=null`，结果 `UNKNOWN`。 |
| `--fast-forward` | 仅实时模式，显式请求一次 `fastForwardTime` 并记录前后仿真时间。该操作推进整个测试实例的仿真，可能影响租约、计时器及邻接。另测端口、地址和协议状态确认收敛。其他动作不会自动快进。 |

输出为单行 JSON。退出 0 和 `ok=true` 表示完成本次采集，**0/4 也可以采集成功**。看 `sent`、`received`、`lost` 及原始 `output` 判读连通性，单独丢包不能证明策略隔离。接口缺失、命令被拒、目标不符、统计不完整或超时返回 1 和 `UNKNOWN`，参数解析错误返回 2。超时会关闭本次连接，不重试、不补发命令，PT 内已发起的动作可能继续。等人工确认终端空闲后再开新会话。

## 导入与复查

```python
from pt_ipc import Session

with Session(private_dir, project, port=39000, timeout=30) as session:
    info = session.info()
    address = session.command("Client", "ipconfig")
    ports = session.command("R1", "show ip interface brief")
    png = session.workspace_image()  # bytes
```

同一会话按操作串行。另可单独调用 `session.ping_process("Client", "192.168.47.1")` 和 `session.fast_forward()`。调用方检查返回记录的 `status`，捕获 `ProbeError`、`OSError` 和 `ValueError`。离线只跑 `python3 -B -S scripts/test_pt_ipc.py`，使用内存中的 PTMP 帧和替身 `meta`。实机逐项对照 PC、路由器窗口和 PNG，检查部分丢包、错误工程和旧回显，保存重开另列一轮。

协议依据为 Cisco [IPC 使用说明](https://tutorials.ptnetacad.net/help/default/ipc.htm)、[PTMP 规范](https://tutorials.ptnetacad.net/help/default/files/CiscoPacketTracerPTMPSpecification.pdf)、[TerminalLine](https://tutorials.ptnetacad.net/help/default/IpcAPI/class_terminal_line.html)、[IcmpProcess](https://tutorials.ptnetacad.net/help/default/IpcAPI/class_icmp_process.html) 和 [PingProcess](https://tutorials.ptnetacad.net/help/default/IpcAPI/class_ping_process.html)。方法签名与权限对照 [8.2.0.0162 接口表](https://github.com/kiskander/pt-mcp-server/blob/main/src/pt_mcp/data/ipc_api_8.2.0.json)。清单生成和帧实现参考 [YanamiAnnaForensic/packet-tracer-mcp 0.1.1](https://github.com/YanamiAnnaForensic/packet-tracer-mcp)，原 MIT 许可证完整保留在单文件开头。
