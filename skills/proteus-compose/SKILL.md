---
name: proteus-compose
description: 查询 Proteus 器件与后端能力，生成、检查和局部修改 .pdsprj 工程，核对网表、动态电气条件、布局和仪表读数。支持 AT89C51、STM32F103、STM32F401 固件仿真、多 MCU 清单、器件交互、原生调试、故障注入、数模波形、跨信号时序与离线复判。
---

# Proteus Compose

先明确要检查的信号、输入时刻、预期和容差。AI 负责查资料、设计电路和固件、解释差异。工具按清单操作副本，记录实际读数和判定依据。把项目专用的控制算法、验收逻辑和交付文件放在项目目录。

**收敛原则**　硬件无限，描述机制有限。项目无限，核心职责有限。知识按需获取，扩展按需加载，证据独立保存，核心谨慎演进。

新项目保持 Core 和全局安装目录原样。遇到陌生器件先查真库、厂家资料和现有能力，在项目目录做最小验证。型号参数归硬件描述，器件行为归外设模型，版本和界面差异归适配层。只用已有接口显式加载扩展，记录来源、版本和摘要。分开报告静态检查、离线模型、原生仿真和实板结果，未验证项保留缺证。

仅在复现通用缺陷或证明现有机制不足时评估修改 Core。禁止为单个型号或作业追加核心特判。每次修复在责任层留最小回归用例，公开案例另行筛选。

用 Python 3.10+ 运行本目录 `prq.py`。从别处调用时传入明确路径。固件相对清单定位，新输出使用独立路径。运行 `python prq.py 命令 --help` 查看具体参数。

| 要做的事 | 命令与选择依据 |
| --- | --- |
| 查找和复判可选案例 | `case list`、`case search STM32 PWM`、`case info` 查目录。用 `case install 编号 --release 可信发行目录/release.json` 安装配套单包，再用 `case verify`、`case review`。`case doctor` 查缺损，`case remove` 移入备份。案例存储独立于 Core |
| 找器件、确认封装和引脚 | `search`、`device` 查询真实器件库。可用 `library-index` 导出指定型号，异机用 `--index` 查声明。核对同名来源、隐藏供电和未引出脚 |
| 读已有工程 | `inspect` 查覆盖范围，`extract` 查位号和网络。`query` 追踪端点，`pages` 区分页与实例。先核实 `complete` 和 `omissions` |
| 改工程 | `diff` 分列属性、端点、固件和几何差异。`edit` 绑定源摘要和旧值，先 `--preview`，再用新目录写副本。Windows 加 `--verify` 做另存、重开和两次网表核对 |
| 新电路 | 单机沿用 v1/v2，多 MCU 用 v3 `nodes`。`validate --syntax-only` 初查，再用真库 `validate`、`compose` 和 `snapshot` |
| 选执行后端 | `capabilities` 列出本机依赖、型号和动作限制。用 `--backend`、`--action` 收窄。`--project` 和 `--scenario` 可预查 `run` 场景端点。预检不证明执行成功 |
| 复核成品 | `check-project --dynamic` 核对网络、声明的驱动条件与分窗波形。`placement route` 按约束分区避让。分别验证电气和可读性 |
| 离线检查和出图 | 同版电气快照用 `check`，场景快照用 `render`。保留未覆盖项和告警 |
| 验证成品 | `verify` 重开副本，核对原生 SDF 与 ERC。额外帧可用 `--frames` |
| 添加仪表 | `instrument inject` 按端点或网络添加，离线给 `--sdf`，Windows 重开给 `--verify`。旧版另有 `study`、`make`、`apply`、`review` |
| 仪表读数 | `meters` 按指定仪表、接线和画面标定复核暂停帧。量程、分辨率或窗口归属不明时保留缺证 |
| 执行固件 | `simulate` 用 uCsim 或 Unicorn，ARM 场景可配置 I²C、SPI 从机应答与异常。`watch` 查单 MCU 离线状态，`watch --native` 限已标定的 8.17 桌面和 F103C8，断点另需匹配源码与符号 |
| 采集 | `wave` 导出数字变化和 VCD。`run` 通过 `interactions` 按位号驱动和回读。`probe --count 2 --expect-restart` 核对连续 I²C 事务。`native` 采集前核对窗口归属、画布与时钟 |
| 复核时序 | `timing` 在同一会话内比较数字、模拟与协议事件。`meters capture` 从记录重建总线、触发窗和有限缓存。保留时间分辨率和截断缺口 |
| 故障实验 | `fault` 在独立副本上注入单一异常，用 `--recover` 恢复、`--review` 复核。接线恢复和功能恢复分开验收 |
| 测电压或解码 | `analog` 记录 SPICE 接受的解算点。无 `source` 时被动测量，施加激励须声明量程、源阻抗及地。`decode` 从数字原始记录或 VCD 重算事件 |
| 对照实验 | `batch --preview` 核对单一变量和预算。实测时每轮独立输出，`--resume` 先复核旧证据 |
| 查失败或复判 | `doctor` 预检指定操作，`diagnose` 读回执，`session-review` 核对分段日志和原始记录。支持 `--replay` 的命令用新目录重算 |
| 复现实验环境 | `environment -o 环境.json` 记录解释器、器件库和明确指定的文件。原参数加 `--lock 环境.json` 比较差异，实际执行另用 `capabilities --probe` |
| 读取原生分析仪 | `meters panel 工程 --plan 计划 --out 新目录` 保存面板与读数。离线用 `--replay`，按实测通道、游标及触发证据判读 |

