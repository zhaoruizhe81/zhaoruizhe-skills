# spec 完整参考

一份 spec 就是一张报表的完整声明：数据模型（表/列/关系/度量值）+ 画布（页面/视觉）。
`scripts/pbipgen.py gen spec.json --out DIR` 把它编译成 PBIP 文本工程。

顶层只有这几个键，其余全在数组里：

```jsonc
{
  "name": "SalesDemo",        // 必填，产物目录名与前缀
  "out": "build/sales",       // 可选，相对当前工作目录，命令行 --out 优先
  "culture": "zh-CN",         // 可选，模型 culture
  "theme": "CY24SU06",       // 可选，默认浅色。深色主题可用 Innovate
  "tables": [ ... ],          // 必填，至少一张
  "relationships": [ ... ],   // 可选
  "expressions": [ ... ],     // 可选，M 参数/函数
  "pages": [ ... ]            // 必填，至少一页
}
```

> v1 的扁平写法（顶层 `table` / `csv` / `columns` / `measures` / `visuals`）仍能跑，
> 生成器会自动折叠成一张表 + 一页。新 spec 不要再用这种写法。

---

## tables[]

```jsonc
{
  "name": "销售订单表",              // 必填。TMDL 表名，也是字段引用的前缀
  "dataCategory": "Time",           // 可选。日期表可配合 isKey 标记日期列
  "csv": "data/orders.csv",         // 三选一：CSV 导入
  "m": "let ... in ...",            // 三选一：自定义 M 代码，可用 {DATA} 占位
  "rows": [["列1", "列2"], ["A", 1], ["B", 2]],  // 三选一：内联行
  "columns": [ ... ],               // 普通列
  "calc": [ ... ],                  // DAX 计算列
  "measures": [ ... ],              // DAX 度量值
  "hierarchies": [ ... ]            // 层次结构
}
```

### columns[]

```jsonc
{ "name": "金额", "type": "int64", "format": "#,0", "summarize": "sum" }
```

- `type` 支持 `text`、`int64`、`double`、`decimal`、`date`、`datetime`、`bool`。别名有 `string`、`int`、`number`、`boolean`。CSV 中的 `datetime` 保留时间部分。
- `format`：模型的 formatString，如 `"0.00"`、`"0.00%"`、`"#,0"`
- `summarize` 常用 `sum`、`average`、`min`、`max`、`count`、`none`。普通数值列默认 `sum`，其他列和计算列默认 `none`。视觉查询的聚合由 `agg` 控制。
- 物理列可设 `"isKey": true`，每表至多一列。`Time` 表的键须为 `date` 或 `datetime`。CSV 和内联行检查空值及重复键，自定义 M 的结果在 Desktop 刷新后核对。日期表另需保证日期连续并覆盖事实数据。
- 列名含空格、点号、NBSP 等非 `[A-Za-z0-9_]` 字符时，生成器自动加单引号；
  **不要自己加**，否则会变成双重引号。

### calc[]

```jsonc
{ "name": "年份", "dax": "YEAR('利润表'[报告日期])", "type": "int64", "format": "0", "summarize": "none" }
```

计算列会被逐行求值，**数据量大时会拖慢刷新**。十万行级别的表优先把逻辑预计算进 CSV，
用普通列代替（实测 1.2 万行 + 2 个计算列，刷新 240 秒都跑不完，ABF 落成空表）。

### measures[]

```jsonc
{ "name": "毛利率", "dax": "DIVIDE([毛利润],[销售收入])", "format": "0.00%", "displayFolder": "指标" }
```

多行 DAX（`var ... return ...`）直接写进 `dax`，生成器会按 tab 缩进 TMDL。
注意 PBIR 里度量值的 `queryRef` 是 `表名.度量值名`，所以**度量值挂在哪张表下会影响引用串**。

### rows[]

```jsonc
"rows": [["列1", "列2"], ["A", 1], ["B", 2]]
```

二维数组的第一行是表头，每行须与表头等宽。也支持对象数组，如 `[{"列1":"A"},{"列1":"B","列2":2}]`。
在 `columns` 中声明全部模型列。生成器按声明顺序写入，字段缺失时补 `null`，额外字段会报错。`rows: []` 生成空表。

### m（自定义 M）

