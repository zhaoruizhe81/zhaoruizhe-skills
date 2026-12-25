# Proteus 8.17 虚拟终端、示波器与 I²C 调试器

仪表使用独立 JSON 清单。给已有工程按网接线，用 [`instrument inject`](execution-tools.md#inject)，在 Windows 加 `--verify` 重开副本并逐网核对 SDF。要取数字波形，直接用 [`wave`](execution-tools.md#wave)。`instrument make` 保留 F401 固定布局，`apply` 可复现桌面操作。下文同时列出原独立脚本的用法。

## `inject` 的网络与位置

`base` 可省略，由工具从源工程回读。提供时核对全部位号和网络。每台仪表自动分配 `sdfRef`，手填时须与分配值一致。位置默认自动选择，指定 `at` 时填写 `[x, y]` 两个网格坐标，精度为 0.001 格。若目标冲突、布线失败或回读不完整，按报告检查目标与可用空间。

| 接入方式 | 示例和约束 |
| --- | --- |
| 引脚、端子 | `U1.P3.1/TXD`、`U2:A.B`、`PWR1`，或[已有仪表的引脚](../examples/wave/combined.inject.json) `$IVIRTUAL TERMINAL#0016.RXD`。 |
| 当前工程网号 | `NET_0008` 取自该源工程的 `extract`。换工程或再次注入前重查。 |
| 供电轨 | `GND` 或 `@RAIL.VCC/VDD`，使用 `extract` 的实际轨名。优先同网可见脚。只有隐藏供电时，绑定正确的 `VCC/VDD` 和 `GND` 各按需新增一个端子。未引出的独立脚不可接。 |
| 仪表之间 | `@LOCAL.LOOP` 连接同一清单内的至少两个引脚，可跨台使用。`null` 让该脚单独悬空。 |

示例包括[计数器四路示波器](../examples/wave/counter.inject.json)、[8051 示波器与串口](../examples/wave/e1_key.inject.json)、[F401 终端与被动 I²C](../examples/stm32f401/native/i2c.json)。最后一份从无仪表的[原工程](../build/native/base/f401-native.pdsprj)一次注入两台。若只给已带终端的工程追加调试器，清单只列要新增的仪表，去掉与当前工程不符的 `base` 和手填位号 `sdfRef`。

## 清单与接线

[最小示例](../examples/instruments/demo.json)使用人工编写的 [SDF 测试数据](../examples/instruments/demo.sdf)。在仓库根目录复判示例。

```sh
python -S scripts/verify_instruments.py review examples/instruments/demo.json examples/instruments/demo.sdf --design Demo.pdsprj
```

| 字段 | 含义 |
| --- | --- |
| `schemaVersion` | 填整数 `1`。 |
| `base.parts`、`base.nets` | 加仪表前逻辑网表的器件位号、完整引脚等价类。单脚网络也要列出。用 `@RAIL.GND`、`@RAIL.3V3`、`@RAIL.5V` 表示原生供电标记；声明供电标记时逐网核对原生 `PR`/`PT`。独立脚本要求 `base`。 |
| `instruments[].ref` | 清单中的仪表名称，用大写字母开头，后跟大写字母、数字或下划线。 |
| `instruments[].kind` | 填 `virtualTerminal`、`oscilloscope` 或 `i2cDebugger`。 |
| `instruments[].pins` | 虚拟终端列出 `RXD`、`RTS`、`TXD`、`CTS`，示波器列出 `A`、`B`、`C`、`D`，I²C 调试器列出 `SDA`、`SCL`、`TRIG`。引脚值是基准电路中的 `位号.引脚`、`@RAIL.电源`、仪表专用网络 `@LOCAL.网络名` 或 `null`。`null` 对应原生独立单脚网。`@LOCAL` 同名组至少两脚，表示这些仪表引脚单独连在一起。 |
| `instruments[].sdfRef` | 可指定原生自动位号，例如 `$IOSCILLOSCOPE#0004`。每种只有一台仪表时可省略。放置多台同种仪表时，可逐台指定自动位号，让同种的未指定项始终可唯一匹配。 |
| `instruments[].config` | 显式声明要核对的原生属性。键名区分大小写。 |

虚拟终端必填 `BAUDRATE`、`DATABITS`、`PARITY`、`STOPBITS`，可选 `XONXOFF`、`SIGPOL`、`CTLPOL`。`PARITY` 填 `NONE`、`EVEN` 或 `ODD`，其余字段填整数。MCU 的 TX 连接终端的 `RXD`，需要 MCU 收数时把终端 `TXD` 接到 MCU 的 RX 网络。

[被动 I²C 示例](../examples/stm32f401/native/i2c-only.json)将 SDA 接 PB7、SCL 接 PB6，TRIG 留空，`config` 填 `{}`。复核要求 `ADDRESS1` 和 `ADDRESS2` 均未配置且 `AUTOLOAD=0`，以免调试器代替从机响应。保留已有终端同时加 I²C 时使用[双仪表清单](../examples/stm32f401/native/i2c.json)和[配套桌面动作](../examples/stm32f401/native/i2c.desktop.json)。

示波器必填 `HORIZVAL`，单位为秒每格。`CHAVAL` 至 `CHDVAL` 的单位为伏每格。数字接受十进制字符串，例如 `"0.001"` 与原生输出 `1.e-003` 等价。可选 `TRIGAUTO`、`TRIGCURSORS`、`CHAINV` 至 `CHDINV`、`CHASUM`、`CHCSUM` 使用布尔值。`TRIGSRC`、`TRIGEDGE`、`TRIGACDC`、`TRIGLEVEL`、`TRIGDELAY`、`HORIZSRC`、`HORIZPOS` 和各通道 `POS`／`ACDC` 采用原生 SDF 数值。

## Windows 副本与坐标配置

在 Windows 的 Python 环境中安装仓库随附的引擎及桌面依赖（`python -m pip install -e ./vendor/proteus-auto`）。对已经放置仪表并完成接线的原生模板运行以下命令。使用清单实际对应的项目名、安装路径和一个全新输出目录。相对路径固件等配套文件通过 `--companion` 逐一传入。

```powershell
python scripts/verify_instruments.py apply plan.json circuit.pdsprj --pds 'E:\Tools\Proteus\8.17\BIN\PDS.EXE' --companion firmware.hex -o out/instrument-run
```

要从无仪表的基准工程开始，在上面的命令加 `--profile desktop.json`。在同一 Windows 屏幕、DPI、Proteus 版本及画布视图下，从同一个源工程副本标定操作。以下数字用于说明格式。`sourceSha256` 与 `planSha256` 填实际 SHA-256 小写十六进制字符串。

```json
{
  "sourceSha256": "source-project-sha256",
  "planSha256": "instrument-plan-sha256",
  "windows": {"main": [1904, 1009], "Edit Component": [560, 420]},
  "actions": [
    {"window": "main", "click": [44, 315]},
    {"window": "main", "click": [192, 208]},
    {"window": "main", "click": [1100, 380]},
    {"window": "main", "doubleClick": [1100, 380]},
    {"window": "Edit Component", "click": [515, 390]},
    {"window": "main", "key": "ESC"}
  ]
}
```

坐标以各自窗口客户区左上角为原点。`main` 对应最大化的 Proteus 主窗体，其余键填对话框的完整标题。按序录入模式栏、仪表列表、放置点、布线拐点、接线端点，以及配置对话框中的操作。每步可用 `click`、`rightClick`、`doubleClick` 或 `key`。`key` 接受字母、数字、`ESC`、`ENTER`、`TAB`、`BACKSPACE`、`SPACE`、`HOME`、`END`。脚本逐步核对 PID、前台窗口和客户区尺寸，鼠标输入前还会检查命中窗口。配置执行完后保存副本，关闭再重开，随后导出新 SDF。全新目录、项目名、摘要与时间戳用于绑定本轮证据。

## 独立复判和脚本接入

`review` 复判已导出的 SDF，可在 Mac 运行。它会验证 `--design` 指定的标题并输出本次读取的 SDF 摘要。`apply` 在输出目录生成 `instrument.report.json`，记录项目副本和 SDF 的摘要、核对阶段及差异。退出码 `0` 表示通过，`1` 表示完整网表的比对有差异，`2` 表示输入、导出或读取失败。

```python
from proteus_compose.instruments import load_plan, verify_instrument_sdf

plan = load_plan("plan.json")
result = verify_instrument_sdf(sdf_path, plan, schematic=base_schematic, design=project.name)
```

库调用可传构建阶段的 `Schematic`，也可传 `parts=`、`nets=` 两个集合。清单可省略 `base`，同时给出两份基准时会先核对一致性。`extend_expected_networks(parts, nets, plan)` 返回加入仪表后的位号集合和网络等价类集合。含单脚悬空、独立短接组、供电和普通信号，漏接、多接或短接都会反映在 `missingNets`、`extraNets`。`matched` 同时考虑器件位号、网络和仪表配置。

在 Windows 8.17 交互桌面从同一份 F401 工程分别放置、接线、重开、导出并核对两种仪表。终端工程 22 个器件、93 组网络，示波器工程 22 个器件、94 组网络，均无差异。见[复现命令](../examples/stm32f401/native/README.md)和[原始文件](../build/native/README.md)。

```sh
python -S scripts/verify_instruments.py review examples/stm32f401/native/terminal.json build/native/terminal/f401-native.SDF --design f401-native.pdsprj
python -S scripts/verify_instruments.py review examples/stm32f401/native/scope.json build/native/scope/f401-native.SDF --design f401-native.pdsprj
```

<a id="scope"></a>
## 用两档时基复判 PWM

使用 Pillow。输入同一稳定工况的两张原生示波器 PNG，依次为 5 ms/格和 1 ms/格。实测在 100% 缩放、1384×877 窗口，黄色 A 通道、5 V/格、与样例相同的基线和触发位置下采集。切换时基和采集这两张图由桌面操作完成。脚本核对时基读数字形、网格、平台和边沿，无法识别时退出 3。它不测量幅值。

```sh
python scripts/review_scope.py build/native/scope/scopeWide.png build/native/scope/scopeCenter.png
python scripts/review_scope.py build/native/scope/scopeHigh.png build/native/scope/scopeZoom.png
```

宽图取相邻上升沿距离的中位数，细图量取一个完整高电平。每格 40 像素，时间分辨率分别为 125 和 25 µs/像素。宽图各周期的极差限 2 像素，两档脉宽差限 250 µs。结果是屏幕估读。配对时仍要核对输入状态，两档相邻工况可能落在同一像素容差内。
