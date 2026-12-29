# 零售报表开发交接

对应 [TODO 17–28](../TODO.md)。基线为 `3bfae9e`，历史桌面样本来自 Windows Power BI Desktop 2.155.756。小样为合成数据。成品、故障版本和实机记录仅在原开发机 `build/retail-20261229/local/`，下文相对文件名均从这里起算。该目录受 `/build/` 忽略规则保护，清理构建目录前请留存。勿将原始业务资料加入 Git、技能发布包或公用测试集。

<a id="repro"></a>
## 先复现 P0

在仓库根目录使用新输出路径。只需 Python 标准库。已有离线结果放在 `build/retail-20261229/repro/`。

```sh
python3 -B scripts/pbipgen.py run references/retail/repro.json --out build/retail-next
python3 -B scripts/check.py build/retail-next/RetailRepro.pbip --strict --spec references/retail/repro.json --bindings
```

基线两步都返回 0，`pending` 为空。打开输出工程的 `RetailRepro.Report/definition/pages/p1/visuals/<视觉名>/visual.json`，核对 `visual.visualType` 及 `visual.query.queryState`。小样本轮只跑了离线检查。

| 视觉 | 基线现象 | 正确性依据 |
| --- | --- | --- |
| `flow` | `funnelChart`，去掉 `y_field` 也会放行 | 原生 `funnel`，角色 `Category`、`Y`，成品另有两个 `Tooltips`。当前 `ROLE_KEY` 缺少相应入口 |
| `pair` | `Rows`、`Columns` 指向不同表，`nativeQueryRef` 却都为 `商品名称` | 成品列保留 `queryRef = 辅助 商品B.商品名称` 和原 `field.Column`，`nativeQueryRef` 与 `displayName` 都为 `商品B` |
| `mixed` | `summarizeBy: none` 已写入模型，视觉中的年、店龄、金额仍全是 `Aggregation.Function = 0` | 前两列用 `Column`，仅金额求和。成品取消汇总后仍有 `queryRef = Sum(年月维度.年)`，据 `field` 判定实际聚合 |
| `control` | 视觉级 `agg: none` 加销售额度量值 | 保留 `Column`、`Column`、`Measure` 三项，且 `active` 都为 `true` |

定位顺序为 [build_index](../scripts/pbip/model.py) → [make_projection 和 _query_state](../scripts/pbip/visuals.py) → [read_bindings](../scripts/pbip/bindings.py) → [独立期望与核对](../scripts/pbip/readback.py)。当前索引仅有种类与类型，回读和生成采用相同的数值默认求和假定。回读还可能误报 Desktop 写入的 `displayName`。测试要覆盖显式重复别名、重复 `queryRef`、文本列求和及合法 `count`。

### 语法正反例

在独立副本中每轮只替换一处。`measures[].dax` 是表达式。测试自定义 M 时以 `m` 替换同一表的 `rows`，不要同时保留两者。

| 触发位置 | 历史故障写法 | 对照写法 |
| --- | --- | --- |
| 复购度量值 | `VAR PreviousYear = 1 RETURN PreviousYear` | `VAR __RollingDates = 1 RETURN __RollingDates` |
| 预测绝对百分比误差 | `VAR Prediction = 1 RETURN Prediction` | `VAR __ForecastMA = 1 RETURN __ForecastMA` |
| 商品 A 内联分区 | `#table(type table [#"商品名称" = type text], {{"甲"}})` | `#table(type table [#"商品名称" = text], {{"甲"}})` |

基线三处同时写入临时副本后，`gen --validate-only --strict` 仍退出 0，只提示自定义 M 未执行。普通 `PREVIOUSYEAR('日期表'[日期])`、字符串中出现 `Prediction` 和 `Table.TransformColumnTypes(Source, {{"商品名称", type text}})` 用作防误报对照。不可对整段脚本做无上下文替换。[现有刷新反例](../tests/fixtures/reversed-m.json)检验引擎排错路径。

