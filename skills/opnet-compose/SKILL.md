---
name: opnet-compose
description: 用 opq 和 JSON 生成 OPNET Modeler 14.5.A 原生工程，检索安装库、属性定义和官方手册，布局多子网拓扑，组合队列和收发机，编写 Proto-C 状态机，命令行仿真、回读、离线绘图和复跑。适用于 OPNET 建模与排错、复合属性、参数提升、派生模型、EMA 和仿真内核函数查询、星型网络负载对比及 .project 与 .ov 交付。
---

# OPNET 声明式建模与仿真

从本 Skill 根目录运行 `./opq`。在其他目录调用时用可执行文件和输入文件的绝对路径。把本次实验的清单、构建目录和交付物留在用户指定的工作区。

## 选择清单

- 星型包交换实验要比较时延、利用率和负载时，使用 [V1 清单](references/manifest.md) 和 [star.json](examples/star.json)。
- 多子网、环形、树形、网状、自定义节点或进程使用 [V2 建模指南](references/graph.md)。从 [网状网络](examples/mesh.json)、[跨子网](examples/branches.json)、[队列与统计线](examples/queue.json)、[自中断](examples/timer.json) 或 [标准设备](examples/ethernet.json) 入手。先用 `plan` 离线核对端口和布局，只需原生模型时用 `generate`。
- 使用安装库时先用 `catalog` 采集，再用 `search` 和 `device` 离线核实具体型号与父模型。给 `plan` 传入 `--catalog`，后续使用其输出的 `manifest.json`。运行含 Proto-C 的外来清单前审阅代码，仿真会在 Windows 编译并执行它。
- 设置属性前用 `attrs`、`attr` 或 `schema` 核对字段来源、类型、单位、取值和限制。自定义进程用 `parameters` 声明，模块用 `attributes` 覆盖，提升后由各场景分别赋值。见[属性指南](references/attributes.md)与[最小回读示例](examples/attributes.json)。
- 要确认 EMA、内核函数或模型含义时，先查[本机版本的手册索引](references/manual.md)。`docs` 搜正文，`api` 查 MFA，`kernel` 查 DES，`examples` 查教程。引用时附上书名和页内定位。
- V2 以事件数、进程输出和结构回读验收。按题目设置 `expect`，检查实际收发或状态变化。标准以太网示例只验证端口和协议初始化，尚未配置应用流量及通用统计探针。

## 优先使用已有数据

普通工程交付默认做到 L3，全程无需启动 Modeler 图形界面。先查看现有产物，按任务选择计算量最小的路径。命令和诊断示例见[离线工作流](references/offline.md)。

| 用户需求 | 路径 |
|---|---|
| 核对端口、格式、探针或场景参数 | 有本次快照时用 `check`。只有原生工程时先 `snapshot`，或 `inspect` 一次生成快照、诊断和图纸 |
| 查看拓扑、模块和状态机 | 用 `render` 从快照离线绘制，检查 `diagnostics.svg` 和 `check.json` |
| 修改判断标准、重新出曲线 | 用 `replay` 读取本地构建目录。只调整断言或图表时无需重跑内核 |
| 修改模型、负载或采样目标 | 新建输出目录执行 `compose`，保留改动前的证据 |
| 需要真实界面、编辑保存验证或定位编辑器兼容问题 | 单独执行 L4，给出人工记录和截图 |

## V1 星型实验要求

读题目和附件，先识别交付格式、命名前缀、终端数、包长、发包方式、各场景间隔、时长、随机种子和要观察的链路。明确区分中心节点和终端数。检查题目是否要求 Modeler 截图、可编辑的提升属性或特定状态机。

- 范围与字段见 [清单和示例](references/manifest.md)。先选最接近的示例，再逐项替换。题目缺少会改变建模方式或评分结果的参数时，先从附件查找，仍有歧义再集中询问。其余假设在交付时注明。
- 要求提升 `Packet Interarrival Time` 时用 `promoted`，按场景保存到 `.seq` 并核实 GUI。只有允许进程自行调度时才用 `subnet_user_id`。两种模式的首包时刻不同。
- V1 使用一个 hub、固定速率双向链路、固定包长和固定间隔。其他需求按 V2 的能力逐项核实。

## 构建与检查

老师要求原生工程和多场景结果时，按以下顺序执行。`--out` 指向尚未创建的路径。环境变量、示例、故障定位和分步命令见 [运行手册](references/operations.md)。

```sh
./opq validate experiment.json
./opq doctor
./opq compose experiment.json --out build/run-01
./opq verify experiment.json --out build/run-01 --level L3
```

1. 校验清单后再连接 Windows。`doctor` 实际编译 EMA 并读取教程资源。仅检查已有同模板工程时，改用 `inspect`，保留原件。
2. `compose` 生成模型、工程和仿真序列，回读端口和引用，逐场景仿真并打包。它从候选包只抽取源模型与工程定义重新编译，核对原生结构。V1 另逐点比对探针向量，V2 比对事件总数和有序进程输出。一致后才发布 ZIP。
3. 查看 `verification.json`、`check.json`、`assertions.json` 和 `preview/`。V1 核对收包数、时延和双向链路利用率。V2 查看 `logs/run-*.log` 与各场景预期。写入阶段的已知 EMA 诊断见运行手册。
4. 用户要求界面验收时，按 [Modeler 复核](references/gui.md) 打开本次 ZIP 的副本，逐场景检查并保留真实截图。`verify --require-gui` 会在缺少人工记录时返回 3。合约、登录等需使用者处理的环节保留现场并说明。

## 交付

交付 `<out>/<project>.zip`，按要求另附真实截图和验收记录。ZIP 内的 `场景说明.txt` 给出参数、运行和看图路径。保留 `verification.json`、日志和复跑目录供追溯。只发送用户要求的文件，排除作业目录中的临时文件和环境配置。

简要说明实际运行的版本、清单假设、每场景有效收包数和关键统计、无缓存复跑结果、生成诊断及界面复核状态。区分仿真数据绘制的 SVG 和 Modeler 实拍截图。仅有 `Simulation Completed`、旧 `.ov` 或单独通过 `validate` 均不足以证明本次工程通过验收。