字符串直接作为分区表达式，`{DATA}` 会被替换成 spec 同级 `data/` 目录的绝对路径：

```jsonc
"m": "let src = Csv.Document(File.Contents(\"{DATA}\\orders.csv\"), [Delimiter=\",\", Columns=8, Encoding=65001]) in src"
```

注意 `Columns=n` 必须等于 CSV 实际列数，否则多出的列被截断、少的列报错。
`csv` 支持本机绝对路径，推荐使用相对 spec 文件的 `data/xxx.csv`。文件须为 UTF-8，表头与声明列集合相同。跨机刷新前检查 `File.Contents`。自定义 `m` 的文件路径和转换逻辑留给 Power Query 验证。

### hierarchies[]

```jsonc
{ "name": "科目层次", "levels": ["一级科目", "二级科目", "三级科目"] }
```

层次在 TMDL 里是真实对象，引用写作 `表[层次名]`。也可在视觉中依次绑定多个真实列。

---

## relationships[]

```jsonc
{ "name": "rel_customer",
  "from": { "table": "销售订单表", "column": "客户ID" },   // many 端
  "to":   { "table": "客户表",     "column": "客户代码" }, // one 端
  "inactive": false }
```

- 方向固定 `fromCardinality: many` → `toCardinality: one`。
- 筛选从 `to` 端传向 `from` 端。存在活动环或多条筛选路径时会报警，按业务为多余的关系设置 `"inactive": true`。
- 对 CSV 和内联数据，一端重复键为错误，多端无匹配行会报告数量，`--strict` 将其视为失败。自定义 M 和 DAX 计算列的实际值需要刷新后核对。
- 关系只能在物理列/计算列上建，不能建在度量值上。

---

## expressions[]

```jsonc
// M 参数
{ "name": "股票代码", "value": "300313", "type": "Text", "isParameter": true }
// M 函数
{ "name": "获取资产负债表", "value": "(code as text) as table => let ... in ..." }
```

参数会生成 `meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]`。
`type` 可选 `Text` / `Number` / `Date` / `Logical`。

两个硬坑：

1. **参数名不能与表名相同** —— 会报 `duplicate member`。
2. 若同时存在同名参数表（表名 = 列名 = 参数名），`SELECTEDVALUE('X'[X])` 会触发
   **循环引用**，改用 `MIN('X'[X])`。

---

## pages[]

```jsonc
{
  "name": "p1",              // 必填，页面内部名，必须是 [A-Za-z0-9_]
  "display": "第 1 页",       // 显示名，可以中文
  "width": 1280, "height": 720,
  "filters": [ ... ],        // 页面级筛选器
  "visuals": [ ... ]
}
```

**`name` 必须 ASCII。** 写成中文（如 `"name": "第 1 页"`）时，生成的文件能落地，
但 Desktop 导出会报「找不到 ActivePageN / 报表没有页面。报表必须具有一个页面」，
保存静默失败。中文只放在 `display`。

`nameFromDisplay: true` 是给特殊场合的逃生口（让内部名 = 显示名），日常不要用。

### 页面级筛选器

```jsonc
"filters": [
  { "field": "订单表[年份]", "values": [2020, 2021] },        // 数值
  { "field": "订单表[项目]", "values": ["资产总计"] }          // 字符串
]
```

生成 Categorical + In 结构。数值会带 `L`/`D` 后缀。

---

## visuals[]

通用字段：

```jsonc
{
  "name": "v1",                    // 必填，页面内唯一
  "type": "clustered_column",      // 必填，见类型别名表
  "x": 10, "y": 70, "w": 600, "h": 300,
  "title": "按地区销量",            // 写进 visualContainerObjects.title
  "titleSize": 20,                 // 默认 20 磅，经典卡片按空间估算
  "titleBold": true,               // 默认 true
  "titleAlign": "center",          // left / center / right
  "titleColor": "#1A1A1A",         // 可选
  "fontSize": 15,                  // 表和矩阵的值及行列标题字号，或经典卡片的数字字号
  "agg": "sum",                    // 数值列的聚合方式，默认 sum
  "filters": [ ... ]               // 视觉级筛选器
}
```

### 横轴和纵轴

`xAxis` 和 `yAxis` 按画面方向设置。以下折线图用 `int64` 年度列作为连续横轴，限定显示区间。数据更新到 2022 年时也要更新上限，或删除固定范围。

