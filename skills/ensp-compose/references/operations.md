# eNSP 实验运行、复验与取证

以下命令从 `scripts/ensp-forge/` 执行。未安装命令行入口时，用 `python3 -m ensp_forge.cli` 代替 `forge`。每次运行都选新输出目录或文件，保留上轮记录供比较。

## 从规划运行一个新工程

```powershell
forge run examples/smoke.json -o out/check01 --dry-run
forge run examples/smoke.json -o out/run01 --deploy C:/NetLabs/Smoke01 --ensp E:/Networking/eNSP/eNSP_Client.exe --wait 240 --evidence tasks.json
```

`--dry-run` 实际执行预检、离线构建、严格回读和打包。`run.json` 列出在线阶段的跳过情况，`project.zip` 可独立取走。在线运行要求在装有 eNSP 的 Windows 桌面上执行，使用 PowerShell 7，保留源码中的 `scripts/win/` 相对位置。按本机实际路径指定客户端和全新的纯英文部署目录。传输阶段将包解压到同一台 Windows 的部署目录并再次回读。控制台地址限本机。

启动前检测已有 eNSP 客户端，遇到已打开的项目就停止。启动后等待主窗口，选择并启动设备。流程按阶段写 `run.json`，保留已完成记录。收敛失败时查看 `converge.json`，验收见 `accept.json`，人工项和截图索引见 `evidence.json`。省略 `--evidence` 时只整理记录。流程结束保留已打开的工程，便于复核和保存。交付前仍需按[验收说明](acceptance-evidence.md)核对人工项、实际保存文件及重开结果，尤其是 AC 启动归档。

若 `##` 持续且 VBoxServer 日志出现 `ST_Booting ... 10060`，先读[Windows 诊断说明](windows-automation.md)。确认 Host-only 邻居解析异常后，可显式加 `--retry-neighbors`。该选项要求管理员权限、唯一活动的 VirtualBox Host-Only 网卡和单一 IPv4 `/24`。启动前等待诊断脚本就绪，限时 35 秒清理该子网内零 MAC 的 `Unreachable` 邻居缓存，保留 `boot.log`、`boot.err`。它不调整代理、路由或虚拟化设置。控制连接仍可能超时，须以 VRP 与协议探测为准。

## 已启动工程的收敛、局部验收和续验

```sh
forge converge plan.json --topo lab/X.topo --wait 180 --interval 3 --jobs 4 --json
forge accept plan.json --topo lab/X.topo --changed previous-plan.json --json out/changed.json
forge accept plan.json --topo lab/X.topo --json out/full.json
forge accept plan.json --topo lab/X.topo --resume out/full.json --json out/retry.json
```

远端控制台加 `--host`。同一设备同一时间只开一个会话。`converge` 先核对提示符里的完整设备名，再查 VRP 版本和规划内的 OSPF、DHCP、AP、VAP。接错设备或查询中途提示符变化时，该设备保持未就绪。所有设备必须在同一轮通过，`--wait 0` 只探测一轮。超时退出 7，查看 `pending` 和 `devices`。DHCP 需要客户端实际发起请求，等待本身不会产生租约。

`--changed` 输入旧规划。仅移动画布位置不触发复验。单改 Telnet 只查本机，路由或 OSPF 变更会沿新旧链路追踪有关的邻居和通信检查。站点、全局 VLAN 或工程名变化会扩大到整套断言。报告中 `scope=changed` 表示局部验收，`planned` 是新规划的用例数，`removal_total` 和 `route_added_total` 分别记录额外的撤销检查和新增静态路由检查。替换路由时，旧路由须消失，新路由须存在。含这两类额外检查的报告需用原对照规划重跑 `--changed`。未选项不算通过，零自动项退出 6。

