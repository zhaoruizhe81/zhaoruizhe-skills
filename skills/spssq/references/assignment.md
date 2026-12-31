# 作业清单与分题验收

把[两题示例](../examples/assignment.json)作为结构参考。每份作业用独立目录，清单和快照用 UTF-8 JSON。Agent 把题面转为验收项并逐项选择操作。CLI 不解释题意、不执行清单内的命令，也不根据核验结果自动重跑。

## 清单结构

| 字段 | 规则 |
| --- | --- |
| `version`、`assignment_id` | 版本为整数 `1`。同一份作业返修时沿用原 ID。文件和题号各自唯一，避免只靠大小写区分。引用保留原拼写。 |
| `files` | 每项有 `id`、`kind`、`path`、`origin`。`path` 用相对清单目录的正斜杠路径，保留文件扩展名。`origin` 说明谁提供或如何产生。`derived_from` 可列直接来源文件 ID，`sha256` 可固定 64 位小写十六进制摘要。 |
| `questions` | 每题写 `id`、`title`、`method`、`params`、`inputs`、`requires`。输入列出参与分析的 SAV、语法和影响计算的其他材料。用 `depends_on` 补充文件关系没有表达的依赖，例如解释题引用另一题的结论。 |
| `evidence` | 每项将 `question`、`requirement` 和 `files` 绑定。组合唯一，指向文件 ID，缺证据时保留相应要求。每题使用独立的分析输出。 |

`kind` 可选 `sav`、`sps`、`xml`、`spv`、`png`、`pdf`、`engine`、`capture`、`review`、`other`。`engine`、`capture`、`review` 都是 JSON。`origin` 与 `derived_from` 是记录的关系，不证明产生过程。无关文件不放入清单，任何登记文件缺失、为空或固定摘要不符都会影响总验收。

### 输入、产物与题目依赖

同一份文件只登记一个 ID。多题可以引用同一份原始 SAV、语法或其他输入。清单会检查重复路径，也会在文件系统提供文件编号时检查硬链接。不同 ID 指向同一份物理文件或清单本身会报错。每题的 XML、SPV、引擎记录、截图和复核记录应独立归属。

对于不同题号各自提交的 `xml`、`spv`、`engine`、`capture`、`png` 和 `review`，按类型分别比较现有文件的实际 SHA-256。同类证据字节完全相同时，换路径、改名或另存一份副本仍会报跨题重复。`check` 会列出冲突题号和文件 ID，`verify` 会在 `file_issues` 和相应验收项中标出双方，保留其他题目的验收结果。仅 XML 或仅 SPV 重复也会影响用到它的验收项。

同题的统计、原表和来源核验可以共用同一份输出。不同题可使用同一方法和相同参数，分别提交各自的输出。若多题确实要解释同一份表，将表登记在产生它的题下，后续题通过 `inputs` 引用。文件比对只能识别完全相同的字节，无法判断哪一份先产生，也无法证明内容不同的文件一定源于独立运行。

`check` 和 `verify` 从每题的 `inputs` 沿 `derived_from` 向上查找证据文件，将产生这些文件的题号与 `depends_on` 合并去重。结果写进返回值的 `questions[].depends_on`，按 `question_order` 处理。原始清单保持不变。文件来源成环、题目读取自己的产物、推导出的依赖与显式依赖合起来成环都会报错。

例如 Q1 提交 `t-spv`，Q2 只与 Q1 共用 `survey`，Q3 解释 Q1 的结论。将 `t-spv` 或源自它的摘要列入 Q3 的 `inputs`，即可推导出 Q3 依赖 Q1。若 Q1 未通过，Q3 的 `blocked_by` 会列出 Q1，Q2 仍独立验收。人工复核再次列出本题输入作为被查材料时，该材料仍按输入处理。

