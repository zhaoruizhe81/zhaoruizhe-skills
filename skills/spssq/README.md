# spssq 0.11 · 按题处理和验收 SPSS 作业

每条命令执行一个动作并返回 JSON。[Agent 操作指南](SKILL.md)说明如何选择目标、安排动作、读取结果、处理弹窗和恢复断点。`run examples\homework.json --check` 只校验旧格式的描述文件和路径。安装步骤见文末。

本机已验证中文 SPSS 27.0.1.0，64 位，100% 缩放。下列 PowerShell 命令按需逐条调用，每次检查 `$LASTEXITCODE` 和返回内容。详见[兼容记录](compatibility.md)。

## 离线快速开始

将完整技能目录放入个人技能目录。在该目录运行以下命令。使用示例数据检查计划、离线复算或解析 SPV 时无需安装 IBM Statistics。[MIT 许可](LICENSE)适用于本项目，IBM 软件和许可另行取得。

```sh
uv tool install --python 3.12 .
spssq assignment check examples/assignment.json --json
spssq stats factor --sav examples/data/survey.sav --params-file examples/verify-factor.json --json
```

用装好项目依赖的 Python 执行 `python scripts/selfcheck.py --require offline`。在 Windows 还可选 `engine` 或 `gui`。自检不启动 IBM 进程，也不验证许可。安装方式见[Windows 安装](#在其他-windows-电脑安装)。

## 逐题规划、验收和返修

参考[两题示例](examples/assignment.json)在作业目录维护清单。`check` 检查输入及其上游文件、题目与文件依赖、跨题证据归属。不同题的同类证据即使改名也会比较文件摘要。复核记录绑定输入和被审材料的整条来源链，原始数据或关系变动后要重新审核。进入已解压的 [0.11 示例包](examples/demo11.md)可复现四份清单、十种方法的中英文输出和三张原生图的验收。示例均用合成数据。

```sh
spssq assignment check assignment.json --json
spssq assignment verify assignment.json --out before.json --json
spssq assignment verify q9/assignment.json --json
spssq assignment verify ../revised/assignment.json --out after.json --json
spssq assignment diff before.json after.json --json
```

后两条仅在创建返修副本后使用。`verify` 同时给出题目、要求、自动核验和人工复核覆盖率。未通过时仍返回逐项结果并退出 5。`diff` 根据方法、参数、来源、变量值与字典、依赖及证据判断影响范围，不会改动数据。看[字段和例子](references/assignment.md)、[复核模板](assets/templates/review.json)和[返修规则](references/repair.md)。

需要按清单验收来源或截图时，在 `open`、`engine start` 或 `engine submit` 中同时传入清单上的 `--assignment-id survey-01 --question Q1`。后续动作可从运行目录继承这两个编号，显式传入时会核对。用 `history --assignment-id survey-01 --question Q1` 查同一作业下的动作。仅按 PID 和 HWND 操作时需自行记录归属。

`evidence capture` 要求题号。清单自动验收仅接受绑定到作业、题号和保存版 SAV 的截图。外部窗口、旧版截图和未绑定的回执仍可单独检查，按需另附人工复核记录。详见[截图指南](references/evidence-capture.md)。

## 选用命令

| 需求 | 对应命令 | 依赖 |
| --- | --- | --- |
| 检查作业计划、复核证据或比较快照 | `assignment check`、`assignment verify`、`assignment diff` | 离线，读取清单及本地文件 |
| 从原始数据运行分析并交 SPV | `engine start` 或 `engine submit` | Windows 上已许可的 IBM Statistics 和自带 Python，无需点击 GUI |
| 独立复算检验、回归、问卷信度与主成分 | `stats` | 离线，安装项目依赖，包括 NumPy 和 SciPy |
| 制作可编辑表图，合并或拆分原生输出 | `spv write`、`spv chart`、`spv edit` | Python，离线运行 |
| 查输出、提取数值、核对统计表 | `engine check`、`spv inspect/table/series`、`oxml` 子命令 | 离线运行，读取 SAV 需 pyreadstat |
| 真实过程截图、手动设置、在 IBM 中验证可编辑性 | GUI 动作、`spv native` | 已解锁的 Windows 交互桌面 |

## 从 SAV 在后台计算

在部署目录执行。每次提交使用新目录和唯一动作 ID。示例对 `group` 做频数分析并生成一张频数条形图。

```powershell
Set-Location "$env:LOCALAPPDATA\spssq"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$id = [guid]::NewGuid().ToString('N')
$d = ".\runs\$id"
.\spssq.cmd engine submit .\examples\frequencies.sps --sav '.\examples\data\练习 01.sav' --out $d --action-id $id --json
.\spssq.cmd engine check --run-dir $d --json
.\spssq.cmd oxml frequencies "$d\output.xml" --sav "$d\input.sav" --variables group --spv "$d\output.spv" --bar-data --json
```

`engine submit` 在独立 IBM 引擎载入 SAV 副本，提交一次 UTF-8 语法，用 OMS 同时捕获 `output.spv` 和 `output.xml`。`analysis.sps`、可选的 `input.sav` 和 `engine.json` 保留在同一目录。已打开的桌面数据集和未保存修改不会传给引擎。支持 `--language zh`（默认）或 `en`，`--exe` 指定安装目录或 stats.exe，`--timeout` 默认 180 秒。语法自带数据时可省略 `--sav`。只运行已核对的可信语法，语法能以当前用户权限读写文件、执行扩展，相对路径基于新目录。不要在语法中关闭外层 OMS 或覆盖这些文件。

`captured` 表示收到回执、文件与输出结构检查通过。`engine check` 核对任务身份、运行参数、派发记录、输入输出摘要和表图清单。统计内容需另行验证。清单的 `source` 要求 `receipt_verified`、`assignment_verified` 和 `parameters_verified` 都为真。归档时保留 `engine.json`、`dispatch.json`、`receipt.json` 和同目录的语法、数据及两份输出，见[后台核验](references/engine-execution.md#核验)。

`submitted_or_unknown` 可能仍在执行，查 `history --id $id`、`engine.json` 与原始文件，勿重复提交。`not_dispatched` 表示作业语法尚未派发。`unverified` 表示返回后未通过检查。保留现场检查警告或差异。

`oxml frequencies` 支持单个标准 FREQUENCIES 过程。按 SAV 核对类别编码、显示标签、频数、缺失、百分比与累计值。加 `--spv` 对比查看器表格的底层变量和类别原码、标签、分组、空单元格和未舍入数值。再加 `--bar-data` 要求每个变量一张受支持的频数条形图，核对 OXML 与 SPV 的坐标轴、类别、柱高和可见性。图例、系列及图面复核范围见 [SPV 指南](references/spv-format.md)。示例为 6 行，有效 5、缺失 1，两组人数 2 和 3，有效百分比 40% 和 60%。其他过程可用 `oxml inspect "$d\output.xml"` 读取结构和原始值，按题单独核对。例如 `examples\descriptives.sps` 的 id 样本均值为 3.5，样本标准差约 1.870829。

保留标准过程的 OXML 备注。频数核验会检查语法中的变量顺序、图表选项、过滤、加权、拆分和缺失处理。指定 SPV 后还会检查图表数量、可见性和所属过程。各核验器按列检查单元格类型，对非预期隐藏、空值、文本冒充数字、百分比与普通数值格式混用等情况报错。清单中的 `source` 还会对照 SPS 和备注语法，详见[分题验收](references/assignment.md)。

## 长任务和迟到回执

远程会话容易超时时，用 `engine start` 提交一次。以下示例用 60 行合成问卷提取两个主成分。先检查语法和返回的运行目录，再按状态执行后续命令。

```powershell
$id = [guid]::NewGuid().ToString('N')
$d = ".\runs\$id"
.\spssq.cmd engine start .\examples\questionnaire\factor.sps --sav .\examples\data\survey.sav --out $d --action-id $id --json
.\spssq.cmd engine status --run-dir $d --json
```

- `starting` 的启动确认窗口为 10 秒。锁空闲且启动超时后，`engine status` 会只读报告 `submitted_or_unknown`。保留现场，按回执判断能否恢复，勿换 ID 重发。
- `running` 或 `supervisor_active=true` 时保留目录。达到 `--timeout` 后允许原进程继续完成。状态查询不会再次提交。
- `submitted_or_unknown` 且监护已结束时，查看 `engine.log` 和 `files`。若有迟到的 `receipt.json`，调用 `engine recover --run-dir $d`。它核对任务身份、派发标记、输入及输出摘要和文件结构。缺少证据时保留未知状态。同步提交超时后也可核验迟到回执。
- 题目明确取消时，只对仍由本次监护进程持有的异步作业调用 `engine cancel --run-dir $d`。等待 `cancelled`，未确认时查状态。停止进程不会撤销语法已经产生的文件写入。
- `captured` 后运行 `engine check`。对本例再调用下方 `stats factor`，确认统计数值。

## 十项离线复算

```powershell
.\spssq.cmd stats factor --sav "$d\input.sav" --params-file .\examples\verify-factor.json --xml "$d\output.xml" --spv "$d\output.spv" --json
```

`stats 方法 --sav 文件 --params-file 参数文件` 只读取 SAV 时返回 `statistics` 和 `validated=false`。加入 `--xml` 复核 IBM OMS 表，再加入 `--spv` 比较两种输出。`oxml_checked.cells` 是用数据复算并对照的格数，`spv_checked.cells` 是跨输出比对的格数。三种标准 t 检验均从 SAV 独立复算 Cohen’s d、Hedges 修正及 95% 区间，独立样本还核对 Glass’s Δ。查看 `statistics.effect_sizes`、`n`、`excluded` 和 `unverified`。分母或区间无定义时保留具体未核实项。只处理与示例一致的单个标准过程、未加权数值变量和受支持的缺失规则。请按原题选择模型。

| 方法 | 参数文件内容 |
| --- | --- |
| `one-sample-t` | `{"variable":"score","test_value":50}` |
| `paired-t` | `{"x":"x","y":"y"}`，差值方向为 x 减 y |
| `independent-t` | `{"variable":"score","group":"binary","groups":[1,2]}`，返回等方差及 Welch 两行 |
| `anova` | `{"variable":"score","group":"group"}`，单因素 |
| `pearson` | `{"x":"x","y":"y"}`，双侧，按对排除缺失。`n` 是有效配对数，`statistics.n_by_variable` 给出各变量自己的有效数，用于核对对角线。 |
| `regression` | `{"dependent":"score","predictors":["x","z"]}`，带截距 ENTER |
| `chi-square` | `{"row":"group","column":"binary"}`，二维列联表 |
| `reliability`、`correlations` | `{"variables":["q1","q2","q3","q4","q5","q6"]}`，分别核对 Cronbach α 和相关矩阵 |
| `factor` | [参数文件](examples/verify-factor.json)，主成分提取、KMO、Bartlett、解释方差及载荷。与 IBM 输出比对限两个成分的 Varimax 旋转 |

十份对应语法见 [推断统计](examples/inference) 和 [问卷](examples/questionnaire)。[验收清单](evals/acceptance.json)每项依次给出参数对象、关键结果路径及参考值。把 `spssq-0.11-demo.zip` 放在 `dist` 或设置 `SPSSQ_DEMO` 指向压缩包，用 `python -m unittest discover -s tests -p test_acceptance.py` 复核二十份 IBM 中英文输出、非等组 t 检验和带标签的频数图。没有样例包时只测离线计算。近完全相关的推断边界见[结果解读](references/statistics-interpretation.md)。

## 对照 SAV、OXML 和 SPV

每次选择一个标准过程。将上面 `engine submit` 的 SPS 换成对应示例，使用新的 `$id`、`$d`。对提交返回的同一目录，选择对应的一条核验命令。

| 示例语法 | 核验内容 |
| --- | --- |
| [descriptives-pair.sps](examples/descriptives-pair.sps) | 逐变量 N、最小值、最大值、均值、样本标准差，另核对整行有效数 |
| [crosstabs.sps](examples/crosstabs.sps) | 二维交叉表，计数、行百分比、列百分比、总百分比、边际合计与缺失摘要 |
| [regression.sps](examples/regression.sps) | 默认 ENTER 法、带截距的一元线性回归，核对模型摘要、方差分析、系数、标准误、Beta、t、F 和显著性 |

```powershell
.\spssq.cmd oxml descriptives "$d\output.xml" --sav "$d\input.sav" --variables id group --spv "$d\output.spv" --json
.\spssq.cmd oxml crosstabs "$d\output.xml" --sav "$d\input.sav" --row group --column id --spv "$d\output.spv" --json
.\spssq.cmd oxml regression "$d\output.xml" --sav "$d\input.sav" --dependent id --predictor group --spv "$d\output.spv" --json
```

这三项核验从 SAV 独立计算，按 SPSS 27 默认中英文布局检查 OXML。支持未加权的普通数值变量。交叉表需 `COUNT ROW COLUMN TOTAL`，回归需至少三个完整个案且排除零方差和完全拟合。示例的回归使用 5 个完整个案，截距为 −1，斜率为 2.5，R² 为 0.75，双侧 p 约 0.05767。

`--spv` 可选。指定时还核对 SPV 结果表的行列路径、脚注文本、原始值、空白与百分比格式。`spv_checked` 给出表和 OXML 单元格数量。`validated=true` 只覆盖所选核验项，`unverified` 列出仍需人工或其他证据确认的部分，包括数据来源、SAV 内筛选与拆分状态和渲染。结果不符时保留原件，退出码 5 的消息可用于定位差异。其他过程先用 `oxml inspect` 检查输出。

## 直接读写 SPV

```powershell
.\spssq.cmd spv write .\examples\report.json --out .\report.spv
.\spssq.cmd spv inspect .\report.spv
.\spssq.cmd spv table .\report.spv --member 00000000002_lightTableData.bin
.\spssq.cmd spv bars .\report.spv --index 6
.\spssq.cmd spv chart .\examples\chart.json --out .\chart.spv
.\spssq.cmd spv write .\examples\mixed-table.json --out .\attendance.spv
.\spssq.cmd spv chart .\examples\line.json --out .\line.spv
.\spssq.cmd spv chart .\examples\scatter.json --out .\scatter.spv
.\spssq.cmd spv series .\line.spv --index 2
```

`spv write` 使用 `title`、可选 `text`、非空 `tables` 和可选 `charts`。每张二维表给定 `title`、`rows`、`columns`、按行排列的 `values`。数字和文本可以混排，`"001"` 保留前导零，`null` 表示空白。`decimals` 和 `formats` 可全表统一或逐列指定。格式为 `number` 或 `percent`，输入 87.5 配一位小数显示为 87.5%。见[混合表](examples/mixed-table.json)与[图文合并](examples/report.json)。合计、比例和统计量由调用方计算。只新建文件，交付时注明数据来源。

`spv chart` 和 `charts` 元素使用相同格式。每图给定 `title`，可选 `x_label`、`y_label` 和 `color`（`#RRGGBB`）。

| `kind` | 数据 | 限制 |
| --- | --- | --- |
| [bar](examples/chart.json)，默认 | `labels`、`values` | 等长，非负柱高 |
| [line](examples/line.json) | `x`、`y` | 连续坐标，至少两点，横坐标严格递增，可以不等距 |
| [scatter](examples/scatter.json) | `x`、`y` | 允许乱序、负值和相同横坐标 |

分组柱、堆积柱、饼图、直方图、多系列折线以及分组表头、脚注见[图表参数与示例](examples/charts/README.md)。实际取数先查 `spv inspect` 的 `items`，按 `references.dataPath` 和 `index` 选择。清单检查 ZIP、结构 XML 和成员引用，支持最大 64 MiB 的常规 SPV。`spv table` 读 v3 lightTable，按 `row_paths`、`column_paths` 和 `numeric_formats` 定位。`spv series` 读图内数据，直方图返回原始样本。静态图与任意多层切片需另行核对。

```powershell
.\spssq.cmd spv outline .\report.spv
.\spssq.cmd spv edit .\report.spv .\line.spv --out .\merged.spv
.\spssq.cmd spv edit .\merged.spv --params-file .\examples\archive-split.json --out .\parts
```

`spv edit` 按输入顺序将所有顶层组从 0 连续编号。参数例 `{"select":[0,1,2],"delete":[1],"order":[2,0],"titles":{"0":"分析结果"}}`。始终使用合并前按顺序分配的组号，`order` 要列出全部保留组。`titles` 同时改目录及对应标题，`labels` 只改目录，`texts` 替换单个普通文本。`split=true` 写入新目录，其余操作写入新 SPV。`structure_verified` 只表示文件结构和成员引用检查通过。重新检查各组对应的题号、数据与图面。

要确认 IBM 能编辑，可在下一节的 GUI `open` 返回运行目录 `$r` 后调用 `.\spssq.cmd spv native .\report.spv --run-dir $r --out .\check-report --edit-copy`。验收使用全新副本，读取输出项并导出图表 PNG。`--edit-copy` 还改变表格首格底色和图宽，另存重开核对后恢复原指定查看器。验收目录与后台目录分开，保留原件交付。此操作验证对象和可编辑属性，数据及图面仍需独立核对。

`spv native` 的 `renders` 记录 PNG 实测结果。在示例目录执行 `spssq spv render render/library.spv --index 6 --png render/library.png --json`，可离线比对单系列竖柱图的实际柱高。检查 `bar_geometry_verified`、`heights_px` 和 `unverified`，再目检文字、刻度和裁切。

## 找到目标

以下 GUI 操作需要已解锁的交互桌面，期间避免手动切换窗口或同时改动文档。

```powershell
Set-Location "$env:LOCALAPPDATA\spssq"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
.\spssq.cmd doctor --json
.\spssq.cmd instances --json
.\spssq.cmd windows --json
```

没有打开 SPSS 时，可以直接 `open`。它会复制输入 SAV，启动可见客户端，并为副本准备一个独立查看器。`launch` 也可单独启动。安装位置特殊时，`doctor`、`launch` 和 `open` 接受 `--exe` 指定安装目录或 `stats.exe`。

```powershell
$job = .\spssq.cmd open '.\examples\data\练习 01.sav' --out .\actions --assignment-id windows-Q7 --question Q7 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '请核对窗口及运行目录' }
$r = $job.run_dir
```

已有多个编辑器时，从 `windows` 中选择一个已保存的 `editor`，把所选行的 `pid` 和 `hwnd` 传入下面的命令。PowerShell 的 `$PID` 指向当前终端进程，示例使用 `$sp`。以下代码按示例文件名定位一个已打开的练习窗口，实际使用时替换匹配条件。

```powershell
$rows = .\spssq.cmd windows --json | ConvertFrom-Json
$found = @($rows | Where-Object { $_.kind -eq 'editor' -and $_.title.StartsWith('练习 01.sav ') })
if ($found.Count -ne 1) { throw '请按 windows 的实际输出选择唯一编辑器' }
$sp = $found[0].pid
$h = $found[0].hwnd
.\spssq.cmd focus --pid $sp --hwnd $h --json
$probe = .\spssq.cmd probe --pid $sp --hwnd $h --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$probe.matched -or $probe.document.modified) { throw '请核对客户端和保存状态' }
$job = .\spssq.cmd open '.\examples\data\练习 01.sav' --pid $sp --hwnd $h --out .\actions --assignment-id windows-Q7 --question Q7 --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '打开副本失败' }
$r = $job.run_dir
```

`focus` 只切前台。IBM 的 `StartClient()` 可能连接另一个进程。`probe` 返回 `target`、`connected`、`document` 和 `matched`。前后两次枚举中同名编辑器无法唯一对应时，`connected` 为空。只有 `matched=true` 才继续使用 IBM 接口。多个实例并存时，先处理相关弹窗，必要时在 IBM 实际连接的实例上另建副本。保留用户的其他文档。

需要隔离时，使用 `open 文件.sav --new-instance` 或 `launch --new-instance`，不要同时提供 `--pid` 或 `--hwnd`。`window maximize|minimize|restore` 接受 `--pid` 和 `--hwnd`。关闭指定文档还需 `window close --title '当前完整标题'`。遇到保存提示时检查 `closed` 和 `children`，命令不会代为丢弃更改。

## 读写单元格和变量属性

下面使用 `open` 返回的新窗口。`view` 切换真实视图，`cell`、`variable` 通过当前可见 SPSS 客户端的 Python 接口操作工作数据。`variables` 读取最近一次落盘的字典，尚未保存的修改用 `variable get` 读取。

```powershell
$sp = $job.editor.pid
$h = $job.editor.hwnd
.\spssq.cmd view data --pid $sp --hwnd $h
.\spssq.cmd variables --run-dir $r
.\spssq.cmd cell get group --row 1 --run-dir $r
.\spssq.cmd cell set group --row 1 --value 2 --run-dir $r
.\spssq.cmd view variables --pid $sp --hwnd $h
.\spssq.cmd variable get group --run-dir $r
.\spssq.cmd variable set group --field label --text '分组' --run-dir $r
.\spssq.cmd variable set group --field measure --text ordinal --run-dir $r
.\spssq.cmd save-data --run-dir $r
```

行号从 1 开始。数值使用 `--value 2`，数值型系统缺失用 `--value null`，字符串用 `--text`。`variable set` 快捷命令支持标签和测量级别，其他属性使用下表的 `table property`。编辑限于提交前且没有对话框的工作副本。`edit_state=dirty` 时用 `save-data` 另存到 `work\edited_<编号>.sav`。从原副本和已确认的编辑记录构造预期数据，再逐行、逐列和逐属性比对新文件。保存成功后更新绑定，原始文件保持不变。

### 区域与变量字典

`table`、`form`、`viewer`、`pivot`、`chart`、`syntax` 的结构化参数为 `--params` 的单个 JSON 对象，或 `--params-file` 指定的 UTF-8 JSON 文件。PowerShell 调用 `.cmd` 时优先用文件，数组嵌套用 `ConvertTo-Json -Depth 10`。除 `form` 按窗口定位外，其余五组均需 `--run-dir $r`。示例中的变量及索引按实际数据替换。

JSON 键必须唯一，嵌套对象也一样。重复的参数选项、非有限数、溢出或下溢为零的非零浮点数、孤立代理字符会在执行动作前报错。文件可带 UTF-8 BOM。

```powershell
$p = Join-Path $r 'read.json'
@{row=1; column=1; rows=2; columns=2} | ConvertTo-Json | Set-Content -Encoding UTF8 $p
.\spssq.cmd table read --run-dir $r --params-file $p --json
```

| `table` 动作 | JSON 参数示例 |
| --- | --- |
| `read` | `{"row":1,"column":1,"rows":2,"columns":2}` |
| `write` | `{"row":1,"column":2,"values":[[2],[1]]}` |
| `insert-rows` | `{"row":7,"values":[[7,1]]}`，插入空行时以 `"count":1` 替代 `values` |
| `delete-rows` | `{"row":7,"count":1}` |
| `insert-columns` | `{"column":3,"variables":[{"name":"score","format":"F10.2"},{"name":"memo","type":"string","width":40}]}` |
| `delete-columns` | `{"column":3,"count":1}`，至少保留一列 |
| `property` | `{"variable":"group","field":"values","value":[{"value":1,"label":"甲"},{"value":2,"label":"乙"}]}`，省略 `value` 即读取 |

数据行列从 1 开始。`values` 为逐行排列的矩形，写入不能超出边界。增删行列后按新位置重新定位。已保存且没有改动时，`table read`、属性读取和同值写入核对活动文档与文件后从 SAV 取值，避开 SPSS 27 的只读标脏问题。存在修改时经可见客户端核对实时表格。大表需要全表比对，注意内存占用。

| `field` | 值 |
| --- | --- |
| `name`、`label` | 变量名、变量标签 |
| `type`、`width`、`decimals`、`format` | `numeric` 或 `string`、宽度、小数位、兼容的 SPSS 格式如 `F9.2`、`A20`。创建时 `format` 与 `width`、`decimals` 二选一。 |
| `values`、`missing` | 值标签对象数组、缺失定义如 `[{"lo":7,"hi":9},99]`。传 `[]` 清空相应属性。 |
| `columns`、`align` | 数据视图列宽、`left` / `right` / `center` |
| `measure`、`role` | `nominal` / `ordinal` / `scale`，以及 `input` / `target` / `both` / `none` / `partition` / `split` |

类型转换要求先处理值标签和缺失定义，校验会阻止有损转换。字符串不接受 `scale`。支持设置日期格式，`table write` 暂不直接向日期变量写入数值。

## 通用菜单、对话框和列表

对自定义统计选项、附加图表或其他过程，先用 `menus` 查实际名称。以下命令与下一节的专用频率入口分开使用。

```powershell
.\spssq.cmd focus --pid $sp --hwnd $h
.\spssq.cmd menus --pid $sp --hwnd $h
.\spssq.cmd menu '分析(A)' '描述统计(E)' '频率(F)...' --pid $sp --hwnd $h --json
.\spssq.cmd windows --pid $sp --owner $h --json
```

取新窗口句柄 `$d`，调用 `form inspect --pid $sp --hwnd $d --json`。每个 `form` 动作都传目标 PID 和 HWND，写之前读一次 `controls`。菜单和普通点击可能返回 `performed=true, verified=false`，应通过新窗口、选项或输出证明效果。`form` 的参数按下表构造。

| 动作 | 参数 |
| --- | --- |
| `click`、`open-child` | 只取实时节点的 `path`、`name`、`role` 三个字段。`open-child` 还会核对子窗口归属。 |
| `toggle`、`input`、`select` | 上述三个字段再加 `value`，分别为布尔值、文本、零基索引或列表多选数组 `[0,1]`。空数组清空列表选中项。 |
| `transfer` | `source`、`target`、`button` 各传一个三字段对象，角色分别为 `list`、`list`、`push button`。先选中源项目，再点一次箭头并比较两端列表。 |
| `continue`、`reset`、`cancel`、`paste`、`ok` | 无参数或 `{"name":"原始按钮文字"}`，按可见按钮唯一匹配。 |

`form ok` 已点击确定时，直接查查看器及 `output snapshot`。低层动作只记全局日志，不更新专用频率对话框的提交状态。不要对同一分析重复执行 `dialog submit`。

## 标准频率主对话框和子对话框

```powershell
$sp = $job.editor.pid
$dlg = .\spssq.cmd dialog open frequencies --run-dir $r --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0) { throw '请核对是否有弹窗' }
.\spssq.cmd dialog set --variables group --run-dir $r
.\spssq.cmd dialog inspect --run-dir $r
$info = .\spssq.cmd popup inspect --pid $sp --hwnd $dlg.hwnd --json | ConvertFrom-Json
$btn = @($info.buttons | Where-Object { $_.name -eq '统计(S)...' })
if ($btn.Count -ne 1) { throw '请核对当前语言及按钮名称' }
$path = ConvertTo-Json -InputObject $btn[0].path -Compress
$opened = .\spssq.cmd control click --pid $sp --hwnd $dlg.hwnd --path $path --role 'push button' --name '统计(S)...' --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$opened.after.child) { throw '请先核对 windows，避免重复点击' }
$child = $opened.after.child.hwnd
.\spssq.cmd windows --pid $sp --owner $dlg.hwnd
.\spssq.cmd ui tree --pid $sp --hwnd $child
```

`dialog set` 先重置主对话框，再选变量。因此需要保留的子对话框设置应放在它之后。每次从当前 `ui tree` 读取目标节点的 `path`、`name`、`role`，路径用紧凑的 JSON 数组传入。操作只针对同一进程、窗口及父窗口链。写入需要目标在前台。

| `control` 动作 | 参数与回读 |
| --- | --- |
| `inspect` | 返回状态、文本或列表项目。 |
| `click` | 返回 `after.child`、`after.closed` 或控件状态。`verified=false` 提醒 Agent 核对预期效果。 |
| `toggle` | `--value true` 或 `false`，回读勾选状态。 |
| `input` | `--value 4` 等文本，回读可编辑文本框。 |
| `select` | `--value 0` 选择单个索引，多选列表可用 `--value '[0,1]'`。 |
| `open-child` | 只打开指定的子窗口并核对归属。 |

例如，在本机“频率 → 统计”子窗口里，按当前树查找“分割点”和“相等组”，确认控件唯一后再修改。下面的试验以取消结束，不会给标准频率表添加额外统计量。

```powershell
$tree = .\spssq.cmd ui tree --pid $sp --hwnd $child --json | ConvertFrom-Json
$box = @($tree | Where-Object { $_.role -eq 'check box' -and $_.name -eq '分割点(U)：' })
$text = @($tree | Where-Object { $_.role -eq 'text' -and $_.name -eq '相等组' })
if ($box.Count -ne 1 -or $text.Count -ne 1) { throw '请检查控件树' }
$bp = ConvertTo-Json -InputObject $box[0].path -Compress
$tp = ConvertTo-Json -InputObject $text[0].path -Compress
.\spssq.cmd control toggle --pid $sp --hwnd $child --path $bp --role 'check box' --name '分割点(U)：' --value true
.\spssq.cmd control input --pid $sp --hwnd $child --path $tp --role text --name '相等组' --value 4
$pop = .\spssq.cmd popup inspect --pid $sp --hwnd $child --json | ConvertFrom-Json
if ($pop.category -ne 'subdialog' -or $pop.window.owner -ne $dlg.hwnd) { throw '窗口归属或类型变化' }
.\spssq.cmd popup dismiss --pid $sp --hwnd $child --token $pop.token --button '取消'
```

`popup inspect` 返回标题、归属链、消息、按钮、分类及内容令牌。Agent 可根据分类选择处理策略。`dismiss` 只接受当前令牌和界面上唯一的取消、关闭或返回按钮，点击后确认窗口消失。对许可、覆盖、丢弃更改、发送报告和未知提示，先核实含义再决定。窗口变化需要重新读取。低层控件动作不写入运行目录，Agent 应记录调用前后的界面状态。

## 提交、截图与输出

回到主对话框后，确认 `ready`、选中变量和表格选项。若修改了数据，清单应引用 `save-data` 另存且核对过的版本。每次截图使用新目录。

```powershell
.\spssq.cmd dialog inspect --run-dir $r
$shot = .\spssq.cmd evidence capture --pid $sp --hwnd $dlg.hwnd --run-dir $r --assignment-id windows-Q7 --question Q7 --out .\shot-dialog --json | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $shot.binding.level -ne 'assignment_sav') { throw '请核实截图和数据版本' }
.\spssq.cmd dialog submit --run-dir $r
if ($LASTEXITCODE -ne 0) { throw '先查 checkpoint 和查看器，不要重复提交' }
.\spssq.cmd viewer list --run-dir $r --json
```

从本次列表中确认目标是可见的 `pivot`，把它的零基索引赋给 `$n`。通过进程和查看器名称核对窗口。`--index` 会选中该表，截图后核对内容和遮挡情况。

```powershell
$rows = .\spssq.cmd windows --pid $sp --json | ConvertFrom-Json
$viewer = @($rows | Where-Object { $_.kind -eq 'viewer' -and $_.title.Contains("[$($job.output)]") })
if ($viewer.Count -ne 1 -or $null -eq $n) { throw '请确认唯一查看器和表索引' }
.\spssq.cmd evidence capture --pid $sp --hwnd $viewer[0].hwnd --run-dir $r --assignment-id windows-Q7 --question Q7 --index $n --out .\shot-pivot --json
.\spssq.cmd evidence verify .\shot-pivot --assignment-id windows-Q7 --question Q7 --json
.\spssq.cmd output save --run-dir $r
.\spssq.cmd output export --run-dir $r
```

放弃提交时使用 `dialog cancel`。`output select <index>` 定位本次输出项，编号从 `output list` 读取。`output designate` 将本次可见查看器重新设为指定输出。两者均需 `--run-dir $r`。普通 `capture` 支持 `editor`、`dialog` 和 `viewer`，只保存临时画面。按题验收须保留 `evidence capture` 生成的 PNG 和 `evidence.json`。

运行目录保存 `run.json`、`items.json`、`results.json`、`Spssq_<编号>.spv`、`output.pdf` 和按需截图。当前结果核验限于标准频率表及统计摘要。额外透视表、图表和警告会阻止通过。若 SPSS 原生 PDF 丢失中文列名，保留 `work\native.pdf`，根据查看器实测表格重排 `output.pdf` 并嵌入中文字体。`pdf_method` 记录生成方式。查看原始版式用 SPV。

标准与通用写入先核对查看器及预期内容，再用独立回执绑定输出摘要。SPV 要核对目录、注释边界、成员 CRC 和文件稳定性，重开独立副本比对输出项和当前查看器，再检查原件与副本。PDF 在原生导出、必要的重排和最终发布各阶段记录并核对摘要。`checkpoint` 的 `published_files` 重新检查已交付文件，`intact=false` 时停止使用该文件。`pending_writes` 非空时，同一运行的标准与通用保存、PDF 导出和新快照全部暂停。保留 `work` 和运行记录，按[恢复指南](references/recovery.md)核验原操作，勿换命令重复写入。

## 通用查看器、透视表、图表和语法

数据保存后调用 `viewer list --run-dir $r` 查本次索引。对每次格式修改都先取值再回读。以下索引仅用于展示 JSON 结构。导出或保存接受未被占用的新文件绝对路径。

| 命令 | 操作和参数 |
| --- | --- |
| `viewer` | `list`、`inspect`，可按 `index` 查单项。`expand`、`collapse`、`show`、`hide` 使用 `index`。`rename`、`text`、`page-break`、`align` 使用 `index` 和 `value`。`header`、`footer`、`splitter`、`state` 使用 `value`。另支持 `insert`、`export`。 |
| `pivot` | `inspect`、`transpose`、`autofit` 使用 `index`。`title`、`caption`、`rotate-rows`、`rotate-columns` 再传 `value`。`get` 用 `{"index":8,"row":0,"column":0}`，`area` 默认 `data`，另有 `row_labels`、`column_labels`。`set` 加 `value`，`format` 加 `field` 和 `value`，例如 `"field":"background","value":"#E5EEF9"`。行列从 0 开始。 |
| `chart` | `inspect` 读类型、宽高与可编辑状态。`width`、`height`、`align` 使用 `index` 和 `value`。`xml` 返回原文与 `token`，`set-xml` 需要匹配的 `index`、`token` 和新 XML `value`。另支持 `insert`。 |
| 单项 `export` | `viewer`、`pivot` 或 `chart` 加 `export`，示例 `{"index":12,"file":"C:\\work\\group.png"}`。图表可导出 PNG 等图片，表格可导出 PDF 等文档。 |
| `syntax` | `list`、`new` 无参数，`open` 传 `file`。其余操作需最新的 `token`。`inspect`、`get` 读当前指定窗口，`set`、`append` 传文本 `value`，`replace` 另传从 0 起、左闭右开的 `start` 和 `end`。`save` 传新 `.sps` 绝对路径 `file`，仅保存 UTF-8 副本。`state` 改窗口状态，`close` 仅关闭未修改文档。无自动执行语法动作。 |

通用输出先用 `output snapshot --run-dir $r` 固定可读取的输出项，再调用 `output raw-save` 或 `output raw-export`。每次更改后重新取快照。SPV 会重开副本比对输出项，PDF 只检查可读取且至少一页。`validated=false` 表示还需 Agent 核验统计内容、图表和 PDF 中文版面。标准频率核验使用上一节的 `save` 和 `export`。

## 动作日志与断点处理

除 `history` 和静态 `run --check` 外，成功解析的动作在 `%LOCALAPPDATA%\spssq\actions.sqlite3` 记录调用时间、目标、参数摘要、状态、退出码和返回摘要。需跨进程追踪时提前指定 `--action-id`，可用 1 至 80 位字母、数字、短横线和下划线。`history --id ID`、`history --pid P` 或 `history --run-dir R --limit 20` 查询回执。只传窗口的动作按 PID 或 ID 查询。ID 本机唯一，重复使用会在操作前退出 4。`started` 或 `failed` 不代表未执行。`returned` 仍需查看动作本身的核验结果。

`checkpoint --run-dir $r --json` 离线读取最后动作、最近确认步骤、待核验写入、提交状态及交付状态。`status --run-dir $r` 对照当前桌面。一个运行目录对应一次分析，新的分析另用 `open` 建立副本。失败后保留目录和原窗口。

| 中断位置 | Agent 可调用的动作 |
| --- | --- |
| 已绑定副本，查看器尚未准备好 | `resume prepare` 核对创建回执。已创建的空窗口需确认身份后续命名，创建结果未知时停止。 |
| 已打开或手动关掉频率对话框 | `resume dialog` 读取当前窗口，清除不一致的选项记录。 |
| `edit_unknown` 或 `save_unknown` | `resume edit` 回读目标值或另存的 SAV，核验成功后更新进度。 |
| `submission_unknown` 或已收到表但未完成校验 | `resume submission` 只读取现有输出，逐项比对 SAV。 |
| `delivery.save` 或 `delivery.export` 为 `writing` | `resume save` 重开 SPV 副本，`resume export` 校验已有 PDF 或从已有原生导出完成排版。 |
| 通用输出写入中断 | `resume raw-save` 或 `resume raw-export` 查验同一快照对应的已有文件。 |
| 已保存的副本更换窗口 | `rebind --pid P --hwnd H --run-dir R` 核对实际文件、标题、修改标记、数据维度和查看器。必要时再 `resume prepare`。 |

上述 `resume` 均需 `--run-dir $r`。执行结果未知时不要重发提交或写入。若没有足够证据，状态保持待核验。`not_dispatched` 标记已确认未发出的请求，排除原因后可重试。进程已退出、文件被改动、窗口句柄已替换时，先保留现有文件并重新确认现场。

退出码 0 表示该动作成功，2 表示输入有误，3 表示环境不可用，4 表示窗口、绑定或操作状态需要核对，5 表示文件或结果核验失败。`--json` 输出单行 JSON，运行错误写到标准错误流。运行记录和诊断可能含文件路径、窗口标题、编辑值和截图。

## 在其他 Windows 电脑安装

解压源码包，安装 64 位 Python 3.12。后台计算另需带 `statisticspython3.bat` 的 IBM SPSS Statistics，GUI 控件操作还需要 Java Access Bridge。源码包不含 IBM 软件、许可和 Python 运行时。在解压目录运行以下命令。只离线处理文件时可跳过 `doctor`。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
.\spssq.cmd doctor
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

`spssq.cmd` 优先使用部署目录的 `runtime\tools\python.exe`，其次使用 `.venv`。通过本工具启动时，仅给新启动的 SPSS 进程启用 Java Access Bridge。已打开的客户端若读不到控件树，先保存文档，再通过 `launch` 或 `open` 启动。
