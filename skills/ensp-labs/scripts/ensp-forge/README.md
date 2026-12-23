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

1. 两台路由器各检查一次已保存的设备名和 OSPF Full 邻居。刚启动时若处于 2-Way，等收敛后重新运行 `accept`。
2. 在 LabPC 的 Command 页运行 `ipconfig` 和 `ping 10.77.0.2`，保留截图。终端检查在 JSON 中标为 `MANUAL`。
3. 回到 eNSP 按 Ctrl+S，保留整个工程目录。关闭、重开、启动后直接验收，避免再次下发掩盖保存问题。

`selfcheck` 只验证离线工具链。启动后用 `doctor` 并行检查拓扑中的 VRP 控制台，跳过 AP 与无控制台的终端。也可用 `forge doctor --port 2002 --host "$WIN_HOST"` 查单台。默认测一次，`--wait` 指每台设备的重试窗口，最后一轮探测可能晚于窗口结束。取得提示符、`display version` 中的 VRP 版本及结束提示符才算就绪。若持续 `BOOTING` 或 `NO_PROMPT`，见 [Windows 启动排查](../../references/windows-automation.md)。就绪后另用 `accept` 核实配置和协议。

## 离线启动

在新目录执行 `forge validate examples/offline_smoke.json` 和 `forge build examples/offline_smoke.json --offline -o out/qa`。将工程连同 UUID 目录移至 Windows，启动 `OfflineQA.topo` 后直接执行 `forge accept examples/offline_smoke.json --topo out/qa/OfflineQA.topo --host "$WIN_HOST"`。无需先下发。

AR201、AR1220、AR2220、AR2240、AR3260、Router 和 AC6005 使用 `vrpcfg.zip`，S3700、S5700 使用多块 `flash.efz`，Server 另写 `PC.xml`。PC 参数写入拓扑。用 `forge efz boot.cfg --base old.efz -o new.efz` 更新现有镜像，省略 `--base` 新建。输入为完整保存配置，输出文件须不存在。详见[格式和限制](../../references/zip-probe.md)。

## 示例和适用范围

| 规划 | 内容 | 自动 / 手工 |
|---|---|---|
| [smoke.json](examples/smoke.json) | 双路由、OSPF、静态 PC、重开复验 | 4 / 1 |
| [switch_smoke.json](examples/switch_smoke.json) | S5700、两台 PC、DHCP、IPv6、Telnet 服务、ACL | 10 / 2 |
| [offline_smoke.json](examples/offline_smoke.json) | 独立的双路由和双栈交换网络，验证离线启动 | 14 / 2 |
| [models_smoke.json](examples/models_smoke.json) | S3700、AC6005、Server 和四种 AR，接口地址及 Server 连通性另测 | 6 / 1 |
| [a1_chain_restaurant.json](examples/a1_chain_restaurant.json) | 总部和三个分店，13 份配置，5 台 AP、1 台无线终端 | 295 / 3 |

A1 先用 [STA 脚本](../../references/windows-automation.md) 关联无线。Ctrl+S 后将实际保存的 UUID 目录传回，`forge accept examples/a1_chain_restaurant.json --topo A1.topo --saved-project saved --json report.json` 核对 AC 启动包。详见[验收条件](../../references/acceptance-evidence.md)。

四份小规划仅覆盖各自场景，校验时会提示缺少部分课程要求。A1 的用例数由规划推导。Windows 实测重开后自动检查 295/295 通过，另有 3 项终端取证。开发工作区的 `TODO.md` 和 `evidence/` 记录实测过程，独立分发版不附现场数据，依赖这些数据的测试会跳过。示例口令仅供仿真使用。

## 网络检查

`forge lint examples/a1_chain_restaurant.json --strict --json` 先执行基础校验，通过后再检查 Trunk 与 PVID、静态下一跳、OSPF、DHCP 地址占用、ACL、NAT 和潜在二层环路。`--json` 将 `ok`、`network_checked`、`issues` 写到标准输出。解析失败返回 2，校验错误返回 3。默认允许提示，`--strict` 遇到提示也返回 3。构建前单独运行 lint，普通 `build` 只执行基础校验。

## 规划与构建

- [字段说明](../../references/plan-schema.md)列出机型、VLAN、地址和链路写法。`forge models` 查看机型，`forge ports S5700` 核对接口名和扁平索引。`role` 用于说明，设备配置由具体字段决定。
- ACL 的 `rules` 使用每行一条完整 VRP 命令的字符串数组。S5700 上将 `traffic-filter` 绑定到流量实际经过的物理接口。例见 `switch_smoke.json`。
- 新建工程用 `build`。`topo` 只生成拓扑，`config` 只写 `configs` 中同名脚本。`build` 和 `topo` 会检查设备子目录中的 `vrpcfg.zip`、`flash.efz` 和 `PC.xml`，发现保存产物就停止。重建请使用新目录。
- 已有工程仅更新终端和 AP 参数时，关闭工程后运行 `forge patch plan.json existing.topo -o patched.topo`。省略 `-o` 会在有改动时备份原件并原子替换。工程目录中的 UUID 与设备配置必须配套保存。
- `python3 -m ensp_forge.compiler.topo_png examples/smoke.json out/smoke.png` 另生成 PNG，需 matplotlib 和中文字体。

## 下发与验收

`provision` 传目录时其中须只有一个 `.topo`。控制台端口从拓扑读取。优先精确匹配同名配置，名称有歧义时停止该设备。预演检查配置、设备归属和控制台映射，不连接设备。AP 单列 `SKIP`。每台设备只开一个会话，`--jobs` 控制并行设备数。

默认执行 `save`，再回读 `display saved-configuration | include sysname`。`--no-save` 跳过这两步。全批成功仍需在 eNSP 按 Ctrl+S。交换机的 DHCP 客户端早于服务器启动时，可在 PC 上运行 `ipconfig /renew` 再验收。

`accept --json` 保存每条用例的命令、预期和回显。`all_ok` 仅表示自动检查非空且全部通过。终端转发、ACL 阻断和实际 NAT 转换需分别取证。详见[验收说明](../../references/acceptance-evidence.md)。

| 退出码 | 含义 |
|---|---|
| 0 | 当前命令成功 |
| 1 | `ports` 未找到机型 |
| 2 | 参数、输入文件、规划解析或拓扑映射有误 |
| 3 | 规划校验有错误 |
| 4 | 编译失败或触发工程保护 |
| 5 | 预演或下发失败，或没有可达设备 |
| 6 | 自动验收存在失败或没有自动用例 |
| 7 | `doctor` 有控制台未确认 VRP 就绪 |

## 开发与排错

在仓库根目录运行 `python3 scripts/selfcheck.py`。本目录可运行 `python3 -m unittest discover -s tests -q`。离线测试含回环 HTTP 文件传输，无需 eNSP。

- `spec/` 负责解析和校验，`compiler/` 负责生成产物，`driver/` 负责控制台、下发和验收。
- `driver/topology.py` 的 `read_topo` 处理声明 `encoding="UNICODE"`、实际 UTF-8 的文件。拓扑白屏时核对 `lib/models.py` 的接口分组、起始编号和 `lib/serializer.py` 的锚点。详见[拓扑格式](../../references/topo-format.md)。
- 需要跨机传输、PC 截图和 Wireshark 抓包时，参考 [Windows 自动化](../../references/windows-automation.md)。

## 许可

MIT。接口表的编号规则与下发流程参考了 [dsh-ensp](https://github.com/lizi600jin/dsh-ensp)（GPL-3.0）的设计思路，本仓库为独立实现。