S3700 和 S5700 的 `telnet: false` 会显式关闭两个地址族的服务。全量验收和增量验收均要求 `display telnet server status` 的 IPv4、IPv6 两行都为 `Disable`。省略字段会保留镜像默认状态，在实测 S5700 上两个服务默认开启。从 `true` 改成省略时，增量验收仍检查撤销结果。

对于新旧规划中同名且可查询的设备，撤销全局 DHCP、接口 DHCP、IPv4/IPv6 ACL 表或绑定、NAT 出口绑定、OSPF 进程或 IPv4 静态路由时，按设备回读一次运行配置。路由按网段、出接口、下一跳和优先级匹配，包括默认路由。只保留核对所需的命令、视图和完整性标记。设备名错误、缺少结尾、未完成分页或遇到无法识别的绑定时检查失败。额外的撤销检查依赖旧规划，重试仍用 `--changed` 并指定新的报告路径。

`--resume` 输入同一工程的旧验收报告，两种模式互斥。每条记录必须唯一、成功且回显复判通过。VRP 回显须匹配原命令并以 `<设备全名>` 结束，混入其他设备提示符时重新采集。同一设备的同一条 `display` 命令只复用整张表，任一项缺失、失败、重复或回显不一致时重新采集整组。同一 AC 的 AP、VAP 和 STA 关联检查一并刷新。多台 STA 可共享终端表，各自仍须有对应 IP 的反向 ping。阻断测试与对照成组重试，依赖 AC 归档的检查重新在线确认。`reused` 标明复用条数。含撤销检查的报告需重新运行 `--changed`。

验收结束时重新读取当前规划和可选的旧规划，核对主机、拓扑、UUID 启动文件和可选 `--saved-project` 归档。规划内容或工程文件发生变化、输入丢失时停止发布报告。磁盘指纹察觉不到尚未保存的运行变更，设备重启、手工改配置或最终交付时请做全量验收。

## 内置 PC 命令与验收

在运行 eNSP 的同一个 Windows 交互会话中执行，保持相同权限。已在 eNSP_Client 1.2.00.510 的隐藏 PC 窗口验证。命令通过终端文本控件收发，不需要鼠标、固定分辨率或把窗口切到前台。下列示例使用 [PcQA](../scripts/ensp-forge/examples/pc_smoke.json)，先生成并启动工程。

```powershell
forge terminal list --json
forge terminal inspect LabA --json
forge terminal exec LabA ipconfig --json
forge terminal ping LabA 10.77.20.254 --timeout 30 --json
forge terminal ping LabB 2001:db8:77:a::10 --json
forge accept examples/pc_smoke.json --topo out/pc/PcQA.topo --endpoints --json out/pc-live.json
forge diff examples/pc_smoke.json --topo out/pc/PcQA.topo --runtime out/pc-live.json --require-runtime --json
```

- `list` 包含隐藏窗口。`inspect` 读取设置页和静态或 DHCP 模式。按完整名称区分大小写，重名时加 `--pid` 限定客户端进程。无法唯一定位、控件不匹配、终端正忙或有未提交输入时停止。运行期间不要同时操作该 PC。
- DHCP 取址后设置页可能仍显示 `0.0.0.0`。以 `exec ... ipconfig` 为准。服务器就绪但租约无效时，可显式运行 `forge terminal exec LabA ipconfig --renew`。仅 DHCP 模式允许续租，地址可能改变。普通验收不主动续租。
- 只接收本次命令至下一个 `PC>` 的文本。`--timeout` 默认 30 秒，上限 300 秒。`ping` 只接受单播 IP，核对命令、目标、应答、5 次逐包记录及统计。`complete` 和 `partial` 表示全部或部分收到，`lost` 表示全部丢失。单独 `terminal ping` 全丢包返回 11，阻断条件另由 `accept` 结合对照判定。
- `accept --endpoints` 和 `run --endpoints` 使用本机控制台。先采集各 PC 的网卡和地址，排除地址冲突后再执行 ICMP 测试。增量验收涉及 PC 时也要采集全部 PC 地址。冲突终端不得充当源或对照。`--resume` 须保留原报告的终端模式，每次重新采集 PC 回显及相关阻断对照。`diff` 按报告中的 `endpoints` 标记离线复判。