```json
{
  "name": "annual", "type": "line",
  "category": "财务年报[年度]", "y_field": "财务年报[营业收入]",
  "xAxis": {"type": "continuous", "start": 2006, "end": 2021, "showTitle": false, "fontSize": 10},
  "yAxis": {"showTitle": false, "start": "auto"}
}
```

- 适用于折线、面积、柱形、横条、组合、丝带、散点和瀑布图。横条图的分类在 Y 轴，散点图两轴均为数值轴，瀑布图的横轴只支持分类。
- `type` 可选 `continuous` 或 `categorical`。数值轴只支持连续。分类角色设为连续时绑定单个数值列或日期列。文本年份请先转成整数。日期连续轴仅支持自动范围。
- `start`、`end` 可分别省略、设为 `null` 或 `"auto"`。指定有限数值会启用连续轴，两端均指定时起点需小于终点。分类轴不接受固定范围。Desktop 根据可用宽度自动选择刻度间隔，端点年份不一定会标出。
- `showTitle` 是布尔值，`fontSize` 为 6–45。省略轴配置沿用 Desktop 默认行为。轴对象内部拼错属性会直接报错。

### 字段绑定

| spec 键 | PBIR 角色 | 说明 |
|---|---|---|
| `category` | Category | 轴/分类 |
| `y_field` / `value` / `measure` | Y | 主值（列 Y） |
| `y2_field` / `line_y` | Y2 | 折线 Y（组合图） |
| `series` / `legend` | Series | 图例/系列 |
| `values` | Values | 表/矩阵/卡片/切片器 |
| `rows` | Rows | 矩阵行 |
| `columns` | Columns | 矩阵列 |
| `x_field` | X | 散点 X |
| `size` | Size | 散点气泡大小 |
| `details` | Details | 散点详细信息 |
| `play_axis` | PlayAxis | 散点播放轴 |
| `target` / `min` / `max` | TargetValue / MinValue / MaxValue | 仪表盘 |
| `indicator` / `trend` / `goal` | Indicator / TrendLine / Goal | KPI |

值可以是单个字符串或字符串数组（多投影），如
`"y_field": ["销售信息表[销售收入]", "销售信息表[销售成本]"]`。

### 类型别名

| spec `type` | PBIR visualType |
|---|---|
| `clustered_column` / `column_chart` | clusteredColumnChart |
| `clustered_bar` / `bar_chart` | clusteredBarChart |
| `column` / `bar` | columnChart / barChart |
| `stacked_column` / `stacked_bar` | stackedColumnChart / stackedBarChart |
| `line` / `line_chart` | lineChart |
| `area` / `area_chart` | areaChart |
| `combo` / `line_column` | lineClusteredColumnComboChart |
| `stackedcombo` | lineStackedColumnComboChart |
| `table` / `table_visual` | tableEx |
| `matrix` / `matrix_visual` | pivotTable |
| `card` / `card_new` | card / cardVisual |
| `donut` / `pie` / `funnel` / `treemap` | donutChart / pieChart / funnelChart / treemap |
| `kpi` / `gauge` / `slicer` / `waterfall` / `ribbon` / `scatter` | 同名 |
| `textbox` / `shape` | textbox / shape |

### table

`table` 和 `table_visual` 生成 `tableEx`。生成器对 `Values` 中每一列都写入 `active: true`，包括原始列、聚合列和度量值。否则 Desktop 可能只显示第一列表头。

### card

```jsonc
{ "name": "c1", "type": "card", "w": 380, "h": 112,
  "values": "订单表[总金额]", "title": "总金额", "titleAlign": "center",
  "titleSize": 16, "fontSize": 32, "showCategoryLabel": false }
```

经典卡片有标题时默认隐藏底部字段名，无标题时默认显示。`showCategoryLabel` 可显式指定显示或隐藏。省略 `titleSize` 或 `fontSize` 时，生成器根据卡片宽高、标题长度和标签所占空间估算对应字号。显式字号优先，长标题或位数较多的数字可加宽卡片。`card_new` 使用独立的格式设置。

### textbox

```jsonc
{ "name": "t1", "type": "textbox", "text": "销售分析", "fontsize": 24, "bold": true, "align": "center", "color": "#FFFFFF" }
```