## 版本、标定与实测

项目模型引用用 `plugin`、`version` 和可选 `sha256` 固定声明。`check-project --dynamic` 可用工况内的 `electricalProfile` 指定同目录 JSON 文件及摘要，只影响该次动态电气判定。见[项目适配](README.md#适配新器件)。

- `case outdated --release 目标清单` 查差异，指定同一清单后用 `case update 编号` 或 `case update --all`。`case versions 编号` 查备份，`case rollback 编号 --core 旧版目录` 恢复。
- `capabilities` 支持实测的动作显式给 `--probe 新目录`，用 `--receipt 目录` 复核本机结果，`--replay 目录` 查历史证据。`diagnose --code 诊断码` 查分类、可恢复性与建议。
- `watch --list-calibrations` 查看内置标定，`--calibration 索引` 指定外部配置。ARM 模拟可用 `simulate --peripheral-plugin 路径` 加载独立的 I²C、SPI 外设 JSON 声明。
- `watch --match-environment 环境描述.json` 分别核对版本、语言、DPI 和窗口。双节点断点同时核对暂停消息中的目标位号和两端帧。案例切换中断时用 `case recover` 核对日志、撤销未完成的批次。

## 环境与起步

标准库可运行只读检查、快照检查、出图和多数复判。图像测量需 Pillow。生成工程前设置 `PROTEUS_HOME` 指向带版本号的安装目录。原生实采需要 Windows 交互桌面、Proteus 8.17 及对应 Python 依赖。无需把随附模型复制到全局安装目录。

在开发仓或独立包根目录用随附的计数器样例试跑。两边使用相同的工程、计划和原始记录。

```sh
python -BS prq.py inspect samples/counter/counter.pdsprj
python -BS prq.py wave samples/counter/counter.pdsprj --plan samples/counter/counter.json --replay samples/counter/raw -o out/counter
```

## 读结果

核对 `protocolVersion`、`exitCode`、`stage`、`checks` 和 `diagnostics`。退出 0 仍可能有告警，1 表示输入或断言失败，2 表示环境或文件问题，3 表示证据不足或未覆盖。先看首个差异、受影响的引脚和原始时刻。

接线匹配、仿真执行、信号采集和功能正确分别举证。看到 NACK 可以证明采集到应答位，要求 ACK 的断言仍失败。回放时本次未执行的实采保持 `untested`。缺证时保留原件，换新目录补测。

按需阅读[命令示例、依赖与资料索引](README.md)。
