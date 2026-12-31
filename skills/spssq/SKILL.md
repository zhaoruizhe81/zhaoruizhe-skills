---
name: spssq
description: 处理 SPSS 作业、问卷清洗与计分、统计方法选择和结果解释，按题号规划、追溯来源、验收和增量返修。适用于 SAV、SPS、OMS、OXML、SPV 读写、频数、描述、交叉表、t 检验、方差分析、相关、回归、卡方、信度与主成分分析，以及 Windows SPSS 对话框、窗口截图、透视表定位和断点恢复。
compatibility: spssq 0.11，Python 3.10+。IBM 引擎和 GUI 需要 Windows 上已许可的 Statistics，截图需要交互桌面。实测中文 27.0.1.0 x64。
---

# 用 spssq 完成 SPSS 作业

Agent 负责读题、选法、编排动作和下结论。每次调用 CLI 只做一件事，先看退出码与 JSON 再决定下一步。单独查表、截图或解释结果时直接读对应指南。整份作业和返修按题维护清单。

从技能目录定位示例及 [安装说明](README.md#离线快速开始)。用 `spssq --help` 确认入口。可用安装好依赖的解释器执行 `python scripts/selfcheck.py --require offline --json`，按需换成 `engine` 或 `gui`。示例和原件保持不变，产物放在用户工作目录。Windows 上也可从部署目录调用 `spssq.cmd`。

## 先按题拆分

1. 列出题号、观察单位、变量、样本范围、统计选项、截图和交付物。保留题目的方向、组别顺序和计分规则。会改变结论的信息缺失时，先查原件和字典，仍有歧义再询问。
2. 参考 [作业清单](references/assignment.md) 和 [两题示例](examples/assignment.json) 写 `assignment.json`。为每项交付要求明确证据。清洗或计分得到的新 SAV 单列文件 ID，记录来源。用 `assignment check` 查题号、输入、引用与依赖。清单不会自动执行语法。
3. 按 `question_order` 处理。核对 SPS 中的文件操作、扩展、筛选和加权。新开 GUI 或提交后台分析时传清单中的 `--assignment-id survey-01 --question Q1`，每个有副作用的动作分配唯一 `--action-id`。后续操作沿用该目录的作业编号和题号。
4. 需要 `source` 时，保留原始派发标记、回执、输入和输出，确认 `parameters_verified=true`。需要 `capture.*` 时，在已保存副本上用 `evidence capture`，携带该题 `--run-dir` 和 `--question`，确认 `binding.level=assignment_sav`。临时截图、旧记录、外部窗口和未绑定子窗口只作补充。保留原件，按题意重新采集或单列人工复核，勿事后补写编号。
5. 多题引用同一份表时只登记一次，后续题引用原文件。复核清洗或计分结果前，沿 `derived_from` 检查原始材料。来源变化后重新审查，勿复用原批准。交付前查 `checkpoint` 的 `published_files`，按需用 `spv render` 核对原生导出的竖柱图，另查文字、刻度和 PDF 版面。

## 按当前动作查指南

| 需要判断或执行的事 | 读取 |
| --- | --- |
| 输入核对、重复个案、缺失、异常值、变量字典 | [数据清洗](references/data-preparation.md) |
| 反向题、分量表、最低作答数、信度、主成分 | [问卷处理](references/questionnaire.md) |
| 分组与配对、检验方向、模型适用条件 | [统计选法](references/analysis-selection.md) |
| 从 SAV 和可信 SPS 生成 IBM 输出，查异步回执 | [后台引擎](references/engine-execution.md) |
| 修改数据、菜单和子窗口、查看器与语法窗口 | [Windows 界面](references/gui-operations.md) |
| 采集窗口或指定透视表，绑定题号和复核 PNG | [截图证据](references/evidence-capture.md) |
| 读写、合并、拆分或验证可编辑的 SPV | [原生输出](references/spv-format.md) |
| 解释区间、检验量、效应量，确定未核验范围 | [结果解读](references/statistics-interpretation.md) |
| 弹窗、提交超时、回执丢失或窗口变化 | [中断恢复](references/recovery.md) |
| 比较两次验收，判断重算、重验与复用 | [增量返修](references/repair.md) |

能用原始数据生成结果时优先后台引擎。需要真实过程时才操作 GUI，先核实 PID、HWND、文档和 IBM 实际连接。禁止并行写同一桌面。状态未知时查 `history`、`engine status` 或 `checkpoint`，保留原动作和运行目录，勿换 ID 重发。

## 交付前逐题复核

保留 OXML 备注及实际运行的 SPS。若查看器创建或 SPV 写入中断，先读 `checkpoint` 和[恢复指南](references/recovery.md)，保留 `work/viewer.json` 及原件。查看器同名仍要核实进程与句柄。截图中 `unread_items` 指出的内容逐项目检。遇到近共线、KMO 无定义等情况，记录原因，按题意复查数据和方法，勿自行改动模型。

```sh
spssq assignment check assignment.json --json
spssq assignment verify assignment.json --out before.json --json
```

`verify` 的退出码 5 可能伴随完整的未通过快照。读 `coverage`、`by_question`、`file_issues`、`evidence` 和 `unverified`。核对原题是否漏列，区分独立复算、跨文件比对、截图完整性与人工判断。即使清单通过，也要检查表头、中文、分页、图面和解释。三种标准 t 检验的效应量见 `statistics.effect_sizes`，注意差值方向、分母和区间。人工复核须有真实复核人和依据，上游证据变化后重新复核。遇到 `pending_writes` 只核验所列原操作，勿切换保存命令重试。

返修保留原件和旧快照。新副本上再次 `verify`，用 `assignment diff before.json after.json` 看影响。即使输出文件字节未变，证据来源变更也要复核。修订后重新验收。只交用户要求的文件，说明对应题号、统计口径、验证范围和未解决项。运行目录、日志与截图可能含私人信息，避免整目录外发。
