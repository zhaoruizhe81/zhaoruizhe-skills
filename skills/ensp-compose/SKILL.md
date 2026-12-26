---
name: ensp-compose
description: 用 JSON 规划生成、修改和验收华为 eNSP 网络仿真工程。用于离线推演终端通信与定位故障、.topo 拓扑、VRP 配置、离线启动镜像、园区网和多站点实验、IP/VLAN 规划表、拓扑图、抓包取证及设备启动排错，覆盖 Trunk、DHCP、OSPF、NAT、ACL、IPv6 和 AC/AP 无线组网。
---

# eNSP 工程制作与复验

从题目要求的通信结果反推规划。先列出源终端、目的地址、协议、预期放行或阻断、验证方式，再把站点、设备、端口和策略写进同一份 `plan.json`。交付时逐项注明实测结果和证据。离线生成、设备运行、保存后重开分别记录。

新工程统一用 `forge build` 生成。根目录先运行 `python3 scripts/selfcheck.py`。下文命令在 `scripts/ensp-forge/` 执行，未安装 `forge` 时用 `python3 -m ensp_forge.cli`。依赖和可运行样例见[工具链说明](scripts/ensp-forge/README.md)。已有工程直接看[返修](#返修)，仅需取证时从[独立验收](#独立验收)开始。

## 新建工程

1. 按[规划字段与组网约束](references/plan-schema.md)写规划。用 `forge ports 机型` 核实接口名。对需要隔离的网段，分别写明 IPv4 与 IPv6 的预期。对 NAT，分别选内网跨站和外网目标。
2. 在 `flows` 中声明通信条件。运行 `forge lint plan.json --json`，核对 `network_checked` 与 `issues`。`build` 也执行基础和跨设备检查。两者加 `--strict` 时连教学提示也会阻止通过。用 `forge matrix plan.json` 排查终端间双栈通信，用 `forge simulate plan.json --json` 批量[推演通信](references/simulation.md)，或加 `--from 源设备 --to 目的终端或IP` 查一条路径。核对失败点、回程、ACL 对照和地址转换。
3. 按下表选一种构建方式。每轮用新目录，检查退出码、配置数量、规划表及图纸。离线预置后运行 `forge verify plan.json --topo 工程.topo --strict --json`，按设备和文件解决差异。用 `forge simulate plan.json --topo 工程.topo --json` 按磁盘配置复跑通信条件。普通构建需等下发保存后再回读原生启动文件。
4. 将整个工程复制到 Windows 纯英文路径，在 eNSP 中打开拓扑并启动设备。用 `forge doctor 工程.topo --host "$WIN_HOST" --wait 180` 检查 VRP 就绪。配置就位后运行 `forge converge plan.json --topo 工程.topo --host "$WIN_HOST" --wait 240` 等待协议收敛。`WIN_HOST` 是运行 eNSP 的主机地址，同机可省略 `--host`。控制台持续输出 `##` 时按 [Windows 启动排查](references/windows-automation.md)检查日志和虚拟网卡。

在 Windows 本机用 `forge run` 可一次完成离线构建、部署、启动、收敛、验收和截图。先用 `--dry-run` 检查工程。按[批量运行与取证](references/operations.md)设置新工作目录和截图任务。离线验证备份路径可用 `simulate --failure`。

| 构建方式 | 生成命令 | 启动后操作 |
| --- | --- | --- |
| 离线预置，优先用于支持的机型和配置 | `forge build plan.json --offline -o out/lab` | 检查 UUID 目录中的[启动文件](references/zip-probe.md)，就绪后直接验收。首次启动前后均不补发配置，以便发现镜像加载失败。 |
| 在线下发，用于需要控制台配置的设备 | `forge build plan.json -o out/lab` | 先 `forge provision 工程.topo --dry-run`，核齐全部脚本后再 `forge provision 工程.topo --host "$WIN_HOST"`。核对每台设备的保存结果，AP 由 AC 管理。见[下发与恢复](references/provisioning.md)。 |

## 独立验收

以[离线双路由和交换机样例](scripts/ensp-forge/examples/offline_smoke.json)为例，工程生成到 `out/qa` 后，启动设备并确认就绪，再运行以下命令。

```sh
forge accept examples/offline_smoke.json --topo out/qa/OfflineQA.topo --host "$WIN_HOST" --json out/first.json
```

1. 按[验收判据](references/acceptance-evidence.md)核对 `cases` 和 `uncovered`。自动项须非空、全过且无证据不足的自动阻断项。补验 `MANUAL`、静态路由、二层端口和未匹配服务 AC 的 STA。DHCP 逐接口核对配置，实际取址另看终端或抓包。协议尚未收敛时保留初测记录，复测另写文件。
2. 在 Windows 同机用 `forge terminal list` 找到内置 PC，`forge terminal exec LabA ipconfig` 读取实际地址。`accept` 和 `run` 加 `--endpoints` 可直接核对 PC 及 `flows`，见[隐藏窗口命令与验收](references/operations.md#内置-pc-命令与验收)。验证 ACL 时，同一源分别访问应放行和应阻断的目标，并从允许的源验证被拦目标可达。验证 NAT 时对照出口两侧的源地址。截图与抓包步骤见 [Windows 操作](references/windows-automation.md)。
   无线工程等 AP 上线、VAP 开启后，先 `forge sta scan LabSTA`，按 SSID 和 BSSID 用 `sta connect` 关联，再用 `sta verify` 核对 WPA2-PSK、地址及转发。业务网关位于 AC 之外时加 `--gateway 网关IPv4/前缀`。选择其他设备的单播地址测试，重开后重新检查关联，见 [STA 无线验收](references/operations.md#sta-无线验收)。
3. 在设备保存配置后，回到 eNSP 前台按 Ctrl+S，回收整个工程。AC6005 保存忙或回显为空时，按[持久化步骤](references/provisioning.md)核对运行配置和启动包，验收加 `--saved-project 实际回收的工程目录`。保留初始镜像作对照。
4. 关闭后重开要交付的副本，启动并直接复验，另存 `reopened.json`。重测关键放行、隔离和无线场景。若需补发才能通过，记录保存失败并修复后重新验证。命令差异查 [VRP 机型说明](references/vrp-quirks.md)。
5. `accept --json` 每轮使用新路径。用 `forge diff plan.json --topo 工程.topo --runtime reopened.json --require-runtime --json` 复判回显。工程指纹不匹配、同一张表的回显冲突、自动项缺证均会失败。旧报告缺少新版指纹时重新验收。人工及未覆盖项目仍须逐项补证。

调试时，`accept --changed 旧规划.json` 只查变化涉及的用例，`accept --resume 上次报告.json` 复判同一工程的既有回显。重启、改过运行配置或准备交付时重新全验。`capture --until` 按协议收包，`evidence` 批量截图，`benchmark --report` 汇总阶段、设备和命令耗时。

## 返修

- 保留原件，复制完整目录。先按[拓扑与 UUID 映射](references/topo-format.md)读取设备名、机型、端口和已有镜像。改动仅涉及运行配置时，在副本上按设备下发差异，避免重建拓扑导致旧配置失联。同一控制台同时只开一条连接。
- 先用 `forge inspect existing.topo --json` 读取现状。关闭工程后，在完整副本执行 `forge patch plan.json existing.topo`。按名称和机型核齐终端、AP，Server 同步更新 UUID 下的 `PC.xml`。原地无改动不写入。有变更时先备份，失败回滚。仅另存拓扑才加 `-o 新文件.topo`，涉及 Server 联动时用原地模式。
- 修改已有交换机镜像时，先提取并核实启动配置，再用 `forge efz boot.cfg --base old.efz -o new.efz` 生成新文件。`boot.cfg` 要含完整保存配置。回读、替换副本并重开测试，格式限制见[镜像说明](references/zip-probe.md)。

## 交付与能力边界

用 `forge package plan.json --topo 工程.topo -o delivery.zip` 打包并解压复验。包内只收拓扑及配套原生文件。另附打开方式、设备清单和约定的图表、报告、证据。启动文件可能含口令，按约定交接，报告中隐藏口令。

| 检查 | 能确认的内容 | 仍需核实 |
| --- | --- | --- |
| `selfcheck`、`lint`、`build` | 本地工具、规划约束和文件生成 | Windows 启动、协议收敛和实际转发 |
| `simulate`、`matrix` | 按规划或原生工程推导双向路径。无规划时用 `forge matrix --topo 工程.topo` | 未支持的 VRP 命令、无线关联、真实租约、协议收敛和报文转发 |
| `verify` | AR201/1220/2220/2240/3260 和 AC6005 用 `vrpcfg.zip`，通用 Router 用 1 KiB 分块的 `flash.efz`，S3700/5700 用 4 KiB 分块，Server 用 `PC.xml` | 设备重存可能改写配置格式。逐条复核差异。PC、STA 参数随拓扑，AP 由 AC 下发业务 |
| `doctor` | 控制台提示符和 VRP 版本响应 | 加载了哪份配置、AP 和终端是否可用 |
| `accept` | IPv4 接口地址、前缀与双状态，整组 IPv4/IPv6 ACL 顺序、OSPF 邻居集合及支持的 ICMP 条件。`--endpoints` 增加内置 PC 实测 | 未声明的通信、无线关联、TCP/UDP、截图和保存重开。缺少 Windows 环境时将现场结果标为待验 |
