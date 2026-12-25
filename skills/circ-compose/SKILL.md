---
name: circ-compose
description: 用 circq 从 JSON 清单、元件连接表或已有工程生成可编辑的 Logisim-evolution .circ。适用于数字逻辑与计组实验、真值表、加法器、计数器、RAM 扩展、三态总线、分层数据通路，以及现有工程断线、输出全 U、位宽冲突、修改子电路和排查布局。可生成向量、逐步仿真、比较接线、分层出图并归档。
---

# circ-compose

先确定收件人要在什么版本里打开、拨哪些输入、观察什么输出、展开哪个子电路。把题目指定的器件数量、接口、有效电平和时钟边沿写进设计与测试。未指定版本时按 **Logisim-evolution 3.9.0** 制作并说明。指定其他版本时保留原格式，用目标版本另验，别只改 XML 文件头。

## 由 Agent 编排新电路

1. 按题意列出接口、状态、组合关系和验收条件。把指定器件与数量单独列出，功能相同也要核对实际结构。先选能区分两种实现的输入，独立算出预期。
2. 先用 `components` 查可用器件，用 `describe Register` 这样的查询核对[端口和时序](references/catalog.md)。用 [通用清单](references/generic.md) 的 `kind: circuit` 组合元件、子电路和网络。逐输出检查反馈路径，尤其是异步控制和 RAM 读口。
3. 重复结构复杂时，在项目目录用脚本生成清单。清单表达不了的器件或接线，按 [自定义拓扑](references/custom.md) 用 builder 生成草稿，走 `source` 验证。题目专用逻辑与测试留在项目中，不为新题增加模板或 `kind`。
4. 用 `simulate --circuit NAME --steps local.json` 验证子电路定义，再驱动顶层。先跑通一条路径，再覆盖每种控制选择、边界和错误假设。时序电路把准备、触发和观察分开，保留必要的历史输入。

## 调用工具

`S` 指向本文件所在目录。以下命令从项目工作目录执行，示例每次使用新输出目录。缺依赖时读 [环境与版本](references/setup.md)。

```bash
Q="$S/scripts/circq"
python3 "$Q" doctor
out=$(mktemp -d ./run.XXXXXXXX)
python3 "$Q" validate "$S/examples/alu4.json"
python3 "$Q" compose "$S/examples/alu4.json" -o "$out/alu.circ" --png "$out/alu.png"
```

| 收到的任务 | 从哪里开始 |
|---|---|
| 新设计与功能测试 | `validate` 后带向量 `compose`。`circuit` 和 `source` 由 Agent 按题意写 `steps` 或独立生成 `rows.json`。参考 [清单与向量](references/manifest.md)。 |
| 既有清单 | `logic/adder/counter/ram` 在接口、器件和行为都吻合时可复用。用 [testgen](references/testgen.md) 生成向量，再补齐题目特有的断言。 |
| 存储器扩展与共享总线 | 按[网络与反馈](references/networks.md)声明 `drivers`。检查[RAM 与三态总线](references/memory.md)的独占、释放和同值争用。 |
| 走线密集或布局返工 | 生成时传 `--layout auto`，旧工程用 `layout input.circ --steps rows.json -o next.circ`。查看[候选结果](references/layout.md)，仅一项通过时说明原因。 |
| 诊断或修改旧工程 | `inspect` 查看版本与接口，`lint` 定位悬空点，`simulate --steps` 追踪首个失败。按 [旧工程](references/custom.md) 预览 `patch`，在副本上重连父层，`diff` 核对端口。 |
| 复验、出图或打包 | 按 [验收与排障](references/checks.md) 选 `verify`、`render --all` 或 `export`。静态图、运行截图和 GUI 编辑分别验收。 |

## 从题目到交付

1. 看退出码和本次 JSON。`--steps` 替换清单向量。按[覆盖报告](references/coverage.md)核对未接入输入、未翻转位和未断言输出。用 `--coverage goals.json` 明列控制分支，确保切换时能观察到差异。
2. 失败时保留首个失败行和必要前序，用 `simulate` 复现，用 [trace 与 probe](references/tracing.md) 回查驱动、使能与实例状态。修正项目接线后重放原向量，再跑全组。不要从实测输出反填预期。旧文件不计入结果。
3. 打开本次 PNG 检查标签、交叉点和走线。复杂电路分别渲染顶层与关键子电路。用户要求实际仿真截图时，在目标 GUI 重放输入并截图。
4. 交付可编辑 `.circ` 和用户要求的图或复现材料。简述版本、通过的断言与覆盖范围、剩余告警和未验证项。`native=reopened` 只说明原生回读，`simulation=unchecked` 表示本次没有功能证据。