<a id="native"></a>
## 原生回读的反例

基线对四个文件分别执行 `inspect --json` 均返回 1，已保留逐项错误和退出码 `build/retail-20261229/inspect-baseline.json`。它们与四图小样的静态放行形成双向对照。以下是检查器诊断，需结合原生定义和实机读数判断。

| 文件 | 原生 `tableEx` 投影缺省 `active` | 角色被判未知 |
| --- | ---: | --- |
| `base5.pbix` | 15 | `lineChart.Y2` |
| `basket4.pbix` | 9 | `scatterChart.Category`、`scatterChart.Tooltips` |
| `finance.pbix` | 15 | `lineChart.Y2` |
| `course.pbix` | 0 | `scatterChart.Category`、`scatterChart.Tooltips` |

在工程源码、Desktop 另存件和显式 `active: false` 反例间对照。保留生成阶段的严格规则，原生回读另查实际视觉字段。`funnel` 在基线 `ROLES` 里没有登记，缺少报错也不能证明已支持。单独运行下面的命令应复现两条散点角色诊断。

```sh
python3 -B scripts/pbipgen.py inspect build/retail-20261229/local/pbix/course.pbix --json
```

## 本机材料与读取顺序

| 文件 | 建议用途 |
| --- | --- |
| `pbix/base5.pbix`、`pbix/finance.pbix` | 继承前后对照，5 页 29 个视觉扩展到 8 页 55 个视觉。比对旧页类型、角色和字段，再查新页 |
| `pbix/basket4.pbix` | 5 页 22 个视觉。`products/pareto` 带 80% 和 100% 两条参考线，`rules/rules_scatter` 为固定规则集。原图使用分类名单筛选，不能证明动态 Top N |
| `pbix/course.pbix` | 12 页 78 个视觉。查 `basket/basket_dynamic`、`dupont/annual`、`store_age/details`、`rfm/fm`、`target/months_rank`，覆盖手工修复后的真实投影 |
| `projects/Finance1.tgz` | 实验六导出前 PBIP。内嵌源数据，适合核对旧模型和新增财务逻辑 |
| `projects/Paper1.tgz`、`projects/Paper2.tgz` | 故障复现专用，依次为 M 类型声明未修、M 已修但仍有 DAX 和视觉问题。各解压至空目录，保留原档。`Paper2` 并非最终 PBIX 的等价源码 |
| `data/lab6.xlsx`、`data/course.xlsx` | 互相独立的两份 8 表源数据。课程工程刷新前在副本将 `FilePath` 设为 `course.xlsx` 的完整本机路径。先验旧缓存，再换路径刷新 |
| `expected/`、`queries/` | Excel 独立结果、原查询、重开返回行及两个适配现有检查器的配置，见下节 |
| `images/` | `basketP` 错图，`reopenedBasket` 重开，`pairAB` 双选，`afterClear` 清除。`duP/duOK`、`ageP/ageOK` 为取消聚合前后，`funnel`、`settingsF2`、`tarF` 对照漏斗、预测设置和条件格式。均为 PNG |
| `notes/` | `report_courses.py.txt` 和 `stage.py.txt` 展示定制 PBIR 生成与预测注入。`model.ps1.txt`、`desktop.ps1.txt`、`ui.ps1.txt` 展示 TOM 检查、现场修复和拍图。是历史片段，包含专用文件名、窗口守卫和坐标，缺少原环境依赖。正式流程沿用仓库实现 |

原生定义位于 PBIX 压缩包内 `Report/definition/pages/<页面>/visuals/<视觉>/visual.json`。对照时只读。`Paper2` 的 TMDL 已声明 `rfm_member`，当时首次刷新后的活模型缺少这条关系，修复时另行补回。不要从文本声明推断运行状态，也不要假定每次刷新都会缺失。重开目标为 14 表、11 条关系，核对会员等级的活动关系和商品 B 的非活动关系。

