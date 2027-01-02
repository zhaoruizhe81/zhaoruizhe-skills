# ensp-forge

用同一份 JSON 生成 eNSP 拓扑、每台设备的 VRP 脚本、IP/VLAN 规划表、可编辑的 draw.io 图和工程说明。`accept` 从规划推导验收用例，用设备回显判定结果。

## 最小复测

在本目录用 Python 3.10 或更高版本运行。安装后可用 `forge`，已有依赖时也可用 `python3 -m ensp_forge.cli`。

```bash
python3 -m pip install -e .
forge validate examples/smoke.json
forge build examples/smoke.json -o out/smoke
forge provision out/smoke/ForgeSmoke.topo --dry-run
```

把 `out/smoke` 复制到 Windows 纯英文目录，在 eNSP 打开 `ForgeSmoke.topo`，全选并启动，等两台 AR2220 就绪。下例从本机连接 Windows，按实际环境设置 `WIN_HOST`。脚本和 eNSP 在同一台机器时可省略 `--host`。

```bash
printf 'Windows eNSP IP: '
read -r WIN_HOST
forge doctor out/smoke/ForgeSmoke.topo --host "$WIN_HOST" --wait 180
forge provision out/smoke/ForgeSmoke.topo --host "$WIN_HOST" --jobs 2
forge accept examples/smoke.json --topo out/smoke/ForgeSmoke.topo --host "$WIN_HOST" --json out/smoke-result.json
```

1. 两台路由器各检查已保存的设备名和 OSPF Full 邻居，另核对三处 IPv4 接口地址和前缀。刚启动时若处于 2-Way，等收敛后重新运行 `accept`。
2. 在 Windows 同机运行 `forge terminal exec LabPC ipconfig` 和 `forge terminal ping LabPC 10.77.0.2`。题目要求截图时另开 Command 页取证，截图项仍为 `MANUAL`。
3. 回到 eNSP 按 Ctrl+S，保留整个工程目录。关闭、重开、启动后直接验收，避免再次下发掩盖保存问题。

`selfcheck` 只验证离线工具链。启动后用 `doctor` 并行检查拓扑中的 VRP 控制台，跳过 AP 与无控制台的终端。也可用 `forge doctor --port 2002 --host "$WIN_HOST"` 查单台。默认测一次，`--wait` 指每台设备的重试窗口，最后一轮探测可能晚于窗口结束。取得提示符、`display version` 中的 VRP 版本及结束提示符才算就绪。若持续 `BOOTING` 或 `NO_PROMPT`，见 [Windows 启动排查](../../references/windows-automation.md)。就绪后另用 `accept` 核实配置和协议。

## 离线启动

在新目录执行 `forge validate examples/offline_smoke.json` 和 `forge build examples/offline_smoke.json --offline -o out/qa`。将工程连同 UUID 目录移至 Windows，启动 `OfflineQA.topo` 后直接执行 `forge accept examples/offline_smoke.json --topo out/qa/OfflineQA.topo --host "$WIN_HOST"`。无需先下发。

AR201、AR1220、AR2220、AR2240、AR3260 和 AC6005 使用 `vrpcfg.zip`。通用 Router、S3700、S5700 使用 `flash.efz`，分块大小分别为 1、4、4 KiB。Server 另写 `PC.xml`。PC 参数写入拓扑。`forge efz boot.cfg --base old.efz -o new.efz` 适用于已识别的 4 KiB 交换机镜像，省略 `--base` 新建。通用 Router 由 `build --offline` 生成。详见[格式和限制](../../references/zip-probe.md)。

## 读盘、复判与交付

```sh
forge build examples/compose_smoke.json --offline -o out/compose
forge inspect out/compose/ComposeQA.topo --json
forge verify examples/compose_smoke.json --topo out/compose/ComposeQA.topo --strict --json
forge package examples/compose_smoke.json --topo out/compose/ComposeQA.topo -o out/ComposeQA.zip
```

