---
name: ensp-compose
description: 创建、修改和验收华为 eNSP 网络仿真工程，从 JSON 规划生成 .topo、VRP 启动配置、IP/VLAN 规划表和拓扑图。处理 eNSP 园区网或多站点实验、检查已有 .topo、离线推演通信、排查设备启动失败、ping 不通、AP 离线或重开后配置丢失时使用。涵盖 Trunk、DHCP、OSPF、ACL、NAT、IPv6 和 AC/AP 无线组网，支持 Windows 实测、截图、抓包和交付复核。
---

# 华为 eNSP 工程制作与验收

先确认用户要交付的文件或要验证的通信条件，再选入口。保留用户的原工程和历次报告，每轮使用新的输出目录或文件名。

| 手头的材料与目标 | 从这里开始 |
| --- | --- |
| 题目或规划，需生成可打开的工程 | [新建工程](#新建工程) |
| 规划或已有工程，只查通信路径、隔离或故障 | [离线推演](#离线推演)，无需启动 eNSP |
| 已有 `.topo`，需检查或修改 | [检查与返修](#检查与返修)，先只读盘点 |
| 工程已在 Windows 打开，需实测或取证 | [现场验收](#现场验收)，从当前阶段继续 |
| 已有工程和验收报告，需复核或打包 | [复判与交付](#复判与交付) |

首次使用或排查工具环境时，在技能根目录运行 `python3 scripts/selfcheck.py`。自检仅覆盖离线流程。下文命令在 `scripts/ensp-forge/` 运行，未安装 `forge` 时用 `python3 -m ensp_forge.cli` 替代。依赖和示例见[工具链说明](scripts/ensp-forge/README.md)。

## 新建工程

1. 列出源设备、目的地址、协议、端口、预期结果和验证方式。双栈隔离分别列出 IPv4 和 IPv6 条件。涉及 NAT 时，分别选跨站内网和外网目标。
2. 按[规划字段与组网约束](references/plan-schema.md)编写 `plan.json`，将通信条件写入 `flows`。用 `forge ports S5700` 等命令核实对应机型的端口编号。
3. 运行 `forge lint plan.json --json`，核对 `network_checked` 和 `issues`。修正错误后[推演关键路径](#离线推演)。`lint` 和 `build` 加 `--strict` 时，教学提示也会导致检查失败。
4. 按机型和配置选择构建方式。检查退出码、设备配置数量、规划表和图纸。修改规划后重新构建，避免手改生成的 `.cfg` 导致规划与工程不一致。

| 方式 | 构建命令 | 配置生效方式 |
| --- | --- | --- |
| 支持[启动镜像](references/zip-probe.md)时优先离线预置 | `forge build plan.json --offline -o out/lab` | 启动前严格回读。首次启动直接验收，补发配置会掩盖镜像加载失败。 |
| 需要通过控制台下发 | `forge build plan.json -o out/lab` | 先用 `forge provision 工程.topo --dry-run` 核对脚本。设备就绪后[下发并保存](references/provisioning.md)，再回收工程检查启动文件。 |

以下命令用同一份 [ComposeQA 样例](scripts/ensp-forge/examples/compose_smoke.json)校验规划和预置文件，并在构建前后分别推演相同的通信条件。

```sh
forge lint examples/compose_smoke.json --json
forge simulate examples/compose_smoke.json --json
forge build examples/compose_smoke.json --offline -o out/compose
forge verify examples/compose_smoke.json --topo out/compose/ComposeQA.topo --strict --json
forge simulate examples/compose_smoke.json --topo out/compose/ComposeQA.topo --json
```

## 离线推演

- **查单条路径**时，运行 `forge simulate plan.json --from 源设备 --to 目的终端或IP --protocol icmp`。用终端名查 IPv6 时加 `--family 6`。只有工程时，将 `plan.json` 换成 `--topo 工程.topo`。
- **验证隔离**时，加 `--expect deny --control 对照源`，确认允许的源能用相同协议和端口访问同一目标。没有可达对照时，阻断结论保留为待验。
- **批量检查**时，用 `forge simulate plan.json --json` 按 `flows` 核对预期。用 `forge matrix --topo 工程.topo` 查看双栈终端之间的有向 ICMP 路径，逐项判断矩阵中的拒绝是否符合题意。

同时提供规划和 `--topo` 时，网络配置只从磁盘恢复，批量条件取自规划中的 `flows`。缺失的启动文件需单独补齐。按[推演报告说明](references/simulation.md)检查去程、回程、ACL 命中与地址转换。验证备份路径时用 `--failure` 对比故障前后结果。

## 检查与返修

1. 用 `forge inspect 工程.topo --json` 盘点设备、链路和启动文件。按[拓扑与 UUID 映射](references/topo-format.md)检查 `missing` 和 `error`。有对应规划时运行 `forge verify plan.json --topo 工程.topo --strict --json`。
2. 关闭工程，复制 `.topo` 和全部 UUID 子目录。只在完整副本上修改，保留原有设备映射。
3. 按改动对象选择操作，完成后重新回读副本并复测受影响的路径。

| 改动对象 | 操作 |
| --- | --- |
| 终端、AP 或 Server 参数 | 用 `forge patch plan.json 工程.topo`。Server 需同步更新 UUID 目录下的 `PC.xml`，在副本内原地执行。仅另存拓扑时才加 `-o 新文件.topo`。 |
| 已有交换机镜像 | 提取并核对完整启动配置，再用 `forge efz boot.cfg --base old.efz -o new.efz` 生成新镜像。按[镜像格式限制](references/zip-probe.md)核实机型和分块。 |
| 运行中的 VRP 配置 | 启动副本，按设备[下发差异并核对保存结果](references/provisioning.md)。遇到命令差异时查[机型说明](references/vrp-quirks.md)。 |

## 现场验收

在 Windows 将整个工程放到纯英文路径。远程连接 VRP 控制台时，给下列控制台命令加 `--host Windows主机地址`。同一设备同时只开一个控制台会话。内置 PC、STA 和截图操作在运行 eNSP 的 Windows 桌面会话中执行。

1. 打开 `.topo` 并**启动设备**。用 `forge doctor 工程.topo --wait 180` 确认 VRP 就绪。持续出现 `##` 或 `NO_PROMPT` 时参考 [Windows 启动排查](references/windows-automation.md)。仅在线下发方案执行 `forge provision 工程.topo`。
2. **等待收敛**。运行 `forge converge plan.json --topo 工程.topo --wait 240 --json`。超时先查 `pending`。DHCP 需要客户端发起请求，实际租约用 `ipconfig` 或抓包确认。
3. **核对终端**。用 `forge terminal list` 找到[内置 PC](references/operations.md#内置-pc-命令与验收)，再用 `forge terminal exec LabA ipconfig` 查地址。无线工程等 AP 上线、VAP 开启后，按 [STA 无线验收](references/operations.md#sta-无线验收)依次扫描、按 SSID 和 BSSID 关联、核对认证与实际转发。业务网关在 AC 之外时给 `sta verify` 加 `--gateway 网关IPv4/前缀`。
4. **执行全量验收**。运行 `forge accept plan.json --topo 工程.topo --json first.json`。在 Windows 本机加 `--endpoints` 可核对内置 PC 地址并实测支持的 ICMP 条件。按[验收判据](references/acceptance-evidence.md)检查 `cases` 和 `uncovered`，补验人工项、未覆盖的静态路由和二层端口。
5. **补取证据**。验证 ACL 时从同一源分别访问放行和阻断目标，再从允许的源访问被拦目标。验证 NAT 时对照出口两侧的地址。按题目要求另存[截图和抓包](references/windows-automation.md)。
6. **保存重开**。保存设备配置，在 eNSP 前台按 Ctrl+S，回收完整目录。AC6005 保存忙或回显为空时按[持久化步骤](references/provisioning.md)核对启动包，验收时加 `--saved-project 回收目录`。重开交付副本，重新检查无线关联，直接全验并另存 `reopened.json`。若依赖补发才能通过，记录保存失败并修复后再测。

从规划批量运行时，按[运行与取证说明](references/operations.md)使用 `forge run`。`--dry-run` 执行到打包，在线运行可加 `--endpoints` 和截图任务。单独取证用 `forge evidence` 批量截图、`forge capture --until` 按协议抓包。用 `forge benchmark --report` 汇总耗时。

调试时可用 `accept --changed 旧规划.json` 做增量验收，或用 `accept --resume 上次报告.json` 续验同一工程。设备重启或运行配置变更后，以及交付前，都要重新全验。

## 复判与交付

1. 用 `forge diff plan.json --topo 工程.topo --runtime reopened.json --require-runtime --json` 复判对应工程的全量报告。核对工程指纹、自动项数量、原始回显和统计。自动项须非空且全部通过，`MANUAL` 和仍为 `uncollected` 的项目逐项列出补证情况。
2. 分开报告磁盘差异和实测结果。设备重存可能改写命令格式、默认项或口令编码。即使自动验收全过，也要逐条核实 `verify` 报出的差异。
3. 需要工程包时，用 `forge package plan.json --topo 工程.topo -o delivery.zip` 创建新包。工具在打包前和解压后执行严格回读。包内仅含拓扑和配套原生文件，另附打开方式、设备清单及约定的图表和证据。报告中隐藏口令。
4. 按用户要求列出交付路径、已验证的通信条件、失败原因和待验项。区分离线推演、首次实测和保存重开结果。没有 Windows 实测证据时，将实际启动、无线关联、协议收敛和报文转发标为待验。
