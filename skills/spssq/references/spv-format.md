# SPV 读写与验收

从已有 SPV 提取数值、用可信数据制作原生表图、合并或拆分多题输出时使用。以下命令省略 `spssq` 前缀和 `--json`，完整示例见 [直接读写 SPV](../README.md#直接读写-spv)。保留输入原件，输出指向作业目录中的新路径。

## 根据问题选择索引

| 目的 | 先看什么 | 如何核对 |
| --- | --- | --- |
| 提取原始表格 | `spv inspect 文件.spv` 的 `items` 和 `references.dataPath` | `spv table 文件.spv --member 成员名`。按 `row_paths`、`column_paths`、`numeric_formats` 核对行列、空白和百分比。支持 v3 lightTable。 |
| 提取图内数据 | `items` 中该图的 `index` | `spv series 文件.spv --index 索引`。单系列柱图也可用 `spv bars`。分类图按标签与系列顺序核对，连续坐标图按实际横纵坐标核对。 |
| 编辑整组 | 对每个原件 `spv outline 文件.spv` | 记录 `groups` 和 `unassigned`。按输入文件顺序对顶层组从 0 连续编号。归属不明的成员需先查清。 |

`inspect` 核查 ZIP、结构 XML 和引用，常规归档上限为 64 MiB。静态图片、复杂切片和最终渲染需另验。编辑后重新取索引，避免沿用原件中的位置。

## 核对图表

用 `oxml frequencies output.xml --sav input.sav --spv output.spv --variables group --bar-data` 核对标准频数条形图。逐行对照 SAV、OXML 与 SPV 频数表底层的变量和原码。图内类别序号指向相应的显示标签。例如 `11=一组` 和 `12=二组` 的柱序号可为 1、2。不要把序号当成编码。核对横纵轴文字、变量映射、频数和可见性。上层标题隐藏时，其下的图也视为隐藏。受支持的图元另查填充、透明度和隐藏样式。

`spv native` 导出实际 PNG 后检查可辨内容，在 `renders` 中保存两份文件的摘要和检查结果。单独复核可运行 `spssq spv render render/group.spv --index 6 --png render/group.png --json`。单系列实色非负竖柱图需至少两个正值且分辨率足够。检查各柱填色、数量、底线、宽度、间距和相对高度，位置与比例容差为 2 像素。`bar_geometry_verified=true` 只表示这些几何检查通过。其他图在原生导出时查非空，几何未覆盖时列入 `unverified`。文字、绝对刻度、来源数据和最终排版均应另查。

`spv series` 读取受支持的分组柱、堆积柱和多系列折线时，会检查图例和系列变量引用、分类顺序及数据矩阵。对照 [GRAPH 示例](../examples/chart-types.sps) 从 SAV 按题目规则另算各组人数或均值。任意 GRAPH 语法尚需逐题核算。字体缺字、标签遮挡和导出裁切需查看渲染图。

## 创建新文件

- `spv write 报告.json --out 新文件.spv` 接收 `title`、可选 `text`、非空 `tables` 和可选 `charts`。表的 `values` 按行排列，`"001"` 保留前导零，`null` 留空。`formats=percent` 时 87.5 显示为 87.5%（一位小数）。先核算合计、比例和统计量并标明来源。参考 [混合表](../examples/mixed-table.json) 和 [图文报告](../examples/report.json)。
- 分组表头按外到内的标签路径填写。单元格脚注的行列从 1 起，回读分组范围从 0 起且不含右端点。见 [分组表头与脚注](../examples/charts/README.md#分组表头与脚注)。
- `spv chart 图.json --out 新图.spv` 使用与 `charts` 元素相同的规格。[连续折线](../examples/line.json) 要求横坐标严格递增，[散点](../examples/scatter.json) 允许重复横坐标。分组柱、堆积柱、多系列折线、饼图和直方图见 [图表输入](../examples/charts/README.md#图表输入)。直方图输入原始样本，图上分箱边界与频数另查。

## 合并或拆分

先独立验完每份原件。`spv edit A.spv B.spv --out 合并.spv` 默认按输入顺序合并。传 `--params-file` 时依次处理 `select`、`delete`、`order`，始终使用原组号。`delete` 只能删除已选组，`order` 须恰好列出全部保留组。修改映射用原组号字符串作键。`titles` 同改目录与标题，`labels` 只改目录，同一组二选一。`texts` 仅替换单个普通文本。`split=true` 时 `--out` 指向新目录，见 [拆分参数](../examples/archive-split.json)。

`structure_verified=true` 只确认结构。重新检查组序、题号、表图数和关键数据。需要证明 IBM 可编辑性时，在 [GUI 工作副本](gui-operations.md) 已保存、无对话框或待确认提交时执行 `spv native 文件.spv --run-dir R --out 新验收目录 --edit-copy`。核对 `edited_and_reopened`、表格底色和图宽的保留情况，目检导出的 PNG。交付未经测试性修改的文件。
