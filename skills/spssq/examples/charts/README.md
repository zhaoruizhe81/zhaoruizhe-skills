# 原生 SPV 表格和图表样例

从项目根目录运行。每次使用新文件名，已存在的文件会保留。

```powershell
.\spssq.cmd spv write .\examples\charts\grouped-table.json --out .\table.spv
.\spssq.cmd spv table .\table.spv --member 00000000001_lightTableData.bin
.\spssq.cmd spv chart .\examples\charts\grouped_bar.json --out .\grouped.spv
.\spssq.cmd spv series .\grouped.spv --index 2
```

## 分组表头与脚注

[考核表](grouped-table.json) 的 `rows` 和 `columns` 每项对应一行或一列。单个字符串表示独立标签，数组按从外到内的顺序指定路径。相邻路径共享的前缀合并成原生分组，允许混排独立的合计行。`values`、`decimals` 和 `formats` 都按最内层标签计数。

`footnotes` 中的字符串引用表格标题。对象含 `text`、`row`、`column` 三项，行列号从 1 开始，目标单元格应有数值或文本。回读时，`dimensions[].groups` 给出从 0 开始、左闭右开的分组范围，`footnotes` 给出可见脚注正文。引用标记和显示效果需在 IBM 查看器中检查。

## 图表输入

每个图表文件也可直接用作 `spv write` 的 `charts` 数组元素。多个输出项的索引以 `spv inspect` 为准。

| 示例 | 数据含义 |
| --- | --- |
| [分组柱](grouped_bar.json)和[堆积柱](stacked_bar.json) | `labels` 是横轴类别。`series` 至少两项，每项含唯一名称 `name` 和与类别等长的非负 `values`。`legend_label` 指定图例标题。 |
| [多系列折线](multi_line.json) | 与分组柱使用相同的矩阵结构，允许负值。至少两个类别，横轴按输入顺序等距排列。示例值为各组均值。 |
| [饼图](pie.json) | `labels` 和非负 `values` 等长，至少一个正值。`x_label` 用作图例标题，`y_label` 标识度量。 |
| [直方图](histogram.json) | `values` 是未加权原始观测，至少有两个不同值。IBM 自动分箱。`spv series` 返回原始值，分箱边界和频数需另查。 |

五张示例图的输入数值取自 [GRAPH 语法](../chart-types.sps) 对 `examples/data/survey.sav` 的 IBM 输出。多系列回读支持按类别、系列顺序存放的完整矩阵。`spv bars` 仅用于单系列条形图。