### P1 的三个易错点

1. `forecast/native_forecast` 使用连续日期轴、升序、单条实际销售额度量值。检查 `visual.objects.forecast[0].properties.transform` 的 `algorithm = Forecast`。样本中 `Unit = 7D`、`ForecastLength = 6D`、`IgnoreLast = 0D`、`ConfidenceLevel = 0.95D`。界面按点数设置，月序列 6 点对应 2024 年 1–6 月。此处只记录该版本的序列化值。均线或 OLS 复算无法证明原生区间已经显示。
2. `target_tracking/months_rank` 与 `target/months_rank` 的 `visual.objects.values[]` 使用 `selector.metadata` 选中完成率列，`backColor` 引用颜色度量值，后者另有 `fontColor`。实验六阈值为 98.5% 和 99.5%，课程为 99% 和 101%，均按小于界限分档，等于时进上档。
3. 实验六用日历唯一日期连接财务月初日期，课程用年月维度分别连接日历和财务。避免拿每天重复的年月当唯一键。财务余额取 12 月期末。实验六 2022 年总资产期末为 568,854,718，全年最大为 705,883,709，两者会产生明显不同的 ROE。

## P2 的验证数据

下列命令只在原开发机仓库根目录运行。`replay.py` 核验 `manifest.json` 的 39 个文件和两组历史查询，按当前 `query.ps1` 规则处理列名，调用 `_load_checks`、`_differences`。`recompute.py` 用 Python 3.11+ 和 `openpyxl` 逐份从 Excel 复算，比较 `expected/`，结果写到相邻 `recalculated/`。附加依赖仅用于这组本地材料。

```sh
python3 -B build/retail-20261229/local/replay.py
python3 -B build/retail-20261229/local/recompute.py
```

| 核对项 | `finance` | `course` |
| --- | ---: | ---: |
| 销售明细 / 去重单据 | 23,040 / 11,622 | 19,471 / 7,600 |
| 销售额 / 目标 | 12,427,229.57 / 12,533,500.00 | 4,903,077.73 / 4,858,000.00 |
| 2022-04 至 2023-12 前三整月均线 MAPE | 8.749714% | 6.960539% |
| 查询与历史返回 | `lab6.json` → `reopenF2.json`，8 组 36 行 | `paper.json` → `reopenP.json`，10 组 81 行 |
| 当前 `verify` 输入 | `queries/finance-verify.json` | `queries/course-verify.json` |

实验六预期由 `expected/lab6.json` 映射。`q3` 的 OLS 金额存在约 0.00036 元的精度差，金额容差取 0.001 元，离线回放另按 `1e-8` 核对完成率。课程配置保留 `course-checks.json` 的原预期，转换列名和 `tolerance` 为 `absTol`。历史原始行仅用于比较，不可作为新文件的 `recheck` 报告。

**两次购物篮检查要分开。** `shots.json` 的 `basket_model` 按 P007 → P033 查模型，`extra.json` 记录 111 / 112 单、交集 5、置信度 4.50%、提升度 3.0566。`pairAB.png` 画面实际选择饼干零食06 → 饼干零食04，分别 136 / 127 单、交集 2、置信度 1.47%。联动验收要在同一状态对比 DAX 与画面，并留清除记录。

在 Windows 将本地资料放在同一相对路径，使用新报告路径。以下为待实机复跑的命令，本次整理仅在本机对照历史结果。采集按[页面计划](export-pipeline.md#pages)另行执行，数值通过后仍要查视觉和交互。

```powershell
python -B scripts/pbipgen.py verify build/retail-20261229/local/pbix/finance.pbix build/retail-20261229/local/queries/finance-verify.json --report build/retail-20261229/finance-live.json
python -B scripts/pbipgen.py verify build/retail-20261229/local/pbix/course.pbix build/retail-20261229/local/queries/course-verify.json --report build/retail-20261229/course-live.json
```
