# spec 完整参考

一份 spec 就是一张报表的完整声明：数据模型（表/列/关系/度量值）+ 画布（页面/视觉）。
`scripts/pbipgen.py gen spec.json --out DIR` 把它编译成 PBIP 文本工程。

顶层只有这几个键，其余全在数组里：

```jsonc
{
  "name": "SalesDemo",        // 必填，产物目录名与前缀
  "culture": "zh-CN",         // 可选，模型 culture
  "theme": "Innovate",        // 可选，内置主题名（CY24SU06 / Innovate / ...）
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
  "dataCategory": "Time",           // 可选。日期表必须写 Time，否则时间智能函数报错
  "csv": "data/orders.csv",         // 三选一：CSV 导入
  "m": "let ... in ...",            // 三选一：自定义 M 代码，可用 {DATA} 占位
  "rows": [["A", 1], ["B", 2]],     // 三选一：内联行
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

- `type` 取值：`text` / `int64` / `double` / `decimal` / `date` / `bool`
- `format`：模型的 formatString，如 `"0.00"`、`"0.00%"`、`"#,0"`
- `summarize`：`sum` / `average` / `min` / `max` / `count` / `none`（默认 none）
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

第一行是表头。适合参数表、维度表这类十几行的小表。

### m（自定义 M）

字符串直接作为分区表达式，`{DATA}` 会被替换成 spec 同级 `data/` 目录的绝对路径：

```jsonc
"m": "let src = Csv.Document(File.Contents(\"{DATA}\\orders.csv\"), [Delimiter=\",\", Columns=8, Encoding=65001]) in src"
```

注意 `Columns=n` 必须等于 CSV 实际列数，否则多出的列被截断、少的列报错。
**CSV 路径在 spec 里必须写相对路径 `data/xxx.csv`**；写成 `build/tasks/x/data/xxx.csv`
会被拼成 `jobs/<job>/build/tasks/...`，Desktop 报「未能找到路径」，刷新失败且保存无声失败。

### hierarchies[]

```jsonc
{ "name": "科目层次", "levels": ["一级科目", "二级科目", "三级科目"] }
```

层次在 TMDL 里是真实对象，引用写作 `表[层次名]`。但**如果目标只是让视觉显示多级字段，
不要用层次** —— 见下面 `<role>_qrefs` 一节。

---

## relationships[]

```jsonc
{ "name": "rel_customer",
  "from": { "table": "销售订单表", "column": "客户ID" },   // many 端
  "to":   { "table": "客户表",     "column": "客户代码" }, // one 端
  "inactive": false }
```

- 方向固定 `fromCardinality: many` → `toCardinality: one`。
- **同一对表之间存在两条路径时，Power BI 直接拒绝打开报表**，报
  「'A' 和 'B' 之间存在不明确的路径」。给其中一条加 `"inactive": true`。
  生成器的 `validate` 会用「删边后是否仍连通」检测这种菱形，提前报警。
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
  "titleSize": 20,                 // 默认 20，单位 D
  "titleBold": true,               // 默认 true
  "titleAlign": "center",          // left / center / right
  "titleColor": "#1A1A1A",         // 可选
  "fontSize": 15,                  // 表/矩阵：values+columnHeaders+rowHeaders 字号
  "agg": "sum",                    // 数值列的聚合方式，默认 sum
  "filters": [ ... ]               // 视觉级筛选器
}
```

角色字段（按 visualType 取用）：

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

### textbox

```jsonc
{ "name": "t1", "type": "textbox", "text": "销售分析", "fontsize": 24, "bold": true, "align": "center" }
```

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

**切片器的投影 field 必须是纯 `Column` 对象，不能带聚合。** 生成器对 slicer 走
`Values` 角色，若字段是数值列会默认套 `Sum(...)`，那样既不显示正确也不被结构化校验认可。
两种解法：把切片器字段换成文本列，或用 `<role>_qrefs` 覆盖（见下）。

### `<role>_qrefs` 覆盖机制

任何角色键都可以加同名后缀 `_qrefs` 的数组，逐项覆盖该投影的 `queryRef`
与 `nativeQueryRef`（后者取 `queryRef.split(".")[-1]`）：

```jsonc
{ "name": "m1", "type": "matrix",
  "rows":    ["科目余额表[一级科目]", "科目余额表[二级科目]", "科目余额表[三级科目]"],
  "columns": ["时间表[日期]", "时间表[日期]", "时间表[日期]"],
  "columns_qrefs": [
    "时间表.日期.变体.日期层次结构.年",
    "时间表.日期.变体.日期层次结构.季度",
    "时间表.日期.变体.日期层次结构.月份"
  ],
  "values": ["科目余额表[本期借方发生额]"],
  "values_qrefs": ["Sum(科目余额表.本期借方发生额)"] }
```

用途有三类：

1. **伪造自动日期层次**：把同一个日期列投影 3~4 次，`qrefs` 写成年/季度/月份/日。
   `field` 仍是普通 Column，但引用串与 Desktop 自动生成的层次完全一致。
2. **伪造聚合表达式**：`values_qrefs: ["Sum(表.列)"]`、`["表.度量值"]`。
3. **切片器去聚合**：`values_qrefs: ["表.列"]`。

> 反过来不成立：用真实 `hierarchy` 对象做多级列，`queryRef` 会变成 `表.层次名`，
> 与「年/季度/月份」三段引用串对不上。

### filters（视觉级）

```jsonc
"filters": [{ "field": "表[列]", "values": ["A", "B"] }]
```

写在 visual.json 顶层 `filterConfig`（不是 `visual.filterConfig`）。
`$schema` 字段不要写，`FilterContainer` 是 `additionalProperties: false`，多写一个键就报「意外属性」。

---

## 校验器

`pbipgen.py gen spec.json --validate-only` 只跑静态检查，不生成文件。
`--strict` 让 warning 也算失败。检查项：

- 表/列/计算列/度量值重名，度量值与列同名
- 缺 `dax`、缺 `type`、缺数据源
- 关系引用的表/列不存在
- 关系菱形（删边后仍连通）
- 页面内部名非 ASCII / 重复
- 视觉类型未知、视觉名重复、缺 title

退出码非 0 表示有 error。

---

## 最小可跑示例

```json
{
  "name": "T1",
  "theme": "Innovate",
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
