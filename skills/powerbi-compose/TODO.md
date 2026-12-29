# powerbi-compose 开发待办

先读 [GOAL.md](GOAL.md)。本轮只做生成可靠性、复杂报表生成和 Windows 自动验收。Word 报告、文案、排版及其他交付工作交给相应技能。上一轮 [01–16 共 56 个已完成子项](TODO-01-16.md)保留原验收记录。

| 顺序 | 本轮工作 | 完成判据 |
| --- | --- | --- |
| [P0](#p0) | 17–20 生成可靠性 | 四图小样在 Desktop 正常显示，已知错误可定位，正确的对照样例不受影响 |
| [P1](#p1) | 21–24 复杂报表生成 | 通过规格生成高级视觉、预测和条件格式，并能在已有模型上增量扩展 |
| [P2](#p2) | 25–28 Windows 自动验收 | 从打开到重开复算可以连续执行，失败能定位到具体对象，每个结论有相应证据 |

**17–28 已按下列范围验收。** [零售案例交接](references/retail-handoff.md)和[最小规格](references/retail/repro.json)保留复现步骤。本机 `build/retail-20261229/local/` 为只读原始资料，`build/retail-next/README.md` 索引本轮生成、故障复现与复判证据。仅在新副本上复跑。页面中的滚动区和截断内容按下方记录限定覆盖范围。

<a id="p0"></a>
## P0 · 生成可靠性

入口 [visuals.py](scripts/pbip/visuals.py)、[model.py](scripts/pbip/model.py)、[validation.py](scripts/pbip/validation.py)、[readback.py](scripts/pbip/readback.py)。生成、回读共用错误映射时两边可能一致，测试预期应取自独立样例或 Desktop 原生定义。

- [x] **17 图表类型与角色。** `funnel`、`funnel_chart` 输出原生 `funnel`，按人数降序，覆盖 `Category`、`Y`、可选 `Tooltips` 和缺失、错绑诊断。小样 100、70、30，`base5` 的 `funnel/member_funnel` 为 2000、1950、1885、1217、376。保留未知或旧类型的只读诊断。
- [x] **18 同名字段与别名。** 在一个视觉的所有角色间检查 `nativeQueryRef`。为跨表同名、同列多次聚合提供稳定消歧和逐投影显式别名，保留旧 `*_qrefs` 用法。显式冲突应定位到两个投影。别名变更不能换掉字段来源、查询引用、排序或格式选择器。`p1/pair` 行列分别来自 A、B，异品格为 1，同品为空。用 `course` 的动态购物篮再验切片器联动与清除。
- [x] **19 混合聚合。** 支持同一 `Values` 中原始数值维度、求和列和度量值并存。明确逐字段设置、现有视觉级 `agg`、显式 `summarize` 和缺省行为的优先级，为旧规格保留兼容测试。`p1/mixed` 应显示 2022 / 2 / 25 和 2023 / 3 / 30，`control` 保持相同结果。检查 `field.Column`、`Aggregation.Function`、`Measure` 与每列 `active`，切片器保留原始列。用带旧 `Sum(...)` 引用的成品验证解析器。
- [x] **20 DAX / M 预检。** 对 `VAR PreviousYear`、`VAR Prediction` 及 `#table(type table [列 = type text], …)` 建立正反例。检查生成模板及自定义表达式，区分变量、函数调用、注释、字符串和合法的 `Table.TransformColumnTypes`。高置信错误在写盘前指出表、分区或度量值、位置和修复示例。无法判定的表达式列入待验，转 25 获取引擎诊断。保留 `reversed-m.json` 等必须刷新才能确定的反例。

**P0 验收**　逐项保留修复前后的投影，单独破坏一处再检查失败定位。对照现有财务、销售、多表样例，复跑严格生成、独立回读和文档测试。用对应版本的 Desktop 打开、刷新、另存、重开并检查小样。静态通过只记为离线结果。

**原生回读也纳入 17–19。** [四份 PBIX 的现有诊断](references/retail-handoff.md#native)包括 `lineChart.Y2`、`scatterChart.Category/Tooltips` 与缺省 `active`。生成 `tableEx` 时仍逐列显式激活，回读已有文件时结合来源和实际展示区分缺省、显式关闭及缺列。核对 `displayName` 和 `nativeQueryRef` 的对应关系，拒绝把合法别名当成换绑，也不能因类型未登记就跳过诊断。

<a id="p1"></a>
## P1 · 复杂报表生成

入口 [规格参考](references/spec-reference.md)、[fields.py](scripts/pbip/fields.py)、[visuals.py](scripts/pbip/visuals.py)、[inspection.py](scripts/pbip/inspection.py)。已有组合图、散点图、矩阵、轴和分类筛选可复用。把案例中的手工 PBIR 设置变成能生成、校验、回读及比较的规格，补齐最小样例。

- [x] **21 高级视觉。** 用 `basket4` 验证按销售额降序的帕累托图、累计占比、80% / 100% 虚线及次轴 0–1。区分固定名单与筛选后动态 Top/Bottom N，测试并列和空值。补 `lineChart` 的双轴 `Y/Y2`、散点的类别粒度与提示、矩阵的多指标和层级展开。核对 `course` 的 `rfm/fm`、`basket/basket_dynamic`，保证同商品排除，筛选改变后交集和分母正确。固定规则表单独标明适用范围。
- [x] **22 原生预测。** 以两份 `forecast/native_forecast` 为准，支持连续月日期轴、单序列、预测长度与单位、忽略尾点数、置信水平及序列选择器。对非连续轴、多序列、错误参数给出诊断。验证 24 个历史月后有 6 个预测点，95% 区间重开仍在。区分原生预测、前 3 个完整月均线与滚动 OLS，在独立页面或视觉分别对照。
- [x] **23 条件格式。** 支持按字段值设置表格、矩阵的背景色和字体色，校验目标列 `selector.metadata`、颜色度量值及明细与合计范围。以两套阈值分别测试低于、恰好等于、高于界限和空值。改列顺序、改显示名、筛选后确认颜色仍跟随正确列。用反例检查误绑相邻列。
- [x] **24 模型继承。** 以 `base5 → finance` 为验收对象，先在 PBIP 副本上预览新增表、计算列、度量值、关系和页面。已有 PBIX 通过 [Desktop 活模型流程](references/modeling-mcp.md)或另存 PBIP 获取可编辑定义。保留查询参数、手工属性、隐藏对象、非活动关系和原页面。检测同名冲突、日期键重复、漏关系，重复执行不重复新增，异常可撤回。原 5 页 29 个视觉的类型与绑定保持一致，新增 3 页后共 8 页 55 个视觉，旧漏斗和新财务读数都须通过。

**P1 验收**　从规格或增量定义重新生成，留存前后 `inspect` / `diff`、Desktop 画面及重开读数。成品中直接抽取的 JSON 只用作对照。禁止把整份现成报表当作生成结果。

<a id="p2"></a>
## P2 · Windows 自动验收

从现有 [run](references/export-pipeline.md#run)、[desktop.ps1](scripts/pbip/desktop.ps1)、[页面采集](references/export-pipeline.md#pages)、[verify](scripts/pbip/verify.py)、[recheck](references/export-pipeline.md#recheck) 和 [recalc](references/data-integrity.md#recalc) 扩展。基础导出、重开查询、经典切片器单选和单值卡片已有实现。

- [x] **25 打开、刷新、排错。** 在现有流程中接入已有 PBIP、新生成工程和 PBIX 副本。按主窗口 PID、子引擎、文件路径确认实例，处理中文路径和 `FilePath` 换机。区分首次加载、M 解析、DAX 编译、关系缺失、数据源异常与超时。刷新后读取 TOM 表和分区状态、列和度量值错误及关系端点与活动性。复现 `Paper1`、`Paper2`，即使 UI 显示完成也要发现错误。沿用有限重试规则，保留首错及截图，未经指定不自动改模型。
- [x] **26 页面和交互截图。** 在副本上逐页等待渲染完成，识别错误视觉、遮挡、空壳、截断与滚动未覆盖。无法自动判定的画面进入人工复核。补双切片器、矩阵单元格、焦点模式、层级展开、预测配置与模型关系的取证。按 `A → B → 清除` 记录选择、读数、页面和视觉标识。模拟前台切换与弹窗，不能误操作其他窗口。临时按键和坐标脚本仅供查证。
- [x] **27 另存、重开、验缓存。** 新路径原生另存，校验扩展名、文件身份和保存完成状态。关闭本轮实例后独立重开，等模型可查询，在任何刷新前查缓存，复查关系、全部关键视觉和重要交互。保存前诊断图与最终文件证据分开。验证同名文件、空缓存、模型尚未就绪、用户另开窗口和超时清理，不覆盖原件或保存测试筛选。
- [x] **28 复算和判定。** 原始 Excel 经明确的导入或转换步骤独立算预期，保存源文件指纹、字段映射与口径。核对行数、去重订单、RFM 八类、购物篮、期末余额、24 月目标和 21 月回测。对比 `finance` 的 8 组 36 行和 `course` 的 10 组 81 行，保留列名、顺序、空值、容差与首个差异。缺图、换文件、改源数据、删关系分别做反例。`run.json` 应能区分失败、待验和未执行，`recheck` 在离线环境能重新判定适用项。

**P2 验收**　普通权限 Windows 交互桌面上各跑一次正例和反例，记录 Desktop 版本、命令、退出码、产物路径和 SHA-256。完整流程无人工修图或补改模型。手动接管的步骤单列，必验项缺证据时保留未通过状态。

<a id="commands"></a>
## 回归入口

从[小样复现与核对方法](references/retail-handoff.md#repro)开始。现有[离线和 Windows 回归命令](TODO-01-16.md#commands)以及[按模块测试要求](AGENTS.md)继续适用。开发后同步规格、CLI 帮助、文档、测试和检查器，未实现能力仅留在待办。

<a id="progress"></a>
## 进度记录

2026-12-30 · 25–28。普通权限 Windows 中文 Desktop 2.155.756.0，实机命令、退出码、SHA-256 及路径见本机 `build/retail-next/README.md`、`SHA256SUMS` 和各轮日志。未人工修图或补改模型。

- **25** `run 工程.pbip --source-file 工作簿 --out 新目录 --checks 配置` 在中文路径完成刷新、另存和重开，退出 0。`first-error/parse19` 的首次加载图显示 M 引擎缺逗号。`native/repro2` 捕获两条度量值错误及 RFM 活动关系缺失。`first-error/bad19` 保留缺列文字，丢弃空白截图。三个反例均退出 1。
- **26** `final/win16.log` 两次 `run --checks --page-plan` 均退出 0。课程 12 页 17 图，财务 8 页 8 图。购物篮五状态、焦点与返回、展开和预测均核对。课程 12 个、财务 5 个视觉只检查可见区，未验证滚动区外的单元格。
- **27** `negative/win17.log` 确认同名的另一实例存活、弹窗遮挡停止采集、强制短超时只清理本轮实例。`negative/nocache17` 未刷新另存，重开报告四个分区 `NoData`，退出 1。正式 PBIX 均在刷新前查缓存。
- **28** Mac `recheck` 均退出 0。`final/finance16` 8 组 36 行，`final/course16` 10 组 81 行。`excel.json` 分别对上 156 和 206 个独立复算值。`rejected-*.json` 四个反例均退出 1，缺图时仍保留查询结果。Python 3.10 和 3.14 各 261 项测试通过，另有 5 个拒绝例通过。

2026-12-30 · 21–24。实机 `run references/retail/advanced.json --export`、`forecast.json` 各用新 `--out`，均返回 0。`build/retail-next/advanced/` 中 24 个月后预测线 6 段、区间及双轴、分组明细可见。East 筛选前 Top 2 保留三人，选后只剩两人，空值 G 无色。`measurements/` 实查阈值、正反向分母 136 / 127、同品为空、60 行累计值。`pareto/` 有组合图、固定规则散点和 RFM。`extend` 预览和独立副本实测见 `plus/`，旧 29 图零变更，新增 26 图，重开 `verify` 返回 0，8 组 36 行通过，重复增量无变化。`tests/test_advanced.py` 四组通过，含误绑、非法预测、冲突与回撤。折线图仅保证 Y/Y2 绑定，次轴范围用组合图。

2026-12-29 · 17–20。Desktop 2.155.756.0 普通权限 `run references/retail/repro.json --out small3 --export` 返回 0。重开四图，`build/retail-next/pass/s6/0.png` 与同名 JSON 显示人数降序、矩阵对角为空、两表金额均合计 55。`p0/s2` 为正式漏斗，`pass/s5` 的 5 个状态中双选为 136 / 127 / 2 / 1.47%，逐一清除后矩阵文本分别与单选和初始相同。四份 `inspect` 无角色错误，旧 Sum 引用的年、店龄均按 Column 读取。`preflight/` 六处独立损坏均在写盘前返回 1。三例严格生成和回读共 21 视觉、文档 5 项及拒绝 5 例通过。预检只识别列明的语法错误。

2026-12-29 · 基线 `3bfae9e`。已整理实测材料，离线 `run` 与 `check.py --strict --bindings` 均退出 0，四图样例仍复现错误类型、别名冲突及多余聚合。尚未修改生成器或 Windows 驱动。每完成一项，记录对应编号、验证命令、退出码、证据与限制，再勾选。此前结果见[历史记录](TODO-01-16.md#progress)。