`inspect` 从拓扑中的 UUID 定位启动文件，列出机型、端口、连线和配置，检查各设备的 `missing` 和 `error`。`verify` 对照规划核实磁盘内容。加 `--strict` 还会独立解析支持的 VRP 命令，检查视图、接口和机型能力，未支持的配置记为 `semantic` 错误。启动配置按非空行及顺序比较，设备保存时的格式变化、增加默认命令或口令重新编码也可能产生差异。报告隐藏已识别的口令行，原生文件仍需妥善保管。

`package` 要求目标为新 ZIP。仅打包通过回读的 `.topo`、对应 UUID 目录和原生启动文件。解压后再次校验才发布，不带 `configs/`、备份、抓包或报告。图表和说明另附。普通构建需先下发并回收实际工程，再检查原生文件。

把解压副本放到 Windows，启动后直接验收。下例假设已把 Ctrl+S 后的完整目录取回 `out/saved`，拓扑及控制台端口与正在运行的工程相同。

```sh
forge accept examples/compose_smoke.json --topo out/saved/ComposeQA.topo --saved-project out/saved --host "$WIN_HOST" --json out/ready.json
forge diff examples/compose_smoke.json --topo out/saved/ComposeQA.topo --runtime out/ready.json --require-runtime --json
```

`diff` 离线复判 `cases` 中的回显。`missing`、`extra` 和 `different` 表示已发现差异。同一设备同一条 `display` 的快照相互矛盾时报告 `conflict`，整组均不采信。默认仅有 `uncollected` 时退出 0。`--require-runtime` 要求全量报告、匹配终端模式的工程指纹、完整用例和一致的统计，缺任一自动项的有效回显时退出 8。人工及未覆盖项仍单列。完整工程可移动目录，旧报告缺少新版 `project_id` 时需重新验收。`package` 在打包前和解压后均执行严格回读。以上读盘和打包命令的 `--json` 向标准输出写紧凑 JSON，`accept --json` 后面则需要报告路径。

## 示例和适用范围

| 规划 | 内容 | 自动 / 手工 |
|---|---|---|
| [smoke.json](examples/smoke.json) | 双路由、OSPF、静态 PC、重开复验 | 7 / 1 |
| [switch_smoke.json](examples/switch_smoke.json) | S5700、两台 PC、DHCP、IPv6、Telnet 服务、ACL | 13 / 2 |
| [pc_smoke.json](examples/pc_smoke.json) | S5700、两台内置 PC、双栈 ICMP、ACL 阻断与对照 | 默认 13 / 6，`--endpoints` 20 / 2 |
| [sta_smoke.json](examples/sta_smoke.json) | AC6005、AP6050 和隐藏 STA，管理 VLAN 99、业务 VLAN 50 | 10 / 1，另跑 `sta verify` |
| [offline_smoke.json](examples/offline_smoke.json) | 独立的双路由和双栈交换网络，验证离线启动 | 20 / 2 |
| [models_smoke.json](examples/models_smoke.json) | S3700、AC6005、Server 和四种 AR，Server 连通性另测 | 12 / 1 |
| [compose_smoke.json](examples/compose_smoke.json) | 双路由、两种 EFZ 分块、AC、Server 和两条 ICMP 通信条件 | 17 / 1 |
| [a1_chain_restaurant.json](examples/a1_chain_restaurant.json) | 总部和三个分店，13 份配置，5 台 AP、1 台无线终端 | 默认 358 / 3，`--endpoints` 368 / 3 |

