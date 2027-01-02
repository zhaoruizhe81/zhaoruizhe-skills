# Proteus Compose 执行包

[任务入口](SKILL.md) · [器件配置](profiles/) · [JSON Schema](schemas/) · [来源和版本](manifest.json) · [引擎许可](vendor/proteus-auto/LICENSE)

Python 3.10 以上，无需安装本项目。进入解压目录执行下列命令，或把脚本和输入换成绝对路径。将输出写在包外，重复执行换新目录。

## 适配新器件

项目目录包含清单、场景、固件、器件资料、独立模型和分层保存的原始记录。资料注明厂家、修订版、章节和工况。I²C、SPI 场景在 `model` 引用中写入 `plugin`、精确 `version`，可附 `sha256` 固定声明文件的原始字节。旧声明仍可按原方式使用。

`check-project --dynamic` 的工况 JSON 可添加 `"electricalProfile":{"file":"device.json","sha256":"…"}`。文件放在工况同目录，结构参照 [electrical.json](profiles/electrical.json)，只列新增型号，摘要填 64 位小写十六进制。型号、封装、焊盘和供电必须匹配。结果见 `result.dynamic.electricalProfiles`。这些条件仅供本次动态电气判定，静态未知项独立保留，原生器件仍需相应器件库。

项目使用同一份 Core，工程、模型、固件、判据和原始记录都放在包外。先用 `search`、`device` 查真库，用 `capabilities` 核对后端，再查手册并做最小验证。记录所用资料、版本和摘要。已有模型能满足要求时直接复用。

ARM 离线仿真可用 `simulate --peripheral-plugin` 指定 I²C、SPI 外设声明，原生调试可用 `watch --calibration` 指定标定索引。按命令实际支持的接口加载。项目保存的引脚表或电气参数不会自动赋予工具新的仿真能力。静态检查、离线模型、原生仿真与实板验证分别报告，证据不足时保留缺口。

新型号和新作业沿用现有核心逻辑。只有复现通用缺陷或证实现有机制不足时，才评估修改 Core。修复时在对应的项目、硬件描述、模型、适配层或核心保留最小回归用例。公开案例另行筛选。

## 试跑随包样例

```sh
python -BS prq.py --help
python -BS prq.py validate samples/e1_key/manifest.json --syntax-only
python -BS prq.py check samples/e1_key/e1_key.electrical.json --manifest samples/e1_key/manifest.json -o ../out/key.erc.json
python -BS prq.py inspect samples/counter/counter.pdsprj
python -BS prq.py doctor inspect samples/counter/counter.pdsprj
python -BS prq.py query samples/counter/counter.pdsprj --pin U1.CLK
python -BS prq.py placement check samples/counter/counter.scene.json
python -BS prq.py extract samples/counter/counter.pdsprj -o ../out/net.json
python -BS prq.py render samples/counter/counter.scene.json --manifest samples/counter/manifest.json -o ../out/counter.svg
python -BS prq.py instrument inject samples/counter/counter.pdsprj --plan samples/counter/counter.inject.json --sdf samples/counter/counter.SDF -o ../out/wired
python -BS prq.py wave samples/counter/counter.pdsprj --plan samples/counter/counter.json --replay samples/counter/raw -o ../out/wave
python -BS prq.py session-review samples/counter/raw
```

计数器的时钟为 2 Hz。`raw/` 收录带探头的测量副本和原始记录，`counter.SDF` 是另一次仪表接入的网表。纯逻辑计数器的电气规则覆盖有限，`check` 退出 3。四键八灯的同版快照可检查负载，退出 0 仍有 18 条告警。

## 从自己的工程开始

本包提供 37 个顶层命令。`python -BS prq.py 命令 --help` 列出参数。用 `python -B prq.py capabilities --action run --project samples/counter/counter.pdsprj` 预查桌面依赖与工程。缺少 Windows 桌面时此项预期退出 2。`python -BS prq.py capabilities --backend offline` 可单查离线操作。预检不启动仿真。

对根图先用 `query` 核对引脚和邻接网络，`diff` 比较副本，`check-project --dynamic` 对照工况与波形。`edit` 要求源文件 SHA-256 和旧值，先用 `--preview`。`pages` 可在已验证的结构上按根页、独立实例或共享定义修改电阻值。共享改值必须列全影响路径，跨页改线和 PCB 联动保留只读。`placement route` 可按分区、操作空间与线距约束搜索布局。调整后核对电气等价。

`python -BS prq.py case search STM32 PWM` 离线检索案例。按[案例管理说明](CASES.md)选用配套发行清单，按需安装。Core 本身可在没有案例、网络或开发仓的环境中运行。

使用外部测量计划时，`analog` 接受如下最小 JSON，前提是目标工程有接地参考和 `R1.2`。未指定激励源时只观测。时间用整数皮秒，输出保留原始秒值。采样间隙过大时查 `evaluation.firstDifference`。

```json
{"schemaVersion":1,"channels":{"mid":"R1.2"},"endPs":1000000000,"maxStepPs":10000000}
```

```sh
python -B prq.py analog divider.pdsprj --plan mid.json -o ../out/live
python -BS prq.py analog divider.pdsprj --plan mid.json --replay ../out/live -o ../out/review
```

`run` 的 `interactions` 把位号关联到输入及回读端点。`probe --count 2 --expect-restart` 检查连续 I²C 事务。`meters capture` 和 `decode` 从原始记录或 VCD 重建软件触发窗与协议事件。`timing` 对同一会话做跨信号断言。模拟复判可用 `--analysis` 追加负载和单频幅相测量，启动间隙不足以判定的部分保留缺证。

