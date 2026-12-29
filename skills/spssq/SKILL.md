---
name: spssq
description: 用 spssq 处理 SPSS 作业、SAV 和 SPS 后台计算、异步回执、OMS 输出、SPV 生成、合并、拆分与解析。适用于频数、描述统计、交叉表、t 检验、方差分析、相关、回归、卡方、信度和主成分核验，可编辑表图，Windows SPSS 数据字典、对话框、查看器、语法编辑器、PDF、截图及中断恢复。
compatibility: spssq 0.6，Python 3.10+。后台计算需要 Windows IBM Statistics 和许可，原生界面另需交互桌面。实测中文 27.0.1.0 x64。
---

# 用 spssq 操作 SPSS

从当前技能目录定位示例和参数文件。先用 `spssq --help` 确认命令可用，缺少依赖时参考 [安装说明](README.md#离线快速开始)。把作业输出写到用户的工作目录，保留技能目录和原件。

Agent 负责理解题意、选择分析、编排单步动作和判定结果。每次调用 CLI 只做一个动作。先读用户要求，记下输入文件、题号、变量、缺失值定义、统计选项与交付格式。别默认每题都是频率分析。命令与参数示例见 [README.md](README.md)，实机证据与已知限制见 [compatibility.md](compatibility.md)。

## 先选执行方式

- 题目给 SAV 和分析要求，交付统计结果或 SPV 时，优先用 IBM 后台引擎。先核实数据字典和语法，保存可信的 UTF-8 SPS。用唯一 ID 调 `engine submit 文件.sps --sav 文件.sav --out 新目录 --action-id ID --json`。引擎使用独立工作副本，桌面未保存的数据需先核对另存。语法可操作本机文件和扩展，检查路径及副作用。
- 远程或耗时分析优先 `engine start`，参数同 `submit`，两者只选一个。查 `engine status --run-dir 目录`。状态 `running` 或 `supervisor_active=true` 时等原作业完成。`submitted_or_unknown` 时禁止重派，监护结束且有回执才用 `engine recover --run-dir 目录`。明确需要取消时用 `engine cancel`，确认 `cancelled`，不要按 PID 杀进程。`captured` 后用 `engine check` 验文件，再验数值。`unverified` 时查警告及原件。后台目录不用 GUI `resume`。
- 三种 t 检验、单因素方差分析、Pearson、带截距多元回归、卡方、信度、相关矩阵和主成分用 [stats](README.md#十项离线复算)。读对应示例 SPS，核实配对方向、组别顺序、整行缺失排除及模型选项。离线复算时 `validated=false`。需要核验导出时同时给 `--xml` 和 `--spv`，报告有效样本、统计量、自由度、显著性及未覆盖项。t 检验效应量只对照两份输出。主成分输出核验限双成分 Varimax。KMO 和 Bartlett 只说明数据对该分析的适用程度，不能单独证明量表有效。
- 整理多题交付时先对各原件逐一核验，再用 `spv outline` 看顶层组，按合并顺序从 0 编号，`spv edit` 写新文件或拆分目录。逐组复查题号、标题和成员。分组表头、脚注、五类新增图表见[示例](examples/charts/README.md)。直方图需另核图上分箱和频数。
- 标准频数用 `oxml frequencies output.xml --sav input.sav --variables group --spv output.spv`，换成题目变量。每变量一张频数条形图时加 `--bar-data` 核对柱高。其他过程先 `oxml inspect`，再按题意独立复算。表格核验与图面验收分开记录。
- 单个标准描述统计、二维交叉表、带截距一元回归分别选 `oxml descriptives`、`oxml crosstabs`、`oxml regression`。核对变量顺序、缺失规则和选项，参数见 [三方核验](README.md#对照-savoxml-和-spv)。交付 SPV 时加 `--spv`，检查 `spv_tables_verified`、`spv_checked` 和 `unverified`。实际模型超出支持范围时保留题目要求，另行复算，避免为了自动通过而简化模型。
- 已有可信数据需要制作可编辑 SPV 时，参考 [混合表](examples/mixed-table.json)、[图文示例](examples/report.json)、[折线](examples/line.json)或[散点](examples/scatter.json)，用 `spv write` 或 `spv chart`。标明数据与计算来源，不把示例数字当作真实计算结果。用 `spv inspect` 确定成员与索引，`spv table` 和 `spv series` 读回并比对。分类折线按标签核对，连续折线按实际横坐标核对。需要证明 IBM 可编辑性时，在干净的 GUI 运行目录上调用 `spv native 文件.spv --run-dir R --out 新目录 --edit-copy`，目检导出的 PNG。只交原件。
- 题目要求 GUI 过程、操作现有窗口或真实截图时，转入下方动作。离线与后台操作均无需启动交互桌面。

## 建立 GUI 工作现场

1. 在 Windows PowerShell 上定位 `spssq.cmd`，检查技能安装目录或 `$env:LOCALAPPDATA\spssq`。从其他机器操作时通过已连接的 Windows 工具执行，文件路径使用 Windows 上的实际路径。保持桌面解锁，避免并行写桌面。
2. 调用 `doctor --json`、`instances --json`、`windows --json`。有弹窗先读 `popup inspect --pid P --hwnd H`。只处理归属链指向目标的窗口。按 `pid` 和 `hwnd` 定位，切前台用 `focus`。连接 IBM 前用 `probe` 核实 `matched`、`document.path`、数据集和修改标记。前台进程可能与 IBM 所连的进程不同。
3. 按需 `open 文件.sav --new-instance --out 目录 --json`，或用 `--pid P --hwnd H` 指向已保存的编辑器。记录返回的 `run_dir`、`editor` 和 `output`。后续示例用 `R` 表示该目录。始终在工作副本编辑，保留源文件及其他窗口。已有断点先查现场，不另开副本覆盖进度。
4. 对可能改变数据或界面的动作，事先生成本机唯一的 `--action-id`，与题号及意图一起记录。可用 `[guid]::NewGuid().ToString('N')`。每次加 `--json`，分别读取标准输出、标准错误和退出码。`performed=true` 只证明已操作，`verified=false` 要另读界面或文档。相同 ID 会被拦截，勿换 ID 猜测重试。

## 根据题意选动作

- **数据与变量**　用 `variables --run-dir R` 读落盘字典。`table read` 核对矩形范围，`table write` 改值，`insert-rows`、`delete-rows`、`insert-columns`、`delete-columns` 变更结构。`table property` 省略 `value` 读取属性，写入后再查。数据行列从 1 开始。结构变化后重新定位变量。脏副本用 `save-data --run-dir R` 另存核对，确认 `edit_state=saved` 再分析。数据量较大时注意全表核对的内存成本。
- **标准频率表**　依次按需使用 `dialog open frequencies`、`dialog set --variables group`、`dialog inspect`，均附 `--run-dir R`。`set` 会重置对话框，子选项放在它之后。确认选中变量、`display_tables`、`ok_enabled` 和 `ready`。需要操作截图时在提交前调用 `capture selection --target dialog --run-dir R`。只提交一次 `dialog submit`。检查 `output list` 后分别 `output save`、`output export`。有附加统计量或图表时选择下面的通用路径。
- **其他分析或图表**　用 `menus` 查本机菜单，`menu` 逐级传实际标签。通过 `windows --owner H` 确认新窗口，再 `form inspect`。从本次返回的 `controls` 取 `path`、`name` 和 `role`。用 `form select` 选择列表中的零基索引，`form transfer` 指明源、目标、箭头并检查移入结果。用 `open-child` 打开子窗，确认 owner 后 `toggle`、`input`、`continue`，回到父窗重读。只调用一次 `form ok` 或 `form paste`。通用动作不更新专用频率提交状态，切勿再用 `dialog submit`。
- **输出文档**　先 `viewer list`，按本次索引和类型 `inspect`。用 `pivot get` 核对单元格，透视表行列从 0 开始。改样式优先 `pivot format`，保留原始统计数值。图表用 `chart inspect`、`chart export`。修改 XML 前重新读取 `chart xml` 的令牌。编辑后重读，调用 `output snapshot` 再按需 `output raw-save`、`output raw-export`。这条路径始终标记 `validated=false`，需由 Agent 单独核验分析和版面。
- **语法**　通过 `syntax list` 或 `syntax new` 确认唯一的可见指定文档。`get`、`set`、`append`、`replace`、`save` 携带当前 token。写后读新 token。`save` 生成独立 UTF-8 `.sps` 副本，保留原窗口的修改标志。保存语法不等于运行语法。

## 出错时先分辨是否已经执行

| 观察结果 | 下一步 |
| --- | --- |
| 退出 2 或 3 | 查参数、输入路径、安装、会话和 JAB。调用 `--help` 或 `doctor` 后再决定。 |
| 退出 4、超时、连接丢失 | 查 `history --id ID`、`checkpoint --run-dir R` 和 `windows`。`started` 或 `failed` 都可能已产生副作用。只有 `not_dispatched` 或独立证据证明未执行时，才在排除原因后发起新动作。 |
| 退出 5 | 保留 SAV、SPV、PDF、快照和日志。对照原始输出定位差异，不重跑覆盖证据。 |
| 弹窗 | 核对 `category`、`owners`、`messages`、`complete` 和按钮。明确可取消时用当前 `token` 和唯一按钮执行 `popup dismiss`。内容变化重新读。未知、覆盖、丢弃、许可及报告发送提示保留现场，涉及用户决策时询问。 |
| 工作副本未保存且查看器切换 | 核实文件和窗口，使用 `output designate --run-dir R` 重新指定原查看器。基线不符时停下。 |
| 窗口句柄变化 | 仅对同一已保存副本核对 `probe` 后 `rebind --pid P --hwnd H --run-dir R`。未保存数据或原输出已丢失时不要声称恢复。 |

`resume` 后跟一个动作及 `--run-dir R`。未准备好查看器用 `prepare`，对话框状态变化用 `dialog`，编辑或另存未知用 `edit`，提交未知用 `submission`，交付中断用 `save`、`export`、`raw-save` 或 `raw-export`。通用控件、语法与格式操作中断时，通过对应的 `inspect`、`get`、实际文件和界面逐项核验。证据不足就保留未知状态，不再点击确定。

## 交付验收

1. 对照原 SAV 和题意核实有效个案数、用户缺失与系统缺失、变量标签、类别映射、筛选、拆分和加权。状态栏没有提示仍可能存在未核实的设置。
2. 标准频率检查 `results.json`、原表及 `delivery`。用频数除以总数和有效数分别核算百分比与有效百分比，核对累计值与舍入。示例原始数据为 6 行、有效 5、缺失 1，类别 1 和 2 各 2 和 3 人。改动数据后重新计算。
3. 通用输出核对过程、变量、表头、图例和关键数值，检查警告。SPV 副本重开只核对可读取的输出项。PDF 要渲染检查中文、分页和截断。区分原生导出与依据查看器重排的报告。
4. 仅交付要求的文件和核验说明。列出文件路径、实际完成的动作、未核实项及可用断点。运行日志和截图可能包含原始数据，避免把整个工作目录作为作业附件。