自动分析和截图证据的 `derived_from` 不能指向另一题的输出，即使把该输出或中间文件同时列在本题 `inputs` 中也会报错。已声明的 SAV、SPS 可以保留各自的清洗与准备来源。需要跨题解读时，把上游产物列为输入，另建本题的复核记录。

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
| `source` | `engine`、`xml` 和 `spv`。题目输入需唯一 SAV 和 SPS。按[引擎归档要求](engine-execution.md#核验)保留原件，核对作业、题号、任务 ID、运行参数摘要、派发标记、第 3 版回执与四个文件摘要。一个任务 ID 只用一次。另查语法是否符合题意。 |
| `capture.名字` | 同目录的 `evidence.json` 和 `screenshot.png`，本题输入含唯一 SAV。只接受 `assignment_sav`，核对作业、题号、保存版 SAV 和声明的 `expect`。同一截图动作只用一次。外部窗口和旧件按[截图证据](evidence-capture.md)另核。 |
| `review.名字` | 一份 `review` 和所有额外被核对的文件。如解释、中文 PDF 排版或自定义模型。核对的是记录与文件绑定，不认证审核人身份。 |

非 `manual` 题的 `source` 还会核对单个过程备注中唯一的语法行与原 SPS。比较时允许词之间的空白和换行变化，引号内的空白保留。`syntax_text_verified=true` 表示文本相符，方法选择及统计解释仍需核对题意。多余命令、注释、改写的语法和删掉备注的输出可能无法通过这一项。

同题的自动分析项应共用相同的 XML 与 SPV。多过程作业按小题拆分独立输出，合并版另验。`statistics`、`tables` 的通过比例按要求计数，不能相加当成独立核算的单元格数。审核 `detail.oxml_checked`、`detail.spv_checked` 及 `unverified`。不支持的选项保留原题方法，另用 `review.名字` 记录依据。

截图项可加 `expect`，其中 `view` 必填。可选 `data`、`variables`、`dialog`、`subdialog`、`viewer`、`pivot`、`syntax`、`other`、`external`。`title` 精确核对窗口全名。仅 `pivot` 支持零基 `index` 和 `label`。例如以下证据限定到指定表，实际索引取自本次 `viewer list`。

```json
{"question":"Q7","requirement":"capture.result","files":["record7","screen7"],"expect":{"view":"pivot","index":5,"label":"group"}}
```

人工验收先登记要求、记录路径与被查文件，执行一次 `verify` 得到待补快照。按[复核模板](../assets/templates/review.json)填写 `assignment_id`、`question`、`requirement` 和 `by_question` 中该题的 `question_sha256`。`sha256` 映射必须覆盖该题所有输入和本项证据文件，排除复核记录自身。复核后据实填写 `reviewer`、`reason` 和布尔值 `approved`，再生成新快照。

有依赖的题要等上游验收完成后再复核。`question_sha256` 绑定本题定义和各级上游的题意、方法参数、输入、证据文件、截图要求及文件来源。上游题目换方法、重出结果或更换复核记录都会使旧批准失效，即使本题文件原样保留。

每份人工复核还绑定本题全部输入、各 `review.*` 项的被查材料和复核记录声明的来源。系统沿 `derived_from` 逐级核对文件 ID、类型、来源说明、实际内容摘要和来源关系。例如 `clean.csv` 由 `raw.csv` 生成，题目只用 `clean.csv`，若替换 `raw.csv`、调换原始行序、改写来源说明或删除来源关系，旧批准都会失效。`sha256` 仍按上面的直接文件清单填写，祖先文件已经计入 `question_sha256`。

同题有多项复核时，先登记所有被查材料，再按同一个 `question_sha256` 逐项签署。本题复核记录自身的字节不计入这个摘要，因此可以依次填写。被查材料不能反过来以本题复核记录为来源。只移动相同文件、调整清单中题目和文件的排列或再次生成快照不会改变绑定。

**旧件限制**　0.10.0 及更早版本的人工复核缺少本题完整来源绑定，包括没有上游题目的复核。保留旧件，重新审查后按新快照记录结论，切勿只替换摘要沿用旧批准。来源追踪覆盖清单中登记的关系，做题前仍需核对原始材料和清洗过程是否漏列。

## 从检查到返修

```sh
spssq assignment check assignment.json --json
spssq assignment verify assignment.json --out before.json --json
spssq assignment verify revised/assignment.json --out after.json --json
spssq assignment diff before.json after.json --json
```

`check` 允许尚无输出，但会沿 `derived_from` 递归检查输入和上游原料是否存在、非空并符合已固定的摘要。声明 `source` 时即使还没登记证据也须提供唯一 SAV 和 SPS。自动分析证据不应引用另题的语法、原始 SAV 或输出。清洗后 SAV 可单独声明其原始来源。

用 `engine start`、`engine submit` 或 GUI `open` 时带 `--assignment-id survey-01 --question Q1`，将两个值换成清单实际编号。后续通过 `history --assignment-id survey-01 --question Q1` 追踪。整份清单的 `check`、`verify`、`diff` 读取清单作业编号，可显式给 `--assignment-id` 核对，省略 `--question`。`--out` 只接受新 JSON，避免覆盖历史快照。

`verify` 以声明要求为分母。`coverage` 单列题目、全部要求、自动项与人工项，零分母显示 `null`。缺少记录为 `missing`，不一致为 `failed`，上游尚未通过为 `blocked`。未通过时仍保留完整报告并退出 5。清单本身无效时先修正清单。`diff` 用新旧快照判断[重算、复核和复用](repair.md)。严格来源验收会要求整个 SAV 与引擎输入副本一致，即使无关列变化也需复核来源。保留这种差异，不要给旧件换题号或改写摘要凑通过率。