A1 先用 `forge sta scan HQ-STA` 查找无线网络，再[按 BSSID 关联并复验](../../references/operations.md#sta-无线验收)。Ctrl+S 后将实际保存的 UUID 目录传回，`forge accept examples/a1_chain_restaurant.json --topo A1.topo --saved-project saved --json report.json` 核对 AC 启动包。详见[验收条件](../../references/acceptance-evidence.md)。

小规划可能提示缺少部分课程要求。表中数量由当前规划推导。示例口令仅供仿真使用。

ComposeQA 在 Windows 重开后自动项通过 17/17，PC 另取证。2026-12-26 的 A1 实测启用了 `--endpoints`，原始包自动项通过 368/368，含 39 个 IPv4 接口、24 个 DHCP 接口和 10 台 PC。保存重开后，两台 S3700 控制台一度无响应，恢复后重新全验通过 368/368。AC6005 重存的启动配置仍有磁盘差异，保存副本未通过严格回读。开发工作区的 `TEST-RECORDS.md` 和 `evidence/` 保留实测记录，独立分发版不附现场数据，依赖这些数据的测试会跳过。

## 网络检查

`forge lint examples/a1_chain_restaurant.json --strict --json` 先执行基础校验，通过后再检查 Trunk 与 PVID、静态下一跳、OSPF、DHCP 地址占用、ACL、NAT 和潜在二层环路。`--json` 将 `ok`、`network_checked`、`issues` 写到标准输出。解析失败返回 2，校验错误返回 3。`lint`、`build` 和构建 API 共用检查，默认允许提示。CLI 加 `--strict` 时提示也返回 3，API 对应 `strict=True`。

### 在启动 eNSP 前推演通信

```sh
forge simulate examples/compose_smoke.json --json
forge simulate examples/switch_smoke.json --from LabA --to LabB --expect deny --control LabSW
forge simulate examples/a1_chain_restaurant.json --from BR1-PC-Cashier --to Web-Server --expect allow
forge simulate --topo out/compose/ComposeQA.topo --from LabAC --to LabServer --expect allow
forge matrix examples/switch_smoke.json --json
forge simulate examples/smoke.json --from LabR2 --to LabPC --failure link:LabR1:GigabitEthernet0/0/0 --json
```

`simulate` 按 `flows` 批量运行，或按名称查询单条路径。加 `--topo` 从磁盘恢复网络，规划仅用于提供批量 `flows`。`matrix` 逐个方向检查终端间的 ICMP 往返，可用 `--topo` 读取已有工程，或加 `--family 4`、`--family 6` 选择地址族。`pending` 需补充条件或实测。详见[推演判据及历史抓包对照](../../references/simulation.md)。

## 规划与构建

- [字段说明](../../references/plan-schema.md)列出机型、VLAN、地址和链路写法。`forge models` 查看机型，`forge ports S5700` 核对接口名和扁平索引。`role` 用于说明，设备配置由具体字段决定。
- ACL 的 `rules` 使用每行一条完整 VRP 命令的字符串数组。S5700 上将 `traffic-filter` 绑定到流量实际经过的物理接口。例见 `switch_smoke.json`。
- 新建工程用 `build`。所有产物在同级临时目录生成，成功后才发布。已有目录保留其他文件，替换失败时回滚。`topo` 只生成拓扑，`config` 只写同名脚本。检测到原生启动文件时 `build` 和 `topo` 会停止，重建请使用新目录。
- 关闭已有工程，在完整副本用 `forge patch plan.json existing.topo` 更新终端和 AP 参数。Server 同步更新 `PC.xml`。匹配不全时中止，原地无改动时不写入。另存单个拓扑可指定 `-o patched.topo`，目标须未占用，涉及 Server 联动时用原地模式。
- `python3 -m ensp_forge.compiler.topo_png examples/smoke.json out/smoke.png` 另生成 PNG，需 matplotlib 和中文字体。

## 下发与验收

预置工程可在 Windows 本机用 `forge run` 串联构建、复验、部署、启动、收敛、验收和取证。以下离线命令会实际生成工程并计时。

```sh
forge run examples/smoke.json -o out/check --dry-run
forge benchmark --report out/check/run.json
```

`converge` 核对控制台设备名，要求 VRP 和动态协议在同一轮就绪。`accept --changed 旧规划.json` 检查受影响项和已撤销配置。`accept --resume 上次报告.json` 按设备和查询命令整组复判旧回显。两者互斥，含撤销检查的报告须用原对照规划重跑 `--changed`。验收期间规划或工程变化时停止写报告。现场全验、故障推演、批量终端截图和协议抓包详见[运行与取证](../../references/operations.md)。

`provision` 传目录时其中须只有一个 `.topo`。预演和正式下发均先检查所有脚本、设备归属和控制台映射，任一预检失败则整批不写入。AP 单列 `SKIP`。每台设备只开一个会话，`--jobs` 控制每批并行数。运行时失败会停止后续批次，已发出的配置需单独核实。

默认执行 `save`，再回读 `display saved-configuration | include sysname`。`--no-save` 跳过这两步。全批成功仍需在 eNSP 按 Ctrl+S。交换机的 DHCP 客户端早于服务器启动时，可在 PC 上运行 `ipconfig /renew` 再验收。

`accept --json` 仅向新文件原子写入命令、预期、回显和 `uncovered`。`all_ok` 要求自动检查非空、全部通过且没有待补对照的自动阻断项。未覆盖的端口、静态路由和实际 NAT 转换需分别取证。详见[验收说明](../../references/acceptance-evidence.md)。

Windows 同机执行 `forge terminal list --json`、`forge terminal inspect LabA` 查看隐藏 PC。`accept` 和 `run` 加 `--endpoints` 可读取实际地址，并从 PC 执行规划中的 IPv4 和静态 IPv6 ICMP 条件。续租、超时和原始回显判据见[内置 PC 命令与验收](../../references/operations.md#内置-pc-命令与验收)。

无线终端独立使用 `forge sta inspect`、`scan`、`connect`、`exec`、`ping` 和 `verify`，不依赖屏幕坐标。`verify` 用本机 AC6005 的终端表和 VAP 表核对关联，再核实取址和 STA 主动发包。截图仍需另取，重开后须复查关联。

| 退出码 | 含义 |
|---|---|
| 0 | 当前命令成功 |
| 1 | `ports` 未找到机型 |
| 2 | 参数、输入文件、规划解析或拓扑映射有误 |
| 3 | 规划校验有错误 |
| 4 | 编译失败或触发工程保护 |
| 5 | 预演或下发失败，或没有可达设备 |
| 6 | 自动验收存在失败、缺少阻断证据或没有自动用例 |
| 7 | `doctor` 或 `converge` 未确认就绪 |
| 8 | `verify` 或 `diff` 发现差异、严格解析失败，或 `--require-runtime` 缺少自动项证据 |
| 9 | `simulate` 或 `matrix` 存在失败、异常、待验、地址冲突或结果为空 |
| 10 | `capture` 到时或文件读完仍缺完整报文 |
| 11 | `terminal` 或 `sta` 定位、命令、关联或验收未成功，包括无结果、未取址和 ping 全丢包 |

## 开发与排错

在仓库根目录运行 `python3 scripts/selfcheck.py`。本目录可运行 `python3 -m unittest discover -s tests -q`。离线测试含回环 HTTP 文件传输，无需 eNSP。

- `spec/` 负责解析和校验，`simulation/` 推导规划中的通信路径，`compiler/` 负责生成产物，`driver/` 负责控制台、下发和验收。
- `driver/topology.py` 的 `read_topo` 处理声明 `encoding="UNICODE"`、实际 UTF-8 的文件。拓扑白屏时核对 `lib/models.py` 的接口分组、起始编号和 `lib/serializer.py` 的锚点。详见[拓扑格式](../../references/topo-format.md)。
- 需要跨机传输、PC 截图和 Wireshark 抓包时，参考 [Windows 自动化](../../references/windows-automation.md)。

## 许可

MIT。接口表的编号规则与下发流程参考了 [dsh-ensp](https://github.com/lizi600jin/dsh-ensp)（GPL-3.0）的设计思路，本仓库为独立实现。
