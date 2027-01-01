---
name: proteus-compose
description: 查询 Proteus 器件、封装和引脚，生成、检查和局部修改 .pdsprj 工程，核对网表、ERC、布局和仪表读数。支持 AT89C51、STM32F103、STM32F401 固件仿真、多 MCU 清单、数字和模拟波形采集、协议解码、单变量批次和离线复判。
---

# Proteus Compose

先明确要检查的信号、输入时刻、预期和容差。AI 负责查资料、设计电路和固件、解释差异。工具按清单操作副本，记录实际读数和判定依据。把项目专用的控制算法、验收逻辑和交付文件放在项目目录。

用 Python 3.10+ 运行本目录 `prq.py`。从别处调用时传入明确路径。固件相对清单定位，新输出使用独立路径。运行 `python prq.py 命令 --help` 查看具体参数。

| 要做的事 | 命令与选择依据 |
| --- | --- |
| 查找和复判可选案例 | `case list`、`case search STM32 PWM`、`case info` 查目录。用 `case install 编号 --release 可信发行目录/release.json` 安装配套单包，再用 `case verify`、`case review`。`case doctor` 查缺损，`case remove` 移入备份。案例存储独立于 Core |
| 找器件、确认封装和引脚 | `search`、`device` 查询真实器件库。可用 `library-index` 导出指定型号，异机用 `--index` 查声明。核对同名来源、隐藏供电和未引出脚 |
| 读已有工程 | `inspect` 查覆盖范围，`extract` 查位号和网络。`query` 追踪端点，`pages` 区分页与实例。先核实 `complete` 和 `omissions` |
| 改工程 | `diff` 分列属性、端点、固件和几何差异。`edit` 绑定源摘要和旧值，先 `--preview`，再用新目录写副本。Windows 加 `--verify` 做另存、重开和两次网表核对 |
| 新电路 | 单机沿用 v1/v2，多 MCU 用 v3 `nodes`。`validate --syntax-only` 初查，再用真库 `validate`、`compose` 和 `snapshot` |
| 复核成品 | `check-project` 核对实际网络与条件规则，`placement` 检查版面或调整局部布线。分别报告电气和可读性 |
| 离线检查和出图 | 同版电气快照用 `check`，场景快照用 `render`。保留未覆盖项和告警 |
| 验证成品 | `verify` 重开副本，核对原生 SDF 与 ERC。额外帧可用 `--frames` |
| 添加仪表 | `instrument inject` 按端点或网络添加，离线给 `--sdf`，Windows 重开给 `--verify`。旧版另有 `study`、`make`、`apply`、`review` |
| 仪表读数 | `meters` 按指定仪表、接线和画面标定复核暂停帧。量程、分辨率或窗口归属不明时保留缺证 |
| 执行固件 | `simulate` 使用外部 uCsim 或 Unicorn。`watch` 复查单 MCU 离线地址、寄存器或写入，标明后端和观测时刻 |
| 采集 | `wave` 导出数字变化和 VCD，`run` 依场景操作、等待和断言，`probe` 检查单笔 I²C。`native` 和 `trace` 保留旧桌面记录流程 |
| 测电压或解码 | `analog` 记录 SPICE 接受的解算点。无 `source` 时被动测量，施加激励须声明量程、源阻抗及地。`decode` 从数字原始记录或 VCD 重算事件 |
| 对照实验 | `batch --preview` 核对单一变量和预算。实测时每轮独立输出，`--resume` 先复核旧证据 |
| 查失败或复判 | `doctor` 预检指定操作，`diagnose` 读回执，`session-review` 核对分段日志和原始记录。支持 `--replay` 的命令用新目录重算 |

## 环境与起步

标准库可运行只读检查、快照检查、出图和多数复判。图像测量需 Pillow。生成工程前设置 `PROTEUS_HOME` 指向带版本号的安装目录。原生实采需要 Windows 交互桌面、Proteus 8.17 及对应 Python 依赖。无需把随附模型复制到全局安装目录。

独立包内试跑计数器。开发仓使用 `build/general/out/counter/counter.pdsprj`、`examples/wave/counter.json` 和 `build/wave/counter` 对应这三个输入。

```sh
python -BS prq.py inspect samples/counter/counter.pdsprj
python -BS prq.py wave samples/counter/counter.pdsprj --plan samples/counter/counter.json --replay samples/counter/raw -o out/counter
```

## 读结果

核对 `protocolVersion`、`exitCode`、`stage`、`checks` 和 `diagnostics`。退出 0 仍可能有告警，1 表示输入或断言失败，2 表示环境或文件问题，3 表示证据不足或未覆盖。先看首个差异、受影响的引脚和原始时刻。

接线匹配、仿真执行、信号采集和功能正确分别举证。看到 NACK 可以证明采集到应答位，要求 ACK 的断言仍失败。回放时本次未执行的实采保持 `untested`。缺证时保留原件，换新目录补测。

按需阅读[命令示例、依赖与资料索引](README.md)。
