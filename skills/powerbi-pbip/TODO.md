# powerbi-pbip 待办

先读 [GOAL.md](GOAL.md)。**01–16 的 56 个子项均已完成。** 新任务按用户要求或已复现的问题补充验收条件，完成后记录结果与限制。制作报表从[技能入口](SKILL.md)开始，维护时参照[回归命令](#commands)。

| 优先级 | 工作项 | 完成这一阶段要证明什么 |
| --- | --- | --- |
| P0 | [01–02 重建与回滚](#p0) | 同名重建、异常和重试均不会丢失用户文件 |
| P1 | [03–06 工程与输入检查](#p1-check) | 能定位缺页、少图、错绑、越界和脏数据 |
| P1 | [07–09 逐项验收](#p1-accept) | 结论对应本次交付文件，且能说明哪些要求还没验证 |
| P1 | [10–11 运行与差异](#p1-run) | 在新目录跑通一轮，遇错中止，无需人工拼接历史结果 |
| P2 | [12–16 复算、返修、取证与交付](#p2) | 换目录后能复验，修改有边界，交付物及限制清楚 |

**记录规则**　只勾选有证据的子项。完成一项，在文末[进度记录](#progress)写下命令、结果和剩余风险。涉及桌面行为时分别报告本地测试、Windows 实测和人工检查。既往成功记录仅供对照。以下未勾选项均为计划，文末[回归命令](#commands)可在当前版本使用。

<a id="p0"></a>
## P0 · 保护原件与手工修改

### 01 安全重建同名工程

入口 [project.py](scripts/pbip/project.py) 的 `publish_validated()`、[publish.py](scripts/pbip/publish.py) 的 `publish()`、`_plan()`、`_apply()`，测试 [test_project.py](tests/test_project.py)。迁移与恢复见[安全重建](SKILL.md#rebuild)。

- [x] **01.1 先复现。** 用 `ProjectTest` 在 `Demo.v2` 中增加手工 `Custom.tmdl`、`page.json` 和 `visual.json`。基线重建后全部丢失，修复后原字节保留。
- [x] **01.2 记录文件归属。** 初次发布记录清单版本、项目名、生成文件的相对路径与 SHA-256。每个工程单独记录，排除清单自身、`.pbi` 缓存、手工文件、其他工程和已导出 PBIX。`--validate-only` 不创建清单或目录。
- [x] **01.3 写前生成变更列表。** 对照旧清单、当前磁盘与本轮暂存内容，逐文件判定新增、保留、替换、清理或冲突。所有冲突一次列出，包含相对路径、原因和可选处理方式。发现冲突时尚未替换任何文件。
- [x] **01.4 处理历史工程。** 无清单时允许写到空目录或无同名碰撞的目录。遇到已有同名工程、清单损坏、项目名不符或不支持的版本时，保留原目录并提示生成到新目录。禁止通过扫描把现有手工文件自动登记为生成物。
- [x] **01.5 限制清理范围。** 拒绝清单中越出工程的路径、重复路径及链接指向的外部文件。保留带点号、空格和中文的合法项目名。手工页被页面索引变更影响时，报告冲突，防止文件虽在但页面入口消失。

| 上轮清单 | 当前磁盘 | 本轮计划 | 验收结果 |
| --- | --- | --- | --- |
| 无该文件 | 已有手工文件 | 不生成该路径 | 保留原字节，不接管 |
| 无该文件 | 已有手工文件 | 生成同路径 | 停止，列出冲突 |
| 有记录 | 与记录一致 | 删除或更新 | 只清理或替换已登记文件 |
| 有记录 | 用户已修改 | 删除或覆盖 | 停止，保留整个上版 |
| 有记录 | 文件缺失 | 本轮仍要求该文件 | 报告缺失，先确认恢复方式，避免静默撤销手工删除 |
| 有记录 | 文件缺失 | 本轮也已移除 | 清除过期记录，其他文件不变 |

### 02 发布失败、回滚与重试

依赖 01 的清单格式。复用 `ProjectTest.snapshot()` 与现有模拟入口锁定测试。每个失败点从同一份完好工程的独立副本开始。

- [x] **02.1 正常重建。** 删去一个生成视觉、一页和一张已解除关系的表。确认旧生成文件消失，手工文件、缓存、相邻工程保持原字节。下一轮清单只包含本轮拥有的文件。
- [x] **02.2 故障注入。** 分别在备份旧文件、写入新表、替换 `.pbip`、发布清单时模拟文件锁或写入异常。每次返回失败，原工程与旧清单逐文件一致，无半成品冒充成功。
- [x] **02.3 回滚也失败。** 模拟恢复原件时再次出错，保留可找回原件的备份目录，错误信息给出路径和未恢复文件。验证再次运行不会清除该备份。
- [x] **02.4 中断与并发。** 同一目录同一项目同时启动两次，验证不会混用两轮产物。模拟上次强制退出后遗留的暂存和备份，下一轮能辨认并安全停止或恢复。不同项目仍能独立构建。

**完成判据**　01 的决策表逐行有测试。执行文末本地回归，证明正常清理、异常恢复和手工修改保护同时成立。历史工程的迁移方式写进使用说明。

<a id="p1-check"></a>
## P1 · 工程与输入检查

### 03 对照原始规格独立回读 PBIP

入口 [check.py](scripts/check.py) 的 `check()`、[readback.py](scripts/pbip/readback.py)、[tmdl_reader.py](scripts/pbip/tmdl_reader.py) 和 [spec.py](scripts/pbip/spec.py) 的 `_load_spec()`。保留无 spec 的基础检查，另加带 spec 的完整性核对。回读必须解析磁盘文件，不能调用生成器重画一份作为唯一预期。

- [x] **03.1 入口链路。** 解析 `.pbip` 的 `artifacts[].report.path`，沿 `definition.pbir` 的 `datasetReference.byPath.path` 找到语义模型，检查 `definition.pbism`、`model.tmdl` 和报表定义。文件存在但内容为空、指向其他同名工程或目标缺失均给出定位。
- [x] **03.2 页面清单。** 对照 `pageOrder`、`activePageName`、目录名、`page.json.name`、显示名称和画布大小。报告重复、缺失、额外、孤立页面及顺序差异。兼容 v1 单表默认 `p1` 和 v2 多页结构。
- [x] **03.3 视觉清单。** 按 `页名/视觉名` 对照类型、顺序、位置、标题、筛选、轴和投影。明确区分缺失与额外对象，额外对象只报告不删除。没有标题要求的分隔线和文本框不得误报。
- [x] **03.4 模型回读。** 核对生成器支持的 TMDL 表、列类型、主键、分区、计算列、度量值、关系端点及活动状态。覆盖多行 DAX、带引号的名称和自定义 M。无法解析的部分列出路径和待验原因。
- [x] **03.5 反例。** 每轮只改变下表一处，用独立临时副本执行。错误必须返回非零，消息包含对象位置和实际差异。原始三套样例作为通过对照。

| 样例 | 单一变更 | 应报告 |
| --- | --- | --- |
| 销售 | 只把 `SalesDemo.pbip` 写成 `{}` | 缺报表入口引用 |
| 销售 | 只把 `SalesDemo.Report/definition.pbir` 写成 `{}` | 缺模型引用 |
| 销售 | 删除 `p1/c1` | 期望 8 个、实有 7 个，定位缺失卡片 |
| 销售 | 删掉 `c1` 又新增 `c9` | 数量仍为 8，分别列出缺失与多余对象 |
| 多表 | 将 `rel_date` 改成非活动关系 | 指出关系名和活动状态差异 |
| 财务 | 改写资产负债率公式，名称不变 | 指出 `Fin[资产负债率]` 定义变化，业务结果另用 09 验证 |

### 04 识别真实字段绑定与缺失角色

入口 [visuals.py](scripts/pbip/visuals.py) 的 `missing_role()` 和 [bindings.py](scripts/pbip/bindings.py) 的 `read_bindings()`。PBIP 与 PBIX 共用 [readback.py](scripts/pbip/readback.py) 的 `check_bindings()`。回归见 [test_visuals.py](tests/test_visuals.py)、[test_pbix.py](tests/test_pbix.py) 与 [test_readback.py](tests/test_readback.py)。

- [x] **04.1 分开解析名称和实际绑定。** 每个投影输出页、视觉、角色、序号、实体、字段种类、字段名、聚合函数、`active`、`queryRef` 和 `nativeQueryRef`。未知表达式保留原始位置，标为待解析。
- [x] **04.2 防止别名掩盖错绑。** 在销售产物 `p1/c1` 只把 `Measure.Property` 改成 `销量合计`，保留 `Sales.销售额合计`。与原 spec 比较必须报错。只改 `_qrefs` 且底层字段正确的合法别名仍可用。
- [x] **04.3 最小角色组合。** 区分允许角色和必需角色。先覆盖示例用到的卡片、柱形、折线、表、矩阵、切片器。`p1/v1` 只留月份分类时指出缺数值；`p1/v5` 三列投影必须全部 `active: true`。文本框和形状允许无字段。
- [x] **04.4 验证聚合和顺序。** 对调明细列、将 `Sum` 换成 `Average`、把多表 `v_month` 的年和月对调，逐一报告。已有跨页同名、切片器纯列及 `agg: none` 用例保持通过。

### 05 布局预检与人工复核边界

入口 [layout.py](scripts/pbip/layout.py) 的 `check_layout()`。生成校验使用待写入的视觉节点，工程和 PBIX 回读使用实际文件。例外和警告规则见[布局预检](references/spec-reference.md#layout)，回归见 [test_layout.py](tests/test_layout.py)。

- [x] **05.1 边界。** 以实际页宽高和视觉矩形求交。1280 宽画布上 `x=3000` 的卡片报错，`x=1200,w=200` 部分越界警告，右边缘恰为 1280 通过。补负坐标、默认尺寸和非默认页大小。
- [x] **05.2 遮挡。** 两张普通卡片完全重合应定位双方，部分覆盖提示交叠范围。只接触边缘不报警。背景、分隔线和用户明确允许的叠放单独处理，不能屏蔽同页其他冲突。
- [x] **05.3 文字风险。** 对经典卡片长标题、重复类别标签、表列宽不足和可确定的低对比度给出风险与调整建议。抽查财务 `p1/c3` 和销售 `p1/v5`。字号估算不得充当 Desktop 显示通过的证据。

### 06 普通业务列的数据质量

入口 [quality.py](scripts/pbip/quality.py) 的 `check_data()`、[relationships.py](scripts/pbip/relationships.py) 的 `csv_rows()`、[model.py](scripts/pbip/model.py) 的 `row_objects()` 和 `validation._table()`。回归见 [test_validation.py](tests/test_validation.py) 和 [test_model.py](tests/test_model.py)。

- [x] **06.1 类型。** 检查可明确判定的非法数值、非有限数、整数小数部分及越界、非法日期和布尔值。保留文本前导零。区域格式有多种解释时提示实际刷新确认。
- [x] **06.2 缺失与约束。** 区分空字符串、空值、零和 `false`。全空列与空表给出提示。按声明核对非空、唯一、范围和期间连续性，普通业务列允许合理重复，不套用主键规则。
- [x] **06.3 定位。** 将销售 CSV 第一条记录的 `125.9` 改为 `not-a-number`，应指出 `Sales[销售额]`、CSV 第 2 行和期望类型。内联字典、首行表头数组各做一次同类反例。错误过多时给总数及有限样本。
- [x] **06.4 边界。** 自定义 M 和计算列列明尚未执行的检查。用列映射写反的 M 在 Windows 复验，要求刷新停止并保留表名、缺失列名和诊断路径。未执行刷新时不能标记数据正确。

<a id="p1-accept"></a>
## P1 · 逐项验收最终交付文件

### 07 把用户要求对应到实际检查

入口 [verify.py](scripts/pbip/verify.py)、[requirements.py](scripts/pbip/requirements.py)、[多表需求表](examples/multitable/checks.json)。[销售检查文件](examples/sales/checks.json)在原有 DAX 查询之外增加明细绑定和页面读数。

- [x] **07.1 需求表。** 每条有唯一编号、原文、是否必验、目标对象、操作前提、预期和证据类型。把“切换类别后两张卡片联动”拆为切片器绑定、销售额变化、数量变化、清除恢复。检查编号重复、未知对象及空预期。
- [x] **07.2 分开记结果。** 逐项记录通过、失败、未执行、需人工确认，注明实际值、预期值和证据路径。DAX 筛选正确只能证明模型计算，页面操作需另验。缺失证据保留为未验证。
- [x] **07.3 汇总。** 每条必验要求至少关联一项检查，任何必验失败或待验时不得输出全部通过。生成待补证据列表，跳转到对应页或查询。

**验收**　用 09 的多表样例只跑 DAX，交互仍待验。补齐实际操作记录后才可通过。删去清除筛选的结果，应重新变为待验。

### 08 将验收记录绑定到文件，支持离线复判

入口 [verify.py](scripts/pbip/verify.py)、[fingerprints.py](scripts/pbip/fingerprints.py)、[query.ps1](scripts/pbip/query.ps1)、[test_verify.py](tests/test_verify.py)。[离线复判](references/export-pipeline.md#recheck)使用已保存的结果，不启动 Desktop。

- [x] **08.1 文件身份。** 保存报告版本、PBIX 和检查文件的 SHA-256、大小、采集时间、Desktop 版本及是否刷新。随包带有 spec 或 CSV 时单独记录。查询前后复核 PBIX，文件变化则作废这次采集。
- [x] **08.2 原始结果。** 逐查询保留 DAX、列、返回行、顺序、空值、预期和容差。错误保留失败步骤与可公开的诊断，不在报告中写凭据。保留原有 `source`、`passed` 和 `checks` 的读取兼容性。
- [x] **08.3 独立复判。** 从原始返回行重新比较，忽略历史通过标记。区分不匹配、缺项、指纹过期和证据不足。重命名同一文件允许复判，同名替换文件必须失效。

**验收**　单独替换 PBIX、修改检查预期、删一行数据、只改 `passed`，四轮分别复判。旧报告缺少指纹时明确提示需要重新采集。摘要只用于关联文件，不证明证据来源可信。

### 09 为三个示例补齐可复跑的验收数据

入口 [财务](examples/finance/spec.json)、[销售](examples/sales/spec.json)、[多表](examples/multitable/spec.json)。用 CSV 独立复算预期，再验证 Desktop 导出的 PBIX。每个工程使用独立目录，关闭重开后先查缓存。

- [x] **09.1 财务。** 新增 `examples/finance/checks.json`。核对 5 个年份、营收合计 192.92、净利合计 9.53、整体净利率 `9.53/192.92`。资产负债率用最新期 2024 年 `(120.35-41.72)/120.35`，显示 65.33%。再筛早一年，独立核对最新期是否随筛选改变。
- [x] **09.2 销售。** 复用现有 `checks.json`，核对 72 行、销售额 5966.1、销量 1813。检查 `p1/v5` 三列均启用，实际显示旗舰 A、标准 B、入门 C 三行，销量分别 849、593、371，合计 1813。
- [x] **09.3 多表。** 新增 `examples/multitable/checks.json`。核对 36 笔订单、365 天、订单日期漏配 0。按下表单独执行 DAX，再操作 `p1/sl_category`，逐次记录 `p1/c_total` 和 `p1/c_qty`。每次切换前清除其他筛选。实测见 07 进度记录。
- [x] **09.4 反例。** 财务换成全期负债率、销售禁用一列、多表移除日期关系，各自至少一项验收应失败。保留正确版本的通过对照，定位具体检查编号。

| `产品表[类别]` 操作 | 销售额 | 数量 |
| --- | ---: | ---: |
| 初始无筛选 | 78,460 | 351 |
| 单选旗舰 | 27,460 | 120 |
| 单选标准 | 51,000 | 231 |
| 清除选择 | 78,460 | 351 |

**验收**　分别报告 5、8、8 个视觉的结构结果、三份 PBIX 的 DAX 结果、页面检查与交互记录。列出尚缺证据的项。

<a id="p1-run"></a>
## P1 · 运行与差异

### 10 统一运行入口与失败处理

入口 [cli.py](scripts/pbip/cli.py)、[pipeline.py](scripts/pbip/pipeline.py)、[desktop.py](scripts/pbip/desktop.py)、[desktop.ps1](scripts/pbip/desktop.ps1)。保留现有独立子命令，新增串联调用时复用相同实现。

- [x] **10.1 环境自检。** 离线检查 Python、源文件和输出位置。请求导出或验证时再检查 Windows 交互会话、PowerShell 7、Desktop 路径及查询组件。指出缺少哪项、影响哪一步，避免启动多余实例。
- [x] **10.2 串联。** 为每轮创建独立输出位置，执行严格校验、生成、03 回读、Desktop 首次刷新导出、关闭重开、08 验证、07 汇总。仅生成时将未请求的阶段标明为未执行。首次刷新沿用已有重试条件。
- [x] **10.3 失败定位。** 保存阶段名、起止时间、输入输出和退出原因。遇到错误停止后续依赖步骤。重试时只复用指纹匹配的输入，保留失败证据。仅关闭本轮启动的进程。

**验收**　分别模拟缺 CSV、无 Desktop、刷新失败、已有同名 PBIX 和 DAX 不符。所有失败均能定位并保留原件。旧目录放一份通过报告，下一轮失败时不可引用它作结论。

### 11 结构化检查和两版差异

入口 [pbix.py](scripts/pbip/pbix.py) 的 `inspect_pbix()` 和 03 的工程回读结果。保留现有文本检查方式。

- [x] **11.1 统一标识。** 对 PBIP 和 PBIX 分别输出带版本的 JSON。按项目、页内部名、视觉内部名、角色和序号定位。不能读取的模型定义标明原因，区分空集合与未知内容。
- [x] **11.2 差异分类。** 分列新增、删除、改动。先比较标题、字段、聚合、顺序、筛选、位置、排序和轴范围。保留数组语义顺序，分开展示生成标识变化与业务变化。
- [x] **11.3 约束修改面。** 允许声明预期变化路径。返修前后对比时，其他页、其他视觉或模型出现未预期变化就需要复核。模型二进制变化不能直接推断业务计算变化。

**验收**　对同一工程跑两次、仅改销售 `p1/c1` 标题、再额外换绑字段，分别得到无业务变化、单处变化和额外变化三种结论。跨页同名视觉定位正确。

<a id="p2"></a>
## P2 · 复算、返修、取证与交付

### 12 离线复算常用业务指标

入口 [recalc.py](scripts/pbip/recalc.py)、[复算方案和口径](references/data-integrity.md#recalc)、[回归测试](tests/test_recalc.py)。以原始 CSV 和内联行独立计算，避免从待测 DAX 结果反推预期。

- [x] **12.1 基础计算。** 支持行数、去重、分组求和、数量乘单价、比率和取最新期。规定空值、零分母、金额精度和期间并列时的处理。
- [x] **12.2 关系覆盖。** 按声明的键核对关联前后行数、金额、未匹配及重复样本。对不支持的自定义 M、复杂筛选或多路径明确列为待验。
- [x] **12.3 偏差定位。** 输出分组、原始行号和差额。将日期表替换为每月首日的临时副本，定位漏配 35 笔、金额 76,180，切回完整日历则归零。

**验收**　独立复现 09 三例，故意改一笔订单后定位到具体行。离线复算和 Desktop 结果分开记录。

### 13 只修改指定对象

入口 [pbix.py](scripts/pbip/pbix.py) 的 `patch_pbix()`、`patch_titles()` 和 11 的差异结果。原生 PBIX 继续走 Desktop 另存副本。

- [x] **13.1 变更预览。** `patch` 和 `title` 的 `--preview` 展示页、视觉、属性路径和新旧值，`expect` 及 `--expect-sha256` 核对前提。重名歧义、无匹配、前提不符或目标路径冲突在启动 Desktop 前停止。
- [x] **13.2 修改与复核。** [返修规则](scripts/pbip/repair.py) 支持标题、字号、位置、排序和轴范围。重开并比对预期定义与资源，保留未知属性、手工视觉和其他页。见[回归测试](tests/test_repair.py)。
- [x] **13.3 撤回。** 命令行保留原文件，使用新的成品和变更记录路径。可用 `--checks` 在发布前验收，失败不发布。模型修改单走 [活模型流程](references/modeling-mcp.md)，另验 DAX。

**验收**　两页都放 `c1`，仅改 `p1/c1`。第二页和未指定属性保持原值，重复执行相同修改得到无变化结果，最终文件通过 08。

### 14 按页面与操作状态取证

入口 [页面取证](references/export-pipeline.md#pages)、[页面与状态](scripts/pbip/pages.py)、[采集端](scripts/pbip/page_driver.py)。用 PBIR 内部名标识页面，记录当前文件和选择状态。

- [x] **14.1 页面枚举。** 对照页清单记录可见页、隐藏页和缺失页。每张图关联文件指纹、页名、操作、时间、尺寸及采集方式。隐藏页按需求决定是否验收。
- [x] **14.2 画面有效性。** 验证截图可读、对应正确页面且未被弹窗遮挡。黑屏、灰色空壳、重复页或仍在加载时标为取证失败，保留诊断。文字裁切、对比度和可读性另做人工检查。
- [x] **14.3 交互序列。** 对 09 切片器逐状态记录截图和实际显示值。清除筛选后复验初始值，不把测试选择写回交付文件。

**验收**　用缺页、错误页面、纯色图片做反例。截图缺失时保留已通过的 DAX 结论，展示与交互维持待验。

### 15 交付包与换目录复验

入口 08 的指纹报告、10 的运行结果、[spec.py](scripts/pbip/spec.py) 的相对数据路径处理和 01 的归属清单。

- [x] **15.1 内容清单。** `pack` 按指定用途收取 PBIX、PBIP、规格、显式许可的 CSV、采集报告、操作记录和截图，附清单与说明。排除 `.pbi`、工作目录、已知凭据文件和无关日志。明文赋值检测有限，分发内容仍需人工确认。
- [x] **15.2 跨机路径。** `--local` 仅在新副本迁移符合规格的 CSV 根目录。列出手工工程的 `File.Contents` 和待配置的外部源，保留原件。跨机刷新、另存后重新验收。
- [x] **15.3 解包复查。** `unpack` 和 `audit` 核对路径、重复名称、字节数、SHA-256 和实际证据。已在含中文、空格、点号的目录实测原包复判、工程回读和 Windows 刷新。见[跨机交付](references/export-pipeline.md#delivery)。

**验收**　原目录不可用时仍可复判随包证据。缺一份 CSV 时明确指出哪些表无法刷新，替换 PBIX 后旧报告失效。

### 16 收敛技能入口与能力说明

入口 [SKILL.md](SKILL.md)、[AGENTS.md](AGENTS.md)、[规格参考](references/spec-reference.md)。每项能力实现后同步对应说明，不提前在快速上手中使用计划命令。

- [x] **16.1 任务选择。** 区分从零生成、已有 PBIP 返修、PBIX 外观调整、活模型修改、只读验收和跨机交付。逐项标明输入、输出、平台、原件保护与排错入口。
- [x] **16.2 最小案例。** 从空目录执行[销售示例](SKILL.md#quickstart)和错用财务规格的反例。核对命令、路径、退出码、文件名及工程内容未变。
- [x] **16.3 边界复核。** 总帮助列出全部子命令。[文档测试](tests/test_documentation.py)检查命令选项、本地链接、别名映射和可执行示例。[验收说明](SKILL.md#readback)区分静态检查、运行读数与人工复核。

**验收**　逐个确认入口链接有效，文档中的可执行步骤可复跑。未完成能力只出现在待办中。

<a id="commands"></a>
## 回归命令

在仓库根目录运行。首次使用空输出目录，第二轮原样重复三条 `gen` 验证同目录重建。已手改或缺清单时换新目录并同步调整 `check.py` 的路径。

```sh
python3 -B -m unittest discover -s tests
python3 -B scripts/check_reject.py
python3 -B scripts/pbipgen.py gen examples/finance/spec.json --strict --out build/finance
python3 -B scripts/pbipgen.py gen examples/sales/spec.json --strict --out build/sales
python3 -B scripts/pbipgen.py gen examples/multitable/spec.json --strict --out build/multitable
python3 -B scripts/check.py
python3 -B scripts/check.py build/multitable/MultiTableDemo
python3 -B scripts/check.py build/finance/FinanceDemo --strict --spec examples/finance/spec.json
python3 -B scripts/check.py build/sales/SalesDemo.pbip --strict --spec examples/sales/spec.json --bindings
python3 -B scripts/check.py build/multitable/MultiTableDemo --strict --spec examples/multitable/spec.json
python3 -B scripts/pbipgen.py inspect build/sales/SalesDemo.pbip --json --spec examples/sales/spec.json
python3 -B scripts/pbipgen.py diff build/sales/SalesDemo.pbip build/sales/SalesDemo.pbip
python3 -B scripts/pbipgen.py recalc examples/finance/spec.json examples/finance/recalc.json --checks examples/finance/checks.json
python3 -B scripts/pbipgen.py recalc examples/sales/spec.json examples/sales/recalc.json --checks examples/sales/checks.json
python3 -B scripts/pbipgen.py recalc examples/multitable/spec.json examples/multitable/recalc.json --checks examples/multitable/checks.json
```

Windows 交互桌面另跑以下检查。先在 Windows 按上面的销售命令生成全新工程，确保没有同名 PBIX 或历史报告。仅在信任数据源时刷新。各步成功后再继续，正反例详见[复跑说明](references/export-pipeline.md#examples)。

```powershell
pwsh -NoProfile -MTA -File tests/test_refresh.ps1
pwsh -NoProfile -MTA -File tests/test_save_as.ps1
pwsh -NoProfile -MTA -File scripts/pbip/desktop.ps1 build/sales/SalesDemo.pbip export
python -B scripts/pbipgen.py inspect build/sales/SalesDemo.pbix --spec examples/sales/spec.json
pwsh -NoProfile -MTA -File tests/observe_examples.ps1 build/sales/SalesDemo.pbix
python -B scripts/pbipgen.py verify build/sales/SalesDemo.pbix examples/sales/checks.json --observations build/sales/observations.json --report build/sales/verify.json
python -B scripts/pbipgen.py recheck build/sales/SalesDemo.pbix examples/sales/checks.json build/sales/verify.json --observations build/sales/observations.json
```

<a id="progress"></a>
## 进度记录

### 2026-12-29 · P2 16 完成

- `python3 -B scripts/pbipgen.py --help` 列出 13 个命令。5 项文档测试核对各命令帮助、示例参数、本地文件与锚点、字段角色、视觉类型和聚合别名。规格参考的双表内联示例可独立生成 `T1.pbip` 并严格回读 1 个视觉。
- 销售快速上手在临时空目录生成并回读 8 个视觉，使用销售规格检查通过，故意改用财务规格后报项目名不符。三条命令退出码依次为 0、0、1，两次检查前后文件内容一致。
- `python3 -B -m unittest discover -s tests` 在 Python 3.10、3.14 各通过 246 项。`check_reject.py` 拦截 5 个反例。三套示例各生成两轮，基础检查、严格回读共 21 个视觉、三组 `recalc` 及销售 `inspect`、同版 `diff` 通过。本轮只核对 Windows 示例的本项目命令选项，未启动 Desktop，也未重新验证第三方工具。

### 2026-12-29 · P2 15 完成

- Mac 打包多表工程，37 个文件另附清单。Windows 在 `接收 目录.1` 解包，原 PBIX 14 项离线复判通过。`刷新 副本.2` 的四份 CSV 绑定到接收目录，8 个视觉通过静态回读。中文 Desktop 2.155.756.0 首次加载报日期表循环引用，按既有规则重试一次成功，根因未定。
- 刷新后另存新 PBIX，实测切片器并重开查缓存。Windows 验收和 Mac 独立复判各 14 项通过。新文件配旧报告在 `fingerprint` 阶段返回 1。原包含四张截图，新文件仅采集 UIA 读数。本地记录见 `build/desktop-delivery-20261229/`。
- Python 3.10 和 3.14 各 241 项通过，含 `tests/test_delivery.py` 13 项。原目录移走、缺 CSV 定位受影响表、手工改指其他 CSV、额外文件、疑似凭据和链接等分支已覆盖。5 个反例拦截，三例分别严格生成两轮并回读共 21 个视觉。最终版复验原包通过。

### 2026-12-29 · P2 14 完成

- 中文 Desktop 2.155.756.0、普通权限、`pbidriver==0.3.1` 实测 `capture`。财务两页对应各自内部名，多表初始、旗舰、标准、清除读数分别为 78,460/351、27,460/120、51,000/231、78,460/351。两份原件 SHA-256 未变。复看六张缩略图，图表与选择相符，切片器仍可见编辑边框，未逐字核对布局。隐藏页仅用模拟页签测试。
- `run examples/multitable/spec.json --out run --checks examples/multitable/checks.json --page-plan examples/multitable/pages.json` 完成刷新、导出、取证、重开和复判。既有和新导出两份文件各 14 项通过。macOS `recheck` 均一致。移去副本的 `002.png` 后返回 1，3 项 DAX 和 3 项绑定通过，8 项交互需人工确认。实机证据在本地 `build/desktop-pages-20261229/`。
- Python 3.10、3.14 各 228 项通过，含缺页、错页、纯色、重复、遮挡、加载、错误选中和清除未恢复等反例。`check_reject.py` 拦截 5 例，三个工程两轮严格生成后 21 个视觉通过规格回读。未验证最小化、锁屏和其他 Desktop 版本。

### 2026-12-29 · P2 14 普通桌面遮挡实验

- 使用 `pbidriver` 0.3.1 和中文 Desktop 2.155.756.0，在同一实例内两轮完全遮住多表样例。初始、旗舰、标准、清除共 8 张图和读数与既有 UIA 记录相符。两轮采集共 2,922 次采样，前台切换、遮挡失效、光标位置变化均为 0。未统计启动和关闭，未测最小化。证据在本地 `build/pbidriver-cover-20261229/`。
- 普通用户启动成功，管理员启动时未见调试端口。`--clean` 仍可能保留切片器编辑框。点「不保存」时驱动报目标已关闭，需独立核对进程退出和文件指纹。此记录仅覆盖正式接入前的单页实验。

### 2026-12-29 · P2 13 完成

- 两页同名 `c1` 只改 `p1/c1`，另页、手工视觉和嵌套格式保留。重复应用相同值生成字节一致的副本。模拟 Desktop 额外改页、改属性、漏图片、验收不符，及输出被其他进程抢先创建，均未发布错误结果。模拟 DAX 采集报告只对新文件复判通过。
- 用 12 月 23 日两份实机归档复核，报表仅 `p1/c1` 标题变化，模型字节也有变化。用 09 销售正例生成无变化副本，原件与副本 SHA-256 一致，08 离线复判 7 项通过。本轮未启动 Windows，实际改动后的新版 Desktop 往返仍待下一次实机复验。证据见本地 `build/offline-repair-20261229/`。
- Python 3.10、3.14 各通过 215 项测试，5 个反例全部按预期拦截。三套示例严格生成两轮、基础与规格回读共 21 个视觉，销售结构检查与自身差异、三例离线复算通过。

### 2026-12-29 · P2 12 完成

- 通过 `recalc --checks --pbix --capture` 核对 09 留存的 6 份 PBIX 和原始读数。正例 8 组全部吻合。财务反例的最新负债率为 61.85%，源表为 65.33%。多表反例一月误计为全年 78,460，源表第 30 行为 5,320。销售反例数据正确，`inspect --spec` 单独拦截 `p1/v5` 第三列未激活。本轮未启动 Desktop 或查看页面。
- `--baseline` 对照订单 O029 调量且换行的副本，定位原第 30 行和新第 2 行，增加 380。仅留月初日期时漏配 35 笔、76,180，恢复逐日日历后漏配归零。报告及复跑说明见本地 `build/offline-recalc-20261228/`。
- Python 3.10 和 3.14 各通过 205 项，含 16 项复算测试。5 个反例均拦截。三例两轮严格生成、基础及带规格回读共 21 个视觉通过。复算保留原始行，需容纳输入表和诊断结果，未做超大数据量测试。

### 2026-12-28 · P1 11 完成

- `inspect --json` 统一输出 PBIP 和 PBIX 的页面、视觉、绑定和模型状态。`diff` 默认预期零变化，`--expect` 按完整路径核对，详情见[两版差异](references/export-pipeline.md#diff)。
- Python 3.10 和 3.14 各通过 189 项，含 [12 项结构检查与差异测试](tests/test_inspection.py)。独立重建仅生成标识变化，单改 `p1/c1` 标题命中一处，保留别名但改字段、跨页同名误改及额外修改度量值均拦截。5 个反例均拦截，三例两轮严格生成和回读通过。
- 离线读取此前 Desktop 导出的三个正例，21 个视觉的页面定义和 35 个投影与本轮 PBIP 一致。销售反例定位至 `p1/v5` 第三列 `active`，财务和多表反例均提示模型字节变化。既有销售改标题样本只有一处报表标题变化，模型字节也变了，仍需复核。本轮未启动 Desktop，未重新执行 DAX 或看图。

### 2026-12-28 · P1 10 完成

- `run` 使用独立输出目录，按需开启 Desktop 导出与重开验收，逐阶段保存 `run.json`。`--preflight-only` 自检不启动 Desktop。`--retry-from` 核对原输入路径、指纹和模式后重新执行。见[统一运行](references/export-pipeline.md#run)。
- Python 3.10 和 3.14 各通过 177 项。新增 [13 项运行测试](tests/test_pipeline.py)，覆盖缺 CSV、无 Desktop、刷新失败、目标冲突、验收差异、输入变化及上一轮成功掩盖本轮失败的风险。5 个反例均被拦截。三个示例离线 `run` 及原有 `gen --strict` 重建、回读均通过，分别核对 5、8、8 个视觉。
- Windows 中文 Desktop 2.155.756.0 实测销售示例先自检，再从自检报告启动全流程，7 项通过。macOS 换目录 `recheck` 同样通过。逆映射反例在 `export` 停止，保留财务年报表缺 `TotalAssets` 的诊断，未生成 PBIX。两轮结束后无残留 Desktop 实例。Windows 刷新、遮挡及另存为测试通过。证据在本地 `build/desktop-run-20261228/`。仅三个示例支持自动采集页面读数，未验证外部强制终止时的进程清理。

### 2026-12-28 · P1 09 完成

- `python3 -B -m unittest discover -s tests` 在 Python 3.10、3.14 各通过 164 项。[示例测试](tests/test_examples.py) 从 CSV 复算预期，并核对三个错误副本各只有一处规格差异。`check_reject.py` 拦截 5 个反例。三例 `gen --strict`、`check.py --strict --spec` 和最终 `inspect --spec` 分别核对 5、8、8 个视觉。
- 中文 Desktop 2.155.756.0 新建并导出三例，运行 `tests/observe_examples.ps1`，再 `verify --observations` 重开查缓存。财务 9、销售 7、多表 14 项实测及离线 `recheck` 全通过。整体净利率约 4.94%，负债率从 65.33% 变为 64.49% 后恢复。销售明细与总计符合 09.2。多表四种状态符合 09.3，一月销售额为 5,320。日期表首次刷新报循环引用，关闭弹窗后重试一次成功，根因待查。实测为控件读数，未人工逐像素审图。
- `python -B tests/example_controls.py negative` 生成三份错误副本，单独导出，用原始检查配置 `verify` 和 `recheck` 均返回 1。财务 `F2/F3`、销售 `S3`、多表 `D1` 有明确差异。反例未复用正例交互证据。原始报告与操作记录在本地 `build/desktop-examples-20261228/`。复跑见[示例对照](references/export-pipeline.md#examples)。

### 2026-12-28 · P1 08 完成

- `python3 -B -m unittest discover -s tests` 在 Python 3.10、3.14 各通过 160 项，含采集期间输入变化、操作记录与文件指纹不符、返回行顺序、空值与容差、选验和待验状态。`check_reject.py` 拦截 5 个反例。三例严格生成两轮，回读核对 21 个视觉通过。
- Windows 中文 Desktop 2.155.756.0 上，`verify` 重开 07 的多表 PBIX 副本，未刷新，3 个查询、3 个绑定、8 项交互读数通过。沿用 07 的实测操作记录，先核对当时归档的 PBIX 与记录各自的 SHA-256，再给副本补入当时的 `pbixSha256`。未重新点击切片器或人工看图。另测空表仍有列名，空值和 0 能区分，故意引用缺失度量值会标记查询失败。
- macOS 在 `build/desktop-evidence-20261228/` 执行 `python3 -B ../../scripts/pbipgen.py recheck run/MultiTableDemo.pbix multitable/checks.json capture.json --observations observations.json`，14 项通过。8 组复判结果见本地 `cases.json`。改名、只把通过标记改为假仍通过。同名同大小替换、修改预期、删一行、旧报告、把错误数据标为通过均返回 1。摘要仅关联文件，记录真实性和外部 M 数据来源仍需独立核实。

### 2026-12-28 · P1 07 完成，同时验证 09.3

- `python3 -B -m unittest discover -s tests` 在 Python 3.10、3.14 各通过 149 项，含[需求验收测试](tests/test_requirements.py) 9 项。`check_reject.py` 拦截 5 个反例。三套示例严格生成、同目录重建及规格回读通过，合计 21 个视觉。
- 中文 Desktop 2.155.756.0 上用本轮多表示例刷新导出。CSV 独立复算、3 个 DAX 查询和 4 组卡片读数与 09.3 一致。实际操作通过 UI 自动化切换复选框，读取选中状态及卡片文字，保留千位单位。没有逐像素检查版式。
- `python -B scripts/pbipgen.py verify run/MultiTableDemo.pbix examples/multitable/checks.json` 未带操作记录时 6 项通过、8 项需人工确认，退出 1。加 `--observations observations.json` 后 14 项全过，退出 0。删除「清除」步骤后只剩 `I7`、`I8` 未执行，退出 1。三轮分别重开且未刷新。结果在本地 `build/desktop-requirements-20261228/`，格式见[逐项验收](references/export-pipeline.md#requirements)。本轮未重新实测另两个示例的 Desktop 操作。
- `verify` 读取外部操作记录，核对 `source` 路径，不自动点击。尚未防止同名文件替换或历史记录过期，下一步见 08。

### 2026-12-28 · P1 06 完成

- 基线 `a5ec978` 放行销售首笔 `not-a-number`。现定位到 `Sales[销售额]`、CSV 第 2 行和 `double`。内联对象和带表头数组按原始下标报告。新增约束及解析规则见[数据质量](references/spec-reference.md#quality)。
- Python 3.10 和 3.14 各通过 140 项，5 个反例均拦截。三例严格生成、同目录重建、基础和严格规格回读通过，共 21 个视觉。Windows `tests/test_refresh.ps1` 通过 6 个刷新分支及真实窗口遮挡与进程归属检查。
- 中文 Desktop 2.155.756.0 实测[反向列映射](tests/fixtures/reversed-m.json)。严格生成提示自定义 M 待验。首次刷新报 `财务年报表` 缺 `TotalAssets`，退出 1，未重试、未导出 PBIX。现场有其他置顶窗口，复测跳过截图并在 `build/desktop-data-20261228/error.json` 保留原因和原始诊断。复现见[刷新诊断](references/export-pipeline.md#刷新诊断)。本轮未重跑三例的 Desktop 正向导出或 DAX。

### 2026-12-28 · P1 05 完成

- 基线 `07ada17` 放行三例中 `x=3000` 的卡片，销售工程基础回读仍返回 8 个视觉、零错误。`python3 -B -m unittest discover -s tests -p test_layout.py` 通过 10 项，覆盖边界和小数贴边、分层背景和叠放例外、销售 `p1/v5` 缩至宽 120、卡片标签和颜色、磁盘及归档内修改、严格模式不落盘。
- Python 3.10 和 3.14 各通过 128 项测试。三例严格生成、同目录重建、基础和严格规格回读共 21 个视觉通过。`check_reject.py` 的 5 个反例均被拦截。带显式底色的卡片、文本框和矩形通过微软 visualContainer 2.7.0 JSON Schema 校验。
- `python3 -B scripts/pbipgen.py inspect build/desktop-qa-20261221/FinanceDemo.pbix --spec examples/finance/spec.json` 提示旧版 `p1/c3` 的标题可能换行或截断。`build/desktop-fixed-20261221/Fixed*Demo.pbix` 三份修订版没有布局警告。四份历史文件检查前后字节一致。本轮未启动 Windows Desktop，未复验实际字体、文字裁切和交互。对比度仅检查颜色明确的标题和文本框。

### 2026-12-28 · P1 04 完成

- 基线 `2d35776` 放行只剩月份分类的销售 `p1/v1`，`inspect` 未显示旧销售表的两列 `active=false`。现在生成、PBIP 基础回读和 PBIX 规格核对均能指出缺失的数值角色。`python3 -B -m unittest discover -s tests -p test_readback.py` 同时覆盖错绑度量值、未知表达式、禁用列、聚合改变、明细及年/月顺序互换和合法跨页别名。
- Python 3.10 和 3.14 各通过 118 项，`check_reject.py` 的 5 个反例均被拦截。三例严格生成、基础检查和规格核对通过。用 `check.py --bindings` 和 `pbipgen.py inspect --spec` 对照新 PBIP 与 `build/desktop-fixed-20261221/Fixed*Demo.pbix` 的 21 个视觉，7 + 16 + 12 项投影一致。
- `python3 -B scripts/pbipgen.py inspect build/desktop-qa-20261221/SalesDemo.pbix --spec examples/sales/spec.json` 返回 1，精准定位 `p1/v5` 下标 1、2 两列未激活。四份历史原件检查前后逐字节相同。历史文件仅用于本地对照，自动测试用临时 PBIR 样本。本轮未运行 Windows Desktop、刷新、DAX 或人工版式检查。

### 2026-12-28 · P1 03 完成

- 在 `a4ccff3` 上把销售 `.pbip` 或 `definition.pbir` 分别改成 `{}`，旧检查均报告 8 个视觉并返回 0。现在两例均返回 1 并指出缺少的引用。`python3 -B -m unittest discover -s tests -p test_readback.py` 覆盖 03 的六个反例、同名异目录、跨页同名视觉、轴和筛选、字段错绑、多行公式、带引号名称及自定义 M。
- Python 3.10.22 和 3.14.10 各通过 111 项测试，`check_reject.py` 的 5 个输入反例全部按预期拦截。三例严格生成并分别通过基础检查和 `--spec` 回读，共 5 + 8 + 8 个视觉。测试确认无需生成清单、不调用整份工程或表和视觉渲染、不改手工文件。
- 本轮是 macOS 静态检查。分区源文本和部分 PBIR 属性沿用规格编码规则。未执行 Power Query、DAX 或 Windows Desktop，未验证实际布局与交互。04 仍需实现可复用于 PBIX 的投影解析和必需角色检查。

### 2026-12-28 · P0 01–02 完成

- 基线 `680a004` 加入 `test_rebuild_preserves_handwritten_power_bi_files` 后，手工表、页、视觉三个子用例均失败。修复后按上方本地回归，Python 3.10.22、3.14.10 各通过 96 项，5 个反例均被预期诊断拦截。
- 三例首次生成和原目录重建均成功。`check.py` 回读 5 + 8 + 8 个视觉，独立遍历并复算 16 + 19 + 22 个文件的 SHA-256，与对应清单一致。
- `python3 -B -m unittest discover -s tests -p test_project.py` 覆盖冲突时零替换、备份中途出现编辑、首次发布失败、四处发布故障、恢复失败保留原件及并发进程。强制退出以遗留现场模拟。逐文件回滚不保证掉电时整目录原子切换。
- 本轮为 macOS 文件发布测试，没有重跑 Windows Desktop、Power Query 或 DAX。P1 从 03.1 开始。