`color` 设置文本框正文颜色，默认 `#262626`。上例用白字搭配深色背景。`titleColor` 单独控制容器标题。
文本框是唯一「内容即字符串」的视觉。如果题面/验收方给了确定文案，
**必须逐字照抄**（多一个字、换一种说法都可能不算）。

### shape

```jsonc
{ "name": "ln1", "type": "shape", "shapeType": "line" }
```

`shapeType` 写英文值：`line` / `rectangle` / `ellipse`。
写成中文「直线」在 Desktop 里看得见，但结构化校验时常不被识别。

### slicer

```jsonc
{ "name": "s1", "type": "slicer", "values": "客户表[地区]" }
```

切片器向 `Values` 绑定普通列或计算列，数字也会生成纯 `Column`。度量值、层次和显式聚合会报错。
其他视觉可用 `"agg": "none"` 保留原始数值列。

### `<role>_qrefs` 覆盖机制

任何角色键都可以加同名后缀 `_qrefs` 的数组，逐项覆盖该投影的 `queryRef`
与 `nativeQueryRef`（后者取 `queryRef.split(".")[-1]`）：

```jsonc
{ "name": "m1", "type": "matrix",
  "rows":    ["科目余额表[一级科目]", "科目余额表[二级科目]", "科目余额表[三级科目]"],
  "columns": ["时间表[年份]", "时间表[季度]", "时间表[月份]"],
  "values": ["科目余额表[本期借方发生额]"],
  "values_qrefs": ["Sum(科目余额表.本期借方发生额)"] }
```

覆盖数组必须与字段一一对应，每项均为非空字符串。`_qrefs` 仅用于兼容已有引用名，投影中的 `field` 保持原样。聚合用 `agg` 设置，日期分组用真实列或层次。

### filters（视觉级）

```jsonc
"filters": [{ "field": "表[列]", "values": ["A", "B"] }]
```

写在 visual.json 顶层 `filterConfig`（不是 `visual.filterConfig`）。
`$schema` 字段不要写，`FilterContainer` 是 `additionalProperties: false`，多写一个键就报「意外属性」。

---

## 校验器

`pbipgen.py gen spec.json --validate-only` 在内存中构建模型和视觉，读取本地数据源，不写工程文件。
`--strict` 将警告视为失败。规格、表、列、关系、页面、视觉等对象的未知字段会报告路径并尽量提示相近拼写。内联数据行的业务字段不参与拼写检查。自定义 M、DAX 的运行结果需在 Desktop 刷新后用 `verify` 核对，详见 `export-pipeline.md`。

- 表/列/计算列/度量值重名，度量值与列同名
- 缺 `dax`、缺 `type`、缺数据源
- 关系引用的表/列不存在
- 关系键类型、唯一性、覆盖率和活动筛选路径
- 页面内部名非 ASCII 或重复，页面或视觉内部名超过 50 个字符
- 视觉类型、角色、字段、筛选器、聚合、引用名覆盖和标题
- CSV 表头和行宽、内联行结构、数据源冲突、层次列、M 表达式重名

退出码非 0 表示有 error。

---

## 最小可跑示例

```json
{
  "name": "T1",
  "theme": "CY24SU06",
  "tables": [
    { "name": "订单", "csv": "data/o.csv",
      "columns": [{ "name": "客户", "type": "text" }, { "name": "数量", "type": "int64" }] },
    { "name": "客户表", "csv": "data/c.csv",
      "columns": [{ "name": "客户", "type": "text" }, { "name": "地区", "type": "text" }],
      "measures": [{ "name": "总量", "dax": "SUM('订单'[数量])", "format": "0" }] }
  ],
  "relationships": [
    { "name": "r1", "from": { "table": "订单", "column": "客户" }, "to": { "table": "客户表", "column": "客户" } }
  ],
  "pages": [{
    "name": "p1", "display": "第 1 页",
    "visuals": [
      { "name": "v1", "type": "clustered_column", "x": 20, "y": 60, "w": 560, "h": 300,
        "category": "客户表[地区]", "y_field": "客户表[总量]",
        "title": "按地区销量", "titleSize": 20, "titleAlign": "center" }
    ]
  }]
}
```

配套 `data/o.csv`（`客户,数量` 两列）与 `data/c.csv`（`客户,地区` 两列），放在 spec 同级的 `data/` 下。