`--endpoints` 只覆盖内置 PC。无线终端用下节的 `sta` 命令，题目需要截图时另行取证。

## STA 无线验收

已在 Windows 经典版 x86 eNSP_Client 1.2.00.510 的隐藏 STA 窗口实测。使用同一 Windows 交互会话和相同权限。脚本直接操作无线列表、认证框和命令控件，无需固定分辨率、前台窗口或鼠标。其他版本若控件不匹配，先停下核对。操作期间避免同时使用同一 STA 或 AC 控制台。

在 `scripts/ensp-forge` 下生成 [StaQA](../scripts/ensp-forge/examples/sta_smoke.json)，打开 `out/sta/StaQA.topo` 并启动全部设备。等 LabAC 的 `display ap all` 显示 LabAP 为 `nor`，`display vap all` 显示两条 `ON`。按完整名称定位，重名时加 `--pid`。每次选用本轮 `scan` 返回的 BSSID，下面演示信道 149 的一次实测。

```powershell
forge build examples/sta_smoke.json --offline -o out/sta
# 启动工程并确认 AP 就绪后执行
forge sta inspect LabSTA --json
forge sta scan LabSTA --json
```

连接只支持已核实的 WPA2-PSK。通过当前进程环境变量 `ENSP_STA_PSK` 传入与 AC 一致的 8–63 位可打印 ASCII 实验口令。下例在 PowerShell 7 中从示例规划加载它，规划未写明口令时用项目默认值。不要把口令写入命令参数、报告或提交记录。

```powershell
$env:ENSP_STA_PSK = python -c 'from ensp_forge.spec.loader import load; print(load("examples/sta_smoke.json").devices[0].wlan.password)'
try {
    forge sta connect LabSTA --ssid Forge-Lab --bssid 00-E0-FC-FD-08-DD --json
} finally {
    Remove-Item Env:ENSP_STA_PSK -ErrorAction SilentlyContinue
}
forge sta exec LabSTA ipconfig --json
forge sta ping LabSTA 10.77.50.254 --json
forge sta verify LabSTA --topo out/sta/StaQA.topo --ac LabAC --ap LabAP --ssid Forge-Lab --bssid 00-E0-FC-FD-08-DD --vlan 50 --target 10.77.50.254 --json
```

