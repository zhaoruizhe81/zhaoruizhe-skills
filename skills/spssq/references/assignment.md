# 作业清单与分题验收

把[两题示例](../examples/assignment.json)作为结构参考。每份作业用独立目录，清单和快照用 UTF-8 JSON。Agent 把题面转为验收项并逐项选择操作。CLI 不解释题意、不执行清单内的命令，也不根据核验结果自动重跑。

## 清单结构

| 字段 | 规则 |
| --- | --- |
| `version`、`assignment_id` | 版本为整数 `1`。同一份作业返修时沿用原 ID。文件和题号各自唯一，避免只靠大小写区分。引用保留原拼写。 |
| `files` | 每项有 `id`、`kind`、`path`、`origin`。`path` 用相对清单目录的正斜杠路径，保留文件扩展名。`origin` 说明谁提供或如何产生。`derived_from` 可列直接来源文件 ID，`sha256` 可固定 64 位小写十六进制摘要。 |
| `questions` | 每题写 `id`、`title`、`method`、`params`、`inputs`、`requires`。`depends_on` 仅列确实依赖的上游题号。共享数据不等于相互依赖。输入要列入参与分析的 SAV、语法和影响计算的其他材料。 |
| `evidence` | 每项将 `question`、`requirement` 和 `files` 绑定。组合唯一，指向文件 ID，缺证据时保留相应要求。每题使用独立的分析输出。 |

`kind` 可选 `sav`、`sps`、`xml`、`spv`、`png`、`pdf`、`engine`、`capture`、`review`、`other`。`engine`、`capture`、`review` 都是 JSON。文件来源和题目依赖分别检查循环。`origin` 与 `derived_from` 是记录的关系，不证明产生过程。无关文件不放入清单，任何登记文件缺失、为空或固定摘要不符都会影响总验收。

## 选方法与参数

普通统计题只指定一份直接 SAV 输入。参考[选法](analysis-selection.md)和[验收参数](../evals/acceptance.json)。

| `method` | `params` 中的字段 |
| --- | --- |
| `frequencies`、`descriptives` | `variables` 变量名数组 |
| `crosstabs`、`chi-square` | `row`、`column`。构成表与卡方使用不同的语法与输出。 |
| `simple-regression`、`regression` | 前者用 `dependent` 和 `predictor`，后者用 `dependent` 和 `predictors` 数组 |
| `one-sample-t`、`paired-t` | 前者用 `variable`、`test_value`，后者用 `x`、`y`，方向为 x 减 y |
| `independent-t`、`anova` | `variable`、`group`。独立样本 t 还需 `groups`，按相减顺序给出两个组码。 |
| `pearson` | `x`、`y` |
| `reliability`、`correlations`、`factor` | `variables` 数组。主成分可指定 `factors` 和 `rotation`，IBM 核表限两个成分与 `varimax`。 |
| `manual` | 对象中记录题设与方法。适合截图题或尚不支持的分析。按要求列人工复核，保留独立计算证据。 |

## 一个要求对应一条证据

| `requires` 中的名字 | `evidence.files` 及核验范围 |
| --- | --- |
| `statistics` | 一个 `xml`。按 SAV 独立复算支持的统计量，核对 OXML。 |
| `tables` | `xml` 和 `spv`。复算并比较原生表格。额外检查的单元格可能只在两份输出间比对。 |
| `bars` | `xml` 和 `spv`。适用于标准频数分析，每变量一张条形图，核对柱高。 |
| `source` | `engine`、`xml` 和 `spv`。题目输入需唯一 SAV 和 SPS。保留原始引擎目录中的 `engine.json`、输入副本、输出及对应回执。比对题号、文件摘要和输出结构。无法凭哈希确认语法是否符合题意。 |
| `capture.名字` | 同目录的 `evidence.json` 和 `screenshot.png`。见[截图证据](evidence-capture.md)。同一次截图只用一次。 |
| `review.名字` | 一份 `review` 和所有额外被核对的文件。如解释、中文 PDF 排版或自定义模型。核对的是记录与文件绑定，不认证审核人身份。 |

同题的自动分析项应共用相同的 XML 与 SPV。多过程作业按小题拆分独立输出，合并版另验。`statistics`、`tables` 的通过比例按要求计数，不能相加当成独立核算的单元格数。审核 `detail.oxml_checked`、`detail.spv_checked` 及 `unverified`。不支持的选项保留原题方法，另用 `review.名字` 记录依据。

截图项可加 `expect`，其中 `view` 必填。可选 `data`、`variables`、`dialog`、`subdialog`、`viewer`、`pivot`、`syntax`、`other`、`external`。`title` 精确核对窗口全名。仅 `pivot` 支持零基 `index` 和 `label`。例如以下证据限定到指定表，实际索引取自本次 `viewer list`。

```json
{"question":"Q7","requirement":"capture.result","files":["record7","screen7"],"expect":{"view":"pivot","index":5,"label":"group"}}
```

人工验收先登记要求、记录路径与被查文件，执行一次 `verify` 得到待补快照。按[复核模板](../assets/templates/review.json)填写 `assignment_id`、`question`、`requirement` 和 `by_question` 中该题的 `question_sha256`。`sha256` 映射必须覆盖该题所有输入和本项证据文件，排除复核记录自身。复核后据实填写 `reviewer`、`reason` 和布尔值 `approved`，再生成新快照。题意或文件变化会使旧记录失效。

## 从检查到返修

```sh
spssq assignment check assignment.json --json
spssq assignment verify assignment.json --out before.json --json
spssq assignment verify revised/assignment.json --out after.json --json
spssq assignment diff before.json after.json --json
```

`check` 检查输入和计划，允许尚无结果。用 `engine start`、`engine submit` 或 GUI `open` 时绑定清单题号，后续通过 `history --question Q1` 追踪。未绑定的旧回执不满足 `source`，保留旧件另行核对。`--out` 只接受新 JSON，避免覆盖历史快照。

`verify` 以声明要求为分母。`coverage` 单列题目、全部要求、自动项与人工项，零分母显示 `null`。缺少记录为 `missing`，不一致为 `failed`，上游尚未通过为 `blocked`。未通过时仍保留完整报告并退出 5。清单本身无效时先修正清单。`diff` 用新旧快照判断[重算、复核和复用](repair.md)。严格来源验收会要求整个 SAV 与引擎输入副本一致，即使无关列变化也需复核来源。保留这种差异，不要给旧件换题号或改写摘要凑通过率。