`watch` 读取单机离线状态。`watch --native` 读取已标定的 Proteus 8.17 中文桌面上 F103C8 的暂停帧，源码断点需匹配符号。ARM 离线场景可设置 I²C、SPI 应答与异常。`fault` 在独立副本上注入断线、短接、传感器、通信或供电异常，`--recover` 恢复工程，功能需要另验。`batch` 先加 `--preview` 核对变量和预算，续跑时传 `--resume` 和新输出目录。`library-index` 导出的器件声明可供异机 `device --index` 使用。

## 实测与诊断

重复实验前可用 `python -B prq.py environment --file project=samples/counter/counter.pdsprj -o out/env.json`，复查时用相同参数，把输出换成新文件并加 `--lock out/env.json`。用 `--compiler 文件`、`--sim 文件` 或多次 `--file 名称=文件` 明确要锁定的输入。环境回执只核对版本和内容。`watch --match-environment` 使用调试窗口校准专用的环境描述。

`meters panel 工程 --plan 计划 --out 新目录` 通过交互桌面读取实际分析仪，复判时用 `--replay 采集目录` 代替 `--out`。保留原图与游标，不以图像宽度推断硬件缓存容量。`meters capture` 的软件缓存独立计量。

MCP 入口为 `python -B vendor/proteus-auto/mcp_server.py`。使用同一目录内的 Core。`proteus_validate`、`proteus_compose`、`proteus_verify` 对应同名命令的 JSON 回执。旧 `proteus_build_circuit` 会依次生成和验证，按返回的 `exitCode`、`compose`、`verify` 分别检查。原生验证指定 `sim_seconds` 时同时给 `frames=true`，该值决定第四帧之前的墙钟等待时间。

```sh
python -BS prq.py capabilities --backend offline --action extract --project samples/counter/counter.pdsprj --probe out/probe-counter
python -BS prq.py capabilities --backend offline --action extract --project samples/counter/counter.pdsprj --receipt out/probe-counter
python -BS prq.py diagnose --code ASSERT.MISMATCH
python -BS prq.py watch --list-calibrations
```

`--probe` 会执行指定动作，`--receipt` 默认核对本机最近 24 小时的结果。跨机历史记录用 `--replay`，可用 `--receipt-sha256` 对照独立保存的摘要。`diagnose --codes` 列出分类与建议。`native` 在启动前检查窗口归属、画布稳定性和遮挡，持续空白最多尝试恢复一次，不重发输入。

外部调试校准用 `watch --calibration 索引` 引用原始记录，版本、屏幕和布局均需匹配。`simulate --peripheral-plugin 文件或目录` 加载 ARM 外设 JSON 声明，目录下只读直接子项 `*.peripheral.json`。回放时使用同一批声明。

## 执行环境

| 任务 | 需要的环境 |
| --- | --- |
| 8051 固件 | `python prq.py simulate samples/e1_key/manifest.json --scenario samples/e1_key/scenarios/k2.json --sim /path/to/ucsim_51 -o ../out/k2`，实测 uCsim 0.9.12。重放时把 `--sim` 和路径换为 `--replay ../out/k2` 并给新输出目录 |
| STM32 离线执行 | Python 包 `unicorn==2.1.4`，另备目标清单、场景和固件。装有依赖时去掉 `-S` |
| 生成和原生运行 | 先设置 `PROTEUS_HOME`，例如 PowerShell 的 `$env:PROTEUS_HOME='E:\Tools\Proteus\8.17'`。需要真库、工程模板和 Pillow。桌面操作还需 Windows 交互会话、pywin32、NumPy，部分旧读数需 Windows OCR |
| `wave`、`analog` 和 `run` | 已验证 32 位 Proteus 8.17，Python 可为 64 位。实采使用包内固定摘要的模型。`wave` 时间为仿真皮秒，`analog` 记录 SPICE 接受的解算点，`run` 按仿真时间等待，桌面操作另有限时 |

```powershell
python prq.py search AT89C51
python prq.py device AT89C51
python prq.py validate samples/e1_key/manifest.json
python prq.py compose samples/e1_key/manifest.json -o ../out/key.pdsprj
python prq.py verify ../out/key.pdsprj --manifest samples/e1_key/manifest.json
```

## 版本与扩展

引擎许可仅覆盖随附的 `vendor/proteus-auto`。本项目的代码、示例、实测数据和自建模型保留各自来源，不额外授予许可。Proteus、器件库、VSM SDK 和外部后端由运行环境提供。包内 [模型源码](proteus_compose/resources/vsm/) 适用 VSM API 110。若需开发模型，在配置好的 MSVC x86 环境中使用 `cl /nologo /EHsc /O2 /MT /LD /I"C:\VSM\sdk" prq_wave.cpp /link /OUT:PRQ_WAVE.DLL`。其余两个模型分别将 `wave` 和 `WAVE` 换为 `run` 和 `RUN`、`analog` 和 `ANALOG`。在单独目录编译，替换前须重做模型验证并更新固定摘要。

历史案例可按[固定版本索引](CASES.md)单独使用。工具参数见 `python prq.py <命令> --help`。完整语法示例可参考[已发布的工具说明](https://github.com/zhaoruizhe81/zhaoruizhe-skills/blob/c297f74d7750ca2281bf050d0b9af06125e4e7bb/skills/proteus-compose/references/execution-tools.md)，其中 `build/`、`examples/` 目录属于完整版。