- `scan` 保留每条射频的 BSSID、信道、安全类型、状态和可读制式。只在 SSID 唯一时省略 `connect --bssid`。仅当目标匹配且终端显示 `WPA2` 或 `WPA2-PSK` 时才复用已有关联并返回 `already_connected=true`。已有其他连接时保留现状，切换前手动断开。列表变化、认证框不符或超时会停止，检查状态后再试。
- `exec` 仅接受 `ipconfig`，DHCP 模式可显式加 `--renew`。`ping` 核对本次 `STA>` 回显、单播目标和五次发包统计。只要收到应答就判可达，部分丢包会标记 `partial`，零丢包要求 `received=5`。扫描默认等待 5 秒，其他交互默认 30 秒，`--timeout` 按步骤计，最长 300 秒。
- `verify` 读取拓扑的 STA MAC 和 AC6005 端口，按 AC 名称核对提示符。`associated` 要求 STA 和 AC 的终端表、VAP 表在 MAC、SSID、VLAN、射频和 BSSID 上一致，且 AC 确认 `WPA2-PSK`。`--ap` 和 `--bssid` 可进一步限定目标。
- `addressed` 要求终端 IPv4 与 AC 终端表一致，掩码和网关均符合业务网段。默认从 AC 的 `display ip interface brief` 读取唯一 `up up` 的业务 Vlanif。业务网关在其他设备时，按规划显式指定，例如 `--gateway 192.168.50.254/24`。结果中的 `expected_gateway` 和 `gateway_source` 标明依据。
- `reachable` 来自 STA 对其他设备发起的 ping。本机 IPv4、IPv6、链路本地地址、IPv4 映射形式和回环地址均不可用作自测目标。以最终 `ok` 为准，中途切换网络也会失败。网关可达只证明这一段，外网另选目标。`accept` 另验 AC 反向 ping。
- `sta` 返回 11 表示没有取得满足要求的结果，详情查看 `error`、`networks` 或 `stats`。重开后先扫描再决定是否关联。StaQA 的 Ctrl+S 样本只保留 MAC 和地址设置，两个 VAP 恢复后 STA 仍未自动连接。详见[保存和截图](windows-automation.md#sta-保存与重开)。

## 终端批量取证

`tasks.json` 使用非空数组。坐标取自本机最大化的 eNSP 画布，示例对应本轮 1920×1080、100% 缩放下的 LabPC。先核对终端名和坐标，执行期间不要切换窗口。

```json
[
  {"name":"LabPC", "x":666, "y":553, "target":"10.77.0.2"},
  {"name":"LabPC", "x":666, "y":553, "target":"10.77.1.1"}
]
```

```sh
forge evidence tasks.json -o out/planned --dry-run
forge evidence tasks.json -o out/shots
```

`mode` 默认为 `pc`。无线新关联用 `sta`，已关联复测用 `connected`，两者都填写 `gateway`。`row` 指定 VAP 列表第 1 至 5 行，默认 1。新关联从环境变量 `ENSP_STA_PSK` 读取密码。脚本按序打开终端、执行 `ipconfig` 和 `ping`、截取窗口并关闭。`index.json` 记录每个目标、耗时和图片文件。预演只检查输入，截图记为 `MANUAL`，需看地址、收到的包数和目标是否符合预期。

## 按完整交换停止抓包

```sh
forge capture --interface 8 --tshark 'C:/Program Files/Wireshark/tshark.exe' --until icmp --timeout 60 -o out/icmp.pcap
forge capture --read raw.pcapng --until dhcp -o out/dora.pcap
forge capture --read raw.pcap --until ospf -o out/hello.pcap
```

先用 `tshark -D` 核实接口。实时模式先启动抓包，再触发流量。支持以太网和 eNSP 虚拟机 UDP 封装。仅导出首次满足条件的内层帧。`ospf` 要求完整 OSPFv2 Hello，不能据此判断邻居已 Full。`icmp` 核对 IPv4 请求和应答的双向地址、标识、序号与载荷。`dhcp` 要求同一事务、客户端、选中地址和服务器的 Discover、Offer、Request、ACK。两类事务均按 VLAN 标签的类型、VID 和顺序分别匹配，隧道内外分层核对，允许优先级变化。残帧不参与判定。等待结束或读到文件末尾仍未匹配时退出 10，不生成成功包。

## 测时与故障推演

```sh
forge benchmark examples/smoke.json
forge benchmark --report out/run01/run.json
forge simulate examples/smoke.json --from LabR2 --to LabPC --failure link:LabR1:GigabitEthernet0/0/0 --json
```

`benchmark PLAN` 计量临时构建、回读和打包。`--report` 读取含计时数据的 `run.json`、验收报告、收敛报告或真实截图索引，按耗时降序列设备和命令。设备会话包含命令耗时，设备也可能并行，不能相加当总时长。完整复用时新增命令数为零。

`--failure` 可重复，支持 `device:设备名`、`link:设备名:端口`、`route:设备名:IPv4前缀[:下一跳]`。撤销非直连最优路由后重选备选，保留 `baseline` 和故障后的双向路径。`before` 给出原判定，前后均可达且路径变化时 `rerouted=true`。示例只有一条路径，断链后预期退出 9。推演只改内存副本，比较收敛后的稳态，等价路径仍待验。详见[推演边界](simulation.md)。
